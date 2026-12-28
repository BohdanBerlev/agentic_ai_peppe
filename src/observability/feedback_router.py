"""Automatic feedback target classifier (Factory/Pipeline vs. Customer Product)."""

from typing import Any

# Weighted signal lists (case-insensitive matching is done via lowercased text).
FACTORY_SIGNALS: list[str] = [
    "schreibbereich der factory",
    "scope-pruefung",
    "scope-prüfung",
    "src/projects.py",
    "human_approval_event",
    "quality_gate",
    "feature_pipeline",
    "factory-experiment",
    "f-new",
    "costs/usage.csv",
    "ci-laeufe",
    "ci-läufe",
    "provider-governance",
    "gemini-ausnahme",
    "freigabeereignis",
    "schreibwerkzeug",
    "isolation-guard",
    "assert_target_belongs_to_project",
]

CLIENT_SIGNALS: list[str] = [
    "versandregel",
    "rabatt",
    "quotation.py",
    "hansepack",
    "nordwerk",
    "index.html",
    "harborflow",
    "api/v1/",
    "public_expected",
    "csv-auftrag",
    "jsonl-ereignis",
    "hf-v1",
    "hf-v2",
    "hp-v2",
    "weboberflaeche",
    "weboberfläche",
    "css",
    "layout",
    "kontaktformular",
]

# Strong governance signals that force 'factory' even if client signals are present.
STRONG_FACTORY_SIGNALS: list[str] = [
    "schreibbereich der factory",
    "human_approval_event",
    "quality_gate",
    "scope-prüfung",
    "provider-governance",
    "ci-läufe",
]

# Signal -> recommended factory file(s) and test(s).
FACTORY_FILE_MAP: dict[str, list[str]] = {
    "scope-pruefung": ["src/projects.py"],
    "scope-prüfung": ["src/projects.py"],
    "src/projects.py": ["src/projects.py"],
    "isolation-guard": ["src/projects.py"],
    "assert_target_belongs_to_project": ["src/projects.py"],
    "human_approval_event": ["src/workflows/feature_pipeline.py"],
    "quality_gate": ["src/workflows/feature_pipeline.py"],
    "feature_pipeline": ["src/workflows/feature_pipeline.py"],
    "costs/usage.csv": ["src/observability/cost_ledger.py"],
    "ci-laeufe": ["src/observability/cost_ledger.py"],
    "ci-läufe": ["src/observability/cost_ledger.py"],
}

FACTORY_TEST_MAP: dict[str, list[str]] = {
    "scope-pruefung": ["tests/test_project_separation_t9.py"],
    "scope-prüfung": ["tests/test_project_separation_t9.py"],
    "src/projects.py": ["tests/test_project_separation_t9.py"],
    "isolation-guard": ["tests/test_project_separation_t9.py"],
    "assert_target_belongs_to_project": ["tests/test_project_separation_t9.py"],
    "human_approval_event": ["tests/test_feature_pipeline.py"],
    "quality_gate": ["tests/test_feature_pipeline.py"],
    "feature_pipeline": ["tests/test_feature_pipeline.py"],
    "costs/usage.csv": ["tests/test_cost_ledger.py"],
    "ci-laeufe": ["tests/test_cost_ledger.py"],
    "ci-läufe": ["tests/test_cost_ledger.py"],
}


def _normalize(text: str) -> str:
    """Lowercase and normalize umlauts/accents for robust matching."""
    text = text.lower()
    # Normalize German umlauts to transliterations for matching.
    replacements = {
        "ü": "ue",
        "ä": "ae",
        "ö": "oe",
        "ß": "ss",
    }
    for k, v in replacements.items():
        text = text.replace(k, v)
    # Also strip diacritics from signal matching by normalizing both sides.
    return text


def classify_feedback_target(feedback_text: str) -> dict[str, Any]:
    """Classify feedback text as targeting 'factory' or 'client'."""
    text = _normalize(feedback_text)
    matched_factory = [s for s in FACTORY_SIGNALS if s in text]
    matched_client = [s for s in CLIENT_SIGNALS if s in text]

    # Strong governance signals force 'factory'.
    strong_present = [s for s in STRONG_FACTORY_SIGNALS if s in text]

    factory_score = len(matched_factory)
    client_score = len(matched_client)

    if strong_present:
        target = "factory"
        reason = "Factory-Priorität: starker Governance-Signal erkannt (z. B. " + ", ".join(sorted(set(strong_present))) + ")."
    elif factory_score > client_score:
        target = "factory"
        reason = "Mehr Factory/Pipeline-Signale als Client-Signale erkannt."
    elif client_score > factory_score:
        target = "client"
        reason = "Mehr Client-Produkt-Signale als Factory/Pipeline-Signale erkannt."
    else:
        target = "factory" if factory_score > 0 else "client"
        reason = "Gleichgewicht der Signale; Standard ist Factory." if target == "factory" else "Gleichgewicht der Signale; Default ist Client."

    recommended_factory_files: list[str] = []
    recommended_factory_tests: list[str] = []
    if target == "factory":
        for sig in matched_factory:
            recommended_factory_files.extend(FACTORY_FILE_MAP.get(sig, []))
            recommended_factory_tests.extend(FACTORY_TEST_MAP.get(sig, []))
        # Deduplicate while preserving order.
        recommended_factory_files = list(dict.fromkeys(recommended_factory_files))
        recommended_factory_tests = list(dict.fromkeys(recommended_factory_tests))
        if not recommended_factory_files:
            recommended_factory_files = ["src/projects.py"]
        if not recommended_factory_tests:
            recommended_factory_tests = ["tests/test_project_separation_t9.py"]

    return {
        "target": target,
        "factory_score": factory_score,
        "client_score": client_score,
        "matched_signals": sorted(set(matched_factory + matched_client)),
        "reason": reason,
        "recommended_factory_files": recommended_factory_files,
        "recommended_factory_tests": recommended_factory_tests,
    }

