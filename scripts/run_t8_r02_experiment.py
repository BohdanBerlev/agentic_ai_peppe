"""Isolated R-02 Experiment Runner for Termin 8 (F-NEW-T8 vs. F-BASE-T7 on HP-V1 Q-BASE).

Usage (on Lars's machine with local Ollama qwen3.5:9b running):
    python scripts/run_t8_r02_experiment.py
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

# Enforce identical provider/model/settings to R-02-BASELINE-1 (Criterion C1)
os.environ.setdefault("LLM_PROVIDER", "ollama")
os.environ.setdefault("LLM_MODEL", "qwen3.5:9b")
os.environ.setdefault("LLM_TEMPERATURE", "0.0")
os.environ.setdefault("LLM_MAX_OUTPUT_TOKENS", "3072")

from scripts.r02_independent_acceptance import evaluate_r02_checkout  # noqa: E402
from src.agents.backend_agent import my_backend_agent  # noqa: E402
from src.app.settings import get_settings  # noqa: E402
from src.workflows.feature_pipeline import (  # noqa: E402
    EngineeringTask,
    collect_pipeline_warnings,
    record_human_decision,
    run_feature_pipeline,
)

ISSUE_R02_SPEC = """# R-02 – Referenzaufgabe JSON-Export-Hinweis (Isoliertes Experiment auf HP-V1 Q-BASE)

**Kunde:** HansePack Handelsgesellschaft (fiktiv) · **Projekt:** `client-02` · **Basis:** `Q-BASE` (`HP-V1`)

## Verbindliche Anforderung (Aufgabenblatt Termin 8, Abschnitt 3)
1. Ergänze im **JSON-Export** (`build_export_payload` / `export_quote_json` bzw. `/api/quote/export`) das Feld:
   - Schlüssel: `"calculation_note"`
   - Exakter Text: `"Net amounts; shipping shown separately."`
2. **Bisherige Werte, reguläre Anzeige/API und Fehlerbehandlung erhalten:**
   - `calculate_quote(...)` und der reguläre Berechnungs-Endpunkt `POST /api/quote` für die Oberfläche müssen weiterhin exakt das unveränderte `HP-V1`-Angebots-Dictionary **ohne** `calculation_note` zurückgeben (`POST /api/quote` darf also `quote` direkt statt `build_export_payload(quote)` zurückgeben).
   - Alle `HP-V1`-Referenzfälle `Q01`–`Q14` und alle Fehlerfälle `E01`–`E10` bleiben fachlich unverändert.
3. **Automatisierter Test:**
   - Ergänze bzw. aktualisiere die Tests in `test_quotation.py` und `test_api_webui.py`, sodass:
     - `calculation_note == "Net amounts; shipping shown separately."` im JSON-Export (`export_quote_json` und `/api/quote/export`) explizit geprüft wird,
     - `POST /api/quote` weiterhin exakt `calculate_quote(...)` entspricht,
     - `python -m pytest -q` mit Exit-Code `0` durchläuft.
"""


def _git_rev(repo_dir: Path, ref: str = "HEAD") -> str:
    res = subprocess.run(
        ["git", "-C", str(repo_dir), "rev-parse", ref],
        capture_output=True,
        text=True,
        check=True,
    )
    return res.stdout.strip()


def main() -> int:
    settings = get_settings()
    print("=" * 70)
    print("TERMIN 8 — ISOLIERTER EXPERIMENT-LAUF R-02 (F-NEW-T8 auf HP-V1 Q-BASE)")
    print("=" * 70)
    print(f"Provider : {settings.llm_provider}")
    print(f"Model    : {settings.llm_model} (temp={settings.llm_temperature}, max_tokens={settings.llm_max_output_tokens})")

    source_product_repo = REPO_ROOT / "client-02-quotation"
    if not source_product_repo.is_dir():
        print("FEHLER: Lokaler Checkout 'client-02-quotation' nicht gefunden!", file=sys.stderr)
        return 1

    f_new_commit = _git_rev(REPO_ROOT, "HEAD")
    tmp_parent = Path(tempfile.mkdtemp(prefix="r02_fnew_t8_"))
    isolated_checkout = tmp_parent / "client-02-quotation"

    try:
        subprocess.run(
            ["git", "clone", "-q", str(source_product_repo), str(isolated_checkout)],
            check=True,
        )
        subprocess.run(
            ["git", "-C", str(isolated_checkout), "checkout", "-q", "Q-BASE"],
            check=True,
        )
        q_base_commit = _git_rev(isolated_checkout, "HEAD")
        status_before = subprocess.run(
            ["git", "-C", str(isolated_checkout), "status", "--porcelain"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        assert status_before == "", f"Checkout nicht sauber: {status_before}"
        print(f"F-NEW-T8 Commit : {f_new_commit[:7]}")
        print(f"Q-BASE Commit   : {q_base_commit[:7]} (git status clean)")
        print(f"Isolierter Pfad : {isolated_checkout}")

        # Write task issue (untracked; git diff only records tracked product/test modifications)
        (isolated_checkout / "issue_r02.md").write_text(ISSUE_R02_SPEC, encoding="utf-8")

        task = EngineeringTask(
            task_id="R-02-FNEW-1",
            description=(
                "R-02 on HP-V1 Q-BASE: Add calculation_note 'Net amounts; shipping shown separately.' "
                "to JSON export only, keep POST /api/quote and calculate_quote unchanged under HP-V1, "
                "and add/update pytest checks so all tests pass."
            ),
            project_id="client-02",
            target_dir=str(isolated_checkout),
            input_files=["quotation.py", "app.py", "test_quotation.py", "test_api_webui.py"],
            test_targets=["test_quotation.py", "test_api_webui.py"],
            issue_file="issue_r02.md",
        )

        trace_summary = run_feature_pipeline(
            task,
            interactive=False,
            full_company_mode=True,
            backend_agent_fn=my_backend_agent,
            max_impl_retries=2,
            session_folder="session-08",
        )

        wf_id = trace_summary["workflow_id"]
        trace_path = REPO_ROOT / "evidence" / "session-08" / f"{wf_id}.jsonl"

        diff_proc = subprocess.run(
            ["git", "-C", str(isolated_checkout), "diff"],
            capture_output=True,
            text=True,
            check=True,
        )
        patch_path = REPO_ROOT / "evidence" / "session-08" / "r02-fnew-run1.patch"
        patch_path.parent.mkdir(parents=True, exist_ok=True)
        patch_path.write_text(diff_proc.stdout, encoding="utf-8")

        ind_report = evaluate_r02_checkout(isolated_checkout)
        ind_path = REPO_ROOT / "evidence" / "session-08" / "r02-fnew-independent-check.json"
        ind_path.write_text(json.dumps(ind_report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

        manifest = {
            "experiment_id": "R-02-FNEW-1",
            "session": "session-08",
            "f_new_tag": "F-NEW-T8",
            "f_new_commit": f_new_commit,
            "q_base_tag": "Q-BASE",
            "q_base_commit": q_base_commit,
            "isolated_git_status_before": "clean",
            "merged_into_customer_candidate": False,
            "provider": settings.llm_provider,
            "model": settings.llm_model,
            "settings": {
                "temperature": settings.llm_temperature,
                "num_ctx": 8192,
                "max_output_tokens": settings.llm_max_output_tokens,
                "max_impl_retries": 2,
                "full_company_mode": True,
            },
            "intervention": "F-NEW-T8: Single intervention - Authorized Multi-File Editing in backend_agent",
            "workflow_id": wf_id,
            "run_id": trace_summary["run_id"],
            "trace_file": f"evidence/session-08/{wf_id}.jsonl",
            "patch_file": "evidence/session-08/r02-fnew-run1.patch",
            "independent_check_file": "evidence/session-08/r02-fnew-independent-check.json",
            "status": trace_summary["status"],
            "calls": trace_summary["calls"],
            "duration_seconds": trace_summary["duration_seconds"],
            "estimated_cost_credits": trace_summary["estimated_cost_credits"],
            "independent_acceptance": ind_report,
        }
        manifest_path = REPO_ROOT / "evidence" / "session-08" / "r02-fnew-manifest.json"
        manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

        print("\n" + "=" * 70)
        print("ERGEBNIS R-02-FNEW-1 (vor menschlicher Gate-Bewertung)")
        print("=" * 70)
        print(f"Workflow-ID          : {wf_id}")
        print(f"Calls / Dauer / Cost : {trace_summary['calls']} Calls / {trace_summary['duration_seconds']}s / {trace_summary['estimated_cost_credits']} Cr.")
        print(f"Unabhaengiger Check  : {ind_report['passed_criteria_count']}/4 Kriterien bestanden (all_passed={ind_report['all_passed']})")
        print(f"Patch gespeichert in : {patch_path.relative_to(REPO_ROOT)}")

        if sys.stdin.isatty():
            review_timer = time.perf_counter()
            warnings = collect_pipeline_warnings(trace_summary.get("result_state") or {})
            print("\n--- LIVE GEMESSENER HUMAN REVIEW (Stoppuhr laeuft) ---")
            if warnings:
                print("Erkannte Vorstufen-/Audit-Warnungen im Trace:")
                for i, w in enumerate(warnings, 1):
                    print(f"  [{i}] {w}")
            reviewer = input("Reviewer-Name (Enter fuer 'Lars Boos'): ").strip() or "Lars Boos"
            default_dec = "approved" if ind_report["all_passed"] else "changes_requested"
            dec_in = input(f"Entscheidung [approved/changes_requested] (Enter fuer '{default_dec}'): ").strip() or default_dec
            reviewed_w: list[str] = []
            if dec_in == "approved" and (warnings or trace_summary["status"] in ("invalid_output", "escalated")):
                reason = input(
                    "Pflichtbegruendung zu den obigen Warnungen (warum ist Freigabe fachlich sicher?): "
                ).strip() or "Vorstufen-Warnung geprueft; Produkt-Patch und alle 4 R-02-Kriterien deterministisch bestanden."
                reviewed_w = [f"{w} -> Geprueft durch {reviewer}: {reason}" for w in (warnings or ["pipeline_status"])]
            note = input("Kurze Review-Notiz: ").strip() or (
                f"Isolierter R-02-FNEW-1 Versuch geprueft ({ind_report['passed_criteria_count']}/4 Kriterien bestanden)."
            )
            measured_sec = round(time.perf_counter() - review_timer, 2)
            record_human_decision(
                str(trace_path),
                reviewer_name=reviewer,
                decision=dec_in,  # type: ignore[arg-type]
                note=note,
                review_seconds=measured_sec,
                review_time_source="measured",
                reviewed_warnings=reviewed_w,
                product_commit=f"patch:{patch_path.name}",
                test_status=f"independent_r02={ind_report['passed_criteria_count']}/4",
            )
            manifest["human_review_seconds_measured"] = measured_sec
            manifest["human_decision"] = dec_in
            manifest["reviewed_by"] = reviewer
            manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            print(f"Human-Review-Event gespeichert (gemessene Zeit: {measured_sec}s).")

        return 0
    finally:
        shutil.rmtree(tmp_parent, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
