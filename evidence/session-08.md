# Evidence Session 8 – Versandänderung `CR-02` (`HP-V2`), `R-02`-Vergleich & Gesamtbilanz T6–T8

**Team:** PepeGroup (Team 3: David Pisarkiewicz, Maxim Bers, Lars Boos, Mehrose Farooq)  
**Datum:** 2026-11-30  
**Kunde:** HansePack Handelsgesellschaft (fiktiv) · **Projekt-ID:** `client-02`  
**Session:** `session-08` · **Gelieferte Regelversion:** **`HP-V2`** (`CR-02`)  
**Provider:** **100 % lokales Ollama (`qwen3.5:9b` sowie die von Lars Boos auf Projektcases feingetunte Dual-Model-Pipeline `agy-planner-35b` + `agy-coder-7b`)** – keine externen Cloud-Tokens in T7/T8.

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
| **Produkt 02 Release (`HP-V2`, `CR-02`)** | `Vanitas50/client-02-quotation` (`main`) | `7394deb` (`issue_cr02.md` & `HP-V2`-Tests) | **`d0bebf8`** Code / **`7c225e5`** Handover (Tag: **`HP-V2-v1.0`**) | ✅ `68 passed`, frischer Checkout ohne Factory geprüft |
| **Isolierter Fehlerstand (aus T7)** | `Vanitas50/client-02-quotation` (`t7-fault-injection-q03`) | `d0b16d5` | `e91db5c` *(nicht in `main`!)* | ⛔ Isolierter Negativ-Nachweis |
| **Factory-Baseline (`F-BASE-T7`)** | `BohdanBerlev/agentic_ai_peppe` | `dde1ea1` | **`0d3a93a`** (Tag: **`F-BASE-T7`**) | ✅ Basis vor T8-Intervention |
| **Factory-Verbesserung (`F-NEW-T8`)** | `BohdanBerlev/agentic_ai_peppe` (`main`) | `6e6429d` | **`723a7a4`** (Tag **`F-NEW-T8`** auf `36a9dd4` + Dual-Model/Gate/Evidence) | ✅ `15 passed` (`test_factory_fnew_t8.py` + `test_backend_agent.py`) |
| **Isoliertes `R-02`-Experiment (T8)** | Temp-Klon von `Q-BASE` (`dfb7604`) | `dfb7604` (`HP-V1`) | Patch [`r02-fnew-run1.patch`](session-08/r02-fnew-run1.patch) *(nicht in Kundenrelease!)* | 🧪 Isolierter Vergleichslauf |

---

## 2. Kundenänderung `CR-02`: Versandregel `HP-V2` & Regression (`A1`–`A3`, `B1`–`B4`, `L8.1`, `L8.2`)

- **Änderungs-Issue & Auswirkungsanalyse:** [`client-02-quotation/issue_cr02.md`](https://github.com/Vanitas50/client-02-quotation/blob/main/issue_cr02.md) (Vorbereitungs-Commit `7394deb`).
- **Realer Factory-Lauf (`CR-02` über `F-NEW-T8` auf lokalem Ollama `qwen3.5:9b`):**
  - **Workflow-ID / Trace:** `1504009d-3cc5-45e8-930e-bde28d3df30c` ([`evidence/session-08/1504009d-3cc5-45e8-930e-bde28d3df30c.jsonl`](session-08/1504009d-3cc5-45e8-930e-bde28d3df30c.jsonl)) · Manifest: [`cr02-delivery-manifest.json`](session-08/cr02-delivery-manifest.json) *(zuvor ein ehrlich verbuchter Fehllauf `e47f8414-eb95-48fa-979c-de5d7025a19e` mit `num_ctx=8192`, `16` Calls, `208,35 s`, `19,14 Cr.`, Prompt-Truncation ohne Diff)*.
  - **Metriken (Erfolgslauf mit `LLM_NUM_CTX=32768`):** `16` Calls · `402,81 s` Agenten-Laufzeit · **`21,60 Credits`** (`21,6004 Cr.`, Gesamt-Agentenkosten `CR-02` inkl. Erstlauf: `40,74 Cr.`).
  - **Agentischer Produkt-Diff (`git diff 7394deb..d0bebf8`):** Agent aktualisierte koordiniert `quotation.py` (`18` Zeilen), `app.py` (`12` Zeilen) und `static/index.html` (`14` Zeilen) auf `HP-V2`. Menschlicher Eingriff vorab: `issue_cr02.md` und die unabhängigen `HP-V2`-Prüftests (`test_quotation.py`, `test_api_webui.py`); manuelle Nacharbeit am Produktcode: `0 Zeilen (kompletter HP-V2-Umbau rein durch Factory-Agenten, 68/68 Tests sofort grün)`.
  - **Dual-Model-Evaluation (`agy-planner-35b` + `agy-coder-7b`, Lars Boos):** Zusätzlich wurden 4 Evaluationsläufe mit der projektbezogen feingetunten Dual-Model-Pipeline gefahren (`d928a77d` [`13,16 Cr.`], `270d14f4` [`23,37 Cr.`], `331e9cfe` [`23,04 Cr.`, 3 Dateien editiert, `25 passed / 43 failed`], `053055e9` [`22,47 Cr.`, Einrückungs-Bug in `_apply_surgical_edit`], gesamt `82,04 Cr.`). Alle 4 Dual-Model-Läufe wurden am Human Gate mit `changes_requested` verworfen und ehrlich abgerechnet; die zwei gefundenen Factory-Lücken (Partial-Edit-Handling & Einrückungs-Fallback in [`src/agents/backend_agent.py`](../src/agents/backend_agent.py)) wurden behoben, während das Kundenrelease **`HP-V2-v1.0` (`d0bebf8`)** unverändert auf dem 100 %-grünen `qwen3.5:9b`-Lauf (`1504009d`) basiert.
- **Fachliche Grenzfälle im Code- & Ergebnis-Review (`Q06`, `Q10`, `Q11` – Kriterium `B1`):**
  1. **`Q06` (`HP-BOX × 200` – Rabatt vor Versandschwelle):** Listenbetrag `50.000` ct − 10 % Rabatt (`5.000` ct) = **`45.000` ct Warenwert**. Da `45.000 >= 40.000` ct, greift unter `HP-V2` Versandfreiheit (`shipping_cents = 0`, `total_cents = 45000` statt `46200` unter `HP-V1`).
  2. **`Q10` (`HP-FILM × 32` – Exakt auf der 400-€-Schwelle):** `32 × 1.250` ct = **`40.000` ct (`400,00 €`)**. Wegen *„ab einschließlich 400,00 Euro frei“* (`goods_net_cents >= 40000`) ist `shipping_cents = 0`, `total_cents = 40000`.
  3. **`Q11` (`HP-FILM × 31` – Knapp unter der Schwelle):** `31 × 1.250` ct = **`38.750` ct (`387,50 € < 400,00 €`)** $\rightarrow$ neuer Versand `shipping_cents = 1500` (`15,00 €`), `total_cents = 40250`.
- **Regressions-, Frisch-Checkout- & Manueller Mehrpositions-Review (`B2`–`B4`, `D1`):**
  - **Automatisierte Suite (`python -m pytest -v`):** **`68 passed`** (alle `Q01`–`Q14` mit unveränderten Positions-/Rabattwerten und neuen `HP-V2`-Summen, `Q06`/`Q10`/`Q11`-Grenztests, alle `E01`–`E10` Zurückweisungen, UI- & Export-Konsistenz).
  - **Frischer Checkout ohne Factory (`B4`):** Separater `git clone` von Tag `HP-V2-v1.0` außerhalb der Factory $\rightarrow$ `68 passed`.
  - **Menschlicher UI- & Export-Review (`B3`, `D1`):** Prüfer: `Lars Boos` am `2026-11-30` (gemessene Gate-Review-Zeit: `90,0 s`, `review_time_source="measured"`). Die automatisierten UI-/API-/Export-Tests (`68 passed`) sowie der abgeschlossene Live-`uvicorn`-Check für **`Q12`** (`HP-BOX × 50` + `HP-TAPE × 10`) liefern über UI (`GET /`), `POST /api/quote` und `POST /api/quote/export` (`hansepack-angebot-HP-V2.json`) übereinstimmend `goods_net_cents: 15875`, `shipping_cents: 1500`, `total_cents: 17375`, `rule_version: "HP-V2"` sowie den Nettohinweis. Geprüfte Vorstufen-Warnungen sind explizit im `human_approval_event` (`reviewed_warnings`) dokumentiert.

---

## 3. Gezieltes Factory-Experiment `F-NEW-T8` gegen `R-02` (`A4`, `C1`–`C3`, `L8.3`)

Vollständiger 1-Seiten-Bericht & Rohdaten: **[`evidence/R02-comparison.md`](R02-comparison.md)** · Manifest: [`r02-fnew-manifest.json`](session-08/r02-fnew-manifest.json) · Patch: [`r02-fnew-run1.patch`](session-08/r02-fnew-run1.patch).

- **Kurzfassung:** Auf einer frischen, isolierten Kopie von `HP-V1` `Q-BASE` (`dfb7604`) mit identischem Modell (`ollama` / `qwen3.5:9b`) erreichte `F-BASE-T7` (`5ea9dada`) im unabhängigen R-02-Check **`2 / 4` Kriterien** (`12` Calls, `494,88 s`, `18,12 Cr.`, 28 Testfehler wegen `/api/quote`-Kopplung und fehlendem Test-Update), während `F-NEW-T8` (`2e9b7a3b-4423-4bd5-bc19-8c7b9336053a`) **`2 / 4` Kriterien** (`12` Calls, `418,69 s`, `17,28 Cr.`, `C2_DISPLAY_API_PRESERVED` und `C3_ERROR_HANDLING_PRESERVED` bestanden, Test ergänzt, `14 failed` wegen `num_ctx=8192` / Attempt-2-JSON-Parse-Fehler) erzielte.

---

## 4. Gesamtkosten-Bilanz T6–T8, Budgetabweichung & Drei Reuse-Antworten (`C4`, `L8.4`)

Vollständige Einzelbuchungen ohne doppelte Stunden: **[`costs/usage.csv`](../costs/usage.csv)**

### 4.1 Kumulierte Bilanz HansePack (Termine 6–8)

| Termin | Kundenlieferung & Review (Mensch + Agenten) | Experiment `R-02` (operativ, getrennt) | Factory-Entwicklung (`FACTORY-DEV`, getrennt) | CI-Läufe (`1 Cr./Run`) | Summe Termin |
| :--- | ---: | ---: | ---: | ---: | ---: |
| **Termin 6** (`HP-V1` Kern & Onboarding) | `158,33` M + `37,09` A = **`195,42 Cr.`** *(inkl. `75,00 Cr.` Projektstart)* | — | `75,00 Cr.` (`0,75 h` Registry & Guard) | `14,00 Cr.` *(14 Runs)* | **`284,42 Cr.`** |
| **Termin 7** (`HP-V1` Web-UI, Export & Gate) | `133,33` M + `87,36` A = **`220,69 Cr.`** *(inkl. Fault-Test & Fehllauf)* | `25,00` M + `18,12` A = **`43,12 Cr.`** | `50,00 Cr.` (`0,50 h` Gate-Tests T7) | `9,00 Cr.` *(9 Runs)* | **`322,81 Cr.`** |
| **Termin 8** (`CR-02` `HP-V2` & `F-NEW-T8`) | `52,50` M + `122,79` A = **`175,29 Cr.`** *(inkl. `19,14` Erstlauf, `21,60` Erfolgslauf `qwen3.5:9b` + `82,04` Dual-Model-Evaluation `agy-planner-35b`/`agy-coder-7b`)* | `1,25` M + `17,28` A = **`18,53 Cr.`** | `50,00 Cr.` (`0,50 h` `F-NEW-T8` + Gate-Guard) | `2,00 Cr.` *(2 Runs)* | **`245,82 Cr.`** |
| **GESAMT T6–T8** | **`591,40 Credits`** | **`61,65 Credits`** | **`175,00 Credits`** | **`25,00 Credits`** | **`853,05 Credits`** |

- **Budgetabweichung gegenüber Plan aus Termin 6 (`779,42 Credits` Gesamtplan = `279,42` T6 + `300,00` T7 + `200,00` T8-Reserve):**  
  `Ist 853,05 Credits vs. Plan 779,42 Credits -> Abweichung +73,63 Credits (+9,45 %), begründet durch die vollständige, ehrliche Verbuchung der 4 Dual-Model-Finetuning-Evaluationsläufe (82,04 Cr., agy-planner-35b + agy-coder-7b), des ersten CR-02-Fehllaufs mit num_ctx=8192 (19,14 Cr.) sowie des isolierten R-02-Experiments (18,53 Cr.).` *(Wichtig: Es wird kein Euro-Gewinn abgeleitet; Nordwerk [statisches HTML/CSS] und HansePack [deterministische Python/FastAPI-Rechenlogik] sind fachlich verschiedene Produkte und werden nicht als direkter Vorher-/Nachher-Sparbenchmark fehlinterpretiert).*

### 4.2 Drei konkret belegte Antworten zu Wiederverwendung & Wirtschaftlichkeit (`C4`, `L8.4`)

1. **Welche Fähigkeit aus Nordwerk wurde in HansePack tatsächlich wiederverwendet?**  
   Der komplette **8-Rollen-LangGraph-Workflow inkl. deterministischem Qualitätsgate (`enforce_quality_gate`), Path-Traversal-/`.git`-Schutz (`write_target_text_file`) und JSONL-Cost-Tracing** ([`src/workflows/feature_pipeline.py`](../src/workflows/feature_pipeline.py), [`src/agents/common.py`](../src/agents/common.py), [`src/observability/tracing.py`](../src/observability/tracing.py)) wurde ohne Projekt-Fork direkt für HansePack übernommen. Konkreter Beleg: Dieselbe Funktion `enforce_quality_gate()`, die in Termin 4 bei Nordwerk defekte Kontakt-/Ankerlinks blockierte, verhinderte in Termin 7 (`dd27bc0e`, Branch `t7-fault-injection-q03`) zuverlässig die Freigabe des absichtlichen `Q03`-Rabattfehlers (`13700 != 13075` Cent).
2. **Welcher Aufwand blieb trotz Factory kundenspezifisch?**  
   Kundenspezifisch blieben **(a) das Domänen-Onboarding & Anforderungs-Engineering** (`75,00 Credits` in T6 für `issue_hp01.md`, `50,00 Credits` in T7 für `issue_hp02*.md`, sowie `issue_cr02.md` in T8), **(b) die Erstellung unabhängiger fachlicher Referenztests** (`test_quotation.py` und `test_api_webui.py` gegen `HansePack_Referenzfaelle.json` für `HP-V1` bzw. `HP-V2`, da Agenten ihre eigenen Rechenregeln nicht ungeprüft selbst abnehmen dürfen) und **(c) der manuelle UI-/Export- und Sicherheits-Review** durch benannte Teammitglieder (`33,33 Cr.` in T6, `83,33 Cr.` Review/Nacharbeit in T7).
3. **Welche Factory-Investition würden wir für einen dritten Kunden unbedingt beibehalten?**  
   Wir behalten drei zentrale Plattform-Investitionen (`175,00 Credits` `FACTORY-DEV` in T6–T8) bei: **(1) die mandantenfähige Projekt-Registry mit striktem Isolations-Guard** ([`src/projects.py`](../src/projects.py), 9/9 Tests in [`test_project_separation_t6.py`](../tests/test_project_separation_t6.py) – ein dritter Kunde erfordert nur noch ~10 Zeilen Konfiguration), **(2) den autorisierten Multi-File-Support `F-NEW-T8`** ([`src/agents/backend_agent.py`](../src/agents/backend_agent.py), nötig sobald API, UI und Fachlogik gekoppelt sind) sowie **(3) das technisch erzwingende Test- & Warnungs-Gate** (`enforce_quality_gate` + `reviewed_warnings` in [`feature_pipeline.py`](../src/workflows/feature_pipeline.py)).

---

## 5. Übergabe & Wahrer Abnahmestatus (`B6`, `D1`, `D2`, `HP-AC09`)

- **Übergabedokument im Produkt-Repo:** [`client-02-quotation/HANDOVER_HP_V2.md`](https://github.com/Vanitas50/client-02-quotation/blob/main/HANDOVER_HP_V2.md) & [`README.md`](https://github.com/Vanitas50/client-02-quotation/blob/main/README.md).
- **Technischer Freigabestatus (Team 3):** `✅ Technisch freigegeben (Lars Boos, 2026-11-29, 68/68 Tests grün, Fresh-Clone verifiziert)` *(am Release-Commit `d0bebf8`, Tag `HP-V2-v1.0`)*.
- **Formale Kundenabnahme (Dozent in Rolle HansePack):** ⏳ **Ausstehend** *(Entscheidung erfolgt in der Kundendemo Termin 8; keine Selbstbehauptung „vom Kunden akzeptiert“)*.
- **Offene Arbeit / Restpunkte:** Formale Kundenabnahme durch den Dozenten im Termin; nachgelagerte Umstellung der Vorstufen-Agenten (`requirements_agent`, `architect_agent`) auf `json_mode=True` als separates Folge-Experiment für künftige Projekte.
