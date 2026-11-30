"""
Backend Engineer Agent (Phase 3: TDD & Implementation)
Implements core business logic and FastAPI endpoints based on Work Packages (WPs) or specifications,
executing automated test-and-repair loops without Human-in-the-Loop.
"""

import argparse
import ast
import json
import subprocess
import sys
import time
import uuid
from pathlib import Path
from typing import Any, Literal, TypedDict

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field

from src.llm.factory import get_chat_model
from src.observability.tracing import (
    append_trace,
    estimate_cost_credits,
    usage_from_message,
)

REPO_ROOT = Path(__file__).resolve().parents[2]


class BackendImplementationReport(BaseModel):
    status: Literal["success", "tests_failed", "error", "unparseable"]
    wp_id: str = "WP-UNKNOWN"
    target_files: list[str] = Field(default_factory=list)
    tests_passed: bool = False
    iterations_used: int = 1
    summary: str
    changes: list[str] = Field(default_factory=list)
    test_output: str = ""


class BackendState(TypedDict, total=False):
    wp_content: str
    wp_id: str
    target_file: str
    test_files: list[str]
    current_iteration: int
    max_iterations: int
    current_code: str
    test_passed: bool
    test_output: str
    result: dict[str, Any]
    error: str


def read_repository_text_file(relative_path: str, base_dir: str | Path | None = None) -> str:
    """Sicherer Dateizugriff innerhalb des Repositorys bzw. autorisierten Kunden-Checkouts mit Path-Traversal-Schutz."""
    root = REPO_ROOT if not base_dir else (Path(base_dir).resolve() if Path(base_dir).is_absolute() else (REPO_ROOT / base_dir).resolve())
    requested = (root / relative_path).resolve()
    try:
        requested.relative_to(root)
    except ValueError as exc:
        raise ValueError(f"Security Violation: Pfad '{relative_path}' verlässt das Repository-Verzeichnis!") from exc

    if not requested.exists():
        raise FileNotFoundError(f"Datei nicht gefunden: {relative_path}")

    return requested.read_text(encoding="utf-8")


def write_repository_text_file(relative_path: str, content: str, base_dir: str | Path | None = None) -> None:
    """Sicheres Schreiben von Quellcode innerhalb des Repositorys bzw. autorisierten Kunden-Checkouts mit Path-Traversal- und .git-Schutz."""
    from src.agents.common import write_target_text_file
    try:
        write_target_text_file(relative_path, content, target_dir=base_dir)
    except ValueError as exc:
        raise ValueError(f"Security Violation: {exc}") from exc


def run_pytest(test_files: list[str]) -> tuple[bool, str]:
    """Führt automatisierte Tests via pytest aus (TDD Loop)."""
    if not test_files:
        return True, "No test files specified."

    cmd = [sys.executable, "-m", "pytest"] + test_files

    try:
        result = subprocess.run(
            cmd,
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            timeout=60,
        )
        output = (result.stdout + "\n" + result.stderr).strip()
        return result.returncode == 0, output
    except subprocess.TimeoutExpired:
        return False, "Pytest execution timed out after 60 seconds."
    except Exception as exc:
        return False, f"Execution error running pytest: {str(exc)}"


def _message_text(message: Any) -> str:
    """Konvertiert String- oder Listen-Outputs in reinen Text."""
    content = getattr(message, "content", "")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict) and isinstance(item.get("text"), str):
                parts.append(item["text"])
        return "\n".join(parts)
    return str(content)


def _parse_backend_output(text: str) -> dict:
    """Parst die Backend-Agent-Antwort robust als JSON.

    Reihenfolge: direktes JSON, JSON-Codeblock, Python-Codeblock.
    Der ursprüngliche JSON-Fehler wird erneut ausgelöst, wenn nichts passt.
    """
    try:
        return json.loads(text, strict=False)
    except json.JSONDecodeError as exc:
        first_error = exc

    if "```json" in text:
        block = text.split("```json", 1)[1].split("```", 1)[0]
        try:
            return json.loads(block, strict=False)
        except json.JSONDecodeError:
            pass

    if "```python" in text:
        code = text.split("```python", 1)[1].split("```", 1)[0].strip()
        return {"code": code}

    raise first_error


def _parse_result(text: str, wp_id: str, tests_passed: bool, iterations: int, test_output: str) -> BackendImplementationReport:
    """Parst die Antwort des LLM und sichert deterministische Metriken ab."""
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`")
        if cleaned.startswith("json"):
            cleaned = cleaned[4:].lstrip()

    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start >= 0 and end > start:
        cleaned = cleaned[start : end + 1]

    try:
        parsed_json = json.loads(cleaned)
        parsed_json["wp_id"] = wp_id
        parsed_json["tests_passed"] = tests_passed
        parsed_json["iterations_used"] = iterations
        parsed_json["test_output"] = test_output[-2000:] if test_output else ""
        if not tests_passed and parsed_json.get("status") == "success":
            parsed_json["status"] = "tests_failed"
        return BackendImplementationReport.model_validate(parsed_json)
    except Exception as exc:
        return BackendImplementationReport(
            status="unparseable",
            wp_id=wp_id,
            target_files=[],
            tests_passed=tests_passed,
            iterations_used=iterations,
            summary=f"Could not parse LLM output: {exc}",
            changes=[],
            test_output=test_output[-2000:] if test_output else "",
        )


def build_backend_graph(llm: Any | None = None):
    """Baut den autonomen LangGraph für den Backend Agent (ohne Human-in-the-Loop)."""
    llm = llm or get_chat_model(role="worker")

    def load_context(state: BackendState) -> BackendState:
        try:
            target_file = state.get("target_file", "src/app/main.py")
            current_code = ""
            target_path = (REPO_ROOT / target_file).resolve()
            if target_path.exists() and target_path.is_file():
                current_code = read_repository_text_file(target_file)

            return {
                "current_code": current_code,
                "current_iteration": 0,
                "max_iterations": state.get("max_iterations", 3),
            }
        except Exception as exc:
            return {"error": str(exc)}

    def route_after_load(state: BackendState):
        return END if state.get("error") else "implement"

    def implement(state: BackendState) -> BackendState:
        iteration = state.get("current_iteration", 0) + 1
        system = SystemMessage(
            content=(
                "You are the Backend / API Engineer for an enterprise AI development pipeline (Phase 3). "
                "Your role is to implement core business logic and FastAPI endpoints according to the Work Package, "
                "architecture specifications, and tests without Human-in-the-Loop.\n"
                "Return ONLY a valid JSON object matching this schema:\n"
                "{\n"
                '  "status": "success",\n'
                '  "target_files": ["src/app/main.py"],\n'
                '  "summary": "Implemented requested endpoints and logic",\n'
                '  "changes": ["Added endpoint X", "Updated model Y"],\n'
                '  "code": "FULL_SOURCE_CODE_OF_TARGET_FILE"\n'
                "}\n"
                "Do not include markdown code block wrappers around the JSON if possible."
            )
        )

        test_feedback = ""
        if state.get("test_output") and not state.get("test_passed"):
            test_feedback = f"\n\nPREVIOUS TEST FAILURE (Iteration {iteration - 1}):\n{state['test_output']}\nPlease fix the errors identified in the test output."

        human = HumanMessage(
            content=(
                f"Work Package Specification:\n{state.get('wp_content', '')}\n\n"
                f"Target File: {state.get('target_file', 'src/app/main.py')}\n\n"
                f"Current Code:\n{state.get('current_code', '')}"
                f"{test_feedback}"
            )
        )

        try:
            response = llm.invoke([system, human])
            text = _message_text(response)
            usage = usage_from_message(response)

            cleaned = text.strip()
            if cleaned.startswith("```"):
                cleaned = cleaned.strip("`")
                if cleaned.startswith("json"):
                    cleaned = cleaned[4:].lstrip()

            start = cleaned.find("{")
            end = cleaned.rfind("}")
            if start >= 0 and end > start:
                cleaned = cleaned[start : end + 1]

            parsed = json.loads(cleaned)
            new_code = parsed.get("code")
            target_file = state.get("target_file", "src/app/main.py")

            if new_code:
                base_dir = state.get("target_dir") or state.get("base_dir")
                write_repository_text_file(target_file, new_code, base_dir=base_dir)
                code_to_keep = new_code
            else:
                code_to_keep = state.get("current_code", "")

            return {
                "current_code": code_to_keep,
                "current_iteration": iteration,
                "result": {
                    "summary": parsed.get("summary", "Code updated"),
                    "changes": parsed.get("changes", []),
                    "target_files": parsed.get("target_files", [target_file]),
                    "_usage": usage,
                    "_raw_text": text,
                },
            }
        except Exception as exc:
            return {"error": f"LLM / Implementation Exception: {str(exc)}", "current_iteration": iteration}

    def run_tests(state: BackendState) -> BackendState:
        test_files = state.get("test_files", [])
        if not test_files:
            return {"test_passed": True, "test_output": "No tests provided."}

        passed, output = run_pytest(test_files)
        return {
            "test_passed": passed,
            "test_output": output,
        }

    def route_after_tests(state: BackendState):
        if state.get("error"):
            return END
        if state.get("test_passed", False):
            return "finalize"

        iteration = state.get("current_iteration", 0)
        max_iter = state.get("max_iterations", 3)
        if iteration >= max_iter:
            return "finalize"

        # Automated repair loop
        return "implement"

    def finalize(state: BackendState) -> BackendState:
        wp_id = state.get("wp_id", "WP-UNKNOWN")
        passed = state.get("test_passed", False)
        iterations = state.get("current_iteration", 1)
        test_output = state.get("test_output", "")

        raw_result = state.get("result", {})
        raw_text = raw_result.get("_raw_text", json.dumps({
            "status": "success" if passed else "tests_failed",
            "summary": raw_result.get("summary", "Completed implementation cycle."),
            "changes": raw_result.get("changes", []),
        }))

        report = _parse_result(raw_text, wp_id, passed, iterations, test_output)
        report_dict = report.model_dump()
        report_dict["_usage"] = raw_result.get("_usage", (None, None))
        return {"result": report_dict}

    builder = StateGraph(BackendState)
    builder.add_node("load_context", load_context)
    builder.add_node("implement", implement)
    builder.add_node("run_tests", run_tests)
    builder.add_node("finalize", finalize)

    builder.add_edge(START, "load_context")
    builder.add_conditional_edges("load_context", route_after_load, ["implement", END])
    builder.add_edge("implement", "run_tests")
    builder.add_conditional_edges("run_tests", route_after_tests, ["implement", "finalize", END])
    builder.add_edge("finalize", END)

    return builder.compile()


def run_backend_agent(
    wp_content: str,
    *,
    wp_id: str = "WP-101",
    target_file: str = "src/app/main.py",
    test_files: list[str] | None = None,
    max_iterations: int = 3,
    task_id: str = "BACKEND-IMPL-001",
    workflow_id: str | None = None,
    trace_file: str | None = None,
) -> BackendImplementationReport:
    """Führt den autonomen Backend-Agenten aus und zeichnet Observability Traces auf."""
    run_id = str(uuid.uuid4())
    actual_workflow_id = workflow_id or run_id
    started = time.perf_counter()
    graph = build_backend_graph()

    test_file_list = test_files or []

    state = graph.invoke({
        "wp_content": wp_content,
        "wp_id": wp_id,
        "target_file": target_file,
        "test_files": test_file_list,
        "max_iterations": max_iterations,
    })
    duration = time.perf_counter() - started

    provider = "unknown"
    model = "unknown"
    try:
        from src.app.settings import get_settings
        settings = get_settings()
        provider = settings.llm_provider
        model = settings.llm_model
    except Exception:
        pass

    if state.get("error"):
        append_trace(
            {
                "run_id": run_id,
                "workflow_id": actual_workflow_id,
                "task_id": task_id,
                "agent": "backend_agent",
                "role": "backend_engineer",
                "provider": provider,
                "model": model,
                "status": "error",
                "tools": ["read_repository_text_file", "write_repository_text_file", "run_pytest"],
                "calls": state.get("current_iteration", 1),
                "duration_seconds": round(duration, 4),
                "error": state["error"],
                "estimated_cost_credits": estimate_cost_credits(
                    duration_seconds=duration,
                    input_tokens=0,
                    output_tokens=0,
                    calls=state.get("current_iteration", 1),
                ),
            },
            trace_file,
        )
        raise RuntimeError(state["error"])

    raw = dict(state.get("result", {}))
    input_tokens, output_tokens = raw.pop("_usage", (None, None))
    result = BackendImplementationReport.model_validate(raw)

    append_trace(
        {
            "run_id": run_id,
            "workflow_id": actual_workflow_id,
            "task_id": task_id,
            "agent": "backend_agent",
            "role": "backend_engineer",
            "provider": provider,
            "model": model,
            "status": "success" if result.tests_passed else "tests_failed",
            "result_status": result.status,
            "tools": ["read_repository_text_file", "write_repository_text_file", "run_pytest"],
            "calls": result.iterations_used,
            "duration_seconds": round(duration, 4),
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "estimated_cost_credits": estimate_cost_credits(
                duration_seconds=duration,
                input_tokens=input_tokens or 0,
                output_tokens=output_tokens or 0,
                calls=result.iterations_used,
            ),
        },
        trace_file,
    )
    return result


def _apply_surgical_edit(content: str, old: str, new: str, path: str) -> str:
    """F-NEW-T8: Wendet ein gezieltes Search/Replace-Snippet fehlertolerant auf eine Datei an."""
    if not old:
        return content + ("\n" if content and not content.endswith("\n") else "") + new

    if old in content:
        return content.replace(old, new, 1)

    # CRLF/LF-Normalisierung fuer plattformuebergreifende Treffer
    use_crlf = "\r\n" in content
    content_lf = content.replace("\r\n", "\n")
    old_lf = old.replace("\r\n", "\n")
    new_lf = new.replace("\r\n", "\n")
    if old_lf in content_lf:
        updated_lf = content_lf.replace(old_lf, new_lf, 1)
        return updated_lf.replace("\n", "\r\n") if use_crlf else updated_lf

    # Zeilenweiser Fallback bei leichten Whitespace-Abweichungen am Zeilenende
    src_lines = content_lf.split("\n")
    old_lines = [ln.rstrip() for ln in old_lf.strip("\n").split("\n")]
    if old_lines:
        matches: list[int] = []
        win = len(old_lines)
        for idx in range(len(src_lines) - win + 1):
            if [ln.rstrip() for ln in src_lines[idx : idx + win]] == old_lines:
                matches.append(idx)
        if len(matches) == 1:
            start_idx = matches[0]
            new_lines = new_lf.strip("\n").split("\n")
            merged = src_lines[:start_idx] + new_lines + src_lines[start_idx + win :]
            joined = "\n".join(merged)
            return joined.replace("\n", "\r\n") if use_crlf else joined

        # Einrueckungs-normalisierter Fallback (strip) bei eindeutigem Treffer
        old_stripped = [ln.strip() for ln in old_lines]
        if any(old_stripped):
            strip_matches: list[int] = []
            for idx in range(len(src_lines) - win + 1):
                if [ln.strip() for ln in src_lines[idx : idx + win]] == old_stripped:
                    strip_matches.append(idx)
            if len(strip_matches) == 1:
                start_idx = strip_matches[0]
                src_indent = ""
                old_indent = ""
                for s_ln, o_ln in zip(src_lines[start_idx : start_idx + win], old_lines):
                    if s_ln.strip() and o_ln.strip():
                        src_indent = s_ln[: len(s_ln) - len(s_ln.lstrip())]
                        old_indent = o_ln[: len(o_ln) - len(o_ln.lstrip())]
                        break
                new_lines_raw = new_lf.strip("\n").split("\n")
                adjusted_new: list[str] = []
                for n_ln in new_lines_raw:
                    if not n_ln.strip():
                        adjusted_new.append("")
                    elif old_indent and n_ln.startswith(old_indent):
                        adjusted_new.append(src_indent + n_ln[len(old_indent) :])
                    elif not old_indent and src_indent and not n_ln.startswith(src_indent):
                        adjusted_new.append(src_indent + n_ln)
                    else:
                        adjusted_new.append(n_ln)
                merged = src_lines[:start_idx] + adjusted_new + src_lines[start_idx + win :]
                joined = "\n".join(merged)
                return joined.replace("\n", "\r\n") if use_crlf else joined

    raise ValueError(f"Edit target snippet not found in '{path}': {old[:100]!r}")


def apply_backend_changes(
    parsed: dict[str, Any],
    *,
    authorized_files: list[str],
    current_files: dict[str, str],
    target_dir: str | Path | None = None,
    edit_errors: list[str] | None = None,
) -> list[str]:
    """F-NEW-T8: Autorisierter Multi-File-Schreibzugriff fuer den Backend-Agenten.

    Erlaubt gezielte Datei-Edits ('edits'), Voll-Updates ('files') sowie das
    abwaertskompatible Einzeldatei-Feld ('code') – strikt begrenzt auf authorized_files.
    """
    allowed = set(authorized_files)
    buffers: dict[str, str] = dict(current_files)
    modified: list[str] = []

    def _check_allowed(rel_path: str) -> str:
        norm = rel_path.replace("\\", "/").strip()
        if norm not in allowed:
            raise ValueError(
                f"Security Violation: File '{norm}' is not in authorized input_files {authorized_files}"
            )
        return norm

    def _mark_modified(rel_path: str) -> None:
        if rel_path not in modified:
            modified.append(rel_path)

    edits = parsed.get("edits")
    files_field = parsed.get("files")

    if isinstance(edits, list) and edits:
        for item in edits:
            if not isinstance(item, dict):
                continue
            rel_path = _check_allowed(str(item.get("path", "")))
            base_text = buffers.get(rel_path, "")
            item_modified = False
            if isinstance(item.get("replacements"), list):
                for rep in item["replacements"]:
                    if isinstance(rep, dict) and "old" in rep and "new" in rep:
                        try:
                            base_text = _apply_surgical_edit(
                                base_text, str(rep["old"]), str(rep["new"]), rel_path
                            )
                            item_modified = True
                        except ValueError as exc:
                            if edit_errors is None:
                                raise
                            edit_errors.append(str(exc))
            elif "old" in item and "new" in item:
                try:
                    base_text = _apply_surgical_edit(
                        base_text, str(item["old"]), str(item["new"]), rel_path
                    )
                    item_modified = True
                except ValueError as exc:
                    if edit_errors is None:
                        raise
                    edit_errors.append(str(exc))
            elif isinstance(item.get("code"), str):
                base_text = item["code"]
                item_modified = True
            if item_modified:
                buffers[rel_path] = base_text
                _mark_modified(rel_path)

    if isinstance(files_field, list) and files_field:
        for entry in files_field:
            if isinstance(entry, dict) and entry.get("path") and isinstance(entry.get("code"), str):
                rel_path = _check_allowed(str(entry["path"]))
                buffers[rel_path] = entry["code"]
                _mark_modified(rel_path)
    elif isinstance(files_field, dict) and files_field:
        for raw_path, file_code in files_field.items():
            if isinstance(file_code, str):
                rel_path = _check_allowed(str(raw_path))
                buffers[rel_path] = file_code
                _mark_modified(rel_path)

    if not modified and isinstance(parsed.get("code"), str) and parsed.get("code"):
        primary = _check_allowed(authorized_files[0])
        buffers[primary] = parsed["code"]
        _mark_modified(primary)

    if not modified and edit_errors:
        raise ValueError("; ".join(edit_errors))

    for rel_path in modified:
        if target_dir:
            write_repository_text_file(rel_path, buffers[rel_path], base_dir=target_dir)
        else:
            write_repository_text_file(rel_path, buffers[rel_path])

    return modified


def my_backend_agent(state: dict[str, Any], attempt: int = 1) -> dict[str, Any]:
    """
    Contract-Funktion für die Multi-Agenten-Pipeline (src/workflows/feature_pipeline.py).

    F-NEW-T8: Unterstützt neben Einzeldateien auch autorisierte Multi-File-Änderungen
    über alle in state['task']['input_files'] freigegebenen Projektdateien.
    """
    task = state.get("task", {})
    task_id = task.get("task_id", "BACKEND-IMPL-001")
    task_desc = task.get("description", "Implement requested backend feature.")
    raw_inputs = task.get("input_files") or ["src/app/main.py"]
    authorized_files = list(dict.fromkeys(f.replace("\\", "/").strip() for f in raw_inputs if f))
    target_file = authorized_files[0]
    test_targets = [
        t.replace("\\", "/").strip()
        for t in (task.get("test_targets") or [])
        if t and t.replace("\\", "/").strip() not in authorized_files
    ]
    target_dir = task.get("target_dir")
    wf_id = state.get("workflow_id") or str(uuid.uuid4())
    trace_file = state.get("trace_file")
    started = time.perf_counter()
    run_id = str(uuid.uuid4())

    req_rep = state.get("requirements_report", {})
    plan_rep = state.get("project_plan_report", {})
    arch_rep = state.get("architecture_report", {})
    qa_rep = state.get("qa_security_report", {})

    if target_dir:
        issue_name = task.get("issue_file") or "issue_t3.md"
        try:
            issue_doc = read_repository_text_file(issue_name, base_dir=target_dir)
            task_desc = f"{task_desc}\n\nCustomer Issue Specification ({issue_name}):\n{issue_doc}"
        except Exception:
            pass

    if attempt == 1:
        feedback_parts = [
            f"Feature Description:\n{task_desc}",
            f"\nRequirements (PO):\n{json.dumps(req_rep, separators=(',', ':'), ensure_ascii=False)}",
            f"\nProject Plan (PM):\n{json.dumps(plan_rep, separators=(',', ':'), ensure_ascii=False)}",
            f"\nArchitecture Spec (SA):\n{json.dumps(arch_rep, separators=(',', ':'), ensure_ascii=False)}",
        ]
    else:
        feedback_parts = [
            f"Feature Description:\n{task_desc}",
            f"\nRequirements (PO):\n{json.dumps(req_rep, separators=(',', ':'), ensure_ascii=False)}",
        ]

    if attempt > 1 and qa_rep:
        feedback_parts.append(
            f"\nPREVIOUS QA / TEST FEEDBACK (Attempt {attempt - 1}):\n"
            f"{json.dumps(qa_rep, separators=(',', ':'), ensure_ascii=False)}"
        )
        pytest_exec = qa_rep.get("pytest_execution")
        if isinstance(pytest_exec, dict):
            pytest_out = pytest_exec.get("output_excerpt") or pytest_exec.get("output")
            if pytest_out:
                feedback_parts.append(
                    f"\nFAILED PYTEST OUTPUT (root cause & summary):\n{str(pytest_out)[:2500]}"
                )
    prev_impl = state.get("implementation_report") or state.get("implementation")
    if attempt > 1 and prev_impl:
        feedback_parts.append(
            f"\nPREVIOUS IMPLEMENTATION ATTEMPT FEEDBACK (Attempt {attempt - 1}):\n"
            f"{json.dumps(prev_impl, separators=(',', ':'), ensure_ascii=False)}\n"
            "IMPORTANT: Copy 'old' snippets VERBATIM (1-3 exact lines) from Current Contents below!"
        )

    full_spec = "\n\n".join(feedback_parts)
    tools_used = ["read_repository_text_file"]

    current_files: dict[str, str] = {}
    for rel_path in authorized_files:
        try:
            current_files[rel_path] = (
                read_repository_text_file(rel_path, base_dir=target_dir)
                if target_dir
                else read_repository_text_file(rel_path)
            )
        except Exception:
            current_files[rel_path] = ""

    readonly_test_context: list[str] = []
    if len(authorized_files) > 1 or attempt > 1:
        for t_path in test_targets:
            try:
                t_code = (
                    read_repository_text_file(t_path, base_dir=target_dir)
                    if target_dir
                    else read_repository_text_file(t_path)
                )
                t_limit = 2500 if attempt > 1 else 4000
                readonly_test_context.append(
                    f"--- Read-Only Test Suite ({t_path}) ---\n{t_code[:t_limit]}"
                )
            except Exception:
                pass

    llm = state.get("_injected_llm") or get_chat_model(json_mode=True, role="worker")

    if len(authorized_files) == 1:
        system = SystemMessage(
            content=(
                "You are the Implementation / Backend Engineer. Implement or update the source code (Python, HTML5, or CSS3) "
                "for the target file based on the specifications provided by PO, PM, Architect, and QA.\n"
                "Preserve all mandatory customer texts verbatim when editing HTML/CSS.\n"
                "Return ONLY a valid JSON object matching this schema:\n"
                "{\n"
                '  "status_str": "approved",\n'
                '  "summary": "Summary of what was changed",\n'
                '  "code": "FULL_SOURCE_CODE_OF_TARGET_FILE"\n'
                "}\n"
                "If you cannot implement the request or if there is a fatal blocker, set 'status_str' to 'changes_requested'.\n"
                "Do not include any text outside the JSON object."
            )
        )
        human_parts = [
            f"Target File: {target_file}",
            f"Attempt: {attempt}\n",
            f"Specifications & Context:\n{full_spec}\n",
            f"Current Code of {target_file}:\n{current_files.get(target_file, '')}",
        ]
        if readonly_test_context:
            human_parts.append("\n\n" + "\n\n".join(readonly_test_context))
        human = HumanMessage(content="\n".join(human_parts))
    else:
        files_listing = "\n\n".join(
            f"=== Authorized File: {path} ===\n{code}"
            for path, code in current_files.items()
        )
        system = SystemMessage(
            content=(
                "You are the Implementation / Backend Engineer (F-NEW-T8 Multi-File Mode). "
                "Update all necessary files from the Authorized Editable Files list so that code, API, UI, "
                "and tests stay 100% consistent. You may ONLY edit paths listed in Authorized Editable Files.\n"
                "Prefer compact surgical 'edits' (exact 'old' snippet -> 'new' replacement) so your JSON response "
                "never exceeds output token limits. Copy 'old' snippets VERBATIM (character-for-character, 1-3 lines) "
                "from Current Contents; never paraphrase or invent lines in 'old'. To append a new test/function at the end of a file, use the last "
                "few existing lines of that file in 'old' and include them plus the new function in 'new'.\n"
                "Return ONLY a valid JSON object matching this schema:\n"
                "{\n"
                '  "status_str": "approved",\n'
                '  "summary": "Summary of coordinated multi-file changes",\n'
                '  "edits": [\n'
                '    {"path": "authorized_file.py", "old": "exact existing lines", "new": "updated lines"}\n'
                "  ]\n"
                "}\n"
                "(Alternatively, 'files': [{'path': '...', 'code': 'FULL_CODE'}] is also accepted for complete rewrites.)\n"
                "Do not include any text outside the JSON object."
            )
        )
        human_parts = [
            f"Authorized Editable Files: {json.dumps(authorized_files)}",
            f"Attempt: {attempt}\n",
            f"Specifications & Context:\n{full_spec}\n",
            f"Current Contents of Authorized Editable Files:\n{files_listing}",
        ]
        if readonly_test_context:
            human_parts.append(
                "\n\nRead-Only Verification Tests (DO NOT EDIT these files, ensure your code passes them):\n"
                + "\n\n".join(readonly_test_context)
            )
        human = HumanMessage(content="\n".join(human_parts))

    in_tok: int | None = None
    out_tok: int | None = None
    llm_called = False
    try:
        llm_called = True
        response = llm.invoke([system, human])
        in_tok, out_tok = usage_from_message(response)
        text = _message_text(response).strip()

        if text.startswith("```"):
            text = text.strip("`")
            if text.startswith("json"):
                text = text[4:].lstrip()

        start = text.find("{")
        end = text.rfind("}")
        if start >= 0 and end > start:
            text = text[start : end + 1]

        parsed = _parse_backend_output(text)
        edit_errors: list[str] = []
        modified_files = apply_backend_changes(
            parsed,
            authorized_files=authorized_files,
            current_files=current_files,
            target_dir=target_dir,
            edit_errors=edit_errors,
        )
        if modified_files:
            tools_used.append("write_repository_text_file")
            for rel_path in modified_files:
                if rel_path.endswith(".py"):
                    try:
                        py_src = (
                            read_repository_text_file(rel_path, base_dir=target_dir)
                            if target_dir
                            else read_repository_text_file(rel_path)
                        )
                        ast.parse(py_src, filename=rel_path)
                    except SyntaxError as syn_exc:
                        edit_errors.append(
                            f"SyntaxError in '{rel_path}' line {syn_exc.lineno}: {syn_exc.msg}"
                        )

        status_str = parsed.get("status_str", "approved")
        if status_str not in ("approved", "changes_requested"):
            status_str = "approved"
        if edit_errors:
            status_str = "changes_requested"

        summary = parsed.get(
            "summary",
            f"Backend implemented changes for {', '.join(modified_files or [target_file])} (attempt {attempt}).",
        )
        if edit_errors:
            summary = f"{summary} | Partial edit warnings: {'; '.join(edit_errors)}"
        duration = time.perf_counter() - started

        if trace_file:
            from src.app.settings import get_settings
            settings = get_settings()
            append_trace(
                {
                    "run_id": run_id,
                    "workflow_id": wf_id,
                    "task_id": task_id,
                    "agent": "backend_agent",
                    "role": "backend_api_engineer",
                    "provider": settings.llm_provider if not state.get("_injected_llm") else "injected",
                    "model": getattr(llm, "model", settings.llm_model) if not state.get("_injected_llm") else getattr(llm, "model", "mock"),
                    "status": "success",
                    "result_status": status_str,
                    "tools": tools_used,
                    "modified_files": modified_files or [target_file],
                    "calls": 1,
                    "duration_seconds": round(duration, 4),
                    "input_tokens": in_tok,
                    "output_tokens": out_tok,
                    "estimated_cost_credits": estimate_cost_credits(
                        duration_seconds=duration,
                        input_tokens=in_tok or 0,
                        output_tokens=out_tok or 0,
                        calls=1,
                    ),
                },
                trace_file,
            )

        return {
            "status_str": status_str,
            "summary": summary,
            "modified_files": modified_files or [target_file],
            "attempt": attempt,
        }
    except Exception as exc:
        duration = time.perf_counter() - started
        if trace_file and llm_called:
            try:
                from src.app.settings import get_settings
                settings = get_settings()
                append_trace(
                    {
                        "run_id": run_id,
                        "workflow_id": wf_id,
                        "task_id": task_id,
                        "agent": "backend_agent",
                        "role": "backend_api_engineer",
                        "provider": settings.llm_provider if not state.get("_injected_llm") else "injected",
                        "model": getattr(llm, "model", settings.llm_model) if not state.get("_injected_llm") else getattr(llm, "model", "mock"),
                        "status": "error",
                        "result_status": "changes_requested",
                        "tools": tools_used,
                        "calls": 1,
                        "duration_seconds": round(duration, 4),
                        "input_tokens": in_tok,
                        "output_tokens": out_tok,
                        "error": str(exc),
                        "estimated_cost_credits": estimate_cost_credits(
                            duration_seconds=duration,
                            input_tokens=in_tok or 0,
                            output_tokens=out_tok or 0,
                            calls=1,
                        ),
                    },
                    trace_file,
                )
            except Exception:
                pass
        return {
            "status_str": "changes_requested",
            "summary": f"Backend agent error on attempt {attempt}: {exc}",
            "modified_files": [],
            "attempt": attempt,
        }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Autonomous Backend Engineer Agent (Phase 3)")
    parser.add_argument("--wp", type=str, default="Implement health and metrics endpoint in FastAPI", help="Work package description")
    parser.add_argument("--wp-id", type=str, default="WP-101", help="Work Package ID")
    parser.add_argument("--target", type=str, default="src/app/main.py", help="Target source file")
    parser.add_argument("--test", type=str, action="append", default=[], help="Pytest file to verify implementation")
    args = parser.parse_args()

    print(f"Running Backend Agent for {args.wp_id}...")
    try:
        report = run_backend_agent(
            wp_content=args.wp,
            wp_id=args.wp_id,
            target_file=args.target,
            test_files=args.test,
        )
        print(report.model_dump_json(indent=2))
    except Exception as exc:
        print(f"Backend Agent failed: {exc}", file=sys.stderr)
        sys.exit(1)
