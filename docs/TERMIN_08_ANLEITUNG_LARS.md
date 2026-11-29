# Anleitung für Lars – Die 2 Ollama-Läufe für Termin 8 (~15 Min.)

Alles für Termin 8 (Factory-Verbesserung `F-NEW-T8`, Gate-Absicherung, `issue_cr02.md`, `HP-V2`-Tests, unabhängiger `R-02`-Check und Evidenz-Templates) ist bereits fertig vorbereitet. **Der Produktcode (`quotation.py`, `app.py`, `static/index.html`) steht bewusst noch auf `HP-V1`**, damit deine lokalen Ollama-Agenten (`qwen3.5:9b`) die echte Arbeit machen!

---

## Schritt 0: Beide Repos pullen & Ollama starten
Stelle sicher, dass **Ollama** lokal läuft (`qwen3.5:9b` geladen) und führe im Hauptordner `agentic_ai_peppe` aus:

```powershell
git pull origin main --tags
git -C client-02-quotation pull origin main --tags
```

---

## Schritt 1: Isolierter Experiment-Lauf `R-02` starten (~5–7 Min.)
Dieser Befehl klont automatisch den alten Stand `Q-BASE` (`dfb7604`, `HP-V1`) in ein temporäres Verzeichnis, lässt die verbesserte Factory (`F-NEW-T8` mit Multi-File-Support) `R-02` lösen, speichert Patch + unabhängiges Prüfergebnis nach `evidence/session-08/` und räumt den Temp-Ordner wieder auf (`client-02-quotation` wird **nicht** verändert!):

```powershell
.\.venv\Scripts\python.exe scripts/run_t8_r02_experiment.py
```

- Am Ende fragt dich das Skript kurz interaktiv (mit **echter Stoppuhr** für das T7-Feedback vom Prof!) nach deinem Namen (`Enter` = `Lars Boos`), deiner Entscheidung und – falls ein Vorstufen-Agent eine Warnung geworfen hat – einem kurzen Satz, warum du die Warnung geprüft hast.

---

## Schritt 2: Echter Kunden-Änderungslauf `CR-02` (`HP-V2`) starten (~5–8 Min.)
Jetzt lässt du die Factory auf `client-02-quotation` los, damit die Agenten `quotation.py`, `app.py` und `static/index.html` anhand von `issue_cr02.md` auf **`HP-V2`** (unter 400 € $\rightarrow$ 15 € Versand, ab 400 € $\rightarrow$ 0 € Versand) umbauen:

```powershell
.\.venv\Scripts\python.exe scripts/run_t8_cr02_delivery.py
```

- Sobald alle **68 `HP-V2`-Produkttests** grün sind, zeigt dir das Skript den Produkt-Diff.
- Prüfe kurz in einem zweiten Terminal `git -C client-02-quotation diff` (insbesondere die Versandregel `< 40000 -> 1500` für `Q06`, `Q10`, `Q11`).
- Bestätige im Skript die Freigabe und das automatische Committen + Taggen (`HP-V2-v1.0`) inkl. automatischem Fresh-Checkout-Test.

---

## Schritt 3: Kurzer manueller Mehrpositions-Check im Browser (~2 Min., Pflicht laut Aufgabenblatt!)
Starte kurz die fertige `HP-V2`-App ohne Factory:

```powershell
.\.venv\Scripts\uvicorn.exe app:app --app-dir client-02-quotation --host 127.0.0.1 --port 8000
```

Öffne `http://127.0.0.1:8000/`:
1. Gib eine **Mehrpositionsanfrage** ein, z. B. **`Q12`** (`HP-BOX` Menge `50` + `+ Position` `HP-TAPE` Menge `10`).
2. Klicke **„Angebot berechnen“** $\rightarrow$ Prüfe: Regelversion **`HP-V2`**, Warenwert **`15875` ct**, Versand **`1500` ct**, Gesamt **`17375` ct**.
3. Klicke **„JSON herunterladen“** (`hansepack-angebot-HP-V2.json`) und prüfe kurz, dass dieselben Werte drinstehen. Server mit `Strg+C` beenden.

---

## Schritt 4: Alles pushen!
Pushe danach beide Repositories, damit David/das Team die zwei neuen Run-IDs und den Commit-Hash in `evidence/session-08.md`, `evidence/R02-comparison.md` und `costs/usage.csv` eintragen kann:

```powershell
git -C client-02-quotation push origin main --tags
git add evidence/session-08/
git commit -m "evidence(session-08): add live Ollama traces and manifests for R-02-FNEW-1 and CR-02"
git push origin main --tags
```
