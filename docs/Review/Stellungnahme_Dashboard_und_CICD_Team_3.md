# Stellungnahme: Zweck und Einordnung des Factory-Dashboards & CI/CD-Flows

**Team:** PepeGroup (Team 3: David Pisarkiewicz, Maxim Bers, Lars Boos, Mehrose Farooq)  
**Datum:** 2026-11-30  
**Bezug:** Factory-Repository (`BohdanBerlev/agentic_ai_peppe`), Session 8 (`evidence/session-08.md`)  
**Betroffene Artefakte:** `src/observability/dashboard.py`, `src/observability/dashboard_template.html`, `docs/dashboard/customer-agentic-dashboard.html`

---

## 1. Warum wir das Dashboard gebaut haben

Das Multi-Tenant-Dashboard wurde gezielt als **operatives Werkbank- und Steuerungswerkzeug für den Projektleiter sowie als transparente Übersicht für den Kunden** entwickelt. Es dient vier konkreten operativen Zwecken im agilen Projektalltag:

1. **Schnelles CI/CD & agiler Feedback-Flow:** Abnahme- und Review-Feedback (z. B. nach Kundendemos oder Dozenten-Reviews) lässt sich per Copy & Paste oder `.md`-Datei strukturiert einspielen und direkt über unsere eigene Factory-Pipeline (`src/workflows/feature_pipeline.py`) auf einem isolierten Git-Worktree-Branch verarbeiten.
2. **Projekt- und Qualitätsübersicht in Echtzeit:** Mandantenübergreifender Überblick über Projektstatus (`client-01` Nordwerk & `client-02` HansePack), Agenten-Workflows, Test-Gates und Human-Gate-Freigaben.
3. **Laufende Kostenkontrolle:** Direkte Visualisierung der realen Buchungen aus `costs/usage.csv` (getrennt nach Kundenlieferung, Experiment `R-02`, `FACTORY-DEV` und CI-Läufen), sodass Budgetabweichungen sofort sichtbar werden.
4. **Nachvollziehbare Dokumentation:** Direkte Anzeige der durch unseren `documentation_agent` erzeugten Lauf-Briefings (`docs/runs/`), verknüpft mit den jeweiligen Aufgabenblättern (`task sheets/`) und JSONL-Traces (`evidence/`).

---

## 2. Einordnung gegenüber Bewertungsraster und Kundenprodukt

Um Missverständnisse bei der manuellen oder KI-gestützten Bewertung auszuschließen, stellen wir folgende Punkte ausdrücklich klar:

- **Kein Anspruch auf „UI-Schmuck“-Bonus:** Gemäß Bewertungsraster (*„Kein Bonus für Agentenzahl, Autonomie, UI-Schmuck oder zusätzliche Frameworks“*) beansprucht Team 3 für das Dashboard **keinerlei Bonuspunkte**. Alle fachlichen, technischen und methodischen Anforderungen (`A1–A4`, `B1–B6`, `C1–C4`, `D1–D2` sowie `L8.1–L8.4`) sind vollständig und unabhängig vom Dashboard in [`evidence/session-08.md`](../../evidence/session-08.md), [`evidence/R02-comparison.md`](../../evidence/R02-comparison.md), `costs/usage.csv` und den verlinkten JSONL-Traces belegt.
- **Strikte Trennung vom Kundenprodukt:** Weder das Produkt **Nordwerk** (`client-01-website`, Tag `T6-NORDWERK-FROZEN` @ `d140f26`) noch das Produkt **HansePack** (`client-02-quotation`, Tag `HP-V2-v1.0` @ `622413e` / Produkt-Commit `9b0ea3e`, `68/68` Tests grün) enthält Dashboard- oder Factory-Code. Beide Kundenprodukte laufen 100 % eigenständig in einem frischen Checkout ohne Factory.
- **Ehrliche Kostentrennung (`FACTORY-DEV`):** Sämtliche Läufe für Bau und Weiterentwicklung des Dashboards sind in `costs/usage.csv` und `evidence/session-08.md` transparent als `FACTORY-DEV` getrennt von der HansePack-Kundenlieferung (`CR-02`) und dem isolierten `R-02`-Experiment verbucht. Die daraus entstandene Budgetabweichung ist offen ausgewiesen.
- **Selbsteinschätzung statt Fremdbewertung:** Im Dashboard dargestellte Rubrik-Übersichten dienen der internen Projektleitung zur Vollständigkeitsprüfung; sie stellen ausdrücklich eine Selbsteinschätzung dar und ersetzen weder die Kundenabnahme noch die Bewertung durch den Dozenten.
- **Session-Isolation & Governance beim Feedback-Flow:** Über das Dashboard angestoßene Feedback-Läufe ändern niemals direkt `main` oder eingefrorene Releases (`HP-V2-v1.0`, `T6-NORDWERK-FROZEN`). Eine 4-Schichten-Isolation (`SESSION_SCOPE_MAP`, isolierte Git-Worktrees unter `.feedback_worktrees/` auf eigenem Branch `feedback/<session>/<task_id>`, Scope-Prompt und deterministischer Post-Run-Scope-Guard) stellt sicher, dass Änderungen ausschließlich im zulässigen Session-Scope entstehen und erst nach menschlicher Prüfung (`git diff` / Human Gate) übernommen werden.

---

## 3. Zusammenfassung & Verbindliche Governance (Reaktion auf Feedback Termin 8)

Das Dashboard ist kein Selbstzweck und kein Bestandteil des Kundenprodukts, sondern eine bewusst gebaute **Factory-Observability- und CI/CD-Schnittstelle für Projektleitung und Kundenkommunikation**, mit der Kosten, Dokumentation, Qualitätssicherung und agiles Feedback jederzeit transparent und kontrollierbar bleiben.

Auf Basis des Feedbacks zu Termin 8 (`91/100 Punkte`) gelten ab sofort drei verbindliche Regeln:
1. **Vollständige Kostenbuchung:** Alle Dashboard-/Dokumentations-Traces, fehlende CI-Läufe (`+19` Runs) sowie `2,50 h` (`250,00 Cr.`, `time_source=estimated`) menschlicher Dashboard-Arbeitszeit sind lückenlos in [`costs/usage.csv`](../../costs/usage.csv) nachgebucht.
2. **Strikter Feature-Freeze fürs Dashboard:** Es werden keine weiteren Dashboard-Funktionen entwickelt, bevor Aufwand, menschliche Nacharbeit und Kosten je akzeptiertem Kunden-Task gemessen wurden.
3. **Provider-Governance:** Die Kursleitung hat eine mündliche Pauschalfreigabe für Cloud-Provider (Google Gemini, DeepSeek, Anthropic Claude) für alle Termine erteilt ([`docs/GEMINI_PROVIDER_WAIVER.md`](../GEMINI_PROVIDER_WAIVER.md)). Alle Läufe werden unabhängig vom Provider vollständig nach Kurs-Kostenmodell gebucht; lokales Ollama bzw. HAW-ICC bleibt über `LLM_PROVIDER` jederzeit verfügbar.
