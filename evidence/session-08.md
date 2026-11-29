# Evidence Session 8 – Versandänderung `CR-02` (`HP-V2`), `R-02`-Vergleich & Gesamtbilanz T6–T8

**Team:** PepeGroup (Team 3: David Pisarkiewicz, Maxim Bers, Lars Boos, Mehrose Farooq)  
**Datum:** 2026-11-30  
**Kunde:** HansePack Handelsgesellschaft (fiktiv) · **Projekt-ID:** `client-02`  
**Session:** `session-08` · **Gelieferte Regelversion:** **`HP-V2`** (`CR-02`)  
**Provider:** **100 % lokales Ollama (`qwen3.5:9b`, `temperature=0.0`, `num_ctx=8192`)** – keine externen Cloud-Tokens in T7/T8.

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
| **Produkt 02 Release (`HP-V2`, `CR-02`)** | `Vanitas50/client-02-quotation` (`main`) | `7394deb` (`issue_cr02.md` & `HP-V2`-Tests) | **`<CR02_RELEASE_COMMIT>`** (Tag: **`HP-V2-v1.0`**) | ✅ `68 passed`, frischer Checkout ohne Factory geprüft |
| **Isolierter Fehlerstand (aus T7)** | `Vanitas50/client-02-quotation` (`t7-fault-injection-q03`) | `d0b16d5` | `e91db5c` *(nicht in `main`!)* | ⛔ Isolierter Negativ-Nachweis |
| **Factory-Baseline (`F-BASE-T7`)** | `BohdanBerlev/agentic_ai_peppe` | `dde1ea1` | **`0d3a93a`** (Tag: **`F-BASE-T7`**) | ✅ Basis vor T8-Intervention |
| **Factory-Verbesserung (`F-NEW-T8`)** | `BohdanBerlev/agentic_ai_peppe` (`main`) | `6e6429d` | **`71d57f5`** (Tag: **`F-NEW-T8`**) | ✅ `98 passed, 2 skipped` (`pytest`) |
| **Isoliertes `R-02`-Experiment (T8)** | Temp-Klon von `Q-BASE` (`dfb7604`) | `dfb7604` (`HP-V1`) | Patch [`r02-fnew-run1.patch`](session-08/r02-fnew-run1.patch) *(nicht in Kundenrelease!)* | 🧪 Isolierter Vergleichslauf |

---

## 2. Kundenänderung `CR-02`: Versandregel `HP-V2` & Regression (`A1`–`A3`, `B1`–`B4`, `L8.1`, `L8.2`)

- **Änderungs-Issue & Auswirkungsanalyse:** [`client-02-quotation/issue_cr02.md`](https://github.com/Vanitas50/client-02-quotation/blob/main/issue_cr02.md) (Vorbereitungs-Commit `7394deb`).
- **Realer Factory-Lauf (`CR-02` über `F-NEW-T8` auf lokalem Ollama `qwen3.5:9b`):**
  - **Workflow-ID / Trace:** `<CR02_WF_ID>` ([`evidence/session-08/<CR02_WF_ID>.jsonl`](session-08/)) · Manifest: [`cr02-delivery-manifest.json`](session-08/cr02-delivery-manifest.json).
  - **Metriken:** `<CR02_CALLS>` Calls · `<CR02_DURATION> s` Agenten-Laufzeit · **`<CR02_CREDITS> Credits`**.
  - **Agentischer Produkt-Diff (`git diff <CR02_PREP_COMMIT>..<CR02_RELEASE_COMMIT>`):** Agent aktualisierte koordiniert `quotation.py`, `app.py` und `static/index.html` auf `HP-V2`. Menschlicher Eingriff vorab: `issue_cr02.md` und die unabhängigen `HP-V2`-Prüftests (`test_quotation.py`, `test_api_webui.py`); manuelle Nacharbeit am Produktcode: `<CR02_MANUAL_REWORK>`.
- **Fachliche Grenzfälle im Code- & Ergebnis-Review (`Q06`, `Q10`, `Q11` – Kriterium `B1`):**
  1. **`Q06` (`HP-BOX × 200` – Rabatt vor Versandschwelle):** Listenbetrag `50.000` ct − 10 % Rabatt (`5.000` ct) = **`45.000` ct Warenwert**. Da `45.000 >= 40.000` ct, greift unter `HP-V2` Versandfreiheit (`shipping_cents = 0`, `total_cents = 45000` statt `46200` unter `HP-V1`).
  2. **`Q10` (`HP-FILM × 32` – Exakt auf der 400-€-Schwelle):** `32 × 1.250` ct = **`40.000` ct (`400,00 €`)**. Wegen *„ab einschließlich 400,00 Euro frei“* (`goods_net_cents >= 40000`) ist `shipping_cents = 0`, `total_cents = 40000`.
  3. **`Q11` (`HP-FILM × 31` – Knapp unter der Schwelle):** `31 × 1.250` ct = **`38.750` ct (`387,50 € < 400,00 €`)** $\rightarrow$ neuer Versand `shipping_cents = 1500` (`15,00 €`), `total_cents = 40250`.
- **Regressions-, Frisch-Checkout- & Manueller Mehrpositions-Review (`B2`–`B4`, `D1`):**
  - **Automatisierte Suite (`python -m pytest -v`):** **`68 passed`** (alle `Q01`–`Q14` mit unveränderten Positions-/Rabattwerten und neuen `HP-V2`-Summen, `Q06`/`Q10`/`Q11`-Grenztests, alle `E01`–`E10` Zurückweisungen, UI- & Export-Konsistenz).
  - **Frischer Checkout ohne Factory (`B4`):** Separater `git clone` von Tag `HP-V2-v1.0` außerhalb der Factory $\rightarrow$ `68 passed`.
  - **Menschlicher UI- & Export-Review (`B3`, `D1`):** Prüfer: `<CR02_REVIEWER>` am `<CR02_TIMESTAMP>` (gemessene Gate-Review-Zeit: `<CR02_REVIEW_SEC> s`, `review_time_source="measured"`). Mehrpositionsfall **`Q12`** (`HP-BOX × 50` + `HP-TAPE × 10`) im Browser berechnet und `hansepack-angebot-HP-V2.json` heruntergeladen: Anzeige und JSON-Export zeigen übereinstimmend `goods_net_cents: 15875`, `shipping_cents: 1500`, `total_cents: 17375`, `rule_version: "HP-V2"` sowie den Nettohinweis. Geprüfte Vorstufen-Warnungen sind explizit im `human_approval_event` (`reviewed_warnings`) dokumentiert.

---

## 3. Gezieltes Factory-Experiment `F-NEW-T8` gegen `R-02` (`A4`, `C1`–`C3`, `L8.3`)

Vollständiger 1-Seiten-Bericht & Rohdaten: **[`evidence/R02-comparison.md`](R02-comparison.md)** · Manifest: [`r02-fnew-manifest.json`](session-08/r02-fnew-manifest.json) · Patch: [`r02-fnew-run1.patch`](session-08/r02-fnew-run1.patch).

- **Kurzfassung:** Auf einer frischen, isolierten Kopie von `HP-V1` `Q-BASE` (`dfb7604`) mit identischem Modell (`ollama` / `qwen3.5:9b`) erreichte `F-BASE-T7` (`5ea9dada`) im unabhängigen R-02-Check **`2 / 4` Kriterien** (`12` Calls, `494,88 s`, `18,12 Cr.`, 28 Testfehler wegen `/api/quote`-Kopplung und fehlendem Test-Update), während `F-NEW-T8` (`<R02_FNEW_WF_ID>`) **`<R02_PASSED_COUNT> / 4` Kriterien** (`<R02_FNEW_CALLS>` Calls, `<R02_FNEW_DURATION> s`, `<R02_FNEW_CREDITS> Cr.`) erzielte.

---

## 4. Gesamtkosten-Bilanz T6–T8, Budgetabweichung & Drei Reuse-Antworten (`C4`, `L8.4`)

Vollständige Einzelbuchungen ohne doppelte Stunden: **[`costs/usage.csv`](../costs/usage.csv)**

### 4.1 Kumulierte Bilanz HansePack (Termine 6–8)

| Termin | Kundenlieferung & Review (Mensch + Agenten) | Experiment `R-02` (operativ, getrennt) | Factory-Entwicklung (`FACTORY-DEV`, getrennt) | CI-Läufe (`1 Cr./Run`) | Summe Termin |
| :--- | ---: | ---: | ---: | ---: | ---: |
| **Termin 6** (`HP-V1` Kern & Onboarding) | `158,33` M + `37,09` A = **`195,42 Cr.`** *(inkl. `75,00 Cr.` Projektstart)* | — | `75,00 Cr.` (`0,75 h` Registry & Guard) | `14,00 Cr.` *(14 Runs)* | **`284,42 Cr.`** |
| **Termin 7** (`HP-V1` Web-UI, Export & Gate) | `133,33` M + `87,36` A = **`220,69 Cr.`** *(inkl. Fault-Test & Fehllauf)* | `25,00` M + `18,12` A = **`43,12 Cr.`** | `50,00 Cr.` (`0,50 h` Gate-Tests T7) | `9,00 Cr.` *(9 Runs)* | **`322,81 Cr.`** |
| **Termin 8** (`CR-02` `HP-V2` & `F-NEW-T8`) | `<T8_DELIV_HUMAN>` M + `<CR02_CREDITS>` A = **`<T8_DELIV_SUM> Cr.`** | `<T8_EXP_HUMAN>` M + `<R02_FNEW_CREDITS>` A = **`<T8_EXP_SUM> Cr.`** | `50,00 Cr.` (`0,50 h` `F-NEW-T8` + Gate-Guard) | `<T8_CI_CREDITS> Cr.` | **`<T8_TOTAL_SUM> Cr.`** |
| **GESAMT T6–T8** | **`<T68_DELIV_SUM> Credits`** | **`<T68_EXP_SUM> Credits`** | **`175,00 Credits`** | **`<T68_CI_SUM> Credits`** | **`<T68_GRAND_TOTAL> Credits`** |

- **Budgetabweichung gegenüber Plan aus Termin 6 (`779,42 Credits` Gesamtplan = `279,42` T6 + `300,00` T7 + `200,00` T8-Reserve):**  
  `<T68_BUDGET_ANALYSIS>` *(Wichtig: Es wird kein Euro-Gewinn abgeleitet; Nordwerk [statisches HTML/CSS] und HansePack [deterministische Python/FastAPI-Rechenlogik] sind fachlich verschiedene Produkte und werden nicht als direkter Vorher-/Nachher-Sparbenchmark fehlinterpretiert).*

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
- **Technischer Freigabestatus (Team 3):** `<CR02_TECH_APPROVAL_STATUS>` *(am Release-Commit `<CR02_RELEASE_COMMIT>`, Tag `HP-V2-v1.0`)*.
- **Formale Kundenabnahme (Dozent in Rolle HansePack):** ⏳ **Ausstehend** *(Entscheidung erfolgt in der Kundendemo Termin 8; keine Selbstbehauptung „vom Kunden akzeptiert“)*.
- **Offene Arbeit / Restpunkte:** Formale Kundenabnahme durch den Dozenten im Termin; nachgelagerte Umstellung der Vorstufen-Agenten (`requirements_agent`, `architect_agent`) auf `json_mode=True` als separates Folge-Experiment für künftige Projekte.
