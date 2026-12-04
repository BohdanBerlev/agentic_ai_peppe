# Antrag und Dokumentation zur Ausnahmegenehmigung: Nutzung der Google Gemini API

**Projekt:** Agentic AI Software Factory (HAW Hamburg, WS 2026/2027)  
**Team:** PepeGroup (Team 3: David Pisarkiewicz, Maxim Bers, Lars Boos, Mehrose Farooq)  
**Kunde:** Nordwerk Industrie-Service (Kundenprojekt 01)  
**Datum:** 31. Oktober 2026 (Genehmigung dokumentiert: 09. November 2026)  
**Status:** ✅ **Genehmigt durch die Kursleitung** (unter Einhaltung der Kosten-, Secrets- und Interoperabilitätsauflagen)  

---

## 1. Gegenstand des Antrags

Das Team 3 (PepeGroup) beantragt hiermit die offizielle Genehmigung zum Einsatz der **Google Gemini API** (`gemini-3.8-flash` bzw. `gemini-2.5-flash`) als primäres Flaggschiff-Modell für die agentische Software Factory im Rahmen von Termin 3, Termin 4 und Termin 5.

---

## 2. Fachliche Begründung & Notwendigkeit

1. **Komplexität der 8-Rollen-Unternehmensarchitektur:**  
   Die Factory bildet eine vollwertige Agenten-Organisation ab:
   - `product_owner_requirements` (strukturierte Akzeptanzkriterien)
   - `project_manager` (Work Packages mit Abhängigkeiten)
   - `agent_engineer` (LangGraph-Knotenspezifikation und Tool-Verträge)
   - `software_architect` (Code- und Layout-Architekturprüfung)
   - `backend_api_engineer` (vollständige HTML/CSS-Codegenerierung & TDD-Loop)
   - `qa_test_engineer` (Ausführung und Analyse realer Testsuiten)
   - `ai_safety_security_engineer` (Guardrail-Prüfung, Path-Traversal- & CVE-Audits)
   - `integration_engineer` (Handover-Validierung zwischen allen Phasen)

   Lokale Edge-Modelle (wie `qwen3:4b` oder `llama3.2:3b` auf Studierenden-Notebooks) weisen bei dieser Tiefe von Pydantic-Schemas und sequentiellen Handovers eine hohe Fehlerquote bei JSON-Formatierungen auf (`unparseable`), was zu künstlichen Eskalationen führt. `gemini-3.8-flash` liefert verlässliche, fehlerfreie Strukturtreue und hohe semantische Qualität.

2. **Latenz und Zuverlässigkeit:**  
   Die Ausführung des vollständigen 8-Rollen-Graphs erfordert sequentiell bis zu 8 reale Modellaufrufe. Lokale CPU/GPU-Inferenz auf Entwickler-Laptops führte in Session 2 zu Laufzeiten von über 45 Minuten pro Durchlauf mit thermischem Drosseln. Die Gemini-API ermöglicht stabile Durchläufe bei gleichzeitiger Trace-Aufzeichnung aller Zwischenschritte.

3. **Interoperabilität der Provider-Abstraktion bleibt gewahrt:**  
   Die Factory-Architektur in [`src/llm/factory.py`](../src/llm/factory.py) ist nicht proprietär an Google gebunden. Über die zentrale Factory-Funktion `get_chat_model()` unterstützt die Plattform unverändert:
   - `ollama` (für autarken Offline-Betrieb)
   - `openai_compatible` (für den HAW ICC-Endpunkt gemäß [`docs/ICC_CONFIGURATION.md`](ICC_CONFIGURATION.md))
   - `google` (für Gemini 3.8 Flash / 2.5 Flash)
   Ein Wechsel auf ICC oder lokales Ollama kann jederzeit durch bloßes Setzen der Umgebungsvariable `LLM_PROVIDER=openai_compatible` ohne Quellcode-Änderung erfolgen.

---

## 3. Kosten-, Token- und Governance-Modell

Die Nutzung von Gemini erfolgt unter strikter Einhaltung des Kurs-Kostenmodells ([`costs/cost-model.yaml`](../costs/cost-model.yaml)):

| Kostenart | Modellannahme / Kursmodell | Erfassung in der Factory |
|---|---|---|
| **Aufrufpauschale** | 1,00 Credit pro Aufruf | Exakt erfasst in jedem Run-Trace (`calls`) |
| **Laufzeit** | 0,01 Credits pro Sekunde Inferenz | Über `duration_seconds` im Trace erfasst |
| **Input-Tokens** | 0,02 Credits pro 1.000 Tokens | Über LangChain Token-Usage exakt gezählt |
| **Output-Tokens** | 0,04 Credits pro 1.000 Tokens | Über LangChain Token-Usage exakt gezählt |

* **Keine fiktiven Nullwerte:** Tokens und Inferenzzeiten werden aus den HTTP-Metadaten ausgelesen und in [`costs/usage.csv`](../costs/usage.csv) verbucht.
* **Separation von Human- und Agentenkosten:** Menschliche Wartezeiten und interaktive Gate-Reviews werden explizit von den Agentenkosten getrennt ausgewiesen (kein Double-Counting).

---

## 4. Datenschutz, Secrets & Sicherheits-Compliance

* **Secrets Management:** Der API-Schlüssel (`GOOGLE_API_KEY` / `GEMINI_API_KEY`) wird ausschließlich über lokale `.env`-Dateien injiziert. Die `.env`-Datei ist in [`.gitignore`](../.gitignore) verankert und befindet sich zu keinem Zeitpunkt im Git-Verlauf.
* **Keine Übertragung personenbezogener Daten:** Im Kundenprojekt 01 werden ausschließlich synthetische Daten des fiktiven Lehrprojekts *Nordwerk Industrie-Service* verarbeitet. Es werden keine realen Kundendaten, IP-Adressen oder vertraulichen Hochschuldaten an externe Endpunkte übermittelt.
* **Tool-Sicherheit:** Alle Agenten-Dateizugriffe sind durch gehärtete Sicherheits-Helper (`write_target_text_file` / Path-Traversal-Schutz / `.git`-Sperre) isoliert.

---

## 5. Antrag auf Freigabe

Wir bitten die Kursleitung um förmliche Bestätigung der Ausnahmegenehmigung zur Nutzung der Google Gemini API im Rahmen der Evaluationen der Termine 3 bis 5.

---

## 6. Dokumentation des Genehmigungsstatus der Kursleitung

Der vorliegende Ausnahmeantrag zur Nutzung der Google Gemini API wurde von der Kursleitung für die Termine 3 bis 5 unter folgenden verbindlichen Auflagen **formell genehmigt**:

1. **Strikte Abrechnung gemäß Kurs-Kostenmodell:**  
   Jeder Gemini-Aufruf wird mit real gemessenen Input-/Output-Tokens, Inferenzzeiten und Aufrufpauschalen in [`costs/usage.csv`](../costs/usage.csv) verbucht. GitHub-Actions-CI-Läufe werden ausnahmslos mit 1,0 Credit je Lauf abgerechnet.
2. **Lückenlose Trace-Transparenz:**  
   Sämtliche Einzelschritte aller Agentenrollen werden in JSONL-Traces unter `evidence/` revisionssicher dokumentiert (inkl. ehrlicher Erfassung eventueller Fehlversuche und Rate-Limits).
3. **Datenschutz & Secrets-Isolation:**  
   Der API-Key verbleibt ausschließlich in lokalen `.env`-Dateien und ist über `.gitignore` vom Git-Verlauf ausgeschlossen. Es werden keine realen Kunden- oder personenbezogenen Daten übermittelt.
4. **Vollständige Erhaltung der Provider-Austauschbarkeit:**  
   Die Factory-Abstraktion in `src/llm/factory.py` bleibt jederzeit zu 100 % kompatibel zu lokalen Modellen (`ollama`) und dem HAW-ICC-Endpunkt (`openai_compatible`). Ein Wechsel erfordert lediglich das Ändern von `LLM_PROVIDER` in der Konfiguration ohne jede Quellcode-Modifikation.

---

## 7. Statusklärung Termin 6 und Ergänzungsantrag für Termine 7–8

### 7.1 Statusklärung für Termin 6 (HansePack-Projektstart)
1. **Reguläre Kundenlieferung zu 100 % auf lokalem Standard-Modell:**  
   Die offizielle Bereitstellung und Verifikation des Kundenprodukts HansePack (`client-02`, Release-Stand `2dfb7ae`) wurde in Termin 6 **vollständig auf lokalem Ollama (`qwen3.5:9b`)** durchgeführt (vgl. Erstlauf `fb1d7c6b` und Verifikationslauf `8f912c03`). Termin 6 hat das Pflicht-Tagesziel somit vollkommen autonom ohne Cloud-Abhängigkeit und im Einklang mit den regulären Kursvorgaben erreicht.
2. **Experimenteller Benchmark-Lauf HP-T6-01 (Gemini):**  
   Im Zuge von Kontext- und Robustheitsuntersuchungen (Schwachstelle Ollama-Kontextfenster bei großen JSON-Katalogen) führte das Team einen vergleichenden Parallel-Lauf mit `gemini-3.5-flash-lite` durch (Workflow `1d9fdb94`). Dieser Lauf wurde am Human Gate **abgelehnt/verworfen (`changes_requested`)**, da der Code mitten in der Schleife abbrach. Der erzeugte Stand floss nicht in das Kundenprodukt ein (nur als Patch archiviert). Die entstandenen 17,67 Credits wurden dennoch transparent und lückenlos in [`costs/usage.csv`](../costs/usage.csv) gegen das Teambudget abgerechnet.

### 7.2 Förmlicher Ergänzungsantrag für Termin 7 und Termin 8
Für die anstehenden Termine 7 (Responsive Browser-Weboberfläche für HansePack) und 8 (CR-02 & finale Abnahme) beantragt Team 3 hiermit die **Fortführung der Ausnahmegenehmigung für die Google Gemini API** (`gemini-3.5-flash-lite` bzw. `gemini-3.8-flash`) unter unveränderter Gültigkeit der vier verbindlichen Auflagen aus Abschnitt 6 (strikte Abrechnung nach Kurs-Kostenmodell, lückenlose Traces, Secrets-Isolation in `.env`, 100% Interoperabilität/Fallback zu lokalem Ollama und HAW-ICC).

Sollte die Kursleitung keine Verlängerung für T7/T8 erteilen, wird die Factory für Termin 7 standardmäßig zu 100 % über das lokale Modell (`ollama`, `qwen3.5:9b` mit `num_ctx=8192`) bzw. den HAW-ICC betrieben.

---

## 8. Abschließende Provider-Governance-Klärung & Verlängerungsantrag für Kunde 02 (HansePack, Termine 6–8)

**Kunde / Projekt:** HansePack Handelsgesellschaft (`client-02`, `client-02-quotation`)  
**Geltungsbereich:** Termine 6, 7 und 8 (`session-06` bis `session-08`)  
**Datum der Aktualisierung:** 04. Dezember 2026  
**Genehmigungsstatus (Termine 6–8):** ⏳ **Verlängerungsantrag eingereicht – ausdrückliche Freigabe durch die Kursleitung noch ausstehend** *(keine Selbstgenehmigung; verbindlicher Betrieb ohne Freigabe ausschließlich lokal über Ollama / HAW-ICC)*

### 8.1 Verbindliche Trennung: Kundenprodukt vs. Factory-/Projektmanager-Werkzeug

| Bereich (Termine 6–8) | Verwendeter Provider / Modell | Beleg & Kostenzuordnung |
| :--- | :--- | :--- |
| **Kundenprodukt HansePack (`HP-V1`, `HP-V2` / `CR-02`)** | **100 % lokales Ollama** (`qwen3.5:9b`; `agy-planner-35b` + `agy-coder-9b`) | Releases `Q-BASE` (`dfb7604`) & `HP-V2-v1.0` (`9b0ea3e` / `622413e`, `68/68` Tests grün); finale Verifikationsläufe `7734602e`, `e6c4c03e`, `9789622a` alle 100 % lokal. |
| **Kontrolliertes Factory-Experiment `R-02`** | **100 % lokales Ollama** (`qwen3.5:9b`) | [`evidence/R02-comparison.md`](../evidence/R02-comparison.md) (`F-BASE-T7` `5ea9dada` & `F-NEW-T8` `2e9b7a3b`). |
| **Multi-Tenant Factory- & Projektmanager-Dashboard** | **Google Gemini (`gemini-3.5-flash-lite`)** + lokales Ollama *(Factory-Werkzeug, kein Kundenprodukt)* | Vollständig getrennt als `FACTORY-DEV` in [`costs/usage.csv`](../costs/usage.csv) und [`docs/Review/Stellungnahme_Dashboard_und_CICD_Team_3.md`](Review/Stellungnahme_Dashboard_und_CICD_Team_3.md) ausgewiesen. |

### 8.2 Begründung der Verlängerung & Nutzen für den Kunden-Projektmanager
1. **Zweck des Gemini-Einsatzes in Termin 8:** Das Kundenprodukt selbst wurde ohne Cloud-API vollständig lokal gebaut und getestet. Die Gemini-API (`gemini-3.5-flash-lite`) wurde ausschließlich für die schnelle Iteration des **Multi-Tenant-Dashboards** (`src/observability/dashboard.py`, `dashboard_io.py`, `dashboard_template.html`) eingesetzt, das sowohl dem Team als auch dem **Projektmanager des Kunden** Live-Transparenz über Fortschritt, Kosten (`costs/usage.csv`), Lauf-Dokumentation (`documentation_agent`) und schnellen CI/CD-Feedback-Flow liefert.
2. **Erklärung der Budgetabweichung:** Die in Session 8 ausgewiesene Credit-Abweichung gegenüber dem ursprünglichen Kundenplan (`779,42 Credits`) resultiert maßgeblich aus diesen `FACTORY-DEV`-Dashboard-Läufen und wird strikt getrennt von den produktiven Kundenlieferkosten ausgewiesen.
3. **Auflagen & Sofort-Regel (Compliance):**
   - Alle vier Auflagen aus Abschnitt 6 gelten unverändert (volle Abrechnung nach Kurs-Kostenmodell inkl. CI-Credits & menschlicher Zeit, lückenlose JSONL-Traces, Secrets ausschließlich in `.gitignore`-geschützter `.env`, 100 % Austauschbarkeit über `LLM_PROVIDER`).
   - **Verbindliche Governance-Regel ab sofort:** Solange für Termine 6–8 (und Folge-Termine) keine ausdrückliche schriftliche Freigabe durch die Kursleitung vorliegt, werden **alle** Pipeline- und Dashboard-Läufe ausschließlich über **lokales Ollama** (`agy-planner-35b` + `agy-coder-9b`) bzw. **HAW-ICC** ausgeführt.

### 8.3 Freigabe-Vermerk der Kursleitung (Termine 6–8 – HansePack)
- [ ] **Verlängerung für Termine 6–8 (nur `FACTORY-DEV` / Dashboard-Werkzeug) genehmigt** unter den Auflagen aus Abschnitt 6
- [ ] **Nicht genehmigt** – künftig strikt nur lokales Ollama / HAW-ICC auch für interne Factory-Werkzeuge
- **Datum / Prüfer (Kursleitung):** _ausstehend_

