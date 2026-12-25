"""Unit tests for the Interactive Customer & Agentic Workflow Showcase Dashboard."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.observability.dashboard import (
    collect_dashboard_payload,
    generate_static_dashboard,
    router as dashboard_router,
)


def test_dashboard_payload_aggregates_real_runs_requirements_and_costs() -> None:
    payload = collect_dashboard_payload()
    assert payload["project"]["rule_version"] == "HP-V2"
    assert len(payload["requirements_mapping"]) >= 5
    assert isinstance(payload["runs"], list)
    assert len(payload["runs"]) >= 1
    assert payload["costs"]["grand_total_t6_t8"] > 0
    assert len(payload["costs"]["optimization_curve"]) == 4


def test_dashboard_fastapi_routes_and_standalone_export(tmp_path: Path) -> None:
    test_app = FastAPI()
    test_app.include_router(dashboard_router)
    client = TestClient(test_app)

    api_res = client.get("/api/dashboard/data")
    assert api_res.status_code == 200
    data = api_res.json()
    assert data["project"]["release_tag"] == "HP-V2-v1.0"

    ui_res = client.get("/dashboard")
    assert ui_res.status_code == 200
    assert "PepeGroup Dashboard" in ui_res.text
    assert "Agentic Workflow Drill-Down" in ui_res.text

    out_html = tmp_path / "standalone_dashboard.html"
    saved = generate_static_dashboard(out_html)
    assert saved.is_file()
    html_text = saved.read_text(encoding="utf-8")
    assert "CR-02" in html_text
    assert "@keyframes fadeSlideUp" in html_text


def test_dashboard_chat_grounded_context_and_validation(monkeypatch) -> None:
    from langchain_core.messages import AIMessage
    from src.observability import dashboard as dash

    class ChatMockLLM:
        model = "mock-reviewer-llm"

        def invoke(self, messages):
            prompt = messages[1].content
            assert "Q06" in prompt
            assert "45000" in prompt
            return AIMessage(content="Q06 hat 45.000 ct Warenwert nach Rabatt -> 0 ct Versand unter HP-V2 (Commit 9b0ea3e).")

    monkeypatch.setattr(dash, "get_chat_model", lambda **kw: ChatMockLLM())
    test_app = FastAPI()
    test_app.include_router(dashboard_router)
    client = TestClient(test_app)

    bad = client.post("/api/dashboard/chat", json={"question": "   "})
    assert bad.status_code == 422

    ok = client.post("/api/dashboard/chat", json={"question": "Wie wurde Q06 in HP-V2 gelöst?"})
    assert ok.status_code == 200
    body = ok.json()
    assert "45.000" in body["answer"]
    assert body["model"] == "mock-reviewer-llm"
    assert any("HansePack_Referenzfaelle.json" in s for s in body["sources"])


def test_dashboard_multitenant_projects_and_sessions() -> None:
    """Acceptance test: Dashboard payload must support multi-tenant projects (client-01 Nordwerk & client-02 HansePack)."""
    payload = collect_dashboard_payload()

    projects = payload.get("projects")
    assert isinstance(projects, dict), "payload['projects'] must be a dict keyed by project_id"
    assert "client-01" in projects and "client-02" in projects

    req_by_proj = payload.get("requirements_by_project")
    assert isinstance(req_by_proj, dict)
    assert len(req_by_proj.get("client-01") or []) >= 2
    assert len(req_by_proj.get("client-02") or []) >= 5

    run_projects = {r.get("project_id") for r in payload.get("runs") or []}
    assert "client-01" in run_projects, "Must include Nordwerk (client-01) traces from session-03..05"
    assert "client-02" in run_projects, "Must include HansePack (client-02) traces from session-06..08"

    by_project_costs = (payload.get("costs") or {}).get("by_project")
    assert isinstance(by_project_costs, dict)
    assert "client-01" in by_project_costs and "client-02" in by_project_costs


def test_dashboard_feedback_endpoint_validation_and_job_status(monkeypatch) -> None:
    """Acceptance test: POST /api/dashboard/feedback validates input, triggers pipeline job, and GET status tracks it."""
    from src.observability import dashboard as dash

    called: dict[str, object] = {}

    def fake_runner(**kwargs):
        called.update(kwargs)
        return {"workflow_id": "wf-fb-99999999", "status": "success", "calls": 6}

    monkeypatch.setattr(dash, "_execute_feedback_pipeline", fake_runner)
    test_app = FastAPI()
    test_app.include_router(dashboard_router)
    client = TestClient(test_app)

    bad = client.post("/api/dashboard/feedback", json={"feedback": "   ", "project_id": "client-02"})
    assert bad.status_code == 422

    bad_proj = client.post("/api/dashboard/feedback", json={"feedback": "Fix spacing", "project_id": "../evil"})
    assert bad_proj.status_code == 422

    ok = client.post(
        "/api/dashboard/feedback",
        json={
            "feedback": "Bitte Versandhinweis in HP-V2 praezisieren.",
            "project_id": "client-02",
            "session": "session-08",
            "task_id": "FB-TEST-01",
            "run_sync": True,
        },
    )
    assert ok.status_code == 200
    body = ok.json()
    assert body["job_id"]
    assert body["status"] in ("queued", "running", "completed")
    assert called.get("task_id") == "FB-TEST-01"

    st = client.get(f"/api/dashboard/feedback/{body['job_id']}")
    assert st.status_code == 200
    assert st.json()["job_id"] == body["job_id"]


def test_dashboard_feedback_enforces_session_scope_and_tenant_match() -> None:
    """Acceptance test: Feedback API must reject client/session mismatches and expose SESSION_SCOPE_MAP."""
    from src.observability import dashboard as dash

    assert hasattr(dash, "SESSION_SCOPE_MAP"), "SESSION_SCOPE_MAP must define allowed files & base commits per session"
    scope_map = dash.SESSION_SCOPE_MAP
    assert scope_map["session-07"]["project_id"] == "client-02"
    assert scope_map["session-05"]["project_id"] == "client-01"
    assert "quotation.py" in scope_map["session-06"]["allowed_files"]

    test_app = FastAPI()
    test_app.include_router(dashboard_router)
    client = TestClient(test_app)

    mismatch = client.post(
        "/api/dashboard/feedback",
        json={"feedback": "Bitte anpassen", "project_id": "client-02", "session": "session-05"},
    )
    assert mismatch.status_code == 422

    mismatch2 = client.post(
        "/api/dashboard/feedback",
        json={"feedback": "Bitte anpassen", "project_id": "client-01", "session": "session-08"},
    )
    assert mismatch2.status_code == 422


def test_dashboard_dynamically_discovers_new_github_client_repo(monkeypatch) -> None:
    """New customer repos created on GitHub (client-04-*) must appear dynamically in payload, costs, and sync endpoint."""
    from src.observability import dashboard as dash

    fake_gh_repos = [
        {
            "project_id": "client-04",
            "customer": "Nova Logistics",
            "checkout_dir": "client-04-nova-logistics",
            "repository": "Vanitas50/client-04-nova-logistics",
            "github_url": "https://github.com/Vanitas50/client-04-nova-logistics",
            "default_branch": "main",
            "updated_at": "2026-12-18T17:00:00Z",
            "description": "Nova Logistics client repo",
            "source": "github",
            "github_synced": True,
        }
    ]
    monkeypatch.setattr(dash, "_fetch_github_client_repos", lambda *args, **kwargs: list(fake_gh_repos))

    payload = dash.collect_dashboard_payload(include_github=True, force_github_refresh=True)
    assert "client-04" in payload["projects"]
    c4 = payload["projects"]["client-04"]
    assert c4["customer"] == "Nova Logistics"
    assert c4["source"] == "github"
    assert c4["github_url"] == "https://github.com/Vanitas50/client-04-nova-logistics"
    assert "client-04" in payload["costs"]["by_project"]
    assert "client-04" in payload["requirements_by_project"]

    test_app = FastAPI()
    test_app.include_router(dashboard_router)
    client = TestClient(test_app)

    sync_res = client.post("/api/dashboard/sync-github")
    assert sync_res.status_code == 200
    sync_body = sync_res.json()
    assert sync_body["status"] == "ok"
    assert "client-04" in sync_body["new_from_github"]
    assert "client-04" in sync_body["projects"]

    html_res = client.get("/dashboard")
    assert html_res.status_code == 200
    assert "populateClientSelects" in html_res.text
    assert "btnSyncGithub" in html_res.text
    assert "client-04-nova-logistics" in html_res.text



