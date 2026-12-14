# Vorführung Termin 9 – HarborFlow `HF-V1`

Produkt `Vanitas50/client-03-harborflow` @ `bb0ec51` (Tag `HF-V1-v0.1`) · Factory `BohdanBerlev/agentic_ai_peppe` · alles lokal, ohne LLM.

Windows/PowerShell: siehe [`DEMO_TERMIN_09_WINDOWS.md`](DEMO_TERMIN_09_WINDOWS.md).

## Was wir zeigen (Lernziele L9.1–L9.4)

- **L9.1 Factory wiederverwendet, kein Fork:** Kunde 03 ist nur ein Eintrag in `src/projects.py`. 4 echte lokale Ollama-Läufe haben Tests, Fachkern und API geschrieben; das QA-Gate hat 2 Restfehler blockiert, Lars hat sie von Hand behoben (4 Zeilen).
- **L9.2 Vertical Slice HF-V1:** CSV und JSONL rein → Status, Ausnahmen, Entscheidung, Audit raus; 100 % gleich mit den Erwartungswerten des Kunden.
- **L9.3 Kundengrenzen:** client-03 kann nicht in client-01/02 schreiben; Kunden sehen nur ihre eigenen Daten. Ehrlich: Datentrennung, keine echte Zugriffskontrolle (kein Login).
- **L9.4 Kosten:** alles gebucht, auch Fehlläufe; Budget T9–T12 = 920 Cr.

## 0. Vorbereitung

Terminal im Factory-Hauptordner öffnen (der Ordner mit `src/`, `tests/` und `.venv/`, bei jedem anders benannt):

```bash
git pull -q && ([ -d client-03-harborflow ] || git clone -q https://github.com/Vanitas50/client-03-harborflow.git) && git -C client-03-harborflow pull -q origin main --tags
```

```bash
F="$(pwd)"; PY="$F/.venv/bin/python"; U=http://127.0.0.1:8000; cd "$F/client-03-harborflow"
```

Zweites Fenster (Cmd+N), ebenfalls im Factory-Hauptordner, offen lassen (Neustart = leerer Speicher):

```bash
cd client-03-harborflow && ../.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

## 1. Start und Import (CSV + JSONL)

```bash
curl -s $U/health
```

→ `{"status":"ok","rule_version":"HF-V1"}`

```bash
"$PY" -m app.importer --base-url $U
```

→ Aufträge **30 accepted** · Ereignisse **32 accepted, 3 duplicates**, 0 rejected

Nochmal ausführen → Aufträge **0 accepted, 30 duplicates** (Import ist wiederholbar)

## 2. Ausnahmen für Kunde NORD

```bash
curl -s "$U/api/v1/exceptions?customer_id=NORD" | "$PY" -c "import json,sys;[print(e['order_id'],e['delay_minutes'],e['severity'],e['proposed_action']) for e in json.load(sys.stdin)['exceptions']]"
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

```bash
curl -s "$U/api/v1/orders?customer_id=HANSA" | "$PY" -c "import json,sys;[print(o['order_id'],o['current_status'],o['latest_eta']) for o in json.load(sys.stdin)['orders'][:2]]"
```

→ `HF-HAN-001 PLANNED 2027-01-20T09:00:00Z`

## 3. Abgleich mit den Erwartungswerten des Kunden (alle 3 Kunden)

```bash
"$PY" -c "
import json,urllib.request as r
x=json.load(open('data/public_expected_HF_V1.json'))['by_customer']
for c,v in x.items():
  o=json.load(r.urlopen('$U/api/v1/orders?customer_id='+c))['orders']
  e=json.load(r.urlopen('$U/api/v1/exceptions?customer_id='+c))['exceptions']
  print(c,len(o),'Auftraege',len(e),'Ausnahmen',o==v['orders'] and e==v['exceptions'])"
```

→ `NORD 10 Auftraege 7 Ausnahmen True` · `ELBE … True` · `HANSA … True`

## 4. Fehlerfälle

```bash
"$PY" -m app.importer --base-url $U --events data/invalid_events.jsonl | grep code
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

```bash
curl -s -o /dev/null -w "%{http_code}\n" -X POST $U/api/v1/import/events -H 'Content-Type: application/json' -d '{}'
```

→ **422** (Liste fehlt ganz)

## 5. Menschliche Entscheidung und Audit

```bash
curl -s -w " %{http_code}\n" -X POST $U/api/v1/decisions -H 'Content-Type: application/json' -d '{"customer_id":"NORD","order_id":"HF-NOR-003","action":"request_update","reviewer":"Lars Boos","decision":"approved","reason":"ETA beim Carrier geprüft"}'
```

→ **200**, `audit_id 1`, `external_notification_sent: false` (es wird nichts verschickt)

Falsche Aktion und fremder Kunde:

```bash
curl -s -w " %{http_code}\n" -X POST $U/api/v1/decisions -H 'Content-Type: application/json' -d '{"customer_id":"NORD","order_id":"HF-NOR-003","action":"notify_customer","reviewer":"Lars Boos","decision":"approved","reason":"falsche Aktion"}'
```

```bash
curl -s -w " %{http_code}\n" -X POST $U/api/v1/decisions -H 'Content-Type: application/json' -d '{"customer_id":"ELBE","order_id":"HF-NOR-003","action":"request_update","reviewer":"Lars Boos","decision":"approved","reason":"fremder Kunde"}'
```

→ beide **409**

```bash
curl -s "$U/api/v1/audit?customer_id=NORD"; echo; curl -s "$U/api/v1/audit?customer_id=ELBE"
```

→ NORD hat 1 Eintrag, ELBE ist leer (Datentrennung, **keine** echte Zugriffskontrolle – es gibt kein Login)

## 6. Offizieller Smoke-Test des Professors

```bash
HARBORFLOW_URL=$U "$PY" -m pytest -q "$F/task sheets/session-09/03_TOOLS/public_blackbox" -p no:cacheprovider
```

→ **2 passed**

## 7. Frischer Checkout ohne Factory

```bash
cd /tmp && rm -rf hf-frisch && git clone -q https://github.com/Vanitas50/client-03-harborflow.git hf-frisch && cd hf-frisch && git describe --tags && "$PY" -m pytest -q
```

→ `HF-V1-v0.1`, **8 passed**

```bash
"$PY" -c "import json,hashlib,pathlib;s=json.load(open('data/SHA256SUMS.json'));print(all(hashlib.sha256(pathlib.Path('data',f).read_bytes()).hexdigest()==v['sha256'] for f,v in s.items()))"
```

→ **True** (Kundendaten unverändert)

```bash
cd "$F" && rm -rf /tmp/hf-frisch
```

## 8. Factory: drei Kunden getrennt

Alle Repos sauber und auf GitHub-Stand:

```bash
cd "$F" && git status -sb | head -1 && git -C client-02-quotation status -sb | head -1 && git -C client-03-harborflow status -sb | head -1
```

→ jeweils `## main...origin/main`

```bash
"$PY" -m pytest -q tests/test_project_separation_t9.py tests/test_project_separation_t6.py && git checkout -q -- docs/dashboard/customer-agentic-dashboard.html
```

→ **13 passed**: client-03 darf nur in `client-03-harborflow` schreiben, nicht in client-01/02

```bash
grep -n '"client-03"' src/projects.py
```

→ ein Eintrag in der Konfiguration, kein Fork der Factory

## 9. Agentenläufe und menschlicher Eingriff

```bash
grep -h '"workflow_summary"' evidence/session-09/*.jsonl | "$PY" -c "
import json,sys
for l in sys.stdin:
  d=json.loads(l);print(d['workflow_id'][:8],d['task_id'],d['status'])"
```

8 Läufe, alle lokal mit Ollama (`agy-planner-35b` + `agy-coder-9b`). Produktiv: `HF-T9-TESTS` (Tests), `HF-T9-SERVICE` (Fachkern), `HF-T9-API` (FastAPI), `HF-T9-POLISH` (Fehlerbehebung). 4 Vorläufe scheiterten (Antwort des Modells abgeschnitten) und sind ehrlich mitgezählt.

Mensch (Lars): QA-Gate blockierte wegen 2 Restfehlern → 4 Zeilen von Hand korrigiert, Begründung in `evidence/session-09.md` Abschnitt 3.

```bash
sed -n '/Dokumentierte menschliche Intervention/,/Ergebnis danach/p' evidence/session-09.md
```

## 10. Kosten Termin 9

```bash
grep "^2026-12-14" costs/usage.csv | cut -d, -f2,8
```

```bash
awk -F, '$1>="2026-12-07" && $1<="2026-12-15"{s+=$8} END{printf "%.2f Cr. (Plan 260)\n", s}' costs/usage.csv
```

→ **305,01 Cr.** (Stand 13:40, jeder weitere Push = +1 CI-Lauf): 8 Agentenläufe 115,01 · Menschen 1,75 h 175,00 (Lars 1,5 h, David 0,25 h) · 15 CI-Läufe 15,00, einzeln mit Run-ID. Plan 260 → **17 % drüber**; Ursache: 4 Fehlläufe (48,84) und viele Pushes. Ohne die Fehlläufe 256,16 → im Plan. Budget T9–T12: 260 / 240 / 220 / 200 = **920 Cr.** (`costs/budget.yaml`). Ollama lokal = 0 € Cloud.

## 11. Dashboard (optional)

```bash
cd "$F" && "$PY" -m src.observability.dashboard --serve --port 8001
```

```bash
open http://127.0.0.1:8001/dashboard
```

Oben **client-03 · HarborFlow HF-V1** und **session-09** wählen → Läufe, Kosten, Human Gate. Beenden mit **Ctrl+C**.

## Bewertungsraster – wo der Beleg ist

| Bereich | Beleg |
|---|---|
| A Factory (40) | `src/projects.py` (client-03), Traces in `evidence/session-09/`, Trennungstests 13 passed, QA-Gate-Blockade auf `ea92d528` |
| B Produkt (30) | `client-03-harborflow` @ `bb0ec51` (`HF-V1-v0.1`), 8 Produkttests, Smoke-Test 2 passed, frischer Klon, Prüfsummen |
| C Messung (20) | `costs/usage.csv` (305,01 Cr. in T9 inkl. Fehlläufe, Plan 260), `costs/budget.yaml` (920 Cr.) |
| D Verantwortung (10) | `docs/issue_hf01.md`, `docs/ADR_001_vertical_slice.md`, `evidence/session-09.md` |

Ende: zweites Fenster **Ctrl+C**.

## Notfall

- `No module named …` → Zeile aus Schritt 0 mit `PY=…` neu ausführen
- `address already in use` → `pkill -f "uvicorn app.main:app"`
- Zahlen in Schritt 1 anders → Server neu starten (Speicher ist dann leer), Import wiederholen
