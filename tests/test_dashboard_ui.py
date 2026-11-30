import re
import subprocess
import tempfile
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.observability.dashboard import render_dashboard_html, router as dashboard_router


def test_dashboard_html_has_multitenant_client_selector() -> None:
    """Acceptance test: Dashboard UI must provide a multi-tenant client selector dropdown."""
    test_app = FastAPI()
    test_app.include_router(dashboard_router)
    client = TestClient(test_app)

    res = client.get("/dashboard")
    assert res.status_code == 200
    assert 'id="clientSelect"' in res.text
    assert 'id="sessionSelect"' in res.text
    assert 'id="feedbackTextarea"' in res.text
    assert 'id="feedbackFileInput"' in res.text
    assert "/api/dashboard/feedback" in res.text
    assert "PepeGroup Dashboard" in res.text
    assert "/api/dashboard/chat" in res.text


def test_dashboard_ui_javascript_syntax_and_bindings() -> None:
    """Acceptance test: Embedded JavaScript in dashboard template must be syntactically valid (node --check) and bind real payload fields."""
    sample_html = render_dashboard_html(
        {
            "project": {"rule_version": "HP-V2"},
            "projects": {"client-01": {"customer": "Nordwerk"}, "client-02": {"customer": "HansePack"}},
            "runs": [],
            "costs": {"by_project": {"client-01": {"total": 0}, "client-02": {"total": 0}}, "grand_total_t6_t8": 0},
            "requirements_by_project": {"client-01": [], "client-02": []},
            "r02_experiment": {},
            "briefing_markdown": "</script> safe-escape-test",
        }
    )

    scripts = re.findall(r"<script[^>]*>(.*?)</script>", sample_html, flags=re.DOTALL | re.IGNORECASE)
    assert scripts, "Dashboard HTML must contain a <script> block"
    js_code = "\n".join(scripts)

    assert "workflow_id" in js_code, "JS must bind run.workflow_id"
    assert "result_state" in js_code, "JS must bind run.result_state for workflow drill-down"
    assert "by_project" in js_code, "JS must bind costs.by_project"
    assert "Math.random" not in js_code, "JS must use real trace durations, never Math.random()"
    assert "gpt-4o" not in js_code, "JS must display real model names from traces, never hardcoded gpt-4o"
    assert "claude" not in js_code.lower(), "JS must never hardcode Claude as fallback model"
    assert "anthropic" not in js_code.lower(), "JS must never hardcode Anthropic as fallback provider"
    assert "renderMarkdownToHtml" in js_code, "JS must include full Markdown-to-HTML renderer for .md briefings"

    with tempfile.NamedTemporaryFile("w", suffix=".js", encoding="utf-8", delete=False) as tmp:
        tmp.write(js_code)
        tmp_path = Path(tmp.name)
    try:
        proc = subprocess.run(["node", "--check", str(tmp_path)], capture_output=True, text=True, timeout=15)
        assert proc.returncode == 0, f"JavaScript syntax error:\n{proc.stderr}"
    finally:
        tmp_path.unlink(missing_ok=True)
