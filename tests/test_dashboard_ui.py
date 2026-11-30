from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.observability.dashboard import router as dashboard_router


def test_dashboard_html_has_multitenant_client_selector() -> None:
    """Acceptance test: Dashboard UI must provide a multi-tenant client selector dropdown."""
    test_app = FastAPI()
    test_app.include_router(dashboard_router)
    client = TestClient(test_app)

    res = client.get("/dashboard")
    assert res.status_code == 200
    assert 'id="clientSelect"' in res.text
    assert "PepeGroup Dashboard" in res.text
    assert "/api/dashboard/chat" in res.text
