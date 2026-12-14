# Termin 9 – Checkliste HarborFlow (Kunde 03)

Grundlage: `task sheets/session-09/01_STUDENTS/` (Aufgabenblatt, Bewertungsraster, Briefing, API_CONTRACT, DATA_DICTIONARY) und Feedback T8 (`docs/Review/Feedback_Session_08_Team_3.md`).
Tagesziel erreicht nur mit **≥ 70/100, A ≥ 28, C ≥ 10 und allen vier Lernzielen**.

## Vorab (Lehren aus Feedback T8)
- [ ] **Kein Gemini / keine Cloud.** Nur Ollama lokal oder HAW-ICC über die vorhandene Provider-Abstraktion (Briefing §7, Feedback Punkt 1).
- [ ] **Keine neuen Agenten, kein Dashboard-Ausbau** – bringt keine Punkte (Briefing §6).
- [ ] Ein Experiment = eine Änderung (Feedback Punkt 2).
- [ ] Kosten pro akzeptiertem Kunden-Task messen (Feedback Punkt 3).

## 10:00–10:20 Kundenanfrage klären (D1)
- [ ] Briefing, API_CONTRACT, DATA_DICTIONARY gelesen.
- [ ] Kunden-Issue mit **max. 5** fachlichen Klärungsfragen + ausdrücklichen Annahmen (keine eigenen Regeln erfinden).
- [ ] Neues Repo `client-03-harborflow` angelegt (eigenes GitHub-Repo, B6).
- [ ] Nordwerk und HansePack unverändert: Freeze-Commits notieren (HansePack: Tag `HP-V2-v1.0` = `622413e`), beide Tests laufen separat.

## 10:20–11:00 Vertical Slice planen (A1, A3)
- [ ] Kurzer ADR: Kunde 03 über **Projektkonfiguration** der bestehenden Factory – neuer Eintrag `client-03` in `src/projects.py` (`PROJECTS`), keine kopierte Factory.
- [ ] ADR nennt: CSV → Auftragsbestand, JSONL → Ereignisbestand, Eindeutigkeit `(customer_id, order_id)` bzw. `(customer_id, event_id)`, Sortierung nach `(event_time, event_id)`, Statusabfrage.
- [ ] Startcommit, Tests und Rollenfreigaben (wer reviewt?) festgelegt.
- [ ] Scope-Guard: Test, dass ein Lauf für `client-03` nicht in `client-01`/`client-02` schreiben kann (negative Probe, A3).

## 11:00–12:20 Echter Kunden-Task durch die Factory (A2, L9.1)
- [ ] Echter LLM-Lauf (Ollama/ICC) mit **mind. zwei** zusammenarbeitenden Fähigkeiten, z. B. Requirements → Backend → QA.
- [ ] Agent erzeugt substanziellen Produktcode/Patch im Produkt-Repo; Run-ID, Trace, Diff gesichert.
- [ ] Menschlicher Eingriff dokumentiert (wer, was geändert/abgelehnt).
- [ ] Mind. 1 Auftrag (`POST /api/v1/import/orders`) und 1 Ereignis (`POST /api/v1/import/events`) importiert, Status per `GET /api/v1/orders?customer_id=…` abgerufen (B1, B2).
- [ ] Mock-Tests ersetzen keinen Modellaufruf.

## 12:50–13:55 Fachlicher Kern HF-V1 (B3–B5, A4)
- [ ] Status = Ereignis mit größtem `(event_time, event_id)`, nicht Importreihenfolge; ohne Ereignis `PLANNED`, ETA-Fallback `planned_delivery_at` (B3).
- [ ] `delay_minutes = max(0, ETA − planned)`; `warning` 30–89 → `request_update`, `critical` ≥ 90 → `notify_customer`; `DELIVERED`/`CANCELLED` ohne Ausnahme; `priority` egal (B4).
- [ ] Tests mindestens: 1× warning, 1× critical, 1× älteres später importiertes Ereignis, 1× Fremdkunden-Verweis → `unknown_order`. Grenzwerte 29/30/89/90 mitnehmen.
- [ ] Erwartungswerte **aus `public_expected_HF_V1.json`**, nie aus Agentenausgaben. Daten nicht ändern, `SHA256SUMS.json` prüfen.
- [ ] Einfache Fehlermeldung (z. B. 422 bei fehlendem `orders`-Array, `rejected` mit `index`/`code`) (B5).
- [ ] Technisches Gate: Release nur wenn unabhängige Tests grün; ein roter Test blockiert die Freigabe nachweisbar (A4).
- [ ] Produkt startet ohne Factory/LLM (`GET /health` → `{"status":"ok","rule_version":"HF-V1"}`); `03_TOOLS/public_blackbox/test_smoke_public.py` dagegen laufen lassen.

## 13:55–14:35 Projektwechsel und Kosten (C1–C4, L9.4)
- [ ] C1: Eingangs-/Ausgangscommit, menschliche Zeit, tatsächliche Iterationen des Projektwechsels.
- [ ] C2: alle Agentenläufe (auch fehlgeschlagene), **jeder CI-Run 1 Credit** mit Run-ID, menschliche Stunden nach Art (100 Cr./h); Unbekanntes als `unknown`, nie `0`. Vorlage: `templates/cost_ledger_template.csv`; CI mit `03_TOOLS/scripts/reconcile_ci_credits.py` abgleichen.
- [ ] Factory-Investition getrennt von Kundenlieferung buchen.
- [ ] C3: Tabelle „wiederverwendet“ (Agenten, Pipeline, Scope-Guard, Cost-Ledger, Gate) vs. „HarborFlow-spezifisch neu“.
- [ ] C4: eigenes, begründetes Budget T9–T12 (in `costs/budget.yaml` ergänzen) + Engpass-/Risikoanalyse; keine Euro-Rentabilität behaupten.

## 14:35–15:00 Repo-Freeze (D2)
- [ ] `evidence/session-09.md` nach `templates/evidence_session_template.md`: Factory-Commit, Produkt-Commit, Issue, ≥ 1 echter Run, Daten-/Contract-Tests, personengebundener Review (Name, Zeit, SHA), Kosten, Risikoliste, **max. 3** nächste Schritte.
- [ ] Technische Freigabe getrennt von Kundenabnahme (Kundenabnahme = `pending`).
- [ ] Selbstcheck: `03_TOOLS/scripts/score_rubric.py`.

## Nicht nötig heute
Vollständige Browser-UI, alle ungültigen Fälle, Human-Decision-Audit, Deployment, neue Agenten.
