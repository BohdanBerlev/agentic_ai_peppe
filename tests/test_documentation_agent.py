"""Unit tests for the post-pipeline Documentation & Release Briefing Agent (src/agents/documentation_agent.py)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from langchain_core.messages import AIMessage

from src.agents.documentation_agent import (
    _validate_output_md_path,
    run_documentation_agent,
)
from src.workflows.feature_pipeline import EngineeringTask, run_feature_pipeline


class DocMockLLM:
    model = "doc-mock-llm"

    def invoke(self, messages):
        sys_prompt = messages[0].content
        if "Documentation & Release Briefing Engineer" in sys_prompt:
            return AIMessage(
                content=json.dumps(
                    {
                        "status_str": "approved",
                        "executive_summary": "CR-02 wurde vollautomatisch über die Multi-File-Pipeline umgesetzt (68/68 Tests grün).",
                        "approach_and_architecture": "Zuerst analysierten PO, PM und SA die Anforderungen aus issue_cr02.md, danach setzte der Backend-Agent die Änderungen um.",
                        "solutions_built": [
                            "Versandregel HP-V2 (< 40000 -> 1500 ct, >= 40000 -> 0 ct) in quotation.py umgesetzt",
                            "API-Defaults und Export-Dateiname in app.py und static/index.html synchronisiert",
                        ],
                        "problems_and_resolutions": [
                            "Versuch 1 wurde durch das deterministische Early-Exit Pytest Gate in 3s abgefangen und in Versuch 2 behoben.",
                        ],
                        "rubric_mapping": [
                            {
                                "criterion": "A1 / A2 (CR-02 durch Factory)",
                                "how_addressed": "Koordinierter 3-Datei-Umbau ohne manuelle Nacharbeit",
                                "evidence_ref": "Commit 9b0ea3e / Trace 7734602e",
                            },
                            {
                                "criterion": "B1 / B2 (Versandregel & Regression)",
                                "how_addressed": "Alle 68 HP-V2-Tests inkl. Q06, Q10, Q11 bestanden",
                                "evidence_ref": "pytest 68 passed",
                            },
                        ],
                        "instructor_pitch_points": [
                            "Early-Exit Pytest Gate sparte 3 Review-LLM-Calls und halbierte die Laufzeit.",
                            "Strikte Trennung von technischer Team-Freigabe und ausstehender Dozenten-Kundenabnahme.",
                        ],
                        "lessons_learned": [
                            "--maxfail=5 liefert kleineren Worker-Modellen sofort die echte Fehlerursache.",
                        ],
                    }
                )
            )
        if "Cost" in sys_prompt or "cost" in sys_prompt:
            return AIMessage(
                content=json.dumps(
                    {
                        "status": "success",
                        "total_runs_analyzed": 3,
                        "total_cost_credits": 3.45,
                        "total_duration_seconds": 12.0,
                        "summary": "Effizienter Lauf ohne Doppelzählung.",
                        "insights": [{"agent_name": "backend_agent", "finding": "Kompakter Retry-Prompt"}],
                    }
                )
            )
        return AIMessage(
            content=json.dumps(
                {
                    "status_str": "approved",
                    "summary": "Mock stage approved.",
                    "acceptance_criteria": ["AC-1"],
                    "findings": ["Clean"],
                    "security_risks": [],
                }
            )
        )


def test_documentation_agent_generates_ai_ready_markdown_and_traces(tmp_path: Path) -> None:
    """Verify standalone documentation_agent writes complete .md briefing and appends a devops_engineer trace."""
    trace_path = tmp_path / "sample_trace.jsonl"
    records = [
        {
            "run_id": "r1",
            "workflow_id": "wf-doc-12345678",
            "task_id": "CR-02",
            "agent": "backend_agent",
            "role": "backend_api_engineer",
            "provider": "ollama",
            "model": "agy-coder-9b",
            "status": "success",
            "result_status": "approved",
            "calls": 1,
            "duration_seconds": 25.4,
            "input_tokens": 3200,
            "output_tokens": 410,
            "estimated_cost_credits": 1.33,
        },
        {
            "record_type": "workflow_summary",
            "run_id": "r-sum",
            "workflow_id": "wf-doc-12345678",
            "task_id": "CR-02",
            "project_id": "client-02",
            "target_dir": "client-02-quotation",
            "agent": "feature_pipeline_workflow",
            "role": "integration_engineer",
            "provider": "ollama",
            "model": "agy-planner-35b",
            "status": "success",
            "calls": 1,
            "duration_seconds": 25.4,
            "estimated_cost_credits": 1.33,
            "result_state": {
                "implementation": {
                    "status_str": "approved",
                    "modified_files": ["quotation.py", "app.py", "static/index.html"],
                },
                "qa_security": {
                    "status_str": "approved",
                    "pytest_execution": {"tests_passed": True, "summary": "68 passed in 0.52s"},
                },
                "human_approval": {
                    "decision": "approved",
                    "reviewed_by": "Lars Boos",
                    "human_review_seconds": 45.0,
                    "review_time_source": "measured",
                    "product_commit": "9b0ea3e",
                },
            },
        },
    ]
    trace_path.write_text("\n".join(json.dumps(r) for r in records) + "\n", encoding="utf-8")

    out_md = tmp_path / "briefing.md"
    rep = run_documentation_agent(
        str(trace_path),
        cost_report={"total_runs_analyzed": 1, "total_cost_credits": 1.33, "total_duration_seconds": 25.4, "summary": "OK"},
        session_folder="session-08",
        output_md_path=str(out_md),
        allow_external_output=True,
        llm=DocMockLLM(),
    )

    assert rep.status == "success"
    assert rep.solutions_count == 2
    assert rep.rubric_items_mapped == 2
    assert out_md.is_file()

    md_text = out_md.read_text(encoding="utf-8")
    assert "KI-Kontextblock" in md_text
    assert "Mapping auf Aufgabenstellung & Bewertungsraster" in md_text
    assert "Argumentationspunkte für das Dozenten-Gespräch" in md_text
    assert "68 passed in 0.52s" in md_text
    assert "9b0ea3e" in md_text
    assert "> [!WARNING]" in md_text or "> [!CAUTION]" in md_text, "Problems must be rendered as GitHub Markdown Alerts"

    updated_lines = [json.loads(x) for x in trace_path.read_text(encoding="utf-8").splitlines() if x.strip()]
    assert updated_lines[-1]["agent"] == "documentation_agent"
    assert updated_lines[-1]["role"] == "devops_engineer"


def test_documentation_agent_blocks_unsafe_output_paths() -> None:
    """Verify path traversal and outside-repo output paths are rejected by default."""
    with pytest.raises(ValueError, match="Security Violation"):
        _validate_output_md_path("../outside.md")
    with pytest.raises(ValueError, match="Security Violation"):
        _validate_output_md_path("src/agents/overwrite.md")


def test_pipeline_generate_docs_runs_cost_and_documentation_agents_at_end(tmp_path: Path) -> None:
    """Verify run_feature_pipeline(..., generate_docs=True) executes cost_agent + documentation_agent after Human Gate."""
    trace_file = tmp_path / "e2e_doc_trace.jsonl"
    out_md = tmp_path / "e2e_briefing.md"

    res = run_feature_pipeline(
        EngineeringTask(
            task_id="DOC-E2E-01",
            description="Verify post-pipeline documentation generation",
            input_files=["src/app/main.py"],
        ),
        llm=DocMockLLM(),
        trace_file=str(trace_file),
        interactive=False,
        session_folder="session-08",
        generate_docs=True,
        docs_output_path=str(out_md),
    )

    assert "cost_report" in res
    assert "documentation_report" in res
    assert out_md.is_file()
    assert "DOC-E2E-01" in out_md.read_text(encoding="utf-8")
