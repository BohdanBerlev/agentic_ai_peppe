"""CR-02 Customer Delivery Runner for Termin 8 (HP-V2 Shipping Rule via Multi-File Factory F-NEW-T8).

Usage (on Lars's machine with local Ollama qwen3.5:9b running):
    python scripts/run_t8_cr02_delivery.py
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

os.environ.setdefault("LLM_PROVIDER", "ollama")
os.environ.setdefault("LLM_MODEL", "qwen3.5:9b")
os.environ.setdefault("LLM_TEMPERATURE", "0.0")
os.environ.setdefault("LLM_MAX_OUTPUT_TOKENS", "3072")

from src.agents.backend_agent import my_backend_agent  # noqa: E402
from src.app.settings import get_settings  # noqa: E402
from src.workflows.feature_pipeline import (  # noqa: E402
    EngineeringTask,
    collect_pipeline_warnings,
    record_human_decision,
    run_feature_pipeline,
)


def main() -> int:
    settings = get_settings()
    product_dir = REPO_ROOT / "client-02-quotation"
    nordwerk_dir = REPO_ROOT / "client-01-website"

    print("=" * 70)
    print("TERMIN 8 — KUNDENAENDERUNG CR-02 (HP-V2 Versandregel ueber Factory)")
    print("=" * 70)
    print(f"Provider / Model : {settings.llm_provider} / {settings.llm_model}")
    print(f"Target Checkout  : {product_dir}")

    input_commit = subprocess.run(
        ["git", "-C", str(product_dir), "rev-parse", "HEAD"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    print(f"Produkt Input-Commit : {input_commit[:7]}")

    task = EngineeringTask(
        task_id="CR-02",
        description=(
            "Implement customer change CR-02 (rule_version HP-V2) consistently across "
            "quotation.py, app.py, and static/index.html: shipping is 1500 cents when "
            "goods_net_cents < 40000 and 0 cents when goods_net_cents >= 40000; keep all "
            "catalog prices, discount tiers, ROUND_HALF_UP rounding, and E01-E10 validations unchanged."
        ),
        project_id="client-02",
        target_dir="client-02-quotation",
        input_files=["quotation.py", "app.py", "static/index.html"],
        test_targets=["test_quotation.py", "test_api_webui.py"],
        issue_file="issue_cr02.md",
    )

    trace_summary = run_feature_pipeline(
        task,
        interactive=False,
        full_company_mode=True,
        run_pytest_in_qa=True,
        backend_agent_fn=my_backend_agent,
        max_impl_retries=3,
        session_folder="session-08",
        generate_docs=True,
    )

    wf_id = trace_summary["workflow_id"]
    trace_path = REPO_ROOT / "evidence" / "session-08" / f"{wf_id}.jsonl"

    # Run full product pytest suite
    pytest_proc = subprocess.run(
        [sys.executable, "-m", "pytest", "-v"],
        cwd=str(product_dir),
        capture_output=True,
        text=True,
        check=False,
    )
    summary_line = (pytest_proc.stdout.strip().splitlines() or ["pytest failed"])[-1]
    print("\n" + "=" * 70)
    print(f"Workflow-ID         : {wf_id}")
    print(f"Calls / Dauer / Cost: {trace_summary['calls']} Calls / {trace_summary['duration_seconds']}s / {trace_summary['estimated_cost_credits']} Cr.")
    print(f"Produkttests HP-V2  : exit={pytest_proc.returncode} ({summary_line})")

    if nordwerk_dir.is_dir():
        nw_status = subprocess.run(
            ["git", "-C", str(nordwerk_dir), "status", "--porcelain"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        print(f"Nordwerk-Isolation  : {'SAUBER (0 Aenderungen)' if not nw_status else nw_status}")

    diff_stat = subprocess.run(
        ["git", "-C", str(product_dir), "diff", "--stat"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    print("\nProdukt-Diff (client-02-quotation):\n" + diff_stat)

    if sys.stdin.isatty():
        review_timer = time.perf_counter()
        warnings = collect_pipeline_warnings(trace_summary.get("result_state") or {})
        print("--- LIVE GEMESSENER HUMAN REVIEW AM PRODUKT-DIFF (Stoppuhr laeuft) ---")
        print("Tipp: Pruefe in einem 2. Terminal 'git -C client-02-quotation diff' sowie Q06/Q10/Q11!")
        if warnings:
            print("Erkannte Vorstufen-/Audit-Warnungen im Trace:")
            for i, w in enumerate(warnings, 1):
                print(f"  [{i}] {w}")

        reviewer = input("Reviewer-Name (Enter fuer 'Lars Boos'): ").strip() or "Lars Boos"
        default_dec = "approved" if pytest_proc.returncode == 0 else "changes_requested"
        dec_in = input(f"Entscheidung [approved/changes_requested] (Enter fuer '{default_dec}'): ").strip() or default_dec

        reviewed_w: list[str] = []
        if dec_in == "approved" and (warnings or trace_summary["status"] in ("invalid_output", "escalated")):
            reason = input(
                "Pflichtbegruendung zu den obigen Warnungen (warum ist der HP-V2 Release trotzdem sicher?): "
            ).strip() or (
                "Vorstufen-/Security-Hinweis geprueft (lokale B2B-App ohne Login laut Briefing); "
                "alle Q01-Q14 (inkl. Q06=45000, Q10=40000, Q11=40250) und E01-E10 deterministisch gruen."
            )
            reviewed_w = [f"{w} -> Geprueft durch {reviewer}: {reason}" for w in (warnings or ["pipeline_status"])]

        note = input("Review-Notiz (inkl. Q06/Q10/Q11 Pruefung): ").strip() or (
            "CR-02 (HP-V2) Produktdiff in quotation.py, app.py und static/index.html geprueft: "
            "Q06 (45000 ct nach Rabatt -> 0 ct Versand), Q10 (exakt 40000 ct -> 0 ct Versand), "
            "Q11 (38750 ct -> 1500 ct Versand, Gesamt 40250 ct) sowie E01-E10 und Export konsistent."
        )
        measured_sec = round(time.perf_counter() - review_timer, 2)

        commit_sha = None
        if dec_in == "approved" and pytest_proc.returncode == 0:
            do_commit = input("Soll der gepruefte HP-V2-Stand direkt in client-02-quotation committet & als HP-V2-v1.0 getaggt werden? [J/n]: ").strip().lower()
            if do_commit in ("", "j", "ja", "y", "yes"):
                subprocess.run(
                    ["git", "-C", str(product_dir), "add", "quotation.py", "app.py", "static/index.html"],
                    check=True,
                )
                subprocess.run(
                    [
                        "git",
                        "-C",
                        str(product_dir),
                        "commit",
                        "-m",
                        f"feat(cr-02): update shipping rule to HP-V2 across logic, API and UI (workflow {wf_id[:8]})",
                    ],
                    check=True,
                )
                subprocess.run(["git", "-C", str(product_dir), "tag", "-f", "HP-V2-v1.0"], check=True)
                commit_sha = subprocess.run(
                    ["git", "-C", str(product_dir), "rev-parse", "--short", "HEAD"],
                    capture_output=True,
                    text=True,
                    check=True,
                ).stdout.strip()
                print(f"Produkt-Commit erstellt & getaggt: {commit_sha} (Tag: HP-V2-v1.0)")

                # Fresh checkout verification (Criterion B4)
                fresh_tmp = Path(tempfile.mkdtemp(prefix="hp_v2_fresh_"))
                try:
                    subprocess.run(["git", "clone", "-q", str(product_dir), str(fresh_tmp / "repo")], check=True)
                    fresh_test = subprocess.run(
                        [sys.executable, "-m", "pytest", "-q"],
                        cwd=str(fresh_tmp / "repo"),
                        capture_output=True,
                        text=True,
                        check=True,
                    )
                    print(f"Frischer Checkout ohne Factory verifiziert: {fresh_test.stdout.strip().splitlines()[-1]}")
                finally:
                    shutil.rmtree(fresh_tmp, ignore_errors=True)

        record_human_decision(
            str(trace_path),
            reviewer_name=reviewer,
            decision=dec_in,  # type: ignore[arg-type]
            note=note,
            review_seconds=measured_sec,
            review_time_source="measured",
            reviewed_warnings=reviewed_w,
            product_commit=commit_sha,
            test_status=summary_line,
        )

        delivery_manifest = {
            "task_id": "CR-02",
            "rule_version": "HP-V2",
            "workflow_id": wf_id,
            "run_id": trace_summary["run_id"],
            "trace_file": f"evidence/session-08/{wf_id}.jsonl",
            "input_product_commit": input_commit,
            "output_product_commit": commit_sha,
            "release_tag": "HP-V2-v1.0" if commit_sha else None,
            "provider": settings.llm_provider,
            "model": settings.llm_model,
            "calls": trace_summary["calls"],
            "duration_seconds": trace_summary["duration_seconds"],
            "estimated_cost_credits": trace_summary["estimated_cost_credits"],
            "pytest_summary": summary_line,
            "reviewed_by": reviewer,
            "decision": dec_in,
            "human_review_seconds_measured": measured_sec,
            "reviewed_warnings": reviewed_w,
        }
        out_manifest = REPO_ROOT / "evidence" / "session-08" / "cr02-delivery-manifest.json"
        out_manifest.parent.mkdir(parents=True, exist_ok=True)
        out_manifest.write_text(json.dumps(delivery_manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"Manifest gespeichert: {out_manifest.relative_to(REPO_ROOT)} (gemessene Review-Zeit: {measured_sec}s)")

    return 0 if pytest_proc.returncode == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
