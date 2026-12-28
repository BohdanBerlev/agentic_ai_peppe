# Evidence Session 9 – Dritter Kunde HarborFlow (`HF-V1`), Vertical Slice & Projektwechsel-Messung

**Team:** PepeGroup (Team 3: David Pisarkiewicz, Maxim Bers, Lars Boos, Mehrose Farooq)  
**Datum / Freeze-Zeit:** 2026-12-14 · `13:40 CET`  
**Kunde:** HarborFlow (fiktiv) · **Projekt-ID:** `client-03`  
**Session:** `session-09` · **Gelieferte Regelversion:** **`HF-V1`**  
**Provider / Modelle:** **100 % lokales Ollama** (`agy-planner-35b` als Planner + `agy-coder-9b` als Worker/Reviewer; **0 Cloud-/Gemini-Calls** in Termin 9).

---

## 1. Repository-Trennung, Commits & Tags (`A1`, `A3`, `B6`, `D2`)

| Rolle / Stand | Repository / Branch | Eingabe-Commit | Ergebnis-Commit & Tag | Status |
| :--- | :--- | :--- | :--- | :--- |
| **Produkt 01 (Nordwerk)** | `DavidPisark/Nordwerk-Industrie-Service-Website` (`main`) | `d140f26` | **`d140f26`** (`T6-NORDWERK-FROZEN`) | ✅ Unverändert & separat ausführbar |
| **Produkt 02 (HansePack)** | `Vanitas50/client-02-quotation` (`main`) | `622413e` | **`622413e`** (`HP-V2-v1.0`) | ✅ Unverändert (`68 passed`) |
| **Produkt 03 (HarborFlow `HF-V1`)** | `Vanitas50/client-03-harborflow` (`main`) | `348e036` *(unveränderte Daten & Contract)* | **`bb0ec51`** (Tag: **`HF-V1-v0.1`**; Code `f6ae55b`/`0d96c96`) | ✅ `8 passed` + `2/2` Black-Box-Smoke (echter GitHub-Fresh-Clone ohne Factory verifiziert) |
| **Factory (zentral, kein Fork)** | `BohdanBerlev/agentic_ai_peppe` (`main`) | `5398c15` | `ed9af21` + finaler Session-9-Freeze-Commit | ✅ `client-03` nur per Config in `src/projects.py`; Worktree sauber (`yes`) |

- **Abgedeckte Abnahmekriterien Termin 9:** `HF-AC01` bis `HF-AC06` (Vertical Slice `HF-V1`; `HF-AC07`–`HF-AC09` folgen planmäßig in Termin 10; keine Vorwegnahme von `HF-V2`/T11 oder Partner-Endpunkt/T12).
- **Unveränderte Kunden-Originaldaten (`B6`):** Alle 6 Dateien unter `client-03-harborflow/data/` (`harborflow_orders.csv`, `carrier_events.jsonl`, `invalid_events.jsonl`, `customers.json`, `public_expected_HF_V1.json`, `DATA_DICTIONARY.md`) sind per `.gitattributes` (`data/* -text`) plattformübergreifend bitgenau geschützt und durch `test_fixture_sha256_integrity` gegen `data/SHA256SUMS.json` (`6/6` Hashes grün) geprüft.
- **Kein Rückschluss aus Mock-Tests auf Live-LLM:** Die deterministischen Isolations-Tests (`test_project_separation_t9.py`) prüfen nur die Guard-Logik; der reale LLM-/Tool-Nachweis stammt ausschließlich aus den echten lokalen Ollama-JSONL-Traces in `evidence/session-09/`.
- **3-Mandanten-Isolation & Negativtest (`A3`):** [`tests/test_project_separation_t9.py`](../tests/test_project_separation_t9.py) (+ T6-Suite: **`13 passed`**) beweist deterministisch, dass `client-03` strikt auf `client-03-harborflow` begrenzt ist und Schreib- oder Path-Traversal-Versuche auf `client-01-website` oder `client-02-quotation` sofort mit `ValueError` blockiert werden.

---

## 2. Klärungsfragen, ADR & Vertical Slice (`D1`, `B1–B5`, `L9.2`)

- **Kunden-Issue (max. 5 Klärungsfragen & explizite Annahmen):** `client-03-harborflow/docs/issue_hf01.md`
- **Architektur-Entscheidung (ADR-001):** `client-03-harborflow/docs/ADR_001_vertical_slice.md` (Customer-Konfiguration in `src/projects.py`, CSV → Auftragsbestand, JSONL → Ereignisbestand, Uniqueness `(customer_id, order_id)`, Sortierung nach `event_time`, `PLANNED`-Fallback).
- **Nachgewiesener fachlicher Kern (`HF-V1`, `python -m pytest -v tests/test_hf_v1.py` → `8 passed in 0.33s`, plus offizieller Black-Box-Smoketest `03_TOOLS/public_blackbox/test_smoke_public.py` → `2 passed in 0.06s`, plus Produkt-CLI `python -m app.importer`):**
  - **`B1` (CSV-Aufträge & API):** 30 CSV-Aufträge (`NORD`/`ELBE`/`HANSA`) via `POST /api/v1/import/orders` importiert, Idempotenz (`duplicates=30`) und `GET /api/v1/orders?customer_id=...` geprüft.
  - **`B2` & `B3` (JSONL-Ereignisse, Zeitreihenfolge, `PLANNED`-Fallback):** 35 JSONL-Ereignisse inkl. 3 älterer, später importierter Ereignisse (`HF-NOR-004` etc.) und 3 exakter Duplikate korrekt nach `event_time` sortiert; Aufträge ohne Ereignis liefern `current_status="PLANNED"` und `latest_eta=planned_delivery_at`; alle 3 Kunden matchen `public_expected_HF_V1.json` zu 100 %.
  - **`B4` (`HF-V1`-Ausnahmelogik):** Alle Grenzfälle (`29, 30, 44, 45, 89, 90, 119, 120 min`), `warning`/`request_update` (`30..89 min`), `critical`/`notify_customer` (`>= 90 min`) sowie Terminalstatus-Unterdrückung (`DELIVERED`/`CANCELLED`) matchen `public_expected_HF_V1.json` für alle 3 Kunden zu 100 %.
  - **`B5` (Fehlerfall & Fremdkunden-Verweis):** Alle 10 ungültigen Datensätze aus `invalid_events.jsonl` (inkl. Fremdkunden-Verweis `unknown_order`, ungültigem Timestamp, fehlender `event_id` und `duplicate_conflict`) werden sauber mit HTTP `200` + `rejected` abgewiesen, ohne Bestandsdaten zu korrumpieren; fehlendes Top-Level-Array liefert HTTP `422`.

---

## 3. Reale lokale Ollama-Pipeline-Läufe & Menschliche Intervention (`A2`, `A4`, `L9.1`, `L9.3`)

Alle produktiven Läufe erfolgten **100 % lokal auf Ollama** (`agy-planner-35b` + `agy-coder-9b`) über die unveränderte 8-Rollen-Factory (`src/workflows/feature_pipeline.py`), inkl. automatischer Buchung über `src/observability/cost_ledger.py`:

| Task-ID | Workflow-ID / Trace | Ziel | Calls / Dauer / Kosten | Ergebnis |
| :--- | :--- | :--- | ---: | :--- |
| `HF-T9-TESTS` | [`f5271019`](session-09/f5271019-e9eb-4cae-bfb1-e8950efa23cb.jsonl) | Unabhängige Vertragstests `tests/test_hf_v1.py` | `11` Calls (`9` Kern + `2` Cost/Doc) · `446,26 s` · **`16,41 Cr.`** | ✅ `7` Testfunktionen gegen `public_expected_HF_V1.json` & `SHA256SUMS.json` (`quality_gate_blocked=True`, da `app/main.py` noch fehlte) |
| `HF-T9-SERVICE` | [`08acce3b`](session-09/08acce3b-fadf-424e-a9d6-fb371db36d1c.jsonl) | Fachkern `app/service.py` (`HarborFlowStore`, `440` Zeilen) | `11` Calls (`9` Kern + `2` Cost/Doc) · `319,68 s` · **`15,09 Cr.`** | ✅ Vollständiger `HF-V1`-Kern erstellt (`quality_gate_blocked=True`, da `app/main.py` im nächsten Schritt folgte) |
| `HF-T9-API` | [`ea92d528`](session-09/ea92d528-9008-461b-a28e-ffb41a3b08b7.jsonl) | FastAPI-Vertrag & Service-Integration (`run_pytest_in_qa=True`) | `12` Calls (`10` Kern + `2` Cost/Doc) · `257,76 s` · **`15,60 Cr.`** | ⚠️ `4 passed, 3 failed` im QA-Lauf; Gate blockierte Freigabe technisch (`quality_gate_blocked=True`, `A4`-Nachweis) |
| `HF-T9-POLISH` | [`4bca04c8`](session-09/4bca04c8-69e1-42cb-a9ba-14c89c10a7d8.jsonl) | Fehlerbehebung in `app/service.py` (`Z`-Format, `import_events`) | `12` Calls (`10` Kern + `2` Cost/Doc) · `574,41 s` · **`19,06 Cr.`** | ⚠️ `4 passed, 3 failed`, QA `unparseable` → `escalate_to_human_review`, Gate blockierte Freigabe technisch (`A4`) |
| *Vorläufe Dashboard-Input* | `110f964d`, `3e827597`, `b2be2dbe`, `7b65de20` | Dashboard-Input-Diagnose (`Test target not found` & Token-Limit `3072`) | `32` Calls · `1.354,65 s` · **`48,84 Cr.`** | ⛔ Ehrlich dokumentierte Fehl-/Diagnoseläufe vor Split in `service.py`/`main.py` |

- **Dokumentierte menschliche Intervention, Review & Kundenstatus (`A2`, `A4`, `D1`):**  
  - **Ursprüngliches Gate-No-Go (im Audit unverändert erhalten):** Im Trace `ea92d528` blockierte `enforce_quality_gate` am noch roten Stand deterministisch (`decision: "changes_requested"`, `quality_gate_blocked: true`, `A4`-Nachweis).  
  - **Eigenes, widerspruchsfreies positives Freigabeereignis für `bb0ec51`:** [`evidence/session-09/human_approval_bb0ec51.json`](session-09/human_approval_bb0ec51.json) (`decision: "approved"`, `quality_gate_blocked: false`, `product_tests_passed: true`, `product_commit: "bb0ec51"`, Prüfer `Lars Boos`, `120 s` `measured`, ergänzende macOS-Verifikation durch `David Pisarkiewicz`, `8/8` pytest + `2/2` Black-Box-Smoke + `7/7` Dozenten-Abnahmetests grün).  
  - **Geprüfte Artefakte:** Agentischer Produkt-Diff (`app/service.py`, `app/main.py`, `app/importer.py`, `tests/test_hf_v1.py`, `README.md`), `8/8` Vertrags- & SHA-256-Tests im frischen GitHub-Clone, Live-`uvicorn`-Lauf mit `python -m app.importer` und `2/2` offiziellen Black-Box-Smoketests (`test_smoke_public.py`).  
  - **Manuelle Nacharbeit nach QA-Gate-Diagnose:** Gezielter Fix in `app/service.py` (`ValueError`-Catch in `import_events`, `(customer_id, event_id)`-Uniqueness nach Regel 2, `latest_event.get('eta') or planned_delivery_at` nach Regel 5), Ergänzung des produktseitigen CSV/JSONL-Importers (`app/importer.py`), `.gitattributes` (`data/* -text`) gegen Windows-CRLF-Konvertierung sowie echter 6-Dateien-Check in `test_fixture_sha256_integrity`.  
  - **Technische Team-Entscheidung:** `released` *(Vertical Slice `HF-V1-v0.1` @ `bb0ec51`)*.  
  - **Formale Kundenabnahme (Dozent in Rolle HarborFlow):** `pending` *(ausstehend bis zur Termin-Abnahme; keine Selbstbehauptung)*.
- **Echtes Human Gate im Dashboard:** Zusätzlich wurde im Dashboard der Tab **„🛡️ Human Gate“** (`POST /api/dashboard/human-gate` → `record_human_decision(...)`) ergänzt, über den ausstehende Läufe mit Live-Stoppuhr und Warnungsprüfung manuell freigegeben werden können.

---

## 4. Projektwechsel-Messung, Tageskosten & Budget T9–T12 (`C1–C4`, `L9.4`)

Vollständige Einzelbuchungen: **[`costs/usage.csv`](../costs/usage.csv)** · Budgetplan: **[`costs/budget.yaml`](../costs/budget.yaml)**

### 4.1 Projektwechsel- & Tageskosten Termin 9

| Kategorie | Menge / Detail | Credits | Quelle / Hinweis |
| :--- | :--- | ---: | :--- |
| **Produktive Ollama-Pipeline-Läufe (`client-03`)** | 4 Läufe (`f5271019`, `08acce3b`, `ea92d528`, `4bca04c8`; `46` Calls inkl. Post-Pipeline Cost-/Doc-Agent) | **`66,16 Cr.`** | Exakt aus `costs/usage.csv` (`cost_ledger.py` ohne Summenzeile) |
| **Dashboard-Input-Diagnoseläufe (`client-03`)** | 4 Vorläufe (`110f964d`, `3e827597`, `b2be2dbe`, `7b65de20`; `32` Calls inkl. Cost-/Doc-Agent) | **`48,84 Cr.`** | Automatisch verbucht (Fehlversuche ehrlich gezählt) |
| **Menschliche Arbeit (Projektwechsel, Klärung, ADR, Review & macOS-Audit)** | `1,50 h` (`Lars Boos`, inkl. `120 s` `measured` Gate-Review) + `0,25 h` (`David Pisarkiewicz`) | **`175,00 Cr.`** | `time_source=estimated`; evtl. nicht gestoppte Kleinstzeiten weiterer Mitglieder: `unknown` |
| **GitHub-Actions-CI (Freeze-Snapshot 13:40 CET)** | `15` abgeschlossene Runs am `2026-12-14` (`49250819678`–`49278087355`, einzeln mit Run-ID gebucht, `1 Cr./Run`) | **`15,00 Cr.`** | Gegen GitHub Actions API abgeglichen |
| **Post-Freeze CI-Nachbuchung (`2026-12-14` nach 13:40 CET)** | `2` weitere CI-Runs desselben Tages (`HF-T9-CI-POSTFREEZE`, `1 Cr./Run`) | **`2,00 Cr.`** | Nachgebucht gemäß Feedback Termin 9 (Trennung Freeze-Snapshot vs. Nacharbeit) |
| **BEKANNTE TEILSUMME TERMIN 9 (Tagesende)** | | **`307,01 Cr.`** | **Freeze-Snapshot `305,01 Cr.` + `2,00 Cr.` Post-Freeze-CI vs. Plan `260,00 Cr.` → Abweichung `+47,01 Cr.` (`+18,1 %`)** *(ohne die 4 Diagnose-Vorläufe: `258,16 Cr.`, im Plan; Zeiten weiterer Teammitglieder: `unknown`)* |

### 4.2 Wiederverwendete Fähigkeiten vs. HarborFlow-spezifische Anpassung (`C3`)
- **Direkt wiederverwendet (0 Zeilen Factory-Fork):** Komplette 8-Rollen-LangGraph-Pipeline (`feature_pipeline.py`), Multi-File-Backend-Agent (`backend_agent.py`), Early-Exit-Pytest-Gate, Isolations-Guard (`src/projects.py`), automatische Kostenbuchung (`cost_ledger.py`), JSONL-Tracing & `documentation_agent`.
- **HarborFlow-spezifisch (einmaliger Projektwechsel-Aufwand):** 8-Zeilen-Eintrag `client-03` in `src/projects.py` + Junction, Kunden-Issue (`issue_hf01.md`), ADR-001, unabhängige fachliche Tests (`tests/test_hf_v1.py` gegen `public_expected_HF_V1.json`) sowie `tests/test_project_separation_t9.py`.

### 4.3 Selbst gewähltes Budget T9–T12 & Risikoanalyse (`C4`, keine Euro-Behauptung)
- **Budgetplan T9–T12 (`920,00 Credits` gesamt, hinterlegt in [`costs/budget.yaml`](../costs/budget.yaml)):**
  - **Session 09 (Onboarding + Vertical Slice `HF-V1`):** `260,00 Cr.` *(Ist bekannt: `305,01 Cr.` inkl. `48,84 Cr.` Diagnose-Vorläufe und `15` CI-Runs; ohne Diagnose-Vorläufe `256,16 Cr.`)*
  - **Session 10 (Persistenz + Browser-UI + vollständige Negativfälle):** `240,00 Cr.`
  - **Session 11 (`CR-03` / `HF-V2` Regeländerung + kontrolliertes Factory-Experiment):** `220,00 Cr.`
  - **Session 12 (Live-Challenge Partner-Endpunkt + Abschlussübergabe):** `200,00 Cr.`
- **Hauptengpässe & Risiken:**
  1. **Output-Token-Limit lokaler 9B-Modelle:** Monolithische >300-Zeilen-Dateien führen bei `agy-coder-9b` zu JSON-Abbrüchen (`Unterminated string`); Gegenmaßnahme: strikte Modularisierung (`service.py` vs. `main.py`, max. ~200 Zeilen/Task) und `LLM_MAX_OUTPUT_TOKENS=8192`.
  2. **Repo-Push-Rechte & Plattform-Zeilenenden (`Vanitas50/client-03-harborflow`):** In Termin 9 verzögerten fehlende Collaborator-Rechte (`Lbo114`) den ersten Push und Windows-CRLF-Normalisierung verursachte zunächst einen SHA-256-Fehler auf macOS/Linux; beides wurde gelöst (`bb0ec51`, Tag `HF-V1-v0.1`, `.gitattributes` `data/* -text`). Lehre für künftige Kunden: Collaborator-Rechte und `.gitattributes` direkt beim Repo-Setup setzen.
  3. **Budgetdisziplin:** Strikter Feature-Freeze für interne Werkzeuge (Dashboard), damit alle Credits in akzeptierte Kunden-Tasks fließen.

---

## 5. Nächste Schritte (max. 3 priorisiert, `D2`)

1. **Session 10 – Persistenz nach Neustart (`HF-AC09`):** `HarborFlowStore` auf dauerhafte Datenbank-Persistenz (PostgreSQL/SQLite gemäß Kursabstimmung) umstellen, sodass Aufträge, Ereignisse und append-only Audit-Einträge Server-Neustarts überstehen.
2. **Session 10 – Kleine Browseransicht & Human-Decision-Flow (`HF-AC07`, `HF-AC08`):** Minimale, konsistente Web-Oberfläche für Kundenauswahl (`NORD`/`ELBE`/`HANSA`), Ausnahmeliste und manuelle `approved`/`rejected`-Entscheidung über dieselbe HTTP-API ergänzen.
3. **Isoliertes Vorstufen-Experiment planen:** `json_mode=True` / strikte Modularisierung (< 200 Zeilen pro Datei-Task) als einzelnes, sauber getrennt versioniertes Factory-Experiment für lokale 9B-Modelle untersuchen.
