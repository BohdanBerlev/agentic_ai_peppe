"""Bucht alle noch nicht gebuchten Läufe aus evidence/session-08 (Traces) in costs/usage.csv.

Idempotent: bereits gebuchte workflow_ids werden übersprungen. Nach jedem neuen Lauf ausführen.
"""
import csv
import glob
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
USAGE = ROOT / "costs" / "usage.csv"

runs = {}
for path in sorted(glob.glob(str(ROOT / "evidence" / "session-08" / "*.jsonl"))):
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            try:
                ev = json.loads(line)
            except json.JSONDecodeError:
                continue
            task = str(ev.get("task_id", ""))
            if not ev.get("workflow_id") or task.startswith("R-02"):
                continue
            wf = ev["workflow_id"]
            r = runs.setdefault(wf, {"task": task, "provider": ev.get("provider"), "models": set(),
                                     "credits": 0.0, "calls": 0, "seconds": 0.0,
                                     "first": ev["logged_at"], "statuses": set()})
            if ev.get("model"):
                r["models"].add(ev["model"])
            r["credits"] += ev.get("estimated_cost_credits") or 0
            r["calls"] += ev.get("calls") or 0
            r["seconds"] += ev.get("duration_seconds") or 0
            r["statuses"].add(str(ev.get("status")))
            r["first"] = min(r["first"], ev["logged_at"])

existing = USAGE.read_text(encoding="utf-8")
new_rows = []
for wf, r in sorted(runs.items(), key=lambda kv: kv[1]["first"]):
    if wf in existing:
        continue
    status = "error" if "error" in r["statuses"] else "success"
    activity = "agent_failure" if status == "error" else "agent_execution"
    if r["task"] == "CR-02":
        task_id = "CR-02"
        label = ("CR-02-Nachlauf nach Release HP-V2-v1.0, nicht ausgeliefert "
                 "(kein Produkt-Commit, Tag unverändert 622413e)")
    else:
        task_id = "FACTORY-DEV"
        label = f"Factory-Werkzeug T8 ({r['task']}), nicht Kundenprodukt"
    notes = (f"model={'+'.join(sorted(r['models']))}; provider={r['provider']}; workflow_id={wf}; "
             f"status={status}; calls={r['calls']}; {r['seconds']:.2f}s; "
             f"{label}; Kosten aus Trace estimated_cost_credits")
    new_rows.append([r["first"][:10], task_id, "agent", "feature_pipeline_workflow", activity,
                     1, "run", f"{r['credits']:.4f}", notes])

with open(USAGE, "a", newline="", encoding="utf-8") as fh:
    if not existing.endswith("\n"):
        fh.write("\n")
    csv.writer(fh, lineterminator="\n").writerows(new_rows)

total = sum(float(x[7]) for x in new_rows)
print(f"gebucht: {len(new_rows)} Läufe, {total:.4f} Credits")
