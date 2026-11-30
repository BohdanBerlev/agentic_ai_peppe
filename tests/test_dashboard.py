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
