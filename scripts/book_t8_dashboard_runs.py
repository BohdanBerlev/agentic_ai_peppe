"""Bucht alle noch nicht gebuchten Läufe aus evidence/session-08 in costs/usage.csv.

Nutzt src/observability/cost_ledger.py (ohne Orchestrator-Summenzeile). Nach jedem neuen Lauf ausführen.
Die Pipeline bucht neue Läufe inzwischen selbst; das Skript ist für Nachträge.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.observability.cost_ledger import book_workflows, budget_status  # noqa: E402

POST_RELEASE_CR02 = {"e6c4c03e-bdcb-4275-8f4f-592dfe942e2b", "9789622a-00ac-49d8-b856-44484e9e2bab"}


def label(wc):
    if wc.workflow_id in POST_RELEASE_CR02:
        return "CR-02", ("CR-02-Nachlauf nach Release HP-V2-v1.0, nicht ausgeliefert "
                         "(kein Produkt-Commit, Tag unverändert 622413e)")
    if wc.task_id.startswith(("CR-", "HP-")):
        return wc.task_id, f"Kundenlauf {wc.task_id}"
    return "FACTORY-DEV", f"Factory-Werkzeug T8 ({wc.task_id}), nicht Kundenprodukt"


if __name__ == "__main__":
    booked = book_workflows(sorted((ROOT / "evidence" / "session-08").glob("*.jsonl")), label=label)
    print(f"gebucht: {len(booked)} Läufe, {sum(b.credits for b in booked):.4f} Credits")
    print(budget_status("2026-11-30").message())
