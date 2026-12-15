import json
import pytest
from langchain_core.messages import AIMessage

from src.agents.qa_security_agent import (
    _parse_qa_result,
    execute_repository_pytest,
    read_repository_text_file,
    run_qa_security_check,
    run_qa_test_execution,
    run_security_audit,
    QASecurityReport,
)


class MockLLMQASecurity:
    def invoke(self, messages):
        content = json.dumps({
            "status_str": "approved",
            "summary": "Code safe from SQL injection.",
            "security_risks": [],
        })
        return AIMessage(content=content)


def test_qa_security_parsing_valid():
    raw_json = json.dumps({
        "status_str": "changes_requested",
        "summary": "Raw SQL injection vulnerability detected",
        "security_risks": ["Line 45 uses unparameterized query"]
    })
    report = _parse_qa_result(raw_json)
    assert isinstance(report, QASecurityReport)
    assert report.status_str == "changes_requested"
    assert len(report.security_risks) == 1


def test_qa_security_parsing_fallback():
    report = _parse_qa_result("Fehlerhafter Text")
    assert report.status_str == "unparseable"
    assert "Parsing error" in report.summary
    assert report.security_risks == ["QA & Security parsing failed."]


def test_qa_security_tool_security():
    with pytest.raises(ValueError, match="Path escapes repository root"):
        read_repository_text_file("../../secret.env")


def test_qa_security_run_mocked(tmp_path):
    trace_file = tmp_path / "qa_test_trace.jsonl"
    result = run_qa_security_check(
        architecture_report={"status_str": "approved", "summary": "OK"},
        target_file="src/app/main.py",
        task_id="QA-TEST-001",
        llm=MockLLMQASecurity(),
        trace_file=str(trace_file),
    )
    assert result["status_str"] == "approved"
    assert trace_file.exists()

    trace_data = json.loads(trace_file.read_text(encoding="utf-8").splitlines()[0])
    assert trace_data["task_id"] == "QA-TEST-001"
    assert trace_data["agent"] == "qa_security_agent"
    assert trace_data["status"] == "success"


def test_qa_security_missing_file_escalates_without_llm_call(tmp_path):
    class ShouldNotBeCalledLLM:
        def invoke(self, messages):
            raise AssertionError("LLM must not be called when file is missing")

    trace_file = tmp_path / "qa_missing.jsonl"
    result = run_qa_security_check(
        architecture_report={"status_str": "approved", "summary": "OK"},
        target_file="src/app/missing_file.py",
        task_id="QA-MISSING-001",
        llm=ShouldNotBeCalledLLM(),
        trace_file=str(trace_file),
    )
    assert result["status_str"] == "escalated"
    trace_data = json.loads(trace_file.read_text(encoding="utf-8").splitlines()[0])
    assert trace_data["calls"] == 0
    assert trace_data["status"] == "escalated"


def test_qa_executes_real_pytest_and_separates_security_role(tmp_path):
    """Verifies (#4, #7) distinct qa_test_engineer (with real pytest execution) and ai_safety_security_engineer roles."""
    trace_file = tmp_path / "qa_sec_split.jsonl"
    qa_res = run_qa_test_execution(
        architecture_report={"status_str": "approved", "summary": "OK"},
        target_file="src/app/main.py",
        test_targets=["tests/starter/test_api.py"],
        task_id="QA-EXEC-01",
        llm=MockLLMQASecurity(),
        trace_file=str(trace_file),
    )
    sec_res = run_security_audit(
        architecture_report={"status_str": "approved", "summary": "OK"},
        target_file="src/app/main.py",
        task_id="SEC-AUDIT-01",
        llm=MockLLMQASecurity(),
        trace_file=str(trace_file),
    )

    assert qa_res["role"] == "qa_test_engineer"
    assert qa_res["pytest_execution"]["tests_executed"] is True
    assert qa_res["pytest_execution"]["tests_passed"] is True
    assert sec_res["role"] == "ai_safety_security_engineer"

    lines = [json.loads(line) for line in trace_file.read_text(encoding="utf-8").splitlines()]
    assert [r["role"] for r in lines] == ["qa_test_engineer", "ai_safety_security_engineer"]
    assert lines[0]["pytest_execution"]["tests_passed"] is True


def test_security_audit_flags_php_rce_surface_cve_2026_109618(tmp_path):
    """Verifies that embedded PHP tags or legacy .php form endpoints are blocked (CVE-2026-109618 / CVE-2026-109619)."""
    client_dir = tmp_path / "client-php-check"
    client_dir.mkdir(parents=True, exist_ok=True)
    bad_html = client_dir / "index.html"
    bad_html.write_text(
        '<!DOCTYPE html><html lang="de"><body><?php echo "legacy"; ?><form action="send.php"></form></body></html>',
        encoding="utf-8",
    )

    trace_file = tmp_path / "php_sec_trace.jsonl"
    sec_res = run_security_audit(
        architecture_report={"status_str": "approved", "summary": "OK"},
        target_file="index.html",
        base_dir=str(client_dir),
        task_id="SEC-PHP-01",
        llm=MockLLMQASecurity(),
        trace_file=str(trace_file),
    )

    assert sec_res["status_str"] == "changes_requested"
    assert any("CVE-2026-109618" in r for r in sec_res["security_risks"])


def test_pytest_only_file_is_run_with_pytest(tmp_path):
    (tmp_path / "test_q.py").write_text("def test_fail():\n    assert 1 == 2\n", encoding="utf-8")
    result = execute_repository_pytest(["test_q.py"], base_dir=str(tmp_path))
    assert result["tests_passed"] is False
    assert "pytest" in result["command"]


def test_main_script_is_run_directly(tmp_path):
    (tmp_path / "check.py").write_text(
        "import sys\nif __name__ == '__main__':\n    sys.exit(0)\n", encoding="utf-8"
    )
    result = execute_repository_pytest(["check.py"], base_dir=str(tmp_path))
    assert result["tests_passed"] is True
    assert result["command"].startswith("python check.py")


def test_factory_security_role_uses_security_model_and_fallback(monkeypatch):
    from src.app.settings import Settings
    from src.llm.factory import get_chat_model

    for var in (
        "LLM_PLANNER_MODEL",
        "LLM_WORKER_MODEL",
        "LLM_SECURITY_MODEL",
        "LLM_REVIEWER_MODEL",
        "LLM_SECURITY_NUM_CTX",
        "LLM_REVIEWER_NUM_CTX",
        "LLM_WORKER_NUM_CTX",
        "LLM_PLANNER_NUM_CTX",
    ):
        monkeypatch.delenv(var, raising=False)

    settings = Settings(_env_file=None, llm_provider="ollama", llm_model="fallback-model")
    monkeypatch.setenv("LLM_PLANNER_MODEL", "qwen4:35b-a3b")
    monkeypatch.setenv("LLM_WORKER_MODEL", "flint-1.1:latest")
    monkeypatch.setenv("LLM_REVIEWER_MODEL", "gemma4:26b")
    monkeypatch.setenv("LLM_SECURITY_MODEL", "deepseek-r1:8b")
    monkeypatch.setenv("LLM_SECURITY_NUM_CTX", "16384")

    assert get_chat_model(settings=settings, json_mode=True, role="planner").model == "qwen4:35b-a3b"
    assert get_chat_model(settings=settings, json_mode=True, role="worker").model == "flint-1.1:latest"
    sec_llm = get_chat_model(settings=settings, json_mode=True, role="security")
    assert sec_llm.model == "deepseek-r1:8b"
    assert sec_llm.num_ctx == 16384
    assert get_chat_model(settings=settings, json_mode=True, role="reviewer").model == "gemma4:26b"

    # Ohne LLM_SECURITY_MODEL greift der Fallback auf LLM_REVIEWER_MODEL
    monkeypatch.delenv("LLM_SECURITY_MODEL", raising=False)
    monkeypatch.delenv("LLM_SECURITY_NUM_CTX", raising=False)
    fallback_llm = get_chat_model(settings=settings, json_mode=True, role="security")
    assert fallback_llm.model == "gemma4:26b"


def test_factory_team_compatibility_single_qwen35_and_gemini(monkeypatch):
    from src.app.settings import Settings
    from src.llm import factory

    for var in (
        "LLM_PLANNER_MODEL",
        "LLM_WORKER_MODEL",
        "LLM_SECURITY_MODEL",
        "LLM_REVIEWER_MODEL",
    ):
        monkeypatch.delenv(var, raising=False)

    # 1. Kollegen mit lokalem Qwen 3.5 (nur LLM_MODEL gesetzt, keine Rollen-Variablen)
    qwen_settings = Settings(_env_file=None, llm_provider="ollama", llm_model="qwen3.5:9b")
    for role in ("planner", "worker", "security", "reviewer", None):
        assert factory.get_chat_model(settings=qwen_settings, json_mode=True, role=role).model == "qwen3.5:9b"

    # 2. Kollegen mit Gemini API (ignoriert Ollama-Rollenvariablen komplett)
    monkeypatch.setenv("LLM_SECURITY_MODEL", "deepseek-r1:8b")
    monkeypatch.setattr(factory, "resolve_google_model", lambda req, key: req or "gemini-3.8-flash")
    gemini_settings = Settings(
        _env_file=None,
        llm_provider="google",
        llm_model="gemini-3.8-flash",
        llm_api_key="test-key-not-real",
    )
    for role in ("planner", "worker", "security", "reviewer"):
        gemini_llm = factory.get_chat_model(settings=gemini_settings, json_mode=True, role=role)
        assert gemini_llm.model == "gemini-3.8-flash"


def test_qa_security_graph_requests_security_role(monkeypatch):
    from src.agents import qa_security_agent

    captured: dict[str, object] = {}

    def fake_get_chat_model(*, json_mode: bool = False, role: str | None = None, **kwargs):
        captured["json_mode"] = json_mode
        captured["role"] = role
        return MockLLMQASecurity()

    monkeypatch.setattr(qa_security_agent, "get_chat_model", fake_get_chat_model)
    qa_security_agent.build_qa_security_graph()
    assert captured == {"json_mode": True, "role": "security"}
