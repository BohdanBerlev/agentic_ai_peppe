# Evidence Session 8 – Versandänderung `CR-02` (`HP-V2`), `R-02`-Vergleich & Gesamtbilanz T6–T8

**Team:** PepeGroup (Team 3: David Pisarkiewicz, Maxim Bers, Lars Boos, Mehrose Farooq)  
**Datum:** 2026-11-30  
**Kunde:** HansePack Handelsgesellschaft (fiktiv) · **Projekt-ID:** `client-02`  
**Session:** `session-08` · **Gelieferte Regelversion:** **`HP-V2`** (`CR-02`)  
**Provider:** Kundenlieferung `CR-02` und Experiment `R-02`: **100 % lokales Ollama** (`qwen3.5:9b`; Dual-Model-Pipeline von Lars Boos `agy-planner-35b` + `agy-coder-7b` in den 6 Benchmark-Läufen, `agy-planner-35b` + `agy-coder-9b` im Release-Lauf `7734602e`). **Ausnahme:** Factory-Werkzeuge (Dashboard, Doku-Agent, Feedback-Flow, Kostenbericht; nicht Kundenprodukt) entstanden am 2026-11-30 in 58 Läufen: 40 über Google Gemini (`gemini-3.5-flash-lite`, Cloud, `446,60 Cr.`) und 18 lokal über Ollama (`274,65 Cr.`); alle sind in `costs/usage.csv` als `FACTORY-DEV` gebucht (siehe Abschnitt 4). Zusätzlich liefen nach dem Release zwei lokale CR-02-Nachläufe (`e6c4c03e`, `9789622a`, `39,71 Cr.`), die nichts ausgeliefert haben (kein Produkt-Commit, Tag `HP-V2-v1.0` unverändert auf `622413e`).

---

## 0. Umsetzung der drei Prioritäten aus dem Feedback zu Termin 7 (`94/100 Punkte`)

Referenz: [`docs/Review/Feedback_Session_07_Team_3.md`](../docs/Review/Feedback_Session_07_Team_3.md)

1. **Menschliche Freigaben & Review-Zeiten abgesichert:** `HumanApprovalRecord` und `record_human_decision` in [`src/workflows/feature_pipeline.py`](../src/workflows/feature_pipeline.py) erzwingen bei Läufen mit Vorstufen-Warnungen (`invalid_output` / `changes_requested`) eine explizite Einzelbewertung in `reviewed_warnings` (sonst `ValueError`) und kennzeichnen über `review_time_source` transparent `"measured"` (Stoppuhr) vs. `"estimated"` (getestet in [`tests/test_factory_fnew_t8.py`](../tests/test_factory_fnew_t8.py)).
2. **Genau EINE Factory-Intervention (`F-NEW-T8`) + unabhängiger `R-02`-Akzeptanztest:** Nur der autorisierte Multi-File-Support in [`src/agents/backend_agent.py`](../src/agents/backend_agent.py) wurde implementiert (`JSON-Repair-Retry` bewusst weggelassen). Das unabhängige Prüfskript [`scripts/r02_independent_acceptance.py`](../scripts/r02_independent_acceptance.py) prüft Vorher (`F-BASE-T7`) und Nachher (`F-NEW-T8`) identisch auf `HP-V1` `Q-BASE`.
3. **Kontrollierte `HP-V2`-Auslieferung (`CR-02`):** Fachlogik (`quotation.py`), FastAPI (`app.py`), Web-UI (`static/index.html`) und alle 68 Tests (`test_quotation.py`, `test_api_webui.py`) sind durchgängig auf `HP-V2` abgestimmt.

---

## 1. Repository-Trennung, Commits & Versionierte Tags (`A1`, `B5`, `B6`, `D2`)

| Rolle / Stand | Repository / Branch | Eingabe-Commit | Ergebnis-Commit & Git-Tag | Status |
| :--- | :--- | :--- | :--- | :--- |
| **Produkt 01 (Nordwerk)** | `DavidPisark/Nordwerk-Industrie-Service-Website` (`main`) | `d140f26` | **`d140f26`** (`T6-NORDWERK-FROZEN`) | ✅ Unverändert & separat startbar (`B5`) |
| **Produkt 02 Historisch (`HP-V1`)** | `Vanitas50/client-02-quotation` (Tag `Q-BASE`) | `2dfb7ae` | **`dfb7604`** (Tag: **`Q-BASE`**) | ✅ Eingefrorener T7-Stand (`64 passed` unter `HP-V1`) |
| **Produkt 02 Release (`HP-V2`, `CR-02`)** | `Vanitas50/client-02-quotation` (`main`) | `7394deb` (`issue_cr02.md` & `HP-V2`-Tests) | **`9b0ea3e`** Code / **`622413e`** Handover (Tag: **`HP-V2-v1.0`**) | ✅ `68 passed`, frischer Checkout ohne Factory geprüft |
| **Isolierter Fehlerstand (aus T7)** | `Vanitas50/client-02-quotation` (`t7-fault-injection-q03`) | `d0b16d5` | `e91db5c` *(nicht in `main`!)* | ⛔ Isolierter Negativ-Nachweis |
| **Factory-Baseline (`F-BASE-T7`)** | `BohdanBerlev/agentic_ai_peppe` | `dde1ea1` | **`0d3a93a`** (Tag: **`F-BASE-T7`**) | ✅ Basis vor T8-Intervention |
| **Factory-Verbesserung (`F-NEW-T8`)** | `BohdanBerlev/agentic_ai_peppe` (`main`) | `6e6429d` | Tag **`F-NEW-T8`** = **`71d57f5`** (Multi-File-Support + Gate-Guard); R-02-Lauf auf `36a9dd4` (direkter Nachfolger von `71d57f5`, nur Doku-Änderungen, gleicher Code); spätere `main`-Commits (3-Rollen-VRAM, Doc-Agent, Dashboard) gehören nicht zu `F-NEW-T8` | ✅ `110 passed, 2 skipped` (`pytest`) |
| **Isoliertes `R-02`-Experiment (T8)** | Temp-Klon von `Q-BASE` (`dfb7604`) | `dfb7604` (`HP-V1`) | Patch [`r02-fnew-run1.patch`](session-08/r02-fnew-run1.patch) *(nicht in Kundenrelease!)* | 🧪 Isolierter Vergleichslauf |

---

## 2. Kundenänderung `CR-02`: Versandregel `HP-V2` & Regression (`A1`–`A3`, `B1`–`B4`, `L8.1`, `L8.2`)

- **Änderungs-Issue & Auswirkungsanalyse:** [`client-02-quotation/issue_cr02.md`](https://github.com/Vanitas50/client-02-quotation/blob/main/issue_cr02.md) (Vorbereitungs-Commit `7394deb`).
- **Realer Factory-Lauf (`CR-02` über optimierte Dual-Model-Pipeline `agy-planner-35b` + `agy-coder-9b` auf lokalem Ollama):**
  - **Finaler Release-Workflow / Trace:** `7734602e-55ac-4669-ad0b-16818a7ea1ec` ([`evidence/session-08/7734602e-55ac-4669-ad0b-16818a7ea1ec.jsonl`](session-08/7734602e-55ac-4669-ad0b-16818a7ea1ec.jsonl)) · Manifest: [`cr02-delivery-manifest.json`](session-08/cr02-delivery-manifest.json) *(zuvor Single-Model-Erfolgslauf `1504009d` mit `qwen3.5:9b` [`16` Calls, `402,81 s`, `21,60 Cr.`, Commit `d0bebf8`] sowie ehrlich verbuchter Erstlauf `e47f8414` mit `num_ctx=8192` [`19,14 Cr.`])*.
  - **Metriken (Finaler Dual-Model-Release `7734602e`):** **`9` Calls · `204,79 s` Agenten-Laufzeit · `11,94 Credits`** (`11,9436 Cr.`, **−49 % Laufzeit** und **−45 % Kosten** gegenüber `1504009d`, `0` `unparseable`-Ausgaben; Early-Exit Pytest Gate mit `--maxfail=5` sparte 3 Review-Calls nach Versuch 1).
  - **Agentischer Produkt-Diff (`git diff 7394deb..9b0ea3e`):** Agent aktualisierte koordiniert `quotation.py` (`16` Zeilen), `app.py` (`12` Zeilen) und `static/index.html` (`6` Zeilen) auf `HP-V2`. Menschlicher Eingriff vorab: `issue_cr02.md` und die unabhängigen `HP-V2`-Prüftests (`test_quotation.py`, `test_api_webui.py`); manuelle Nacharbeit am Produktcode: `0 Zeilen (kompletter HP-V2-Umbau rein durch Factory-Agenten, 68/68 Tests grün)`.
  - **Iterative Dual-Model- & VRAM-Optimierungsreihe (Lars Boos, 64 GB RAM + RTX A2000 8 GB VRAM):** Vor dem finalen `68/68`-Erfolgslauf `7734602e` (`11,94 Cr.`) wurden 6 Entwicklungs-/Benchmark-Läufe mit `agy-planner-35b` + `agy-coder-7b` ehrlich dokumentiert und am Gate verworfen (`d928a77d` [`13,16 Cr.`], `270d14f4` [`23,37 Cr.`], `331e9cfe` [`518,07 s / 23,04 Cr.`], `053055e9` [`22,47 Cr.`], `d54935e8` [`248,59 s / 19,99 Cr.`], `ce3a9849` [`182,86 s / 13,06 Cr.`], Summe `115,10 Cr.`). Dadurch sank die Dual-Model-Laufzeit von `550,35 s` auf `204,79 s` bei vollen **`68 / 68 passed`** am Release **`HP-V2-v1.0` (`9b0ea3e`)**. *Grenze:* Zwischen den Läufen wurden mehrere Dinge gleichzeitig geändert (VRAM-Rollen, `json_mode`, Early-Exit-Gate, Coder-Modell `7b` → `9b`) und jede Stufe lief nur einmal (`n = 1`); die Laufzeitsenkung lässt sich daher keiner einzelnen Änderung ursächlich zuordnen.
- **Fachliche Grenzfälle im Code- & Ergebnis-Review (`Q06`, `Q10`, `Q11` – Kriterium `B1`):**
  1. **`Q06` (`HP-BOX × 200` – Rabatt vor Versandschwelle):** Listenbetrag `50.000` ct − 10 % Rabatt (`5.000` ct) = **`45.000` ct Warenwert**. Da `45.000 >= 40.000` ct, greift unter `HP-V2` Versandfreiheit (`shipping_cents = 0`, `total_cents = 45000` statt `46200` unter `HP-V1`).
  2. **`Q10` (`HP-FILM × 32` – Exakt auf der 400-€-Schwelle):** `32 × 1.250` ct = **`40.000` ct (`400,00 €`)**. Wegen *„ab einschließlich 400,00 Euro frei“* (`goods_net_cents >= 40000`) ist `shipping_cents = 0`, `total_cents = 40000`.
  3. **`Q11` (`HP-FILM × 31` – Knapp unter der Schwelle):** `31 × 1.250` ct = **`38.750` ct (`387,50 € < 400,00 €`)** $\rightarrow$ neuer Versand `shipping_cents = 1500` (`15,00 €`), `total_cents = 40250`.
- **Regressions-, Frisch-Checkout- & Manueller Mehrpositions-Review (`B2`–`B4`, `D1`):**
  - **Automatisierte Suite (`python -m pytest -v`):** **`68 passed`** (alle `Q01`–`Q14` mit unveränderten Positions-/Rabattwerten und neuen `HP-V2`-Summen, `Q06`/`Q10`/`Q11`-Grenztests, alle `E01`–`E10` Zurückweisungen, UI- & Export-Konsistenz).
  - **Frischer Checkout ohne Factory (`B4`):** Separater `git clone` von Tag `HP-V2-v1.0` außerhalb der Factory $\rightarrow$ `68 passed`.
  - **Menschlicher UI- & Export-Review (`B3`, `D1`):** Prüfer: `Lars Boos` am `2026-11-30` am Release-Commit `9b0ea3e` (Gate-Review-Zeit laut Trace `7734602e` und `costs/usage.csv`: `45,0 s`, `review_time_source="measured"`). Die frühere Freigabe vom `2026-11-29` (`90,0 s`) betraf den Single-Model-Stand `d0bebf8` (Lauf `1504009d`) und ist durch diesen Release ersetzt; der Tag `HP-V2-v1.0` zeigt jetzt auf `622413e` (enthält `9b0ea3e`). Die automatisierten UI-/API-/Export-Tests (`68 passed`) sowie der abgeschlossene Live-`uvicorn`-Check für **`Q12`** (`HP-BOX × 50` + `HP-TAPE × 10`) liefern über UI (`GET /`), `POST /api/quote` und `POST /api/quote/export` (`hansepack-angebot-HP-V2.json`) übereinstimmend `goods_net_cents: 15875`, `shipping_cents: 1500`, `total_cents: 17375`, `rule_version: "HP-V2"` sowie den Nettohinweis. Geprüfte Vorstufen-Warnungen sind explizit im `human_approval_event` (`reviewed_warnings`) dokumentiert.

---

## 3. Gezieltes Factory-Experiment `F-NEW-T8` gegen `R-02` (`A4`, `C1`–`C3`, `L8.3`)

Vollständiger 1-Seiten-Bericht & Rohdaten: **[`evidence/R02-comparison.md`](R02-comparison.md)** · Manifest: [`r02-fnew-manifest.json`](session-08/r02-fnew-manifest.json) · Patch: [`r02-fnew-run1.patch`](session-08/r02-fnew-run1.patch).

- **Kurzfassung:** Auf einer frischen, isolierten Kopie von `HP-V1` `Q-BASE` (`dfb7604`) mit identischem Modell (`ollama` / `qwen3.5:9b`) erreichte `F-BASE-T7` (`5ea9dada`) im unabhängigen R-02-Check **`2 / 4` Kriterien** (`12` Calls, `494,88 s`, `18,12 Cr.`, 28 Testfehler wegen `/api/quote`-Kopplung und fehlendem Test-Update), während `F-NEW-T8` (`2e9b7a3b-4423-4bd5-bc19-8c7b9336053a`) **`2 / 4` Kriterien** (`12` Calls, `418,69 s`, `17,28 Cr.`, `C2_DISPLAY_API_PRESERVED` und `C3_ERROR_HANDLING_PRESERVED` bestanden, Test ergänzt, `14 failed` wegen `num_ctx=8192` / Attempt-2-JSON-Parse-Fehler) erzielte. **Wichtig:** Der archivierte F-NEW-Patch [`r02-fnew-run1.patch`](session-08/r02-fnew-run1.patch) ändert nur die Testdateien (neue Asserts `calculation_note`), das Feld selbst wurde nicht eingebaut (`C1_EXPORT_NOTE FAILED`). Die `14 failed` sind genau diese neuen Asserts (Q01–Q14). Weniger rote Tests bedeuten hier also keine Verbesserung, sondern ein anderes Fehlerbild bei gleichem Ergebnis `2 / 4`.

---

## 4. Gesamtkosten-Bilanz T6–T8, Budgetabweichung & Drei Reuse-Antworten (`C4`, `L8.4`)

Vollständige Einzelbuchungen ohne doppelte Stunden: **[`costs/usage.csv`](../costs/usage.csv)**

### 4.1 Kumulierte Bilanz HansePack (Termine 6–8)

| Termin | Kundenlieferung & Review (Mensch + Agenten) | Experiment `R-02` (operativ, getrennt) | Factory-Entwicklung (`FACTORY-DEV`, getrennt) | CI-Läufe (`1 Cr./Run`) | Summe Termin |
| :--- | ---: | ---: | ---: | ---: | ---: |
| **Termin 6** (`HP-V1` Kern & Onboarding) | `158,33` M + `37,09` A = **`195,42 Cr.`** *(inkl. `75,00 Cr.` Projektstart)* | — | `75,00 Cr.` (`0,75 h` Registry & Guard) | `14,00 Cr.` *(14 Runs)* | **`284,42 Cr.`** |
| **Termin 7** (`HP-V1` Web-UI, Export & Gate) | `133,33` M + `87,36` A = **`220,69 Cr.`** *(inkl. Fault-Test & Fehllauf)* | `25,00` M + `18,12` A = **`43,12 Cr.`** | `50,00 Cr.` (`0,50 h` Gate-Tests T7) | `9,00 Cr.` *(9 Runs)* | **`322,81 Cr.`** |
| **Termin 8** (`CR-02` `HP-V2` & `F-NEW-T8`) | `53,75` M + `210,28` A = **`264,03 Cr.`** *(inkl. 2 CR-02-Nachläufe nach Release `39,71`, Dual-Model-Release `11,94`, Post-Pipeline Cost/Doc-Agent `2,79`, `qwen3.5:9b` `40,74` + 6 VRAM-Benchmarks `115,10`)* | `1,25` M + `17,28` A = **`18,53 Cr.`** | `300,00` M + `740,83` A = **`1.040,83 Cr.`** (`0,50 h` `F-NEW-T8` + Gate-Guard; `2,50 h` = `250,00 Cr.` `time_source=estimated` menschliche Dashboard-Zeit; 59 Werkzeug-Läufe: 40× Gemini Cloud `446,60`, 19× Ollama `294,23`) | `33,00 Cr.` *(33 Runs, inkl. 21 nachgebuchter T8-CI-Runs)* | **`1.356,39 Cr.`** |
| **GESAMT T6–T8** | **`680,14 Credits`** | **`61,65 Credits`** | **`1.165,83 Credits`** | **`56,00 Credits`** | **`1.963,62 Credits`** *(vollständig verbucht, inkl. geschätzter menschlicher Dashboard-Zeit & aller CI-Runs)* |

- **Budgetabweichung gegenüber Plan aus Termin 6 (`779,42 Credits` Gesamtplan = `279,42` T6 + `300,00` T7 + `200,00` T8-Reserve):**  
   `Ist 1.963,62 Credits vs. Plan 779,42 Credits -> Abweichung +1.184,20 Credits (+151,9 %).` Ursache: zu `990,83 Cr.` die 59 Werkzeug-Läufe (`740,83 Cr.`) inkl. `250,00 Cr.` (`2,50 h`, `time_source=estimated`) menschlicher Dashboard-Zeit (Dashboard, Doku-Agent, Feedback-Flow – Factory-/Projektmanager-Werkzeug, nicht Teil des Kundenprodukts), dazu die 6 Dual-Model-Benchmarks (`115,10 Cr.`). Ohne diese Werkzeug-Läufe & Dashboard-Zeit läge T6–T8 bei `972,79 Cr.` (+24,8 %, inkl. der zwei CR-02-Nachläufe und aller 33 T8-CI-Runs). *Korrektur:* Eine frühere Fassung zählte bei diesen Läufen die Orchestrator-Summenzeile doppelt; seit Commit `0003b93`/`c8a54d1` bucht `src/observability/cost_ledger.py` ohne Summenzeile, und die Pipeline bucht jeden Lauf automatisch und meldet den Stand gegen `costs/budget.yaml`. **Lehre & Konsequenz (aus Feedback Termin 8):** Ab sofort gilt ein strikter **Feature-Freeze für das Dashboard**; neue Factory-Funktionen werden erst nach gemessener Kosten-/Aufwands-Nutzen-Analyse pro akzeptiertem Kunden-Task und mit vorab budgetierter Freigabe entwickelt. *(Es wird kein Euro-Gewinn abgeleitet; Nordwerk [statisches HTML/CSS] und HansePack [Python/FastAPI-Rechenlogik] sind verschiedene Produkte und kein Vorher-/Nachher-Sparbenchmark.)*

### 4.2 Drei konkret belegte Antworten zu Wiederverwendung & Wirtschaftlichkeit (`C4`, `L8.4`)

1. **Welche Fähigkeit aus Nordwerk wurde in HansePack tatsächlich wiederverwendet?**  
   Der komplette **8-Rollen-LangGraph-Workflow inkl. deterministischem Qualitätsgate (`enforce_quality_gate`), Path-Traversal-/`.git`-Schutz (`write_target_text_file`) und JSONL-Cost-Tracing** ([`src/workflows/feature_pipeline.py`](../src/workflows/feature_pipeline.py), [`src/agents/common.py`](../src/agents/common.py), [`src/observability/tracing.py`](../src/observability/tracing.py)) wurde ohne Projekt-Fork direkt für HansePack übernommen. Konkreter Beleg: Dieselbe Funktion `enforce_quality_gate()`, die in Termin 4 bei Nordwerk defekte Kontakt-/Ankerlinks blockierte, verhinderte in Termin 7 (`dd27bc0e`, Branch `t7-fault-injection-q03`) zuverlässig die Freigabe des absichtlichen `Q03`-Rabattfehlers (`13700 != 13075` Cent).
2. **Welcher Aufwand blieb trotz Factory kundenspezifisch?**  
   Kundenspezifisch blieben **(a) das Domänen-Onboarding & Anforderungs-Engineering** (`75,00 Credits` in T6 für `issue_hp01.md`, `50,00 Credits` in T7 für `issue_hp02*.md`, sowie `issue_cr02.md` in T8), **(b) die Erstellung unabhängiger fachlicher Referenztests** (`test_quotation.py` und `test_api_webui.py` gegen `HansePack_Referenzfaelle.json` für `HP-V1` bzw. `HP-V2`, da Agenten ihre eigenen Rechenregeln nicht ungeprüft selbst abnehmen dürfen) und **(c) der manuelle UI-/Export- und Sicherheits-Review** durch benannte Teammitglieder (`33,33 Cr.` in T6, `83,33 Cr.` Review/Nacharbeit in T7).
3. **Welche Factory-Investition würden wir für einen dritten Kunden unbedingt beibehalten?**  
   Wir behalten drei zentrale Plattform-Investitionen (`175,00 Credits` menschliche `FACTORY-DEV`-Zeit in T6–T8; die Dashboard-Läufe zählen wir bewusst nicht als Pflicht-Investition) bei: **(1) die mandantenfähige Projekt-Registry mit striktem Isolations-Guard** ([`src/projects.py`](../src/projects.py), 9/9 Tests in [`test_project_separation_t6.py`](../tests/test_project_separation_t6.py) – ein dritter Kunde erfordert nur noch ~10 Zeilen Konfiguration), **(2) den autorisierten Multi-File-Support `F-NEW-T8`** ([`src/agents/backend_agent.py`](../src/agents/backend_agent.py), nötig sobald API, UI und Fachlogik gekoppelt sind) sowie **(3) das technisch erzwingende Test- & Warnungs-Gate** (`enforce_quality_gate` + `reviewed_warnings` in [`feature_pipeline.py`](../src/workflows/feature_pipeline.py)).

---

## 5. Übergabe & Wahrer Abnahmestatus (`B6`, `D1`, `D2`, `HP-AC09`)

- **Hinweis zum Dashboard:** `docs/dashboard/customer-agentic-dashboard.html` ist ein operatives Factory-Werkzeug für Projektleiter und Kunden (schnelles CI/CD, agiler Feedback-Flow, Kosten- & Dokumentationsübersicht) – kein Kundenprodukt und ohne Bonusanspruch; ausführliche Einordnung siehe [`docs/Review/Stellungnahme_Dashboard_und_CICD_Team_3.md`](../docs/Review/Stellungnahme_Dashboard_und_CICD_Team_3.md). Dort angezeigte Rubrik-Punkte (z. B. „A1 (10/10)“) sind Selbsteinschätzung, keine Bewertung; maßgeblich sind diese Datei und die verlinkten Belege.

- **Übergabedokument im Produkt-Repo:** [`client-02-quotation/HANDOVER_HP_V2.md`](https://github.com/Vanitas50/client-02-quotation/blob/main/HANDOVER_HP_V2.md) & [`README.md`](https://github.com/Vanitas50/client-02-quotation/blob/main/README.md).
- **Technischer Freigabestatus (Team 3):** `✅ Technisch freigegeben (Lars Boos, 2026-11-30, 68/68 Tests grün, Fresh-Clone & Live-uvicorn-Check Q12 verifiziert)` *(am Dual-Model-Release-Commit `9b0ea3e`, Tag `HP-V2-v1.0`)*.
- **Formale Kundenabnahme (Dozent in Rolle HansePack):** ⏳ **Ausstehend** *(Entscheidung erfolgt in der Kundendemo Termin 8; keine Selbstbehauptung „vom Kunden akzeptiert“)*.
- **Offene Arbeit / Restpunkte:** (1) Formale Kundenabnahme durch den Dozenten im Termin. (2) Kosmetik im Produkt: Docstring in `quotation.py` (Zeile 39) nennt noch „Standard: HP-V1“; das Verhalten ist per Tests `HP-V2`, Korrektur folgt in einem eigenen Patch-Release. (3) Nettohinweis steht in UI und Handover, im JSON-Export gibt es kein eigenes Feld dafür (wie in `HP-V1`). (4) R-02 mit `F-NEW-T8` und `num_ctx=32768` erneut und mehrfach (`n ≥ 3`) laufen lassen, bevor eine Wirkung behauptet wird. (5) Formelle Rückmeldung der Kursleitung zum Gemini-Verlängerungsantrag (Termine 6–8, [`docs/GEMINI_PROVIDER_WAIVER.md`](../docs/GEMINI_PROVIDER_WAIVER.md)); neue Läufe bucht die Pipeline automatisch über `src/observability/cost_ledger.py`, und ohne Freigabe gilt strikter Betrieb auf lokalem Ollama / HAW-ICC. (6) Vorstufen-Agenten (`requirements_agent`, `architect_agent`) auf `json_mode=True` als separates, isoliertes Folge-Experiment (1 Intervention pro Tag).
