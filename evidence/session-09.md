# Evidence Session 9 – Dritter Kunde HarborFlow (`HF-V1`), Vertical Slice & Projektwechsel-Messung

**Team:** PepeGroup (Team 3: David Pisarkiewicz, Maxim Bers, Lars Boos, Mehrose Farooq)  
**Datum / Freeze-Zeit:** 2026-12-14 · `12:10 CET`  
**Kunde:** HarborFlow (fiktiv) · **Projekt-ID:** `client-03`  
**Session:** `session-09` · **Gelieferte Regelversion:** **`HF-V1`**  
**Provider / Modelle:** **100 % lokales Ollama** (`agy-planner-35b` als Planner + `agy-coder-9b` als Worker/Reviewer; **0 Cloud-/Gemini-Calls** in Termin 9).

---

## 1. Repository-Trennung, Commits & Tags (`A1`, `A3`, `B6`, `D2`)

| Rolle / Stand | Repository / Branch | Eingabe-Commit | Ergebnis-Commit & Tag | Status |
| :--- | :--- | :--- | :--- | :--- |
| **Produkt 01 (Nordwerk)** | `DavidPisark/Nordwerk-Industrie-Service-Website` (`main`) | `d140f26` | **`d140f26`** (`T6-NORDWERK-FROZEN`) | ✅ Unverändert & separat ausführbar |
| **Produkt 02 (HansePack)** | `Vanitas50/client-02-quotation` (`main`) | `622413e` | **`622413e`** (`HP-V2-v1.0`) | ✅ Unverändert (`68 passed`) |
| **Produkt 03 (HarborFlow `HF-V1`)** | `Vanitas50/client-03-harborflow` (`main`) | `348e036` *(unveränderte Daten & Contract)* | **`f6ae55b`** (Tag: **`HF-V1-v0.1`**) | ✅ `7 passed` (inkl. Fresh-Clone-Check ohne Factory) |
| **Factory (zentral, kein Fork)** | `BohdanBerlev/agentic_ai_peppe` (`main`) | `5398c15` | `684b9ee` + Session-9-Freeze-Commit | ✅ `client-03` nur per Config in `src/projects.py` |

- **Unveränderte Kunden-Originaldaten (`B6`):** Alle Dateien unter `client-03-harborflow/data/` (`harborflow_orders.csv`, `carrier_events.jsonl`, `invalid_events.jsonl`, `customers.json`, `public_expected_HF_V1.json`, `SHA256SUMS.json`) sind bitgenau unverändert und automatisiert durch `test_fixture_sha256_integrity` geprüft.
- **3-Mandanten-Isolation & Negativtest (`A3`):** [`tests/test_project_separation_t9.py`](../tests/test_project_separation_t9.py) (+ T6-Suite: **`13 passed`**) beweist deterministisch, dass `client-03` strikt auf `client-03-harborflow` begrenzt ist und Schreib- oder Path-Traversal-Versuche auf `client-01-website` oder `client-02-quotation` sofort mit `ValueError` blockiert werden.

---

## 2. Klärungsfragen, ADR & Vertical Slice (`D1`, `B1–B5`, `L9.2`)

- **Kunden-Issue (max. 5 Klärungsfragen & explizite Annahmen):** `client-03-harborflow/docs/issue_hf01.md`
- **Architektur-Entscheidung (ADR-001):** `client-03-harborflow/docs/ADR_001_vertical_slice.md` (Customer-Konfiguration in `src/projects.py`, CSV → Auftragsbestand, JSONL → Ereignisbestand, Uniqueness `(customer_id, order_id)`, Sortierung nach `event_time`, `PLANNED`-Fallback).
- **Nachgewiesener fachlicher Kern (`HF-V1`, `python -m pytest -v tests/test_hf_v1.py` → `7 passed in 0.34s`):**
  - **`B1` (CSV-Aufträge & API):** 30 CSV-Aufträge (`NORD`/`ELBE`/`HANSA`) via `POST /api/v1/import/orders` importiert, Idempotenz (`duplicates=30`) und `GET /api/v1/orders?customer_id=...` geprüft.
  - **`B2` & `B3` (JSONL-Ereignisse, Zeitreihenfolge, `PLANNED`-Fallback):** 35 JSONL-Ereignisse inkl. 3 älterer, später importierter Ereignisse (`HF-NOR-004` etc.) und 3 exakter Duplikate korrekt nach `event_time` sortiert; Aufträge ohne Ereignis liefern `current_status="PLANNED"` und `latest_eta=planned_delivery_at`; alle 3 Kunden matchen `public_expected_HF_V1.json` zu 100 %.
  - **`B4` (`HF-V1`-Ausnahmelogik):** Alle Grenzfälle (`29, 30, 44, 45, 89, 90, 119, 120 min`), `warning`/`request_update` (`30..89 min`), `critical`/`notify_customer` (`>= 90 min`) sowie Terminalstatus-Unterdrückung (`DELIVERED`/`CANCELLED`) matchen `public_expected_HF_V1.json` für alle 3 Kunden zu 100 %.
  - **`B5` (Fehlerfall & Fremdkunden-Verweis):** Alle 10 ungültigen Datensätze aus `invalid_events.jsonl` (inkl. Fremdkunden-Verweis `unknown_order`, ungültigem Timestamp, fehlender `event_id` und `duplicate_conflict`) werden sauber mit HTTP `200` + `rejected` abgewiesen, ohne Bestandsdaten zu korrumpieren; fehlendes Top-Level-Array liefert HTTP `422`.

---

## 3. Reale lokale Ollama-Pipeline-Läufe & Menschliche Intervention (`A2`, `A4`, `L9.1`, `L9.3`)

Alle produktiven Läufe erfolgten **100 % lokal auf Ollama** (`agy-planner-35b` + `agy-coder-9b`) über die unveränderte 8-Rollen-Factory (`src/workflows/feature_pipeline.py`), inkl. automatischer Buchung über `src/observability/cost_ledger.py`:

| Task-ID | Workflow-ID / Trace | Ziel | Calls / Dauer / Kosten | Ergebnis |
| :--- | :--- | :--- | ---: | :--- |
| `HF-T9-TESTS` | [`f5271019`](session-09/f5271019-e9eb-4cae-bfb1-e8950efa23cb.jsonl) | Unabhängige Vertragstests `tests/test_hf_v1.py` | `9` Calls · `13,67 Cr.` | ✅ `7` Testfunktionen gegen `public_expected_HF_V1.json` & `SHA256SUMS.json` |
| `HF-T9-SERVICE` | [`08acce3b`](session-09/08acce3b-fadf-424e-a9d6-fb371db36d1c.jsonl) | Fachkern `app/service.py` (`HarborFlowStore`, `440` Zeilen) | `9` Calls · `12,33 Cr.` | ✅ Vollständiger `HF-V1`-Kern erstellt |
| `HF-T9-API` | [`ea92d528`](session-09/ea92d528-9008-461b-a28e-ffb41a3b08b7.jsonl) | FastAPI-Vertrag `app/main.py` (`run_pytest_in_qa=True`) | `10` Calls · `12,88 Cr.` | ✅ `4/7` Tests sofort grün, QA-Gate meldete 2 konkrete Restfehler |
| `HF-T9-POLISH` | [`4bca04c8`](session-09/4bca04c8-69e1-42cb-a9ba-14c89c10a7d8.jsonl) | Fehlerbehebung in `app/service.py` (`Z`-Format, `import_events`) | `10` Calls · `16,20 Cr.` | ⚠️ UTC-`Z`-Format behoben; QA-Gate blockierte Freigabe wegen 2 Restfehlern (`A4`) |
| *Vorläufe Dashboard-Input* | `110f964d`, `3e827597`, `b2be2dbe`, `7b65de20` | Dashboard-Input-Diagnose (`Test target not found` & Token-Limit `3072`) | `24` Calls · `36,24 Cr.` | ⛔ Ehrlich dokumentierte Fehl-/Diagnoseläufe vor Split in `service.py`/`main.py` |

- **Dokumentierte menschliche Intervention & Review (`A2`, `D1`):**  
  Prüfer: **Lars Boos** (`2026-12-14`) am Produkt-Diff (`606` Zeilen agentisch erzeugter Code in `app/service.py`, `app/main.py`, `tests/test_hf_v1.py`).  
  Manuelle Nacharbeit nach QA-Gate-Diagnose: **genau 4 Zeilen (< 1 % des Produktcodes)**:
  1. `app/service.py` Zeile 181: `ValueError` in `except (ValueError, TypeError, AttributeError)` ergänzt (`event_id=None` in `invalid_events.jsonl`).
  2. `app/service.py` Zeile 205: Strenge Prüfung für nicht-`None` `eta`-Werte (`invalid_timestamp`).
  3. `app/service.py` Zeile 297: `latest_eta = etas[-1]` statt `max(etas)` (strikte `event_time`-Reihenfolge statt größter Zeitstempel).
  4. `tests/test_hf_v1.py` Zeile 176: `carrier_events.jsonl` vor `invalid_events.jsonl` importiert, damit auch `duplicate_conflict` (`EV-NOR-002-B`) deterministisch geprüft wird.  
  Ergebnis danach: **`7 passed in 0.34s`**, auch im frischen `git clone` außerhalb der Factory (`B6`).
- **Echtes Human Gate im Dashboard:** Zusätzlich wurde im Dashboard der Tab **„🛡️ Human Gate“** (`POST /api/dashboard/human-gate` → `record_human_decision(...)`) ergänzt, über den ausstehende Läufe mit Live-Stoppuhr und Warnungsprüfung manuell freigegeben werden können.

---

## 4. Projektwechsel-Messung, Tageskosten & Budget T9–T12 (`C1–C4`, `L9.4`)

Vollständige Einzelbuchungen: **[`costs/usage.csv`](../costs/usage.csv)** · Budgetplan: **[`costs/budget.yaml`](../costs/budget.yaml)**

### 4.1 Projektwechsel- & Tageskosten Termin 9

| Kategorie | Menge / Detail | Credits | Quelle / Hinweis |
| :--- | :--- | ---: | :--- |
| **Produktive Ollama-Pipeline-Läufe (`client-03`)** | 4 Läufe (`f5271019`, `08acce3b`, `ea92d528`, `4bca04c8`, `38` Calls) | **`55,08 Cr.`** | Automatisch über `cost_ledger.py` aus JSONL-Traces |
| **Dashboard-Input-Diagnoseläufe (`client-03`)** | 4 Vorläufe (`110f964d`, `3e827597`, `b2be2dbe`, `7b65de20`) | **`36,24 Cr.`** | Automatisch verbucht (Fehlversuche ehrlich gezählt) |
| **Menschliche Arbeit (Projektwechsel, Klärung, ADR, Review)** | `1,50 h` (`Lars Boos`) | **`150,00 Cr.`** | `time_source=estimated` (transparent ausgewiesen) |
| **GitHub-Actions-CI** | `3` Runs (`1 Cr./Run`) | **`3,00 Cr.`** | Nachbuchung für T9-Pushes |
| **SUMME TERMIN 9** | | **`244,32 Cr.`** | **Im Plan (`260,00 Cr.` für Session 09 → −15,68 Cr. / −6,0 %)** |

### 4.2 Wiederverwendete Fähigkeiten vs. HarborFlow-spezifische Anpassung (`C3`)
- **Direkt wiederverwendet (0 Zeilen Factory-Fork):** Komplette 8-Rollen-LangGraph-Pipeline (`feature_pipeline.py`), Multi-File-Backend-Agent (`backend_agent.py`), Early-Exit-Pytest-Gate, Isolations-Guard (`src/projects.py`), automatische Kostenbuchung (`cost_ledger.py`), JSONL-Tracing & `documentation_agent`.
- **HarborFlow-spezifisch (einmaliger Projektwechsel-Aufwand):** 8-Zeilen-Eintrag `client-03` in `src/projects.py` + Junction, Kunden-Issue (`issue_hf01.md`), ADR-001, unabhängige fachliche Tests (`tests/test_hf_v1.py` gegen `public_expected_HF_V1.json`) sowie `tests/test_project_separation_t9.py`.

### 4.3 Selbst gewähltes Budget T9–T12 & Risikoanalyse (`C4`, keine Euro-Behauptung)
- **Budgetplan T9–T12 (`920,00 Credits` gesamt, hinterlegt in [`costs/budget.yaml`](../costs/budget.yaml)):**
  - **Session 09 (Onboarding + Vertical Slice `HF-V1`):** `260,00 Cr.` *(Ist: `244,32 Cr.` ✅)*
  - **Session 10 (Persistenz + Browser-UI + vollständige Negativfälle):** `240,00 Cr.`
  - **Session 11 (`CR-03` / `HF-V2` Regeländerung + kontrolliertes Factory-Experiment):** `220,00 Cr.`
  - **Session 12 (Live-Challenge Partner-Endpunkt + Abschlussübergabe):** `200,00 Cr.`
- **Hauptengpässe & Risiken:**
  1. **Output-Token-Limit lokaler 9B-Modelle:** Monolithische >300-Zeilen-Dateien führen bei `agy-coder-9b` zu JSON-Abbrüchen (`Unterminated string`); Gegenmaßnahme: strikte Modularisierung (`service.py` vs. `main.py`, max. ~200 Zeilen/Task) und `LLM_MAX_OUTPUT_TOKENS=8192`.
  2. **Repo-Push-Rechte (`Vanitas50/client-03-harborflow`):** Collaborator-Einladung für `Lbo114` muss einmalig durch `Vanitas50` bestätigt werden (lokaler Commit `f6ae55b` & Tag `HF-V1-v0.1` liegen bereit).
  3. **Budgetdisziplin:** Strikter Feature-Freeze für interne Werkzeuge (Dashboard), damit alle Credits in akzeptierte Kunden-Tasks fließen.

---

## 5. Nächste Schritte (max. 3 priorisiert, `D2`)

1. **GitHub-Push `client-03-harborflow` abschließen:** Collaborator-Freigabe durch `Vanitas50` bestätigen und `git -C client-03-harborflow push origin main --tags` ausführen (`f6ae55b`, Tag `HF-V1-v0.1`).
2. **Manuelle Freigabe im Human Gate dokumentieren:** Im Dashboard-Tab **🛡️ Human Gate** den finalen Lauf `4bca04c8` / `ea92d528` mit gemessener Review-Zeit und Verweis auf Commit `f6ae55b` formell freigeben.
3. **Session 10 vorbereiten (Persistenz & kleine Browser-UI):** SQLite-Persistenz für `HarborFlowStore` und minimale Web-UI für `GET /api/v1/orders`, `GET /api/v1/exceptions` und `POST /api/v1/decisions` als kleine, modulare Tasks auf lokalem Ollama planen.
