"""Tests for automatic instructor feedback routing (factory vs client)."""

from __future__ import annotations

from pathlib import Path

from src.observability.feedback_router import classify_feedback_target


def test_session_09_feedback_routes_to_factory() -> None:
    fb_path = Path(__file__).resolve().parents[1] / "docs" / "Review" / "Feedback_Session_09_Team_3.md"
    text = fb_path.read_text(encoding="utf-8")
    res = classify_feedback_target(text)
    assert res["target"] == "factory"
    assert "src/projects.py" in res["recommended_factory_files"]
    assert res["factory_score"] > res["client_score"]


def test_session_08_feedback_routes_to_factory() -> None:
    text = (
        "Feedback Session 8 HansePack: Provider-Governance klaeren, "
        "Factory-Experimente sauber isolieren (F-NEW-T8), "
        "fehlende CI-Laeufe in costs/usage.csv nachtragen."
    )
    res = classify_feedback_target(text)
    assert res["target"] == "factory"
    assert res["recommended_factory_files"]


def test_product_bug_feedback_routes_to_client() -> None:
    text = (
        "In HansePack quotation.py stimmt die Versandregel HP-V2 bei Q11 nicht "
        "und der Rabatt in der Weboberflaeche weicht ab."
    )
    res = classify_feedback_target(text)
    assert res["target"] == "client"


def test_harborflow_api_feedback_routes_to_client() -> None:
    text = (
        "HarborFlow API /api/v1/exceptions liefert fuer HF-V1 bei 30 Minuten "
        "noch kein warning und CSV-Auftrag / JSONL-Ereignis weicht von public_expected ab."
    )
    res = classify_feedback_target(text)
    assert res["target"] == "client"
