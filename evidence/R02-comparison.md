# R-02 Experiment-Vergleich: `F-BASE-T7` vs. `F-NEW-T8` auf `HP-V1 Q-BASE`

**Team:** PepeGroup (Team 3: David Pisarkiewicz, Maxim Bers, Lars Boos, Mehrose Farooq) · **Session:** `session-08`  
**Lernziel:** `L8.3` (Kriterien `A4`, `C1`, `C2`, `C3`) – Gezielte Einzel-Intervention unter identischen Bedingungen prüfen

---

## 1. Versuchsmanifest & Kontrollierte Bedingungen (`C1`)

Gemäß Feedback aus Termin 7 wurde für `F-NEW-T8` **ausschließlich EINE einzige Factory-Intervention** umgesetzt (**Autorisierter Multi-File-Support im `backend_agent`**); auf den zweiten ursprünglich angedachten Eingriff (`JSON-Repair-Retry` im `requirements_agent`) wurde bewusst verzichtet, um Kausalität nicht zu vermischen.

| Merkmal | Vorher-Variante (`R-02-BASELINE-1`, Termin 7) | Nachher-Variante (`R-02-FNEW-1`, Termin 8) |
| :--- | :--- | :--- |
| **Factory-Commit & Tag** | **`0d3a93a`** (Tag: **`F-BASE-T7`**) | **`71d57f5`** (Tag: **`F-NEW-T8`**); Lauf auf `36a9dd4` = `71d57f5` + reiner Doku-Commit, gleicher Code |
| **Gezielte Intervention (`A4`)** | *Keine* (`backend_agent` kann nur `input_files[0]` lesen/schreiben) | **Nur Multi-File-Editing in [`src/agents/backend_agent.py`](../src/agents/backend_agent.py)** (`input_files`: `quotation.py`, `app.py`, `test_quotation.py`, `test_api_webui.py`) |
| **Produkt-Ausgangsstand** | Frischer Checkout von **`Q-BASE`** (`dfb7604`, **`HP-V1`**, `git status` clean) | Frischer Checkout von **demselben `Q-BASE`** (`dfb7604`, **`HP-V1`**, `git status` clean) |
| **Provider / Modell / Parameter** | `ollama` / `qwen3.5:9b` (`temp=0.0`, `num_ctx=8192`, `max_retries=2`) | `ollama` / `qwen3.5:9b` (`temp=0.0`, `num_ctx=8192`, `max_retries=2`) *(100 % identisch)* |
| **Aufgabe (`R-02`)** | `calculation_note: "Net amounts; shipping shown separately."` im JSON-Export + Test, Bestand erhalten | Identische `R-02`-Aufgabe ohne Vorher-Patch oder Lösungsübernahme |
| **Unabhängiger Abnahmecheck** | [`scripts/r02_independent_acceptance.py`](../scripts/r02_independent_acceptance.py) $\rightarrow$ [`r02-baseline-independent-check.json`](session-08/r02-baseline-independent-check.json) | Identisches Skript $\rightarrow$ [`r02-fnew-independent-check.json`](session-08/r02-fnew-independent-check.json) |
| **Trace & archivierter Patch** | [`session-07/5ea9dada...jsonl`](session-07/5ea9dada-74fb-4760-b579-85e031910e78.jsonl) · [`r02-baseline-run1.patch`](session-07/r02-baseline-run1.patch) | [`session-08/2e9b7a3b...jsonl`](session-08/2e9b7a3b-4423-4bd5-bc19-8c7b9336053a.jsonl) · [`r02-fnew-run1.patch`](session-08/r02-fnew-run1.patch) *(nicht in `main` gemergt!)* |

---

## 2. Gemessene Vorher-/Nachher-Rohdaten (`C2`)

| Messgröße | `R-02-BASELINE-1` (`F-BASE-T7`) | `R-02-FNEW-1` (`F-NEW-T8`) | Veränderung ($\Delta$) |
| :--- | :---: | :---: | :---: |
| **Unabhängiger Check `C1_EXPORT_NOTE`** (`calculation_note` im Export) | ✅ `PASSED` | ❌ `FAILED` *(fehlte in `export_quote_json` / `/api/quote/export`)* | verschlechtert (`PASSED` $\rightarrow$ `FAILED`) |
| **Unabhängiger Check `C2_DISPLAY_API_PRESERVED`** (`/api/quote` unverändert) | ❌ `FAILED` *(Leak über `build_export_payload` in `app.py`)* | ✅ `PASSED` *(`/api/quote` blieb unverändert)* | verbessert (`FAILED` $\rightarrow$ `PASSED`) |
| **Unabhängiger Check `C3_ERROR_HANDLING_PRESERVED`** (`E01`–`E10`) | ✅ `PASSED` | ✅ `PASSED` | unverändert |
| **Unabhängiger Check `C4_AGENT_TEST_AND_PYTEST_GREEN`** | ❌ `FAILED` *(kein neuer Test; `28 failed, 36 passed`)* | ❌ `FAILED` *(`has_calculation_note_test: true`; `14 failed, 50 passed`, JSON-Parse-Fehler Attempt 2)* | kein echter Fortschritt: Patch ändert nur Tests, Feld fehlt; die `14` Fehler sind genau die neuen Asserts |
| **Bestandene unabhängige R-02-Kriterien gesamt** | **`2 / 4`** | **`2 / 4`** | `0` (`2/4` $\rightarrow$ `2/4`, verschobenes Fehlerbild) |
| **Anzahl LLM-Calls (`calls`)** | `12` (`2` Backend-Versuche) | `12` (`2` Backend-Versuche) | `0` |
| **Reine Agenten-Laufzeit (`duration_seconds`)** | `494,88 s` | `418,69 s` | `-76,19 s` (`-15,4 %`) |
| **Operative Agenten-Kosten (`estimated_cost_credits`)** | `18,12 Credits` (`18,1157`) | `17,28 Credits` (`17,2797`) | `-0,84 Credits` (`-4,6 %`) |
| **Menschliche Review-Zeit am Versuch** | `15,0 Min.` (`25,00 Cr.`, *geschätzt* inkl. Baseline-Doku) | `45,0 s` (`1,25 Cr.`, *live gemessen*, Stoppuhr) | getrennt erfasst |
| **Einmaliger Entwicklungsaufwand für `F-NEW-T8`** | — | `30,0 Min.` (`50,00 Credits`, `FACTORY-DEV` separat!) | einmalige Investition |

---

## 3. Ehrliche Interpretation, Grenzen & Entscheidung (`C3`)

1. **Ursachenanalyse (T7-Feedback verifiziert):** In `F-BASE-T7` scheiterte `R-02` aus **zwei gekoppelten Gründen**: Erstens rief `POST /api/quote` in `app.py` (Zeile 72) ebenfalls `build_export_payload(quote)` auf, sodass eine reine Änderung in `quotation.py` zwangsläufig die reguläre API-Antwort veränderte (`C2 FAILED`). Zweitens konnte `backend_agent` im Single-File-Modus weder `app.py` entkoppeln noch die Export-Assertions in `test_quotation.py` / `test_api_webui.py` um einen `calculation_note`-Test ergänzen (`C4 FAILED`). Mit `F-NEW-T8` sieht und editiert der Agent alle autorisierten Dateien koordiniert.
2. **Stichprobenlimits ($n = 1$ Versuchspaar):** Ein einzelnes Vorher-/Nachher-Paar liefert nur eine **vorläufige empirische Beobachtung** und keinen statistischen Allgemeinbeweis. Zudem blieben Vorstufen-Agenten (`requirements_agent`), die ohne `json_mode` laufen, bewusst unverändert, um keine zweite Variable einzuführen.
3. **Entscheidung (`retain` / `adapt` / `revert`):** **`adapt`** – Multi-File-Editing behielt `/api/quote` unverändert (`C2 PASSED`), aber der Agent schrieb nur Test-Asserts und vergaß das Feld `calculation_note` selbst (`C1 FAILED`). Ergebnis: gleiche `2 / 4` wie die Baseline, nur ein anderer Fehler. Eine Wirkung von `F-NEW-T8` auf R-02 ist damit **nicht belegt**. Ob `num_ctx=8192` die Ursache war, ist eine Vermutung. Der spätere CR-02-Erfolg (`1504009d`, `68 / 68`) ist eine andere Aufgabe mit anderen Einstellungen und daher **kein Beleg** für R-02. Nächster Schritt: R-02 mit `F-NEW-T8` und `num_ctx=32768` mindestens dreimal wiederholen (`n ≥ 3`), Baseline ebenso; erst dann über `retain` oder `revert` entscheiden.
4. **Kosten-Hinweis:** Die menschlichen Review-Zeiten am Versuch sind unterschiedlich erhoben (Baseline geschätzt `15,0 Min.`, F-NEW gemessen `45,0 s`) und deshalb nicht direkt vergleichbar.
