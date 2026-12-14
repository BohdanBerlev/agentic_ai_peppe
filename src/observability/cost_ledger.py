"""Idempotente Kostenbuchung aus Trace-Dateien und Abgleich mit dem Plan.

Die Orchestrator-Summenzeile (``agent == "feature_pipeline_workflow"`` oder
``record_type == "workflow_summary"``) wird nie mitgezaehlt: sie enthaelt
bereits die Summe der Agentenzeilen.
"""
from __future__ import annotations

import csv
import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Callable, Iterable

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
USAGE_CSV = REPO_ROOT / "costs" / "usage.csv"
BUDGET_YAML = REPO_ROOT / "costs" / "budget.yaml"
SUMMARY_AGENTS = {"feature_pipeline_workflow"}
LEDGER_MARKER = "Kosten aus Trace estimated_cost_credits (ohne Summenzeile)"


@dataclass
class WorkflowCost:
    workflow_id: str
    task_id: str
    provider: str | None
    models: list[str]
    credits: float
    calls: int
    seconds: float
    first_logged_at: str
    status: str  # "error" wenn irgendeine Zeile status == "error", sonst "success"
    project_id: str = ""


@dataclass
class BudgetStatus:
    session: str | None
    session_plan: float | None
    session_actual: float | None
    total_plan: float
    total_actual: float
    deviation: float
    deviation_percent: float
    over_budget: bool

    def as_dict(self) -> dict:
        return asdict(self)

    def message(self) -> str:
        base = (
            f"Plan {self.total_plan:.2f} Cr., Ist {self.total_actual:.2f} Cr., "
            f"Abweichung {self.deviation:+.2f} Cr. ({self.deviation_percent:+.1f} %) – "
            f"{'über Plan' if self.over_budget else 'im Plan'}"
        )
        if self.session:
            prefix = (
                f"{self.session}: Plan {self.session_plan:.2f} / "
                f"Ist {self.session_actual:.2f} Cr.; gesamt "
            )
            return prefix + base
        return base


def _iter_trace_rows(paths: Iterable[Path]) -> Iterable[dict]:
    for path in paths:
        p = Path(path)
        if not p.is_file():
            continue
        for line in p.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(row, dict):
                yield row


def aggregate_traces(paths: Iterable[Path]) -> dict[str, WorkflowCost]:
    acc: dict[str, dict] = {}
    for row in _iter_trace_rows(paths):
        workflow_id = row.get("workflow_id")
        if not workflow_id:
            continue
        # Summenzeilen zählen nie zu Credits/Calls/Laufzeit (sonst Doppelzählung),
        # legen den Lauf aber an, damit abgebrochene Läufe mit 0 Credits sichtbar bleiben.
        is_summary = row.get("agent") in SUMMARY_AGENTS or row.get("record_type") == "workflow_summary"

        entry = acc.setdefault(
            workflow_id,
            {
                "task_id": row.get("task_id", ""),
                "provider": row.get("provider"),
                "models": set(),
                "credits": 0.0,
                "calls": 0,
                "seconds": 0.0,
                "logged": [],
                "status": "success",
                "project_id": row.get("project_id") or "",
            },
        )
        if not entry.get("project_id"):
            entry["project_id"] = row.get("project_id") or ""
        if not is_summary:
            entry["credits"] += float(row.get("estimated_cost_credits") or 0.0)
            entry["calls"] += int(row.get("calls") or 0)
            entry["seconds"] += float(row.get("duration_seconds") or 0.0)
        model = row.get("model")
        if model:
            entry["models"].add(model)
        logged_at = row.get("logged_at")
        if logged_at:
            entry["logged"].append(logged_at)
        if row.get("status") == "error":
            entry["status"] = "error"

    result: dict[str, WorkflowCost] = {}
    for workflow_id, e in acc.items():
        result[workflow_id] = WorkflowCost(
            workflow_id=workflow_id,
            task_id=e["task_id"],
            provider=e["provider"],
            models=sorted(e["models"]),
            credits=e["credits"],
            calls=e["calls"],
            seconds=e["seconds"],
            first_logged_at=min(e["logged"]) if e["logged"] else "",
            status=e["status"],
            project_id=e["project_id"],
        )
    return result


def _default_label(wc: WorkflowCost) -> tuple[str, str]:
    if wc.task_id.startswith(("CR-", "HP-")):
        return wc.task_id, f"Kundenlauf {wc.task_id}"
    if wc.task_id.startswith("HF-") or wc.project_id == "client-03":
        task_col = wc.task_id if wc.task_id.startswith("HF-") else "HF-T9"
        return task_col, f"Kundenlauf client-03 HarborFlow ({wc.task_id})"
    return "FACTORY-DEV", f"Factory-Werkzeug ({wc.task_id}), nicht Kundenprodukt"


def book_workflows(
    paths: Iterable[Path],
    usage_csv: Path = USAGE_CSV,
    label: Callable[[WorkflowCost], tuple[str, str]] | None = None,
    skip_task_prefixes: tuple[str, ...] = ("R-02",),
) -> list[WorkflowCost]:
    label = label or _default_label
    usage_csv = Path(usage_csv)
    existing_text = usage_csv.read_text(encoding="utf-8") if usage_csv.is_file() else ""

    newly: list[WorkflowCost] = []
    for wc in aggregate_traces(paths).values():
        if wc.workflow_id in existing_text:
            continue
        if any(wc.task_id.startswith(prefix) for prefix in skip_task_prefixes):
            continue
        newly.append(wc)

    if not newly:
        return []

    newly.sort(key=lambda w: w.first_logged_at)
    needs_newline = bool(existing_text) and not existing_text.endswith("\n")
    with usage_csv.open("a", encoding="utf-8", newline="") as fh:
        if needs_newline:
            fh.write("\n")
        writer = csv.writer(fh, lineterminator="\n")
        for wc in newly:
            task_col, beschreibung = label(wc)
            notes = (
                f"model={'+'.join(wc.models)}; provider={wc.provider}; "
                f"workflow_id={wc.workflow_id}; status={wc.status}; "
                f"calls={wc.calls}; {wc.seconds:.2f}s; {beschreibung}; {LEDGER_MARKER}"
            )
            writer.writerow(
                [
                    wc.first_logged_at[:10],
                    task_col,
                    "agent",
                    "feature_pipeline_workflow",
                    "agent_failure" if wc.status == "error" else "agent_execution",
                    1,
                    "run",
                    f"{wc.credits:.4f}",
                    notes,
                ]
            )
    return newly


def load_budget(path: Path = BUDGET_YAML) -> dict:
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def _rows(usage_csv: Path) -> list[dict]:
    usage_csv = Path(usage_csv)
    if not usage_csv.is_file():
        return []
    with usage_csv.open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def budget_status(
    on_date: str,
    usage_csv: Path = USAGE_CSV,
    budget_path: Path = BUDGET_YAML,
) -> BudgetStatus:
    budget = load_budget(budget_path)
    sessions = budget.get("sessions", {}) or {}
    total_plan = round(sum(float(s["plan_credits"]) for s in sessions.values()), 2)

    rows = _rows(usage_csv)
    if sessions:
        min_from = min(s["from"] for s in sessions.values())
        max_to = max(s["to"] for s in sessions.values())
        total_actual = sum(
            float(r["credits"])
            for r in rows
            if r.get("date") and min_from <= r["date"] <= max_to
        )
    else:
        total_actual = 0.0

    session = None
    session_plan = None
    session_actual = None
    for name, s in sessions.items():
        if s["from"] <= on_date <= s["to"]:
            session = name
            session_plan = float(s["plan_credits"])
            session_actual = sum(
                float(r["credits"])
                for r in rows
                if r.get("date") and s["from"] <= r["date"] <= s["to"]
            )
            break

    deviation = total_actual - total_plan
    deviation_percent = round(deviation / total_plan * 100, 1) if total_plan else 0.0

    return BudgetStatus(
        session=session,
        session_plan=session_plan,
        session_actual=session_actual,
        total_plan=total_plan,
        total_actual=total_actual,
        deviation=deviation,
        deviation_percent=deviation_percent,
        over_budget=total_actual > total_plan,
    )
