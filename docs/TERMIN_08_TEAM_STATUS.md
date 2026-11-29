# Termin 8 – Team-Übersicht: Was bereits vorbereitet ist & was noch fehlt

**Stand:** 29.11.2026 (Vorabend Termin 8)  
**Team 3 (`PepeGroup`):** David Pisarkiewicz, Maxim Bers, Lars Boos, Mehrose Farooq  
**Verbindliche Aufgabenblätter:** [`Aufgabenblatt_Termin_08_de.md`](../task%20sheets/session-06-08/Aufgabenblatt_Termin_08_de.md) · [`Bewertungsraster_Termin_08_Factory.md`](../task%20sheets/session-06-08/Bewertungsraster_Termin_08_Factory.md)  
**Feedback aus Termin 7 (`94/100 Punkte`):** [`docs/Review/Feedback_Session_07_Team_3.md`](Review/Feedback_Session_07_Team_3.md)

---

## 1. Was bereits komplett fertig vorbereitet & eingecheckt ist ✅

### A. Aufarbeitung der 3 Feedback-Punkte des Professors aus Termin 7
1. **Menschliche Freigaben & Review-Zeiten abgesichert (`src/workflows/feature_pipeline.py`):**
   - `HumanApprovalRecord` trennt jetzt explizit zwischen live mit Stoppuhr gemessenen Review-Zeiten (`review_time_source: "measured"`) und geschätzten Zeiten (`"estimated"`).
   - Neue Schutzregel `collect_pipeline_warnings()` + Gate-Guard: Wenn ein Lauf Vorstufen-Warnungen oder `status: "invalid_output"` / `escalated` aufweist, **verweigert `record_human_decision` eine pauschale `approved`-Freigabe technisch**, solange nicht in `reviewed_warnings` konkret begründet wird, welche Warnungen geprüft und warum sie fachlich akzeptiert wurden.
2. **Genau EINE gezielte Factory-Verbesserung als `F-NEW-T8` umgesetzt (`src/agents/backend_agent.py`):**
   - Gemäß Feedback (*„Nur eine Factory-Verbesserung gleichzeitig untersuchen“*) haben wir **ausschließlich den autorisierten Multi-File-Support im `backend_agent`** implementiert (kompakte Search/Replace-`edits` und `files` über alle freigegebenen `input_files`, kein Token-Overflow bei `3072` Tokens) und den zweiten Eingriff (`JSON-Repair-Retry`) bewusst weggelassen.
   - Abgesichert durch neue Unit-Tests in [`tests/test_factory_fnew_t8.py`](../tests/test_factory_fnew_t8.py) (inkl. Security-Blockade gegen unautorisierte Dateipfade).
3. **Unabhängiger `R-02`-Akzeptanztest fixiert (`scripts/r02_independent_acceptance.py`):**
   - Prüft deterministisch und identisch für Vorher (`F-BASE-T7`) und Nachher (`F-NEW-T8`) auf `HP-V1` `Q-BASE`:
     - `C1_EXPORT_NOTE`: `calculation_note == "Net amounts; shipping shown separately."` im JSON-Export.
     - `C2_DISPLAY_API_PRESERVED`: Reguläre Berechnung & `POST /api/quote` bleiben unverändert (kein Leak von `calculation_note` in die normale UI-API!).
     - `C3_ERROR_HANDLING_PRESERVED`: `E01`–`E10` werden weiterhin abgewiesen.
     - `C4_AGENT_TEST_AND_PYTEST_GREEN`: Expliziter Test für `calculation_note` vorhanden & `pytest` mit Exit-Code `0`.
   - Bereits gegen den T7-Baseline-Patch (`r02-baseline-run1.patch`) ausgeführt und unter [`evidence/session-08/r02-baseline-independent-check.json`](../evidence/session-08/r02-baseline-independent-check.json) gesichert (`2/4` bestanden; reproduziert exakt die 28 Testfehler und den API-Leak).

### B. Vorbereitung im Kundenprodukt `client-02-quotation` (ohne den Agenten die Arbeit wegzunehmen!)
- **Wichtig:** Die drei Produktdateien **`quotation.py`, `app.py` und `static/index.html` wurden bewusst NICHT von Hand auf `HP-V2` geändert!** Sie stehen noch auf `HP-V1`, damit die Factory-Agenten beim echten Lauf (`CR-02`) den gesamten Produkt-Diff erzeugen!
- Vorbereitet im Produkt-Repo sind:
  - **`issue_cr02.md`:** Kunden-Issue für `CR-02` (`HP-V2`: `< 400 €` $\rightarrow$ `15 €` Versand, `>= 400 €` $\rightarrow$ `0 €` Versand) inkl. vollständiger Auswirkungsanalyse zu **`Q06`**, **`Q10`** und **`Q11`**.
  - **`test_quotation.py` & `test_api_webui.py`:** Unabhängige `HP-V2`-Regressions- und Grenzfalltests (**68 Tests** gegen `expected["HP-V2"]` aus der unveränderten Referenzdatei; schlagen vor dem Agentenlauf erwartungsgemäß fehl und müssen durch den Agentenlauf grün werden!). Der historische `HP-V1`-Stand bleibt über den Git-Tag **`Q-BASE` (`dfb7604`)** unverändert eingefroren.
  - **`README.md` & `HANDOVER_HP_V2.md`:** Aktualisierte Start-, Test-, Regel- und Übergabedokumentation.

### C. Fertige Start-Skripte & Vorlagen im Factory-Repo
- **[`scripts/run_t8_r02_experiment.py`](../scripts/run_t8_r02_experiment.py):** Startet den isolierten `R-02`-Nachher-Versuch auf einer frischen Temp-Kopie von `Q-BASE`.
- **[`scripts/run_t8_cr02_delivery.py`](../scripts/run_t8_cr02_delivery.py):** Startet den echten `CR-02`-Kundenlauf auf `client-02-quotation` inkl. Review-Stoppuhr, Commit/Tag `HP-V2-v1.0` und Fresh-Checkout-Verifikation.
- **[`evidence/R02-comparison.md`](../evidence/R02-comparison.md) & [`evidence/session-08.md`](../evidence/session-08.md):** Fertig ausgearbeitete Berichte inkl. T6–T7-Zahlen und Antworten auf die 3 wirtschaftlichen Reuse-Fragen (nur die `<PLATZHALTER>` der 2 Live-Runs müssen nach Lars' Durchlauf eingesetzt werden).

---

## 2. Was noch fehlt / noch gemacht werden muss ⏳

| Schritt | Wer? | Aufgabe | Dauer |
| :--- | :--- | :--- | :---: |
| **1. Ollama-Lauf `R-02` (`F-NEW-T8`)** | **Lars** (GPU / lokales Ollama `qwen3.5:9b`) | `python scripts/run_t8_r02_experiment.py` ausführen (siehe [`docs/TERMIN_08_ANLEITUNG_LARS.md`](TERMIN_08_ANLEITUNG_LARS.md)) | ~6 Min. |
| **2. Ollama-Lauf `CR-02` (`HP-V2`)** | **Lars** (GPU / lokales Ollama `qwen3.5:9b`) | `python scripts/run_t8_cr02_delivery.py` ausführen, Diff (`Q06`/`Q10`/`Q11`) prüfen, als `HP-V2-v1.0` committen & taggen | ~7 Min. |
| **3. Manueller UI- & Export-Check** | **Lars / Team** | `uvicorn app:app` starten, Mehrpositionsfall `Q12` (`HP-BOX × 50` + `HP-TAPE × 10` $\rightarrow$ `1500` ct Versand, `17375` ct Gesamt) im Browser rechnen & JSON-Download prüfen, beide Repos pushen | ~3 Min. |
| **4. Platzhalter & T8-Kosten finalisieren** | **David (mit KI) / Team** | Nach Lars' Push die erzeugten Manifest-Werte aus `evidence/session-08/*.json` in [`evidence/R02-comparison.md`](../evidence/R02-comparison.md), [`evidence/session-08.md`](../evidence/session-08.md), [`client-02-quotation/HANDOVER_HP_V2.md`](../client-02-quotation/HANDOVER_HP_V2.md) und [`costs/usage.csv`](../costs/usage.csv) (inkl. CI-Läufen à 1 Credit) eintragen & final pushen | ~5 Min. |
| **5. Kundendemo beim Dozenten** | **Alle (Team 3)** | `HP-V2`-Rechner (`Q06`, `Q10`, `Q11`, `Q12`), `R-02`-Vergleich und T6–T8-Reuse-Bilanz vorführen | im Termin |
