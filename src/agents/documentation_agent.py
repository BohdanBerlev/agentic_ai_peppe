"""
Documentation & Release Briefing Agent (Post-Pipeline Stage after Cost Agent)
Synthesizes workflow traces, CostReport metrics, customer issue context, and session rubric/task sheets
into a comprehensive, AI-ready Markdown briefing (.md) for team handover and instructor presentation.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import time
import uuid
from pathlib import Path
from typing import Any, Literal, TypedDict

from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field

from src.agents.common import clean_json_block, extract_message_text
from src.app.settings import get_settings
from src.llm.factory import get_chat_model
from src.observability.tracing import (
    append_trace,
    estimate_cost_credits,
    usage_from_message,
)

REPO_ROOT = Path(__file__).resolve().parents[2]


class RubricMappingItem(BaseModel):
    criterion: str
    how_addressed: str
    evidence_ref: str = ""


class DocumentationSynthesis(BaseModel):
    status_str: Literal["approved", "changes_requested", "unparseable"] = "approved"
    executive_summary: str
    approach_and_architecture: str
    solutions_built: list[str] = Field(default_factory=list)
    problems_and_resolutions: list[str] = Field(default_factory=list)
    rubric_mapping: list[RubricMappingItem] = Field(default_factory=list)
    instructor_pitch_points: list[str] = Field(default_factory=list)
    lessons_learned: list[str] = Field(default_factory=list)


class DocumentationReport(BaseModel):
    status: Literal["success", "error", "unparseable"] = "success"
    status_str: Literal["approved", "changes_requested", "unparseable"] = "approved"
    task_id: str
    workflow_id: str
    markdown_path: str
    summary: str
    solutions_count: int = 0
    rubric_items_mapped: int = 0


class DocumentationState(TypedDict, total=False):
    trace_file: str
    session_folder: str
    cost_report: dict[str, Any]
    output_md_path: str
    allow_external_output: bool
    trace_records: list[dict[str, Any]]
    workflow_summary: dict[str, Any]
    rubric_excerpt: str
    task_sheet_excerpt: str
    issue_excerpt: str
    synthesis: dict[str, Any]
    markdown_content: str
    saved_path: str
    error: str


def _load_session_task_and_rubric(session_folder: str) -> str:
    """Map session folders to task sheets and evaluation rubrics, returning a compact excerpt (~1500 chars each)."""
    match = re.search(r"(\d+)", session_folder or "")
    if not match:
        return ""
    num = int(match.group(1))
    if 3 <= num <= 5:
        sub_folder = "session-03-05"
    elif 6 <= num <= 8:
        sub_folder = "session-06-08"
    else:
        sub_folder = f"session-{num:02d}"
    folder_path = REPO_ROOT / "task sheets" / sub_folder
    if not folder_path.is_dir():
        folder_path = REPO_ROOT / "task sheets"
    if not folder_path.is_dir():
        return ""
    num_pad = f"{num:02d}"
    task_text = ""
    rubric_text = ""
    for path in sorted(folder_path.rglob("*.md")):
        name_low = path.name.lower()
        if f"_{num_pad}" in name_low or f"termin_{num}" in name_low or f"session_{num_pad}" in name_low or sub_folder in path.as_posix():
            try:
                raw = path.read_text(encoding="utf-8", errors="ignore")
            except Exception:
                continue
            if ("aufgaben" in name_low or "task" in name_low) and not task_text:
                task_text = f"Aufgabenblatt ({path.name}):\n{raw[:1500]}"
            elif ("bewertung" in name_low or "rubric" in name_low) and not rubric_text:
                rubric_text = f"Bewertungsraster ({path.name}):\n{raw[:1500]}"
    excerpts = [ex for ex in (task_text, rubric_text) if ex]
    return "\n\n".join(excerpts) if excerpts else ""


def _collect_problem_alerts(steps: list[dict[str, Any]], res_state: dict[str, Any], problems_and_resolutions: list[str]) -> list[tuple[str, str]]:
    """Deterministically scan steps, result state, and problems for errors, failed tests, security risks, or retries."""
    alerts: list[tuple[str, str]] = []
    seen_alerts = set()
    
    for step in steps:
        st = str(step.get("status", "")).lower()
        r_st = str(step.get("result_status", "")).lower()
        if st in ("error", "invalid_output", "failed") or r_st == "changes_requested":
            sev = "CAUTION" if st in ("error", "failed") or r_st == "changes_requested" else "WARNING"
            msg = f"Agent `{step.get('agent', 'unknown')}` (Rolle: `{step.get('role', 'n/a')}`, Modell: `{step.get('model', 'n/a')}`) meldete Status `{st}` / Result-Status `{r_st}`."
            key = (sev, msg)
            if key not in seen_alerts:
                seen_alerts.add(key)
                alerts.append(key)
        
    impl_attempts = res_state.get("impl_attempts", 1)
    qa_sec = res_state.get("qa_security") or {}
    pytest_exec = qa_sec.get("pytest_execution") or {}
    tests_passed = pytest_exec.get("tests_passed")
    
    if impl_attempts > 1:
        msg = f"Implementierungsversuche (`impl_attempts`) betrugen {impl_attempts} (Retry erforderlich)."
        key = ("WARNING", msg)
        if key not in seen_alerts:
            seen_alerts.add(key)
            alerts.append(key)
            
    if tests_passed is False:
        msg = "Pytest-Ausführung meldete fehlgeschlagene Tests (`tests_passed=False`)."
        key = ("CAUTION", msg)
        if key not in seen_alerts:
            seen_alerts.add(key)
            alerts.append(key)
            
    sec_risks = qa_sec.get("security_risks") or []
    for risk in sec_risks:
        if risk:
            msg = f"Sicherheitsrisiko erkannt: {risk}"
            key = ("WARNING", msg)
            if key not in seen_alerts:
                seen_alerts.add(key)
                alerts.append(key)
                
    for prob in problems_and_resolutions:
        if prob:
            sev = "CAUTION" if any(k in prob.lower() for k in ("error", "fail", "blocker", "critical")) else "WARNING"
            key = (sev, prob)
            if key not in seen_alerts:
                seen_alerts.add(key)
                alerts.append(key)
                
    return alerts


def _discover_session_sheets(session_folder: str) -> tuple[str, str]:
    """Locate matching Aufgabenblatt and Bewertungsraster excerpts for the given session folder (e.g. session-08)."""
    match = re.search(r"(\d+)", session_folder or "")
    if not match:
        return "", ""
    num = int(match.group(1))
    num_pad = f"{num:02d}"
    task_sheets_dir = REPO_ROOT / "task sheets"
    if not task_sheets_dir.is_dir():
        return "", ""

    task_text = ""
    rubric_text = ""
    for path in sorted(task_sheets_dir.rglob("*.md")):
        name_low = path.name.lower()
        if f"_{num_pad}" in name_low or f"termin_{num}" in name_low or f"session_{num_pad}" in name_low:
            try:
                raw = path.read_text(encoding="utf-8", errors="ignore")
            except Exception:
                continue
            if "aufgaben" in name_low and not task_text:
                task_text = f"Quelle ({path.relative_to(REPO_ROOT).as_posix()}):\n{raw[:3000]}"
            elif ("bewertung" in name_low or "rubric" in name_low) and not rubric_text:
                rubric_text = f"Quelle ({path.relative_to(REPO_ROOT).as_posix()}):\n{raw[:3500]}"
    return task_text, rubric_text


def _validate_trace_path(trace_file: str) -> Path:
    raw = Path(trace_file)
    if ".." in raw.parts:
        raise ValueError(f"Security Violation: Path traversal in trace_file '{trace_file}'")
    resolved = raw.resolve() if raw.is_absolute() else (REPO_ROOT / raw).resolve()
    if not resolved.is_file():
        raise FileNotFoundError(f"Trace file not found: {trace_file}")
    return resolved


def _validate_output_md_path(output_md_path: str, *, allow_external: bool = False) -> Path:
    raw = Path(output_md_path)
    if ".." in raw.parts or ".git" in raw.parts:
        raise ValueError(f"Security Violation: Unsafe markdown output path '{output_md_path}'")
    resolved = raw.resolve() if raw.is_absolute() else (REPO_ROOT / raw).resolve()
    if resolved.suffix.lower() != ".md":
        raise ValueError(f"Documentation output must be a .md file, got '{output_md_path}'")
    if not allow_external:
        allowed_docs = (REPO_ROOT / "docs").resolve()
        allowed_ev = (REPO_ROOT / "evidence").resolve()
        if not (
            str(resolved).startswith(str(allowed_docs))
            or str(resolved).startswith(str(allowed_ev))
        ):
            raise ValueError(
                f"Security Violation: Output path '{output_md_path}' must stay inside docs/ or evidence/"
            )
    return resolved


def _coerce_str_list(val: Any) -> list[str]:
    if isinstance(val, list):
        out: list[str] = []
        for item in val:
            if isinstance(item, str) and item.strip():
                out.append(item.strip())
            elif isinstance(item, dict):
                parts = [str(v).strip() for v in item.values() if v is not None and str(v).strip()]
                if len(parts) >= 2:
                    out.append(f"**{parts[0]}** → {' — '.join(parts[1:])}")
                elif parts:
                    out.append(parts[0])
        return out
    if isinstance(val, str) and val.strip():
        return [val.strip()]
    return []


def _parse_documentation_synthesis(text: str) -> DocumentationSynthesis:
    cleaned = clean_json_block(text)
    try:
        data = json.loads(cleaned)
        if isinstance(data, dict):
            raw_status = str(data.get("status_str") or data.get("status") or "approved").strip().lower()
            data["status_str"] = (
                "changes_requested"
                if raw_status in ("changes_requested", "failed", "error")
                else "approved"
            )
            data["executive_summary"] = str(
                data.get("executive_summary")
                or data.get("summary")
                or "Workflow-Durchlauf erfolgreich dokumentiert."
            )
            data["approach_and_architecture"] = str(
                data.get("approach_and_architecture")
                or data.get("approach")
                or "Mehrstufige LangGraph-Pipeline mit Qualitäts- und Human-Gate."
            )
            for key in (
                "solutions_built",
                "problems_and_resolutions",
                "instructor_pitch_points",
                "lessons_learned",
            ):
                data[key] = _coerce_str_list(data.get(key))

            raw_mapping = data.get("rubric_mapping") or []
            norm_mapping: list[dict[str, str]] = []
            if isinstance(raw_mapping, list):
                for entry in raw_mapping:
                    if isinstance(entry, dict):
                        crit = str(
                            entry.get("criterion")
                            or entry.get("id")
                            or entry.get("kriterium")
                            or "Kriterium"
                        )
                        how = str(
                            entry.get("how_addressed")
                            or entry.get("implementation")
                            or entry.get("umsetzung")
                            or entry.get("description")
                            or ""
                        )
                        ev = str(entry.get("evidence_ref") or entry.get("evidence") or entry.get("beleg") or "")
                        if how:
                            norm_mapping.append(
                                {"criterion": crit, "how_addressed": how, "evidence_ref": ev}
                            )
                    elif isinstance(entry, str) and entry.strip():
                        norm_mapping.append(
                            {"criterion": "Anforderung", "how_addressed": entry.strip(), "evidence_ref": ""}
                        )
            data["rubric_mapping"] = norm_mapping
        return DocumentationSynthesis.model_validate(data)
    except Exception as exc:
        return DocumentationSynthesis(
            status_str="unparseable",
            executive_summary=f"Automatische JSON-Synthese unvollständig ({exc}); deterministische Fakten sind unten vollständig aufgeführt.",
            approach_and_architecture="Deterministische Extraktion aus dem JSONL-Workflow-Trace und Cost-Agent-Report.",
            solutions_built=[],
            problems_and_resolutions=[f"Parser-Hinweis: {str(exc)[:180]}"],
            rubric_mapping=[],
            instructor_pitch_points=[],
            lessons_learned=[],
        )


def _render_markdown_document(
    *,
    session_folder: str,
    workflow_summary: dict[str, Any],
    agent_steps: list[dict[str, Any]],
    human_events: list[dict[str, Any]],
    cost_report: dict[str, Any],
    synthesis: DocumentationSynthesis,
    trace_rel_path: str,
) -> str:
    task_id = workflow_summary.get("task_id", "UNKNOWN")
    wf_id = workflow_summary.get("workflow_id", "unknown")
    project_id = workflow_summary.get("project_id", "unknown")
    target_dir = workflow_summary.get("target_dir") or "Factory-Repo"
    status = workflow_summary.get("status", "unknown")
    calls = workflow_summary.get("calls", len(agent_steps))
    dur = workflow_summary.get("duration_seconds", 0.0)
    credits = workflow_summary.get("estimated_cost_credits", 0.0)
    res_state = workflow_summary.get("result_state") or {}

    impl = res_state.get("implementation") or {}
    all_mod_files: list[str] = []
    for st in agent_steps:
        if st.get("agent") == "documentation_agent":
            continue
        for mf in st.get("modified_files") or []:
            if mf and mf not in all_mod_files:
                all_mod_files.append(mf)
    for mf in impl.get("modified_files") or []:
        if mf and mf not in all_mod_files:
            all_mod_files.append(mf)
    mod_files = all_mod_files
    qa = res_state.get("qa_security") or {}
    pytest_exec = qa.get("pytest_execution") or {}
    pytest_summary = pytest_exec.get("summary") or pytest_exec.get("output_excerpt", "")[:120] or "n/a"

    latest_human = human_events[-1] if human_events else {}
    human_app = latest_human.get("human_approval") or res_state.get("human_approval") or {}
    reviewer = latest_human.get("reviewed_by") or human_app.get("reviewed_by") or "ausstehend"
    decision = latest_human.get("decision") or human_app.get("decision") or "pending_human_review"
    prod_commit = latest_human.get("product_commit") or human_app.get("product_commit") or "n/a"

    lines: list[str] = [
        f"# Team- & Dozenten-Briefing: `{task_id}` (`{session_folder}`)",
        "",
        "> **KI-Kontextblock (direkt in eigene KI wie ChatGPT, Claude, Gemini oder lokales Ollama kopierbar):**  ",
        f"> Dieses Dokument beschreibt den realen Multi-Agenten-Durchlauf `{wf_id}` von **Team 3 (PepeGroup)** in `{session_folder}` für Projekt `{project_id}` (`{target_dir}`). Es enthält die exakten Trace-Metriken, den Lösungsaufbau, behobene Hürden, die Kostenanalyse des `cost_agent` sowie das direkte Mapping auf Aufgabenblatt und Bewertungsraster für das Gespräch mit dem Dozenten.",
        "",
        "---",
        "",
        "## 1. Kurzüberblick & Kennzahlen auf einen Blick",
        "",
        "| Merkmal | Wert |",
        "| :--- | :--- |",
        f"| **Task-ID / Session** | `{task_id}` (`{session_folder}`) |",
        f"| **Workflow-ID / Trace** | `{wf_id}` (`{trace_rel_path}`) |",
        f"| **Kundenprojekt / Zielordner** | `{project_id}` (`{target_dir}`) |",
        f"| **Pipeline-Status / Produkt-Commit** | `{status}` / Commit `{prod_commit}` |",
        f"| **Geänderte Produktdateien** | {', '.join(f'`{f}`' for f in mod_files) if mod_files else '*(nur Analyse / kein Schreibzugriff)*'} |",
        f"| **Produkttest-Ergebnis (`pytest`)** | `{pytest_summary}` (`tests_passed={pytest_exec.get('tests_passed')}`) |",
        f"| **LLM-Calls / Reine Agenten-Laufzeit** | `{calls}` Calls / `{dur} s` |",
        f"| **Operative Agenten-Kosten** | **`{credits} Credits`** (Cost-Agent-Check: `{cost_report.get('total_cost_credits', credits)} Credits`) |",
        f"| **Human Gate Entscheidung** | `{decision}` (Prüfer: `{reviewer}`, Review-Zeit: `{human_app.get('human_review_seconds', 0.0)} s` `{human_app.get('review_time_source', '')}`) |",
        "",
        "### Executive Summary",
        synthesis.executive_summary,
        "",
        "---",
        "",
        "## 2. Wie wir die Problemstellung angegangen sind (Architektur & Ablauf fürs Team)",
        "",
        synthesis.approach_and_architecture,
        "",
        "### Reale Schritt-für-Schritt-Ausführung aus dem Trace",
        "",
        "| # | Agent | Rolle | Provider / Modell | Status | Dauer (`s`) | Tokens (In/Out) | Kosten (`Cr.`) |",
        "|---:|:---|:---|:---|:---|---:|---:|---:|",
    ]

    for idx, step in enumerate(agent_steps, start=1):
        ag = step.get("agent", "unknown")
        role = step.get("role", "-")
        prov = step.get("provider", "-")
        mod = step.get("model", "-")
        st = f"{step.get('status', '-')}"
        if step.get("result_status"):
            st += f" (`{step['result_status']}`)"
        sdur = step.get("duration_seconds", 0.0)
        tok_in = step.get("input_tokens")
        tok_out = step.get("output_tokens")
        tok_str = f"{tok_in or 0} / {tok_out or 0}"
        scost = step.get("estimated_cost_credits", 0.0)
        lines.append(f"| {idx} | `{ag}` | `{role}` | `{prov}` / `{mod}` | {st} | {sdur} | {tok_str} | {scost} |")

    lines.extend(["", "---", "", "## 3. Erstellte Lösungen & Technische Umsetzung", ""])
    if synthesis.solutions_built:
        for sol in synthesis.solutions_built:
            lines.append(f"- {sol}")
    else:
        lines.append(f"- Implementierungs-Zusammenfassung: {impl.get('summary', 'Siehe Trace-Artefakte.')}")

    lines.extend(["", "---", "", "## 4. Aufgetretene Probleme, Gate-Warnungen & Wie wir sie gelöst haben", ""])
    
    alerts = _collect_problem_alerts(agent_steps, res_state, synthesis.problems_and_resolutions)
    if alerts:
        for sev, details in alerts:
            lines.append(f"> [!{sev}]")
            lines.append(f"> **Problem / Hinweis:** {details}")
            lines.append(">")
    else:
        lines.append("> [!NOTE]")
        lines.append("> Alle Agenten-Schritte und Qualitäts-Gates liefen ohne Fehler oder Warnungen durch.")
        lines.append(">")

    if synthesis.problems_and_resolutions:
        lines.append("")
        lines.append("### Synthetisierte Problemanalyse")
        for prob in synthesis.problems_and_resolutions:
            lines.append(f"- {prob}")
            
    rev_warnings = latest_human.get("reviewed_warnings") or human_app.get("reviewed_warnings") or []
    if rev_warnings:
        lines.append("")
        lines.append("**Explizit am Human Gate geprüfte Vorstufen-Warnungen (`reviewed_warnings`):**")
        for w in rev_warnings:
            lines.append(f"- {w}")

    lines.extend(["", "---", "", "## 5. Mapping auf Aufgabenstellung & Bewertungsraster (Vorlage für den Dozenten)", ""])
    if synthesis.rubric_mapping:
        lines.append("| Kriterium / Aufgabe | Wie wir es gelöst & umgesetzt haben | Konkreter Beleg |")
        lines.append("| :--- | :--- | :--- |")
        for item in synthesis.rubric_mapping:
            ev = item.evidence_ref or f"`{trace_rel_path}`"
            lines.append(f"| **{item.criterion}** | {item.how_addressed} | {ev} |")
    else:
        lines.append("- Siehe Abschnitt 1 und 3 für die direkten Commit-, Test- und Trace-Belege.")

    lines.extend(["", "### Argumentationspunkte für das Dozenten-Gespräch (Live-Pitch)", ""])
    if synthesis.instructor_pitch_points:
        for pt in synthesis.instructor_pitch_points:
            lines.append(f"1. {pt}")
    else:
        lines.append(f"1. Vollständig reproduzierbarer Lauf `{wf_id}` mit echtem Qualitätsgate und sauberer Kostenbilanz.")

    lines.extend([
        "",
        "---",
        "",
        "## 6. Kosten- & Laufzeitanalyse (aus `cost_agent`)",
        "",
        f"- **Analysierte Agenten-Aufrufe (ohne Orchestrator-Doppelzählung):** `{cost_report.get('total_runs_analyzed', calls)}`",
        f"- **Kumulierte Agenten-Kosten:** `{cost_report.get('total_cost_credits', credits)} Credits`",
        f"- **Kumulierte Agenten-Laufzeit:** `{cost_report.get('total_duration_seconds', dur)} s`",
        f"- **Cost-Agent-Zusammenfassung:** {cost_report.get('summary', 'Deterministisch aus Trace aggregiert.')}",
    ])
    for ins in cost_report.get("insights") or []:
        if isinstance(ins, dict):
            lines.append(f"  - *Insight (`{ins.get('agent_name', 'agent')}`):* {ins.get('finding', '')}")

    lines.extend(["", "---", "", "## 7. Erkenntnisse (*Lessons Learned*) fürs Team", ""])
    if synthesis.lessons_learned:
        for lesson in synthesis.lessons_learned:
            lines.append(f"- {lesson}")
    else:
        lines.append("- Kombination aus deterministischen Vorab-Gates (`pytest`, `ast.parse`) und klaren Rollen-Modellen senkt Kosten und Fehlerrate deutlich.")

    lines.append("")
    return "\n".join(lines)


def build_documentation_graph(llm: Any | None = None, *, trace_context: dict[str, Any] | None = None):
    llm = llm or get_chat_model(json_mode=True, role="reviewer")
    trace_ctx = trace_context if trace_context is not None else {"tools": [], "calls": 0}

    def collect_context(state: DocumentationState) -> DocumentationState:
        trace_ctx["tools"].append("read_workflow_trace")
        try:
            t_path = _validate_trace_path(state["trace_file"])
            records = [
                json.loads(line)
                for line in t_path.read_text(encoding="utf-8").splitlines()
                if line.strip()
            ]
            wf_summaries = [
                r for r in records
                if r.get("record_type") == "workflow_summary" or r.get("agent") == "feature_pipeline_workflow"
            ]
            if not wf_summaries:
                return {"error": f"No workflow_summary record found in {state['trace_file']}"}
            wf_sum = wf_summaries[-1]

            session_folder = state.get("session_folder") or "session-08"
            task_sheet, rubric_sheet = _discover_session_sheets(session_folder)
            combined_session_context = _load_session_task_and_rubric(session_folder)
            if combined_session_context:
                task_sheet = combined_session_context if not task_sheet else f"{task_sheet}\n\n{combined_session_context}"
            if task_sheet or rubric_sheet:
                trace_ctx["tools"].append("read_session_rubric_and_tasks")

            issue_excerpt = ""
            target_dir = wf_sum.get("target_dir")
            if target_dir:
                cand_root = (REPO_ROOT / target_dir).resolve()
                for cand in sorted(cand_root.glob("issue*.md")):
                    try:
                        issue_excerpt = f"Issue ({cand.name}):\n{cand.read_text(encoding='utf-8')[:2000]}"
                    except Exception:
                        pass

            return {
                "trace_records": records,
                "workflow_summary": wf_sum,
                "task_sheet_excerpt": task_sheet,
                "rubric_excerpt": rubric_sheet,
                "issue_excerpt": issue_excerpt,
            }
        except Exception as exc:
            return {"error": str(exc)}

    def route_after_collect(state: DocumentationState):
        return END if state.get("error") else "synthesize_insights"

    def synthesize_insights(state: DocumentationState) -> DocumentationState:
        wf_sum = state["workflow_summary"]
        records = state.get("trace_records") or []
        agent_steps = [
            {
                "agent": r.get("agent"),
                "role": r.get("role"),
                "model": r.get("model"),
                "status": r.get("status"),
                "result_status": r.get("result_status"),
                "duration_seconds": r.get("duration_seconds"),
                "estimated_cost_credits": r.get("estimated_cost_credits"),
                "error": r.get("error"),
            }
            for r in records
            if r.get("agent") not in ("feature_pipeline_workflow", "human_gate", "documentation_agent")
            and r.get("record_type") not in ("workflow_summary", "human_approval_event")
        ]

        all_modified: list[str] = []
        for r in records:
            if r.get("agent") == "documentation_agent":
                continue
            for mf in r.get("modified_files") or []:
                if mf and mf not in all_modified:
                    all_modified.append(mf)

        res_state = wf_sum.get("result_state") or {}
        compact_context = {
            "task_id": wf_sum.get("task_id"),
            "workflow_id": wf_sum.get("workflow_id"),
            "project_id": wf_sum.get("project_id"),
            "status": wf_sum.get("status"),
            "calls": wf_sum.get("calls"),
            "duration_seconds": wf_sum.get("duration_seconds"),
            "estimated_cost_credits": wf_sum.get("estimated_cost_credits"),
            "all_modified_product_files": all_modified,
            "agent_steps": agent_steps,
            "implementation": res_state.get("implementation"),
            "impl_attempts": res_state.get("impl_attempts"),
            "qa_security": res_state.get("qa_security"),
            "human_approval": res_state.get("human_approval"),
            "cost_report": state.get("cost_report") or {},
        }

        system = SystemMessage(
            content=(
                "Du bist der Documentation & Release Briefing Engineer von Team 3 (PepeGroup). "
                "Erstelle für deine Teamkollegen und für die Präsentation beim Dozenten eine glasklare, "
                "verständliche deutsche Auswertung dieses Pipeline-Durchlaufs. Erkläre technisch präzise WAS getan wurde "
                "und logisch WARUM sowie WIE jeder Agentenschritt ablief (unter strikter Verwendung der echten Aufgabenblätter "
                "und Bewertungsraster der Session; erfinde niemals unzusammenhängende CR-02-Versandregeln für Dashboard- oder andere Läufe!). "
                "Antworte AUSSCHLIESSLICH mit validem JSON exakt nach diesem Schema:\n"
                "{\n"
                '  "status_str": "approved",\n'
                '  "executive_summary": "Prägnante Zusammenfassung in 2-4 Sätzen",\n'
                '  "approach_and_architecture": "Verständliche Erklärung für Teammitglieder, wie die Pipeline das Problem Schritt für Schritt gelöst hat",\n'
                '  "solutions_built": ["Konkrete Lösung 1", "Konkrete Lösung 2"],\n'
                '  "problems_and_resolutions": ["Problem/Retry/Warnung und wie die Pipeline es gelöst hat"],\n'
                '  "rubric_mapping": [\n'
                '    {"criterion": "A1/A2 oder Lernziel", "how_addressed": "Wie unsere Umsetzung das erfüllt", "evidence_ref": "Commit/Trace/Test"}\n'
                "  ],\n"
                '  "instructor_pitch_points": ["Starkes Argument 1 für den Dozenten", "Argument 2"],\n'
                '  "lessons_learned": ["Erkenntnis 1", "Erkenntnis 2"]\n'
                '}'
            )
        )

        prompt_parts = [
            f"Run-Daten & Agenten-Ergebnisse:\n{json.dumps(compact_context, separators=(',', ':'), ensure_ascii=False)}"
        ]
        if state.get("issue_excerpt"):
            prompt_parts.append(state["issue_excerpt"][:1200])
        if state.get("task_sheet_excerpt"):
            prompt_parts.append(f"Echtes Aufgabenblatt & Kontext:\n{state['task_sheet_excerpt'][:1800]}")
        if state.get("rubric_excerpt"):
            prompt_parts.append(f"Echtes Bewertungsraster:\n{state['rubric_excerpt'][:1800]}")

        trace_ctx["calls"] += 1
        response = llm.invoke([system, HumanMessage(content="\n\n".join(prompt_parts))])
        in_tok, out_tok = usage_from_message(response)
        trace_ctx["input_tokens"] = in_tok
        trace_ctx["output_tokens"] = out_tok

        parsed = _parse_documentation_synthesis(extract_message_text(response))
        return {"synthesis": parsed.model_dump()}

    def write_markdown(state: DocumentationState) -> DocumentationState:
        wf_sum = state["workflow_summary"]
        records = state.get("trace_records") or []
        session_folder = state.get("session_folder") or "session-08"
        task_id = str(wf_sum.get("task_id", "RUN")).replace("/", "_")
        wf_short = str(wf_sum.get("workflow_id", "00000000"))[:8]

        default_rel = f"docs/runs/{session_folder}/{task_id}-{wf_short}.md"
        out_raw = state.get("output_md_path") or default_rel
        out_path = _validate_output_md_path(
            out_raw,
            allow_external=bool(state.get("allow_external_output", False)),
        )

        agent_steps = [
            r for r in records
            if r.get("agent") not in ("feature_pipeline_workflow", "human_gate", "documentation_agent")
            and r.get("record_type") not in ("workflow_summary", "human_approval_event")
        ]
        human_events = [r for r in records if r.get("record_type") == "human_approval_event"]

        t_path = _validate_trace_path(state["trace_file"])
        try:
            trace_rel = t_path.relative_to(REPO_ROOT).as_posix()
        except ValueError:
            trace_rel = t_path.name

        synthesis_obj = DocumentationSynthesis.model_validate(state["synthesis"])
        md_text = _render_markdown_document(
            session_folder=session_folder,
            workflow_summary=wf_sum,
            agent_steps=agent_steps,
            human_events=human_events,
            cost_report=state.get("cost_report") or {},
            synthesis=synthesis_obj,
            trace_rel_path=trace_rel,
        )

        trace_ctx["tools"].append("write_markdown_report")
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(md_text, encoding="utf-8")

        try:
            saved_display = out_path.relative_to(REPO_ROOT).as_posix()
        except ValueError:
            saved_display = str(out_path)

        return {"markdown_content": md_text, "saved_path": saved_display}

    builder = StateGraph(DocumentationState)
    builder.add_node("collect_context", collect_context)
    builder.add_node("synthesize_insights", synthesize_insights)
    builder.add_node("write_markdown", write_markdown)
    builder.add_edge(START, "collect_context")
    builder.add_conditional_edges("collect_context", route_after_collect, ["synthesize_insights", END])
    builder.add_edge("synthesize_insights", "write_markdown")
    builder.add_edge("write_markdown", END)
    return builder.compile()


def run_documentation_agent(
    trace_file: str,
    *,
    cost_report: dict[str, Any] | BaseModel | None = None,
    session_folder: str = "session-08",
    output_md_path: str | None = None,
    allow_external_output: bool = False,
    llm: Any | None = None,
) -> DocumentationReport:
    """Run the post-pipeline Documentation Agent after cost_agent and write a team/instructor .md briefing."""
    settings = get_settings()
    run_id = str(uuid.uuid4())
    started = time.perf_counter()
    ctx: dict[str, Any] = {"tools": [], "calls": 0, "input_tokens": None, "output_tokens": None}

    if isinstance(cost_report, BaseModel):
        cost_dict = cost_report.model_dump()
    elif isinstance(cost_report, dict):
        cost_dict = dict(cost_report)
    else:
        cost_dict = {}

    active_llm = llm or get_chat_model(json_mode=True, role="reviewer")
    graph = build_documentation_graph(llm=active_llm, trace_context=ctx)
    state = graph.invoke(
        {
            "trace_file": trace_file,
            "session_folder": session_folder,
            "cost_report": cost_dict,
            **({"output_md_path": output_md_path} if output_md_path else {}),
            "allow_external_output": allow_external_output,
        }
    )
    duration = time.perf_counter() - started

    provider = settings.llm_provider if llm is None else "injected"
    model_name = (
        getattr(active_llm, "model", settings.llm_model)
        if llm is None
        else getattr(llm, "model", "mock")
    )

    if state.get("error"):
        append_trace(
            {
                "run_id": run_id,
                "workflow_id": run_id,
                "task_id": "DOC-ERROR",
                "agent": "documentation_agent",
                "role": "devops_engineer",
                "provider": provider,
                "model": model_name,
                "status": "error",
                "tools": ctx["tools"],
                "calls": ctx["calls"],
                "duration_seconds": round(duration, 4),
                "error": state["error"],
                "estimated_cost_credits": estimate_cost_credits(
                    duration_seconds=duration,
                    input_tokens=ctx["input_tokens"] or 0,
                    output_tokens=ctx["output_tokens"] or 0,
                    calls=ctx["calls"],
                ),
            },
            trace_file,
        )
        raise RuntimeError(state["error"])

    wf_sum = state["workflow_summary"]
    synth = DocumentationSynthesis.model_validate(state["synthesis"])
    report = DocumentationReport(
        status="unparseable" if synth.status_str == "unparseable" else "success",
        status_str=synth.status_str,
        task_id=str(wf_sum.get("task_id", "UNKNOWN")),
        workflow_id=str(wf_sum.get("workflow_id", run_id)),
        markdown_path=state["saved_path"],
        summary=synth.executive_summary,
        solutions_count=len(synth.solutions_built),
        rubric_items_mapped=len(synth.rubric_mapping),
    )

    append_trace(
        {
            "run_id": run_id,
            "workflow_id": report.workflow_id,
            "task_id": report.task_id,
            "agent": "documentation_agent",
            "role": "devops_engineer",
            "provider": provider,
            "model": model_name,
            "status": "invalid_output" if report.status == "unparseable" else "success",
            "result_status": report.status_str,
            "tools": ctx["tools"],
            "modified_files": [report.markdown_path],
            "calls": ctx["calls"],
            "duration_seconds": round(duration, 4),
            "input_tokens": ctx["input_tokens"],
            "output_tokens": ctx["output_tokens"],
            "estimated_cost_credits": estimate_cost_credits(
                duration_seconds=duration,
                input_tokens=ctx["input_tokens"] or 0,
                output_tokens=ctx["output_tokens"] or 0,
                calls=ctx["calls"],
            ),
        },
        trace_file,
    )
    if not allow_external_output:
        try:
            from src.observability.dashboard import generate_static_dashboard

            generate_static_dashboard()
        except Exception:
            pass
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Generate an AI-ready Markdown team & instructor briefing from a workflow trace."
    )
    parser.add_argument("--trace", type=str, required=True, help="Path to workflow .jsonl trace file")
    parser.add_argument("--session", type=str, default="session-08", help="Session folder name (e.g. session-08)")
    parser.add_argument("--out", type=str, default=None, help="Optional custom output .md path inside docs/ or evidence/")
    parser.add_argument("--with-cost-agent", action="store_true", help="Run cost_agent first and embed its report")
    args = parser.parse_args()

    cost_rep = None
    if args.with_cost_agent:
        from src.agents.cost_agent import run_cost_analysis

        cost_rep = run_cost_analysis(
            log_directory=args.trace,
            user_query="Analysiere Kosten, Tokenverbrauch und Effizienz dieses Laufs.",
            trace_file=args.trace,
        )

    doc_rep = run_documentation_agent(
        args.trace,
        cost_report=cost_rep,
        session_folder=args.session,
        output_md_path=args.out,
    )
    print(doc_rep.model_dump_json(indent=2))
