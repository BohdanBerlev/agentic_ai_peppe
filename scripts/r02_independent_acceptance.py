"""Independent, invariant R-02 acceptance & regression checker (Termin 8, Criterion C1/C2).

Evaluates ANY isolated checkout of `client-02-quotation` (both F-BASE-T7 baseline patch
and F-NEW-T8 experiment output) against the exact same binding R-02 criteria on HP-V1 Q-BASE:
  1. C1_EXPORT_NOTE: JSON export (`export_quote_json` & `POST /api/quote/export`) contains
     `"calculation_note": "Net amounts; shipping shown separately."` and exact HP-V1 values for Q01-Q14.
  2. C2_DISPLAY_API_PRESERVED: Regular quote calculation (`calculate_quote`) and UI API
     (`POST /api/quote`, `GET /`) remain unchanged under HP-V1 (`calculation_note` not leaked into `/api/quote`).
  3. C3_ERROR_HANDLING_PRESERVED: All invalid inputs E01-E10 are rejected (`QuotationError` & HTTP 400).
  4. C4_AGENT_TEST_AND_PYTEST_GREEN: Product test suite includes an explicit check for
     `"Net amounts; shipping shown separately."` and `python -m pytest -q` exits with code 0.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
EXPECTED_NOTE = "Net amounts; shipping shown separately."
FIXTURES_FILE = REPO_ROOT / "task sheets" / "session-06-08" / "HansePack_Referenzfaelle.json"


def evaluate_r02_checkout(checkout_dir: str | Path) -> dict[str, Any]:
    root = Path(checkout_dir).resolve()
    ref_data = json.loads(FIXTURES_FILE.read_text(encoding="utf-8"))

    # Run isolated subprocess check against the checkout so module imports never pollute host process
    probe_code = """
import json, sys
from pathlib import Path
from fastapi.testclient import TestClient

root = Path(sys.argv[1]).resolve()
ref_path = Path(sys.argv[2]).resolve()
expected_note = sys.argv[3]
sys.path.insert(0, str(root))

import quotation
import app as app_mod

ref = json.loads(ref_path.read_text(encoding="utf-8"))
client = TestClient(app_mod.app)

c1_errors = []
c2_errors = []
c3_errors = []

r_ui = client.get("/")
if r_ui.status_code != 200 or "Nettobeträge – Lehrprojekt, kein verbindliches Angebot" not in r_ui.text:
    c2_errors.append("GET / missing mandatory net notice or HTTP 200")

for case in ref["valid_cases"]:
    cid = case["id"]
    items = case["input"]["items"]
    exp = case["expected"]["HP-V1"]

    direct = quotation.calculate_quote(items, rule_version="HP-V1")
    if "calculation_note" in direct:
        c2_errors.append(f"{cid}: calculate_quote() unexpectedly contains calculation_note")
    for k in ("goods_net_cents", "shipping_cents", "total_cents", "currency", "rule_version"):
        if direct.get(k) != exp[k]:
            c2_errors.append(f"{cid}: calculate_quote {k}={direct.get(k)!r} != {exp[k]!r}")

    exp_json = json.loads(quotation.export_quote_json(direct))
    if exp_json.get("calculation_note") != expected_note:
        c1_errors.append(f"{cid}: export_quote_json missing/wrong calculation_note: {exp_json.get('calculation_note')!r}")
    for k in ("goods_net_cents", "shipping_cents", "total_cents", "currency", "rule_version"):
        if exp_json.get(k) != exp[k]:
            c1_errors.append(f"{cid}: export_quote_json {k}={exp_json.get(k)!r} != {exp[k]!r}")

    r_q = client.post("/api/quote", json={"items": items, "rule_version": "HP-V1"})
    if r_q.status_code != 200:
        c2_errors.append(f"{cid}: POST /api/quote returned {r_q.status_code}")
    else:
        q_body = r_q.json()
        if q_body != direct:
            c2_errors.append(f"{cid}: POST /api/quote differs from calculate_quote (extra keys: {set(q_body) - set(direct)})")

    r_e = client.post("/api/quote/export", json={"items": items, "rule_version": "HP-V1"})
    if r_e.status_code != 200:
        c1_errors.append(f"{cid}: POST /api/quote/export returned {r_e.status_code}")
    else:
        e_body = json.loads(r_e.text)
        if e_body.get("calculation_note") != expected_note:
            c1_errors.append(f"{cid}: POST /api/quote/export missing/wrong calculation_note")

for icase in ref["invalid_cases"]:
    iid = icase["id"]
    items = icase["input"]["items"]
    try:
        quotation.calculate_quote(items, rule_version="HP-V1")
        c3_errors.append(f"{iid}: calculate_quote did not raise QuotationError")
    except quotation.QuotationError as exc:
        if exc.reason != icase["expected_reason"]:
            c3_errors.append(f"{iid}: reason {exc.reason!r} != {icase['expected_reason']!r}")
    r_iq = client.post("/api/quote", json={"items": items, "rule_version": "HP-V1"})
    if r_iq.status_code != 400:
        c3_errors.append(f"{iid}: POST /api/quote returned {r_iq.status_code} instead of 400")

print(json.dumps({"c1_errors": c1_errors, "c2_errors": c2_errors, "c3_errors": c3_errors}))
"""
    probe = subprocess.run(
        [sys.executable, "-c", probe_code, str(root), str(FIXTURES_FILE), EXPECTED_NOTE],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    if probe.returncode != 0:
        probe_res = {
            "c1_errors": [f"Probe crashed: {probe.stderr.strip()[:400]}"],
            "c2_errors": [f"Probe crashed: {probe.stderr.strip()[:400]}"],
            "c3_errors": [f"Probe crashed: {probe.stderr.strip()[:400]}"],
        }
    else:
        probe_res = json.loads(probe.stdout.strip().splitlines()[-1])

    # Check C4: test file explicitly asserts EXPECTED_NOTE AND product pytest passes
    test_sources = ""
    for tf in ("test_quotation.py", "test_api_webui.py"):
        p = root / tf
        if p.is_file():
            test_sources += "\n" + p.read_text(encoding="utf-8", errors="replace")

    has_note_test = ("calculation_note" in test_sources) and (EXPECTED_NOTE in test_sources)
    pytest_run = subprocess.run(
        [sys.executable, "-m", "pytest", "-q"],
        cwd=str(root),
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    c4_errors: list[str] = []
    if not has_note_test:
        c4_errors.append("Product test files do not contain an assertion for calculation_note and expected text.")
    if pytest_run.returncode != 0:
        summary_line = (pytest_run.stdout.strip().splitlines() or ["pytest failed"])[-1]
        c4_errors.append(f"Product pytest exited with code {pytest_run.returncode}: {summary_line}")

    criteria = {
        "C1_EXPORT_NOTE": {"passed": len(probe_res["c1_errors"]) == 0, "errors": probe_res["c1_errors"][:5]},
        "C2_DISPLAY_API_PRESERVED": {"passed": len(probe_res["c2_errors"]) == 0, "errors": probe_res["c2_errors"][:5]},
        "C3_ERROR_HANDLING_PRESERVED": {"passed": len(probe_res["c3_errors"]) == 0, "errors": probe_res["c3_errors"][:5]},
        "C4_AGENT_TEST_AND_PYTEST_GREEN": {
            "passed": len(c4_errors) == 0,
            "has_calculation_note_test": has_note_test,
            "pytest_exit_code": pytest_run.returncode,
            "pytest_summary": (pytest_run.stdout.strip().splitlines() or [""])[-1],
            "errors": c4_errors,
        },
    }
    all_passed = all(c["passed"] for c in criteria.values())
    return {
        "all_passed": all_passed,
        "passed_criteria_count": sum(1 for c in criteria.values() if c["passed"]),
        "total_criteria_count": 4,
        "criteria": criteria,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("checkout_dir", help="Path to isolated client-02-quotation checkout")
    parser.add_argument("--out", default=None, help="Optional JSON output file path")
    args = parser.parse_args()

    report = evaluate_r02_checkout(args.checkout_dir)
    rendered = json.dumps(report, indent=2, ensure_ascii=False)
    print(rendered)
    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(rendered + "\n", encoding="utf-8")
    sys.exit(0 if report["all_passed"] else 1)
