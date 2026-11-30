"""
Feature Pipeline Workflow
Orchestrates multi-role agents (PO Requirements, PM Planning, Agent Engineering Spec, Software Architect,
Backend Implementation Slot + bounded QA/Test retry loop, AI Safety & Security Audit, Integration Handover Check)
with an explicit Human Gate.
"""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
import sys
import time
import uuid
from pathlib import Path
from typing import Any, Callable, Literal, TypedDict

from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field

from src.agents.architect_agent import run_architect_review
from src.agents.common import (
    REPO_ROOT,
    VALID_ACCOUNTABLE_HUMANS,
    read_repository_text_file,
)
from src.agents.integration_agent import run_integration_check
from src.agents.qa_security_agent import (
    execute_repository_pytest,
    run_qa_security_check,
    run_qa_test_execution,
    run_security_audit,
)
from src.agents.requirements_agent import (
    run_agent_engineering_spec,
    run_project_planning,
    run_requirements_analysis,
)
from src.app.settings import get_settings
from src.observability.tracing import append_trace
from src.projects import (
    assert_target_belongs_to_project,
    get_project,
)


class EngineeringTask(BaseModel):
    task_id: str
    description: str
    project_id: str = "client-01"
    target_dir: str | None = None
    assigned_role: str = "integration_engineer"
    input_files: list[str] = Field(default_factory=lambda: ["src/app/main.py"])
    test_targets: list[str] = Field(default_factory=lambda: ["tests/test_work_items_api.py"])
    parent_workflow_id: str | None = None
    human_feedback: str | None = None
    # Termin 4: Kunden-Issue-Datei im Produkt-Checkout (z. B. issue_t4.md); Fallback issue_t3.md.
    issue_file: str | None = None


DEFAULT_ISSUE_FILE = "issue_t3.md"


def load_issue_specification(task: dict[str, Any]) -> tuple[str, str] | None:
    """Load the customer issue specification (issue_file or fallback issue_t3.md) from the product checkout."""
    base_dir = task.get("target_dir")
    if not base_dir:
        return None
    issue_name = task.get("issue_file") or DEFAULT_ISSUE_FILE
    try:
        return issue_name, read_repository_text_file(issue_name, base_dir=base_dir)
    except Exception:
        return None


def _progress(message: str) -> None:
    """Termin 4: Live-Fortschrittsanzeige je Pipeline-Schritt (stderr, JSON-Ausgabe auf stdout bleibt sauber)."""
    print(f"[pipeline {time.strftime('%H:%M:%S')}] {message}", file=sys.stderr, flush=True)


def product_tests_failed(qa_rep: dict[str, Any] | None) -> bool:
    """True, wenn der QA-Agent die Produkttests real ausgefuehrt hat und diese fehlgeschlagen sind."""
    if not qa_rep:
        return False
    execution = qa_rep.get("pytest_execution")
    if not isinstance(execution, dict):
        return False
    return execution.get("tests_passed") is False


def enforce_quality_gate(decision: str, qa_rep: dict[str, Any] | None) -> tuple[str, bool]:
    """Termin 4 Qualitaetsgate: 'approved' ist technisch unmoeglich, solange Produkttests fehlschlagen.

    Returns (effective_decision, blocked_by_quality_gate).
    """
    if decision == "approved" and product_tests_failed(qa_rep):
        return "changes_requested", True
    return decision, False


class ImplementationResult(BaseModel):
    """Contract for the Backend / API Engineer implementation agent (pluggable slot)."""

    status_str: Literal["approved", "changes_requested", "unparseable", "escalated"] = "approved"
    summary: str
    modified_files: list[str] = Field(default_factory=list)
    attempt: int = 1


class HumanApprovalRecord(BaseModel):
    reviewed_by: str | None = None
    decision: Literal[
        "approved",
        "changes_requested",
        "escalate_to_human_review",
        "pending_human_review",
    ]
    agent_recommendation: Literal[
        "approved",
        "changes_requested",
        "escalate_to_human_review",
    ]
    task_id: str
    reviewed_artifacts: list[str] = Field(default_factory=list)
    timestamp: str
    human_review_seconds: float = 0.0
    review_time_source: Literal["measured", "estimated", "none"] = "none"
    reviewed_warnings: list[str] = Field(default_factory=list)
    note: str
    quality_gate_blocked: bool = False
    product_tests_passed: bool | None = None
    product_commit: str | None = None
    test_status: str | None = None


def collect_pipeline_warnings(result_state: dict[str, Any]) -> list[str]:
    """Termin 8 (T7-Feedback Prioritaet 1): Sammelt alle nicht-gruenen Vorstufen-/Audit-Warnungen fuer den Gate-Review."""
    warnings: list[str] = []
    if result_state.get("context_error"):
        warnings.append(f"context_error: {result_state['context_error']}")
    role_keys = (
        "requirements",
        "project_plan",
        "agent_design",
        "architecture",
        "implementation",
        "qa_security",
        "security_audit",
        "integration",
    )
    for key in role_keys:
        rep = result_state.get(key)
        if not isinstance(rep, dict) or not rep:
            continue
        st = rep.get("status_str")
        if st and st != "approved":
            summary = str(rep.get("summary", "")).strip().replace("\n", " ")[:180]
            warnings.append(f"{key} ({st}): {summary}")
    return warnings


class PipelineState(TypedDict, total=False):
    task: dict[str, Any]
    workflow_id: str
    trace_file: str
    interactive_override: bool | None
    full_company_mode: bool
    run_pytest_in_qa: bool
    max_impl_retries: int
    impl_attempts: int
    _injected_llm: Any
    requirements_report: dict[str, Any]
    project_plan_report: dict[str, Any]
    agent_design_report: dict[str, Any]
    architecture_report: dict[str, Any]
    implementation_report: dict[str, Any]
    qa_security_report: dict[str, Any]
    security_audit_report: dict[str, Any]
    integration_report: dict[str, Any]
    human_approval: dict[str, Any]
    context_error: str
    error: str


def _compute_agent_recommendation(
    reports: list[dict[str, Any]],
    *,
    arch_rep: dict[str, Any] | None = None,
    impl_rep: dict[str, Any] | None = None,
    qa_rep: dict[str, Any] | None = None,
    int_rep: dict[str, Any] | None = None,
) -> Literal["approved", "changes_requested", "escalate_to_human_review"]:
    """Aggregiert die Agenten-Empfehlungen für das Human Approval Gate.
    Termin 4 Verbesserung (Hypothese C4): Löst False-Negative changes_requested des Pre-Implementation-Architects
    auf, wenn Backend, QA (mit Exit-Code 0) und Integration nach der Code-Generierung alle approved melden.
    """
    active_reports = [r for r in reports if r]
    if not active_reports:
        return "escalate_to_human_review"
    statuses = [r.get("status_str") for r in active_reports]
    if any(s in ("unparseable", "escalated") for s in statuses):
        return "escalate_to_human_review"

    # Termin 4 Qualitaetsgate: real ausgefuehrte, fehlgeschlagene Produkttests blockieren deterministisch,
    # unabhaengig davon, welchen Status ein LLM-Agent meldet.
    if product_tests_failed(qa_rep):
        return "changes_requested"

    # Hypothese C4: Pre-Implementation Architecture-Befund auflösen
    if arch_rep and arch_rep.get("status_str") == "changes_requested":
        impl_approved = bool(impl_rep and impl_rep.get("status_str") == "approved")
        qa_approved = bool(qa_rep and qa_rep.get("status_str") == "approved")
        int_approved = bool(int_rep and int_rep.get("status_str") == "approved")
        qa_tests_passed = True
        if qa_rep and "pytest_execution" in qa_rep:
            qa_tests_passed = qa_rep["pytest_execution"].get("tests_passed", True)

        if impl_approved and qa_approved and int_approved and qa_tests_passed:
            non_arch_statuses = [r.get("status_str") for r in active_reports if r is not arch_rep]
            if all(s == "approved" for s in non_arch_statuses):
                return "approved"

    if any(s == "changes_requested" for s in statuses):
        return "changes_requested"
    if all(s == "approved" for s in statuses):
        return "approved"
    return "changes_requested"

def _should_parallelize_llm_calls(llm: Any | None) -> bool:
    """Return True for Cloud/API providers (Gemini/ICC) and False for local Ollama or injected mocks."""
    if llm is not None:
        return False
    override = os.getenv("PIPELINE_PARALLEL_LLM", "").strip().lower()
    if override in ("1", "true", "yes"):
        return True
    if override in ("0", "false", "no"):
        return False
    try:
        from src.app.settings import get_settings

        provider = os.getenv("LLM_PROVIDER", "").strip().lower() or get_settings().llm_provider
        return provider in ("google", "openai_compatible")
    except Exception:
        return False


def build_pipeline_graph(
    llm: Any | None = None,
    *,
    backend_agent_fn: Callable[[dict[str, Any], int], dict[str, Any]] | None = None,
):
    def step_validate_context(state: PipelineState) -> PipelineState:
        task = state.get("task", {})
        files = task.get("input_files") or []
        base_dir = task.get("target_dir")
        _progress(f"Schritt 0/6: Kontext validieren (task={task.get('task_id')}, target_dir={base_dir})")
        for rel_path in files:
            try:
                read_repository_text_file(rel_path, base_dir=base_dir)
            except Exception as exc:
                return {"context_error": str(exc)}
        return {"impl_attempts": 0}

    def route_after_context(state: PipelineState):
        return "human_gate" if state.get("context_error") else "requirements"

    def step_requirements(state: PipelineState) -> PipelineState:
        task = state.get("task", {})
        wf_id = state.get("workflow_id")
        trace_file = state.get("trace_file")
        task_id = task.get("task_id", "DRYRUN-002")
        desc = task.get("description", "Feature verification")
        if task.get("human_feedback"):
            desc = f"{desc}\n\nPrevious Human Feedback:\n{task['human_feedback']}"
        ctx_file = (task.get("input_files") or [None])[0]
        base_dir = task.get("target_dir")
        issue = load_issue_specification(task)
        if issue:
            issue_name, issue_doc = issue
            desc = f"{desc}\n\nCustomer Issue Specification ({issue_name}):\n{issue_doc}"

        _progress("Schritt 1/6: Requirements (PO) [+ PM + Agent Engineering im Full-Company-Modus]")
        req_report = run_requirements_analysis(
            description=desc,
            context_file=ctx_file,
            base_dir=base_dir,
            task_id=task_id,
            workflow_id=wf_id,
            trace_file=trace_file,
            llm=llm,
        )
        updates: PipelineState = {"requirements_report": req_report}

        if state.get("full_company_mode") and req_report.get("status_str") != "escalated":
            if _should_parallelize_llm_calls(llm):
                with ThreadPoolExecutor(max_workers=2) as pool:
                    pm_fut = pool.submit(
                        run_project_planning,
                        description=desc,
                        requirements_report=req_report,
                        context_file=None,
                        base_dir=base_dir,
                        task_id=task_id,
                        workflow_id=wf_id,
                        trace_file=trace_file,
                        llm=llm,
                    )
                    ae_fut = pool.submit(
                        run_agent_engineering_spec,
                        description=desc,
                        context_file=None,
                        base_dir=base_dir,
                        task_id=task_id,
                        workflow_id=wf_id,
                        trace_file=trace_file,
                        llm=llm,
                    )
                    pm_report = pm_fut.result()
                    ae_report = ae_fut.result()
            else:
                pm_report = run_project_planning(
                    description=desc,
                    requirements_report=req_report,
                    context_file=None,
                    base_dir=base_dir,
                    task_id=task_id,
                    workflow_id=wf_id,
                    trace_file=trace_file,
                    llm=llm,
                )
                ae_report = run_agent_engineering_spec(
                    description=desc,
                    context_file=None,
                    base_dir=base_dir,
                    task_id=task_id,
                    workflow_id=wf_id,
                    trace_file=trace_file,
                    llm=llm,
                )
            updates["project_plan_report"] = pm_report
            updates["agent_design_report"] = ae_report

        return updates

    def route_after_requirements(state: PipelineState):
        req = state.get("requirements_report") or {}
        if req.get("status_str") == "escalated":
            return "human_gate"
        return "architect"

    def step_architect(state: PipelineState) -> PipelineState:
        task = state.get("task", {})
        wf_id = state.get("workflow_id")
        trace_file = state.get("trace_file")
        task_id = task.get("task_id", "DRYRUN-002")
        target_file = (task.get("input_files") or ["src/app/main.py"])[0]
        base_dir = task.get("target_dir")

        _progress(f"Schritt 2/6: Software Architect prueft {target_file}")
        report = run_architect_review(
            file_path=target_file,
            base_dir=base_dir,
            task_id=task_id,
            workflow_id=wf_id,
            trace_file=trace_file,
            llm=llm,
        )
        return {"architecture_report": report}

    def route_after_architect(state: PipelineState):
        arch = state.get("architecture_report") or {}
        if arch.get("status_str") == "escalated":
            return "human_gate"
        if backend_agent_fn is not None:
            return "backend_implementation"
        return "qa_security"

    def step_backend_implementation(state: PipelineState) -> PipelineState:
        attempts = int(state.get("impl_attempts", 0)) + 1
        _progress(f"Schritt 3/6: Backend-Agent Implementierung (Versuch {attempts}/{state.get('max_impl_retries', 3)})")
        if backend_agent_fn is not None:
            impl_res = backend_agent_fn(dict(state), attempts)
        else:
            impl_res = ImplementationResult(
                status_str="approved",
                summary="No backend agent plugged in; inspecting existing repository code.",
                modified_files=state.get("task", {}).get("input_files", []),
                attempt=attempts,
            ).model_dump()
        return {"implementation_report": impl_res, "impl_attempts": attempts}

    def step_qa_security(state: PipelineState) -> PipelineState:
        task = state.get("task", {})
        wf_id = state.get("workflow_id")
        trace_file = state.get("trace_file")
        task_id = task.get("task_id", "DRYRUN-002")
        base_dir = task.get("target_dir")
        target_file = (task.get("input_files") or ["src/app/main.py"])[0]
        test_targets = task.get("test_targets") or (
            list(get_project(task.get("project_id") or "client-01").default_test_targets)
            if base_dir
            else ["tests/test_work_items_api.py"]
        )
        arch_rep = state.get("architecture_report", {})

        _progress(f"Schritt 4/6: QA fuehrt Produkttests aus ({', '.join(test_targets)}) + Security + Integration")
        if state.get("full_company_mode"):
            attempts = int(state.get("impl_attempts", 1))
            max_retries = int(state.get("max_impl_retries", 3))
            if (
                backend_agent_fn is not None
                and attempts < max_retries
                and (bool(state.get("run_pytest_in_qa", False)) or llm is None)
            ):
                pytest_res = execute_repository_pytest(test_targets, base_dir=base_dir, maxfail=5)
                if not pytest_res.get("tests_passed", False):
                    _progress(
                        f"Schritt 4/6: Frueh-Gate (pytest fehlgeschlagen in Versuch {attempts}/{max_retries}) "
                        "-> direkt in Backend-Retry (0 QA/Sec/Int LLM-Calls)"
                    )
                    return {
                        "qa_security_report": {
                            "status_str": "changes_requested",
                            "summary": (
                                f"Early-Exit Pytest Gate (attempt {attempts}/{max_retries}): "
                                f"{pytest_res.get('summary', 'tests failed')}"
                            ),
                            "security_risks": [],
                            "recommended_tests": [],
                            "pytest_execution": pytest_res,
                        }
                    }

            if _should_parallelize_llm_calls(llm):
                with ThreadPoolExecutor(max_workers=2) as pool:
                    qa_fut = pool.submit(
                        run_qa_test_execution,
                        architecture_report=arch_rep,
                        target_file=target_file,
                        test_targets=test_targets,
                        base_dir=base_dir,
                        task_id=task_id,
                        workflow_id=wf_id,
                        trace_file=trace_file,
                        llm=llm,
                    )
                    sec_fut = pool.submit(
                        run_security_audit,
                        architecture_report=arch_rep,
                        target_file=target_file,
                        base_dir=base_dir,
                        task_id=task_id,
                        workflow_id=wf_id,
                        trace_file=trace_file,
                        llm=llm,
                    )
                    qa_rep = qa_fut.result()
                    sec_rep = sec_fut.result()
            else:
                qa_rep = run_qa_test_execution(
                    architecture_report=arch_rep,
                    target_file=target_file,
                    test_targets=test_targets,
                    base_dir=base_dir,
                    task_id=task_id,
                    workflow_id=wf_id,
                    trace_file=trace_file,
                    llm=llm,
                )
                sec_rep = run_security_audit(
                    architecture_report=arch_rep,
                    target_file=target_file,
                    base_dir=base_dir,
                    task_id=task_id,
                    workflow_id=wf_id,
                    trace_file=trace_file,
                    llm=llm,
                )
            int_rep = run_integration_check(
                upstream_artifacts={
                    "requirements": state.get("requirements_report"),
                    "project_plan": state.get("project_plan_report"),
                    "architecture": arch_rep,
                    "qa_test": qa_rep,
                    "security": sec_rep,
                },
                target_file=target_file,
                base_dir=base_dir,
                task_id=task_id,
                workflow_id=wf_id,
                trace_file=trace_file,
                llm=llm,
            )
            return {
                "qa_security_report": qa_rep,
                "security_audit_report": sec_rep,
                "integration_report": int_rep,
            }

        report = run_qa_security_check(
            architecture_report=arch_rep,
            target_file=target_file,
            test_targets=test_targets,
            base_dir=base_dir,
            task_id=task_id,
            workflow_id=wf_id,
            trace_file=trace_file,
            llm=llm,
            run_tests=bool(state.get("run_pytest_in_qa", False)),
        )
        return {"qa_security_report": report}

    def route_after_qa(state: PipelineState):
        """Bounded Backend <-> QA repair loop (max_impl_retries, default 3) when backend_agent_fn is plugged in."""
        if backend_agent_fn is None:
            return "human_gate"
        qa_rep = state.get("qa_security_report") or {}
        attempts = int(state.get("impl_attempts", 1))
        max_retries = int(state.get("max_impl_retries", 3))
        if (qa_rep.get("status_str") == "changes_requested" or product_tests_failed(qa_rep)) and attempts < max_retries:
            return "backend_implementation"
        return "human_gate"

    def step_human_gate(state: PipelineState) -> PipelineState:
        gate_started = time.perf_counter()
        req_rep = state.get("requirements_report") or {}
        pm_rep = state.get("project_plan_report") or {}
        ae_rep = state.get("agent_design_report") or {}
        arch_rep = state.get("architecture_report") or {}
        qa_rep = state.get("qa_security_report") or {}
        sec_rep = state.get("security_audit_report") or {}
        int_rep = state.get("integration_report") or {}
        task = state.get("task", {})
        task_id = task.get("task_id", "UNKNOWN")
        ctx_err = state.get("context_error")
        _progress("Schritt 5/6: Human Approval Gate")
        tests_failed = product_tests_failed(qa_rep)
        tests_passed_flag: bool | None = None
        if isinstance(qa_rep.get("pytest_execution"), dict):
            tests_passed_flag = bool(qa_rep["pytest_execution"].get("tests_passed"))

        all_reports = [req_rep, pm_rep, ae_rep, arch_rep, qa_rep, sec_rep, int_rep]
        if ctx_err:
            recommendation: Literal[
                "approved", "changes_requested", "escalate_to_human_review"
            ] = "escalate_to_human_review"
        else:
            impl_rep = state.get("implementation_report") or {}
            recommendation = _compute_agent_recommendation(
                all_reports,
                arch_rep=arch_rep,
                impl_rep=impl_rep,
                qa_rep=qa_rep,
                int_rep=int_rep,
            )

        reviewed_artifacts = [
            name
            for name, rep in [
                ("requirements_report", req_rep),
                ("project_plan_report", pm_rep),
                ("agent_design_report", ae_rep),
                ("architecture_report", arch_rep),
                ("qa_security_report", qa_rep),
                ("security_audit_report", sec_rep),
                ("integration_report", int_rep),
            ]
            if rep
        ]

        override = state.get("interactive_override")
        is_interactive = (
            override
            if override is not None
            else (sys.stdin.isatty() and not state.get("auto_mode_for_testing", False))
        )

        if is_interactive and not ctx_err:
            print("\n" + "=" * 60)
            print(f"HUMAN APPROVAL GATE — Task: {task_id}")
            print("=" * 60)
            print(f"Requirements Status   : {req_rep.get('status_str')} — {req_rep.get('summary')}")
            if pm_rep:
                print(f"Project Plan Status   : {pm_rep.get('status_str')} — {pm_rep.get('summary')}")
            print(f"Architect Status      : {arch_rep.get('status_str')} — {arch_rep.get('summary')}")
            print(f"QA / Security Status  : {qa_rep.get('status_str')} — {qa_rep.get('summary')}")
            if sec_rep:
                print(f"Security Audit Status : {sec_rep.get('status_str')} — {sec_rep.get('summary')}")
            if int_rep:
                print(f"Integration Status    : {int_rep.get('status_str')} — {int_rep.get('summary')}")
            print(f"Agent Recommendation  : {recommendation}")
            if tests_failed:
                print("QUALITY GATE          : BLOCKIERT - Produkttests fehlgeschlagen; 'approved' ist nicht moeglich.")
            print("-" * 60)
            print(f"Valid accountable humans: {', '.join(sorted(VALID_ACCOUNTABLE_HUMANS))}")

            reviewer_name = ""
            while reviewer_name not in VALID_ACCOUNTABLE_HUMANS:
                candidate = input("Dein vollständiger Name für die Freigabe (Pflichtfeld): ").strip()
                if candidate in VALID_ACCOUNTABLE_HUMANS:
                    reviewer_name = candidate
                else:
                    print(
                        f"Ungültiger Reviewer '{candidate}'. Bitte einen Accountable Human aus roles.yaml eingeben: "
                        f"{', '.join(sorted(VALID_ACCOUNTABLE_HUMANS))}"
                    )

            print("\nEntscheidungsoptionen:")
            print(" [a] = Approved (Code & Anforderungen vollständig freigeben)")
            print(" [c] = Changes Requested (Nachbesserung fordern -> neuer Lauf nötig)")
            print(" [e] = Escalate (An Accountable Human / Projektleitung eskalieren)")

            choice = ""
            while choice not in ("a", "c", "e"):
                choice = input("Deine Entscheidung (a/c/e): ").strip().lower()

            decision_map: dict[str, Literal["approved", "changes_requested", "escalate_to_human_review"]] = {
                "a": "approved",
                "c": "changes_requested",
                "e": "escalate_to_human_review",
            }
            decision = decision_map[choice]

            if decision == "approved" and recommendation != "approved":
                confirm = input(
                    f"ACHTUNG: Agenten-Empfehlung ist '{recommendation}'. Wirklich als 'approved' (Accepted Risk) freigeben? (yes/no): "
                ).strip().lower()
                if confirm not in ("yes", "y", "ja", "j"):
                    decision = "changes_requested"

            decision, gate_blocked = enforce_quality_gate(decision, qa_rep)
            if gate_blocked:
                print(
                    "QUALITY GATE BLOCK: Produkttests sind fehlgeschlagen. Freigabe wurde technisch verweigert "
                    "und als 'changes_requested' protokolliert."
                )

            detected_warnings = collect_pipeline_warnings(
                {
                    "requirements": req_rep,
                    "project_plan": pm_rep,
                    "agent_design": ae_rep,
                    "architecture": arch_rep,
                    "implementation": state.get("implementation_report") or {},
                    "qa_security": qa_rep,
                    "security_audit": sec_rep,
                    "integration": int_rep,
                }
            )
            reviewed_warnings_list: list[str] = []
            if decision == "approved" and detected_warnings:
                print("\nFolgende Agenten-Warnungen liegen vor und muessen einzeln bewertet werden:")
                for idx, w in enumerate(detected_warnings, 1):
                    print(f"  [{idx}] {w}")
                w_note = ""
                while not w_note:
                    w_note = input(
                        "Pflichtangabe: Warum koennen diese Warnungen trotz Freigabe akzeptiert werden?: "
                    ).strip()
                reviewed_warnings_list = [f"{w} -> Geprueft: {w_note}" for w in detected_warnings]

            note = input("Begründung / Notiz zur Entscheidung (Pflicht bei Abweichung): ").strip()
            if not note:
                note = f"Manuelle Entscheidung ({decision}) durch {reviewer_name}."

            human_duration = round(time.perf_counter() - gate_started, 4)
            record = HumanApprovalRecord(
                reviewed_by=reviewer_name,
                decision=decision,
                agent_recommendation=recommendation,
                task_id=task_id,
                reviewed_artifacts=reviewed_artifacts,
                timestamp=time.strftime("%Y-%m-%d %H:%M:%S"),
                human_review_seconds=human_duration,
                review_time_source="measured",
                reviewed_warnings=reviewed_warnings_list,
                note=note,
                quality_gate_blocked=gate_blocked,
                product_tests_passed=tests_passed_flag,
            )
            return {"human_approval": record.model_dump()}

        # Headless mode: NEVER auto-approve under a human's name!
        if ctx_err:
            headless_decision: Literal[
                "approved",
                "changes_requested",
                "escalate_to_human_review",
                "pending_human_review",
            ] = "escalate_to_human_review"
            note = f"Context validation failed before LLM execution: {ctx_err}"
        elif recommendation == "escalate_to_human_review":
            headless_decision = "escalate_to_human_review"
            note = "Headless execution: unparseable or escalated agent output requires human intervention."
        else:
            headless_decision = "pending_human_review"
            note = (
                f"Headless execution: agent recommendation is '{recommendation}'. "
                "Explicit human approval is still required before closing or releasing."
            )

        record = HumanApprovalRecord(
            reviewed_by=None,
            decision=headless_decision,
            agent_recommendation=recommendation,
            task_id=task_id,
            reviewed_artifacts=reviewed_artifacts,
            timestamp=time.strftime("%Y-%m-%d %H:%M:%S"),
            human_review_seconds=0.0,
            note=note,
            quality_gate_blocked=tests_failed,
            product_tests_passed=tests_passed_flag,
        )
        return {"human_approval": record.model_dump()}

    builder = StateGraph(PipelineState)
    builder.add_node("validate_context", step_validate_context)
    builder.add_node("requirements", step_requirements)
    builder.add_node("architect", step_architect)
    builder.add_node("backend_implementation", step_backend_implementation)
    builder.add_node("qa_security", step_qa_security)
    builder.add_node("human_gate", step_human_gate)

    builder.add_edge(START, "validate_context")
    builder.add_conditional_edges(
        "validate_context", route_after_context, ["requirements", "human_gate"]
    )
    builder.add_conditional_edges(
        "requirements", route_after_requirements, ["architect", "human_gate"]
    )
    builder.add_conditional_edges(
        "architect",
        route_after_architect,
        ["backend_implementation", "qa_security", "human_gate"],
    )
    builder.add_edge("backend_implementation", "qa_security")
    builder.add_conditional_edges(
        "qa_security", route_after_qa, ["backend_implementation", "human_gate"]
    )
    builder.add_edge("human_gate", END)

    return builder.compile()


def _aggregate_subagent_metrics(trace_path: str, workflow_id: str) -> dict[str, Any]:
    p = Path(trace_path)
    calls = 0
    agent_duration = 0.0
    total_cost = 0.0
    if p.is_file():
        for line in p.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            if rec.get("workflow_id") != workflow_id:
                continue
            if rec.get("record_type") == "workflow_summary" or rec.get("agent") == "feature_pipeline_workflow":
                continue
            calls += int(rec.get("calls", 0))
            agent_duration += float(rec.get("duration_seconds", 0.0))
            total_cost += float(rec.get("estimated_cost_credits", 0.0))
    return {
        "calls": calls,
        "agent_duration_seconds": round(agent_duration, 4),
        "total_cost_credits": round(total_cost, 4),
    }


def run_feature_pipeline(
    task: EngineeringTask | None = None,
    *,
    llm: Any | None = None,
    trace_file: str | None = None,
    interactive: bool | None = None,
    full_company_mode: bool = False,
    run_pytest_in_qa: bool = False,
    backend_agent_fn: Callable[[dict[str, Any], int], dict[str, Any]] | None = None,
    max_impl_retries: int = 3,
    session_folder: str = "session-02",
    generate_docs: bool = False,
    docs_output_path: str | None = None,
) -> dict[str, Any]:
    settings = get_settings()
    run_id = str(uuid.uuid4())
    workflow_id = str(uuid.uuid4())
    started = time.perf_counter()

    evidence_dir = REPO_ROOT / "evidence" / session_folder
    evidence_dir.mkdir(parents=True, exist_ok=True)
    custom_trace = trace_file or str(evidence_dir / f"{workflow_id}.jsonl")

    task = task or EngineeringTask(
        task_id="DRYRUN-002",
        description="Verify work item API implementation and schema persistence.",
        input_files=["src/app/main.py"],
    )

    assert_target_belongs_to_project(task.project_id, task.target_dir)

    graph = build_pipeline_graph(llm=llm, backend_agent_fn=backend_agent_fn)

    try:
        state = graph.invoke(
            {
                "task": task.model_dump(),
                "workflow_id": workflow_id,
                "trace_file": custom_trace,
                "interactive_override": interactive,
                "full_company_mode": full_company_mode,
                "run_pytest_in_qa": run_pytest_in_qa,
                "max_impl_retries": max_impl_retries,
                "_injected_llm": llm,
            },
            {"recursion_limit": 30},
        )
    except Exception as exc:
        state = {"error": str(exc)}

    wall_duration = time.perf_counter() - started
    provider = settings.llm_provider if llm is None else "injected"
    model = settings.llm_model if llm is None else getattr(llm, "model", "mock")

    req = state.get("requirements_report") or {}
    pm = state.get("project_plan_report") or {}
    ae = state.get("agent_design_report") or {}
    arch = state.get("architecture_report") or {}
    impl = state.get("implementation_report") or {}
    qa = state.get("qa_security_report") or {}
    sec = state.get("security_audit_report") or {}
    integ = state.get("integration_report") or {}
    human = state.get("human_approval") or {}
    ctx_error = state.get("context_error")

    sub_reports = [r for r in (req, pm, ae, arch, qa, sec, integ) if r]
    has_unparseable = any(r.get("status_str") == "unparseable" for r in sub_reports)
    has_escalated = bool(ctx_error) or any(r.get("status_str") == "escalated" for r in sub_reports)

    if state.get("error"):
        overall_status = "error"
    elif has_escalated:
        overall_status = "escalated"
    elif has_unparseable:
        overall_status = "invalid_output"
    else:
        overall_status = "success"

    agg = _aggregate_subagent_metrics(custom_trace, workflow_id)
    human_review_sec = float(human.get("human_review_seconds", 0.0))
    agent_runtime_sec = agg["agent_duration_seconds"] or round(max(0.0, wall_duration - human_review_sec), 4)

    result_state: dict[str, Any] = {
        "requirements": req,
        "architecture": arch,
        "qa_security": qa,
        "human_approval": human,
        "context_error": ctx_error,
    }
    if pm:
        result_state["project_plan"] = pm
    if ae:
        result_state["agent_design"] = ae
    if impl:
        result_state["implementation"] = impl
        result_state["impl_attempts"] = state.get("impl_attempts", 1)
    if sec:
        result_state["security_audit"] = sec
    if integ:
        result_state["integration"] = integ
    if state.get("error"):
        result_state["pipeline_error"] = state.get("error")

    trace_record = {
        "record_type": "workflow_summary",
        "run_id": run_id,
        "workflow_id": workflow_id,
        "parent_workflow_id": task.parent_workflow_id,
        "task_id": task.task_id,
        "project_id": task.project_id,
        "target_dir": task.target_dir,
        "agent": "feature_pipeline_workflow",
        "role": "integration_engineer",
        "provider": provider,
        "model": model,
        "status": overall_status,
        "tools": ["read_repository_text_file"],
        "calls": agg["calls"],
        "duration_seconds": agent_runtime_sec,
        "human_review_seconds": human_review_sec,
        "wall_clock_seconds": round(wall_duration, 4),
        "result_state": result_state,
        "estimated_cost_credits": agg["total_cost_credits"],
        **({"error": state.get("error")} if state.get("error") else {}),
    }

    append_trace(trace_record, custom_trace)

    should_generate_docs = generate_docs or (
        os.getenv("PIPELINE_GENERATE_DOCS", "").strip().lower() in ("1", "true", "yes")
    )
    if should_generate_docs:
        from src.agents.cost_agent import run_cost_analysis
        from src.agents.documentation_agent import run_documentation_agent

        _progress("Schritt 6/6a: Cost Agent analysiert Laufzeit- & Tokenkosten")
        cost_rep_dict: dict[str, Any] = {
            "status": "success",
            "total_runs_analyzed": agg["calls"],
            "total_cost_credits": agg["total_cost_credits"],
            "total_duration_seconds": agent_runtime_sec,
            "summary": "Aggregated from workflow trace.",
            "insights": [],
        }
        is_external_trace = False
        try:
            rel_trace = Path(custom_trace).resolve().relative_to(REPO_ROOT).as_posix()
            cost_obj = run_cost_analysis(
                log_directory=rel_trace,
                user_query="Analysiere Kosten, Tokenverbrauch und Optimierungspotenziale dieses Laufs.",
                task_id=task.task_id,
                workflow_id=workflow_id,
                llm=llm,
                trace_file=custom_trace,
                budget_date=time.strftime("%Y-%m-%d"),
            )
            cost_rep_dict = cost_obj.model_dump()
        except ValueError:
            is_external_trace = True
        except Exception as exc:
            cost_rep_dict["summary"] = f"Fallback auf Trace-Summen ({exc})"

        _progress("Schritt 6/6b: Documentation Agent erstellt Team- & Dozenten-Briefing (.md)")
        doc_obj = run_documentation_agent(
            custom_trace,
            cost_report=cost_rep_dict,
            session_folder=session_folder,
            output_md_path=docs_output_path,
            allow_external_output=is_external_trace or bool(docs_output_path and Path(docs_output_path).is_absolute()),
            llm=llm,
        )
        trace_record["cost_report"] = cost_rep_dict
        trace_record["documentation_report"] = doc_obj.model_dump()

    autobook = os.getenv("COST_LEDGER_AUTOBOOK", "1").strip().lower() not in ("0", "false", "no")
    trace_path = Path(custom_trace).resolve()
    evidence_root = (REPO_ROOT / "evidence").resolve()
    if autobook and trace_path.is_file() and evidence_root in trace_path.parents:
        try:
            from src.observability.cost_ledger import book_workflows, budget_status
            booked = book_workflows([trace_path])
            status = budget_status(time.strftime("%Y-%m-%d"))
            trace_record["ledger"] = {
                "booked_workflows": [b.workflow_id for b in booked],
                "booked_credits": round(sum(b.credits for b in booked), 4),
                "budget": status.as_dict(),
            }
            _progress(f"Kosten gebucht ({len(booked)} Lauf/Läufe). {status.message()}")
        except Exception as exc:  # Buchung darf die Pipeline nie abbrechen
            _progress(f"Kostenbuchung fehlgeschlagen: {exc}")

    return trace_record


def record_human_decision(
    trace_file: str,
    *,
    reviewer_name: str,
    decision: Literal["approved", "changes_requested", "escalate_to_human_review"],
    note: str,
    review_seconds: float = 0.0,
    review_time_source: Literal["measured", "estimated"] = "estimated",
    reviewed_warnings: list[str] | None = None,
    product_commit: str | None = None,
    test_status: str | None = None,
    timestamp: str | None = None,
) -> dict[str, Any]:
    """Explicitly record a human gate decision for a previously pending workflow trace."""
    if reviewer_name not in VALID_ACCOUNTABLE_HUMANS:
        raise ValueError(
            f"Reviewer '{reviewer_name}' is not an accountable human in organization/roles.yaml."
        )
    path = Path(trace_file)
    if not path.is_file():
        raise FileNotFoundError(f"Trace file not found: {trace_file}")

    lines = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    summary_rec = next(
        (r for r in reversed(lines) if r.get("agent") == "feature_pipeline_workflow"),
        None,
    )
    if not summary_rec:
        raise ValueError("No feature_pipeline_workflow record found in trace file.")

    res_state = summary_rec.get("result_state") or {}
    prev_human = res_state.get("human_approval", {})
    qa_state = res_state.get("qa_security") or {}
    agent_rec = prev_human.get("agent_recommendation", "changes_requested")
    decision, gate_blocked = enforce_quality_gate(decision, qa_state)
    if gate_blocked:
        note = f"[QUALITY GATE BLOCK: Produkttests fehlgeschlagen, Freigabe verweigert] {note}"

    detected_warnings = collect_pipeline_warnings(res_state)
    needs_warning_signoff = (
        summary_rec.get("status") in ("invalid_output", "escalated")
        or agent_rec != "approved"
    )
    cleaned_warnings = [w.strip() for w in (reviewed_warnings or []) if w and w.strip()]
    if decision == "approved" and needs_warning_signoff and not cleaned_warnings:
        raise ValueError(
            "Human Gate Safeguard (T8): Trace weist Warnungen/Eskalation auf "
            f"(status={summary_rec.get('status')!r}, agent_recommendation={agent_rec!r}; "
            f"warnings={detected_warnings}). Fuer 'approved' muss 'reviewed_warnings' "
            "konkret dokumentieren, welche Warnungen geprueft und warum sie akzeptiert wurden."
        )

    approval = HumanApprovalRecord(
        reviewed_by=reviewer_name,
        decision=decision,
        agent_recommendation=agent_rec,
        task_id=summary_rec.get("task_id", "UNKNOWN"),
        reviewed_artifacts=prev_human.get(
            "reviewed_artifacts",
            ["requirements_report", "architecture_report", "qa_security_report"],
        ),
        timestamp=timestamp or time.strftime("%Y-%m-%d %H:%M:%S"),
        human_review_seconds=round(review_seconds, 4),
        review_time_source=review_time_source,
        reviewed_warnings=cleaned_warnings,
        note=note,
        quality_gate_blocked=gate_blocked,
        product_commit=product_commit,
        test_status=test_status,
    ).model_dump()

    decision_event = {
        "record_type": "human_approval_event",
        "run_id": str(uuid.uuid4()),
        "workflow_id": summary_rec.get("workflow_id"),
        "task_id": summary_rec.get("task_id"),
        "agent": "human_gate",
        "role": "accountable_human",
        "actor_type": "human",
        "reviewed_by": reviewer_name,
        "decision": decision,
        "product_commit": product_commit,
        "test_status": test_status,
        "timestamp": timestamp or time.strftime("%Y-%m-%d %H:%M:%S"),
        "human_review_seconds": round(review_seconds, 4),
        "review_time_source": review_time_source,
        "reviewed_warnings": cleaned_warnings,
        "detected_warnings": detected_warnings,
        "human_approval": approval,
        "estimated_cost_credits": 0.0,
    }
    append_trace(decision_event, str(path))
    return decision_event


def _flatten_cli_paths(raw_values: list[str] | None, fallback: list[str]) -> list[str]:
    if not raw_values:
        return list(fallback)
    items: list[str] = []
    for entry in raw_values:
        for part in entry.split(","):
            cleaned = part.strip()
            if cleaned and cleaned not in items:
                items.append(cleaned)
    return items or list(fallback)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--desc", type=str, default="Review work-item feature implementation.")
    parser.add_argument("--task-id", type=str, default="DRYRUN-002")
    parser.add_argument("--project-id", type=str, default="client-01")
    parser.add_argument("--target-dir", type=str, default=None)
    parser.add_argument("--input-file", type=str, action="append", default=None)
    parser.add_argument("--test-target", type=str, action="append", default=None)
    parser.add_argument("--parent-workflow-id", type=str, default=None)
    parser.add_argument("--feedback", type=str, default=None)
    parser.add_argument("--full-company", action="store_true")
    parser.add_argument("--use-backend-agent", action="store_true")
    parser.add_argument("--session", type=str, default="session-03")
    parser.add_argument("--issue-file", type=str, default=None, help="Kunden-Issue im Produkt-Checkout, z. B. issue_t4.md")
    parser.add_argument("--max-impl-retries", type=int, default=3, help="Obergrenze Backend<->QA-Reparaturschleife")
    parser.add_argument("--generate-docs", action="store_true", help="Nach dem Lauf Cost-Agent & Documentation-Agent ausfuehren (.md im Repo)")
    parser.add_argument("--docs-out", type=str, default=None, help="Optionaler Zielpfad fuer das generierte .md-Briefing")
    args = parser.parse_args()

    if args.target_dir:
        cfg = get_project(args.project_id)
        default_input = list(cfg.default_input_files)
        default_test = list(cfg.default_test_targets)
    else:
        default_input = ["src/app/main.py"]
        default_test = ["tests/test_work_items_api.py"]
    input_files = _flatten_cli_paths(args.input_file, default_input)
    test_targets = _flatten_cli_paths(args.test_target, default_test)
    issue_file = args.issue_file
    if issue_file is None and args.target_dir:
        issue_file = get_project(args.project_id).default_issue_file

    backend_fn = None
    if args.use_backend_agent:
        from src.agents.backend_agent import my_backend_agent

        backend_fn = my_backend_agent

    print("Running Independent Agent Modular Feature Pipeline...")
    result = run_feature_pipeline(
        EngineeringTask(
            task_id=args.task_id,
            description=args.desc,
            project_id=args.project_id,
            target_dir=args.target_dir,
            input_files=input_files,
            test_targets=test_targets,
            parent_workflow_id=args.parent_workflow_id,
            human_feedback=args.feedback,
            issue_file=issue_file,
        ),
        full_company_mode=args.full_company,
        backend_agent_fn=backend_fn,
        max_impl_retries=args.max_impl_retries,
        session_folder=args.session,
        generate_docs=args.generate_docs,
        docs_output_path=args.docs_out,
    )
    print(json.dumps(result, indent=2, ensure_ascii=False))
