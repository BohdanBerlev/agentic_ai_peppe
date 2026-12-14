# Vorführung Termin 9 – HarborFlow `HF-V1` (Windows / PowerShell)

Gleicher Ablauf wie [`DEMO_TERMIN_09.md`](DEMO_TERMIN_09.md) (Mac), hier mit PowerShell-Befehlen. Produkt `Vanitas50/client-03-harborflow` @ `bb0ec51` (Tag `HF-V1-v0.1`), alles lokal, ohne LLM.

## Was wir zeigen (Lernziele L9.1–L9.4)

- **L9.1 Factory wiederverwendet, kein Fork:** Kunde 03 ist nur ein Eintrag in `src/projects.py`. 4 echte lokale Ollama-Läufe haben Tests, Fachkern und API geschrieben; das QA-Gate hat 2 Restfehler blockiert, Lars hat sie von Hand behoben (4 Zeilen).
- **L9.2 Vertical Slice HF-V1:** CSV und JSONL rein → Status, Ausnahmen, Entscheidung, Audit raus; 100 % gleich mit den Erwartungswerten des Kunden.
- **L9.3 Kundengrenzen:** client-03 kann nicht in client-01/02 schreiben; Kunden sehen nur ihre eigenen Daten. Ehrlich: Datentrennung, keine echte Zugriffskontrolle (kein Login).
- **L9.4 Kosten:** alles gebucht, auch Fehlläufe; Budget T9–T12 = 920 Cr.

## 0. Vorbereitung

PowerShell im Factory-Hauptordner öffnen (der Ordner mit `src\`, `tests\` und `.venv\`, bei jedem anders benannt):

```powershell
git pull origin main; if (!(Test-Path client-03-harborflow)) { git clone https://github.com/Vanitas50/client-03-harborflow.git }; git -C client-03-harborflow pull origin main --tags
```

```powershell
$F = (Get-Location).Path; $PY = "$F\.venv\Scripts\python.exe"; $U = "http://127.0.0.1:8000"; cd "$F\client-03-harborflow"
```

Zweites PowerShell-Fenster, ebenfalls im Factory-Hauptordner, offen lassen (Neustart = leerer Speicher):

```powershell
cd client-03-harborflow; ..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

## 1. Start und Import (CSV + JSONL)

```powershell
Invoke-RestMethod "$U/health"
```

→ `status ok`, `rule_version HF-V1`

```powershell
& $PY -m app.importer --base-url $U
```

→ Aufträge **30 accepted** · Ereignisse **32 accepted, 3 duplicates**, 0 rejected

Nochmal ausführen → Aufträge **0 accepted, 30 duplicates** (Import ist wiederholbar)

## 2. Ausnahmen für Kunde NORD

```powershell
(Invoke-RestMethod "$U/api/v1/exceptions?customer_id=NORD").exceptions | Format-Table order_id, delay_minutes, severity, proposed_action
```

| Auftrag | Verspätung | Stufe | Vorschlag |
|---|---|---|---|
| HF-NOR-003 | 30 min | warning | request_update |
| HF-NOR-004 | 44 min | warning | request_update |
| HF-NOR-005 | 45 min | warning | request_update |
| HF-NOR-006 | 89 min | warning | request_update |
| HF-NOR-007 | 90 min | critical | notify_customer |
| HF-NOR-008 | 119 min | critical | notify_customer |
| HF-NOR-009 | 120 min | critical | notify_customer |

Regel: unter 30 min keine Ausnahme · 30–89 warning · ab 90 critical · DELIVERED/CANCELLED nie.

Auftrag ohne Ereignis steht auf `PLANNED`, ETA = geplanter Termin:

```powershell
(Invoke-RestMethod "$U/api/v1/orders?customer_id=HANSA").orders | Select-Object -First 2 | Format-Table order_id, current_status, latest_eta
```

→ `HF-HAN-001 PLANNED 2027-01-20T09:00:00Z`

## 3. Abgleich mit den Erwartungswerten des Kunden (alle 3 Kunden)

```powershell
& $PY -c "import json,urllib.request as r;U='http://127.0.0.1:8000';x=json.load(open('data/public_expected_HF_V1.json'))['by_customer'];[print(c,len(v['orders']),'Auftraege',len(v['exceptions']),'Ausnahmen',json.load(r.urlopen(U+'/api/v1/orders?customer_id='+c))['orders']==v['orders'] and json.load(r.urlopen(U+'/api/v1/exceptions?customer_id='+c))['exceptions']==v['exceptions']) for c,v in x.items()]"
```

→ `NORD 10 Auftraege 7 Ausnahmen True` · `ELBE … True` · `HANSA … True`

## 4. Fehlerfälle

```powershell
& $PY -m app.importer --base-url $U --events data/invalid_events.jsonl | Select-String code
```

→ alle **10 abgelehnt**, nichts überschrieben:

| Nr. | Fehler | Code |
|---|---|---|
| 0 | Auftrag gibt es nicht | unknown_order |
| 1 | Zeit `bad-timestamp` | invalid_timestamp |
| 2 | Status `COMPLETED` | invalid_status |
| 3 | ELBE verweist auf NORD-Auftrag | unknown_order |
| 4 | `event_id` fehlt | invalid_record |
| 5 | `+00:00` statt `Z` | invalid_timestamp |
| 6 | `eta` ist Zahl | invalid_timestamp |
| 7, 8 | `note` ist kein Text | invalid_record |
| 9 | gleiche `event_id`, anderer Inhalt | duplicate_conflict |

```powershell
try { Invoke-RestMethod -Method Post -Uri "$U/api/v1/import/events" -ContentType "application/json" -Body "{}" } catch { $_.Exception.Response.StatusCode.value__ }
```

→ **422** (Liste fehlt ganz)

## 5. Menschliche Entscheidung und Audit

```powershell
$b = @{customer_id="NORD"; order_id="HF-NOR-003"; action="request_update"; reviewer="Lars Boos"; decision="approved"; reason="ETA beim Carrier geprueft"} | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri "$U/api/v1/decisions" -ContentType "application/json" -Body $b
```

→ Antwort mit `audit_id 1` und `external_notification_sent False` (es wird nichts verschickt)

Falsche Aktion und fremder Kunde:

```powershell
$b = @{customer_id="NORD"; order_id="HF-NOR-003"; action="notify_customer"; reviewer="Lars Boos"; decision="approved"; reason="falsche Aktion"} | ConvertTo-Json
try { Invoke-RestMethod -Method Post -Uri "$U/api/v1/decisions" -ContentType "application/json" -Body $b } catch { $_.Exception.Response.StatusCode.value__ }
```

```powershell
$b = @{customer_id="ELBE"; order_id="HF-NOR-003"; action="request_update"; reviewer="Lars Boos"; decision="approved"; reason="fremder Kunde"} | ConvertTo-Json
try { Invoke-RestMethod -Method Post -Uri "$U/api/v1/decisions" -ContentType "application/json" -Body $b } catch { $_.Exception.Response.StatusCode.value__ }
```

→ beide **409**

```powershell
(Invoke-RestMethod "$U/api/v1/audit?customer_id=NORD").decisions | Format-Table audit_id, order_id, decision, reviewer
(Invoke-RestMethod "$U/api/v1/audit?customer_id=ELBE").decisions.Count
```

→ NORD hat 1 Eintrag, ELBE `0` (Datentrennung, **keine** echte Zugriffskontrolle – es gibt kein Login)

## 6. Offizieller Smoke-Test des Professors

```powershell
$env:HARBORFLOW_URL = $U; & $PY -m pytest -q "$F\task sheets\session-09\03_TOOLS\public_blackbox" -p no:cacheprovider
```

→ **2 passed**

## 7. Frischer Checkout ohne Factory

```powershell
cd $env:TEMP; Remove-Item -Recurse -Force hf-frisch -ErrorAction SilentlyContinue; git clone -q https://github.com/Vanitas50/client-03-harborflow.git hf-frisch; cd hf-frisch; git describe --tags; & $PY -m pytest -q
```

→ `HF-V1-v0.1`, **8 passed**

```powershell
& $PY -c "import json,hashlib,pathlib;s=json.load(open('data/SHA256SUMS.json'));print(all(hashlib.sha256(pathlib.Path('data',f).read_bytes()).hexdigest()==v['sha256'] for f,v in s.items()))"
```

→ **True** (Kundendaten unverändert)

```powershell
cd $F; Remove-Item -Recurse -Force "$env:TEMP\hf-frisch"
```

## 8. Factory: drei Kunden getrennt

Alle Repos sauber und auf GitHub-Stand:

```powershell
cd $F; git status -sb; git -C client-02-quotation status -sb; git -C client-03-harborflow status -sb
```

→ jeweils `## main...origin/main` in der ersten Zeile

```powershell
& $PY -m pytest -q tests/test_project_separation_t9.py tests/test_project_separation_t6.py; git checkout -q -- docs/dashboard/customer-agentic-dashboard.html
```

→ **13 passed**: client-03 darf nur in `client-03-harborflow` schreiben, nicht in client-01/02

```powershell
Select-String -Path src\projects.py -Pattern '"client-03"'
```

→ ein Eintrag in der Konfiguration, kein Fork der Factory

## 9. Agentenläufe und menschlicher Eingriff

```powershell
Select-String -Path evidence\session-09\*.jsonl -Pattern workflow_summary | ForEach-Object { $d = $_.Line | ConvertFrom-Json; "{0} {1} {2}" -f $d.workflow_id.Substring(0,8), $d.task_id, $d.status }
```

8 Läufe, alle lokal mit Ollama (`agy-planner-35b` + `agy-coder-9b`). Produktiv: `HF-T9-TESTS` (Tests), `HF-T9-SERVICE` (Fachkern), `HF-T9-API` (FastAPI), `HF-T9-POLISH` (Fehlerbehebung). 4 Vorläufe scheiterten (Antwort des Modells abgeschnitten) und sind ehrlich mitgezählt.

Mensch (Lars): QA-Gate blockierte wegen 2 Restfehlern → 4 Zeilen von Hand korrigiert, Begründung in `evidence/session-09.md` Abschnitt 3.

```powershell
Select-String -Path evidence\session-09.md -Pattern "Dokumentierte menschliche Intervention" -Context 0,12
```

## 10. Kosten Termin 9

```powershell
Import-Csv costs\usage.csv | Where-Object { $_.date -eq "2026-12-14" } | Format-Table task_id, credits
```

```powershell
(Import-Csv costs\usage.csv | Where-Object { $_.date -ge "2026-12-07" -and $_.date -le "2026-12-15" } | ForEach-Object { [double]::Parse($_.credits, [cultureinfo]::InvariantCulture) } | Measure-Object -Sum).Sum
```

→ **305,01 Cr.** (Stand 13:40, jeder weitere Push = +1 CI-Lauf): 8 Agentenläufe 115,01 · Menschen 1,75 h 175,00 (Lars 1,5 h, David 0,25 h) · 15 CI-Läufe 15,00, einzeln mit Run-ID. Plan 260 → **17 % drüber**; Ursache: 4 Fehlläufe (48,84) und viele Pushes. Ohne die Fehlläufe 256,16 → im Plan. Budget T9–T12: 260 / 240 / 220 / 200 = **920 Cr.** (`costs\budget.yaml`). Ollama lokal = 0 € Cloud.

## 11. Dashboard (optional)

```powershell
cd $F; & $PY -m src.observability.dashboard --serve --port 8001
```

Browser: **http://127.0.0.1:8001/dashboard** → oben **client-03 · HarborFlow HF-V1** und **session-09** wählen → Läufe, Kosten, Human Gate. Beenden mit **Strg+C**.

## Bewertungsraster – wo der Beleg ist

| Bereich | Beleg |
|---|---|
| A Factory (40) | `src/projects.py` (client-03), Traces in `evidence/session-09/`, Trennungstests 13 passed, QA-Gate-Blockade auf `ea92d528` |
| B Produkt (30) | `client-03-harborflow` @ `bb0ec51` (`HF-V1-v0.1`), 8 Produkttests, Smoke-Test 2 passed, frischer Klon, Prüfsummen |
| C Messung (20) | `costs/usage.csv` (305,01 Cr. in T9 inkl. Fehlläufe, Plan 260), `costs/budget.yaml` (920 Cr.) |
| D Verantwortung (10) | `docs/issue_hf01.md`, `docs/ADR_001_vertical_slice.md`, `evidence/session-09.md` |

Ende: zweites Fenster **Strg+C**.

## Notfall

- `$PY` leer oder „nicht erkannt“ → Zeile aus Schritt 0 im Factory-Hauptordner neu ausführen
- Port 8000 belegt → `Get-NetTCPConnection -LocalPort 8000 | ForEach-Object { Stop-Process -Id $_.OwningProcess }`
- Zahlen in Schritt 1 anders → Server neu starten (Speicher ist dann leer), Import wiederholen
- Skripte gesperrt → `Set-ExecutionPolicy -Scope Process Bypass` (nur für dieses Fenster)
