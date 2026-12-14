"""Tests fuer die idempotente Kostenbuchung (ohne echte usage.csv)."""
import csv
import json

from src.observability.cost_ledger import (
    aggregate_traces,
    book_workflows,
    budget_status,
)


def _write_trace(path, rows):
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")


def test_summary_line_not_double_counted(tmp_path):
    trace = tmp_path / "trace.jsonl"
    _write_trace(
        trace,
        [
            {
                "workflow_id": "wf-1",
                "task_id": "DASH-X",
                "agent": "backend_agent",
                "model": "gemini",
                "provider": "cloud",
                "estimated_cost_credits": 1.0,
                "calls": 1,
                "duration_seconds": 2.0,
                "logged_at": "2026-11-30T10:00:00",
                "status": "success",
            },
            {
                "workflow_id": "wf-1",
                "task_id": "DASH-X",
                "agent": "qa_security_agent",
                "model": "gemini",
                "provider": "cloud",
                "estimated_cost_credits": 2.0,
                "calls": 1,
                "duration_seconds": 3.0,
                "logged_at": "2026-11-30T10:01:00",
                "status": "success",
            },
            {
                "workflow_id": "wf-1",
                "task_id": "DASH-X",
                "agent": "feature_pipeline_workflow",
                "record_type": "workflow_summary",
                "estimated_cost_credits": 3.0,
                "calls": 2,
                "duration_seconds": 5.0,
                "logged_at": "2026-11-30T10:02:00",
                "status": "success",
            },
        ],
    )
    result = aggregate_traces([trace])
    assert result["wf-1"].credits == 3.0


def test_book_is_idempotent_and_labels(tmp_path):
    trace = tmp_path / "trace.jsonl"
    _write_trace(
        trace,
        [
            {
                "workflow_id": "wf-1",
                "task_id": "DASH-X",
                "agent": "backend_agent",
                "model": "gemini",
                "provider": "cloud",
                "estimated_cost_credits": 1.5,
                "calls": 1,
                "duration_seconds": 2.0,
                "logged_at": "2026-11-30T10:00:00",
                "status": "success",
            },
            {
                "workflow_id": "wf-2",
                "task_id": "CR-02",
                "agent": "backend_agent",
                "model": "gemini",
                "provider": "cloud",
                "estimated_cost_credits": 2.5,
                "calls": 1,
                "duration_seconds": 2.0,
                "logged_at": "2026-11-30T11:00:00",
                "status": "success",
            },
            {
                "workflow_id": "wf-3",
                "task_id": "R-02-FNEW-2",
                "agent": "backend_agent",
                "model": "gemini",
                "provider": "cloud",
                "estimated_cost_credits": 9.0,
                "calls": 1,
                "duration_seconds": 2.0,
                "logged_at": "2026-11-30T12:00:00",
                "status": "success",
            },
        ],
    )
    usage = tmp_path / "usage.csv"
    usage.write_text(
        "date,task_id,actor_type,actor,activity,quantity,unit,credits,notes\n",
        encoding="utf-8",
    )

    first = book_workflows([trace], usage_csv=usage)
    assert len(first) == 2
    second = book_workflows([trace], usage_csv=usage)
    assert second == []

    with usage.open(encoding="utf-8", newline="") as fh:
        rows = {r["notes"].split("workflow_id=")[1].split(";")[0]: r for r in csv.DictReader(fh)}
    assert rows["wf-1"]["task_id"] == "FACTORY-DEV"
    assert rows["wf-2"]["task_id"] == "CR-02"
    assert "\r" not in usage.read_text(encoding="utf-8")


def test_client03_runs_booked_as_customer_delivery(tmp_path):
    trace = tmp_path / "trace.jsonl"
    _write_trace(
        trace,
        [
            {
                "workflow_id": "wf-a",
                "task_id": "task-123",
                "project_id": "client-03",
                "agent": "backend_agent",
                "provider": "ollama",
                "model": "agy-coder-9b",
                "calls": 1,
                "duration_seconds": 10,
                "estimated_cost_credits": 1.5,
                "status": "success",
                "logged_at": "2026-12-14T10:00:00+00:00",
            },
            {
                "workflow_id": "wf-b",
                "task_id": "HF-T9-TESTS",
                "project_id": "client-03",
                "agent": "backend_agent",
                "provider": "ollama",
                "model": "agy-coder-9b",
                "calls": 1,
                "duration_seconds": 10,
                "estimated_cost_credits": 1.5,
                "status": "success",
                "logged_at": "2026-12-14T10:00:00+00:00",
            },
        ],
    )
    usage = tmp_path / "usage.csv"
    usage.write_text(
        "date,task_id,actor_type,actor,activity,quantity,unit,credits,notes\n",
        encoding="utf-8",
    )

    book_workflows([trace], usage_csv=usage)

    with usage.open(encoding="utf-8", newline="") as fh:
        rows = {r["notes"].split("workflow_id=")[1].split(";")[0]: r for r in csv.DictReader(fh)}
    assert rows["wf-a"]["task_id"] == "HF-T9"
    assert "Kundenlauf client-03 HarborFlow (task-123)" in rows["wf-a"]["notes"]
    assert rows["wf-b"]["task_id"] == "HF-T9-TESTS"
    assert all("FACTORY-DEV" not in r["task_id"] for r in rows.values())


def test_budget_status_over_plan(tmp_path):
    budget = tmp_path / "budget.yaml"
    budget.write_text(
        "project: test\n"
        "sessions:\n"
        '  session-a: {from: "2026-11-01", to: "2026-11-10", plan_credits: 100.00}\n'
        '  session-b: {from: "2026-11-11", to: "2026-11-20", plan_credits: 50.00}\n',
        encoding="utf-8",
    )
    usage = tmp_path / "usage.csv"
    usage.write_text(
        "date,task_id,actor_type,actor,activity,quantity,unit,credits,notes\n"
        "2026-11-05,T,s,act,agent_execution,1,run,60.0,n\n"
        "2026-11-15,T,s,act,agent_execution,1,run,120.0,n\n"
        "2026-12-01,T,s,act,agent_execution,1,run,999.0,n\n",
        encoding="utf-8",
    )

    status = budget_status("2026-11-15", usage_csv=usage, budget_path=budget)
    assert status.total_actual == 180
    assert status.deviation == 30
    assert status.deviation_percent == 20.0
    assert status.over_budget is True
    assert status.session == "session-b"
    assert status.session_actual == 120
    assert "über Plan" in status.message()


def test_cost_agent_report_contains_budget(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from src.agents.cost_agent import run_cost_analysis
    from src.observability.cost_ledger import BudgetStatus

    monkeypatch.setattr(
        "src.agents.cost_agent.budget_status",
        lambda d: BudgetStatus(
            session="session-08",
            session_plan=200.0,
            session_actual=250.0,
            total_plan=779.42,
            total_actual=900.0,
            deviation=120.58,
            deviation_percent=15.5,
            over_budget=True,
        ),
    )

    class FakeLLM:
        def __init__(self):
            self.messages = []

        def invoke(self, messages):
            self.messages.extend(messages)
            return SimpleNamespace(
                content='{"status":"success","summary":"ok","insights":[]}'
            )

    fake = FakeLLM()
    trace = __import__("pathlib").Path("logs") / "test_cost_budget.jsonl"
    trace.parent.mkdir(parents=True, exist_ok=True)
    trace.write_text(
        json.dumps(
            {
                "workflow_id": "wf-t",
                "task_id": "CR-99",
                "agent": "backend_agent",
                "estimated_cost_credits": 1.0,
                "calls": 1,
                "duration_seconds": 1.0,
                "status": "success",
            }
        )
        + "\n",
        encoding="utf-8",
    )
    try:
        report = run_cost_analysis(
            log_directory="logs/test_cost_budget.jsonl",
            llm=fake,
            budget_date="2026-11-30",
            trace_file=str(tmp_path / "t.jsonl"),
        )
    finally:
        trace.unlink(missing_ok=True)

    assert report.budget["over_budget"] is True
    assert "über Plan" in report.budget_message
    human_contents = [
        m.content for m in fake.messages if getattr(m, "type", "") == "human"
    ]
    assert human_contents and "Budget-Plan" in human_contents[-1]
