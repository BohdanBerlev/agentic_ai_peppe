# Team 3 – Feedback zu Session 9 (HarborFlow)

**91/100 Punkte – sehr starker technischer Stand. Formales Tagesziel gemäß Raster erreicht (4/4 Lernziele); zwei wichtige Governance-Risiken bleiben.**

Ihr habt einen fachlich überzeugenden ersten HarborFlow-Release geliefert. Unabhängig geprüft: **8/8 Produkttests** und **7/7 verdeckte API-Abnahmetests** bestanden. Auch die Datenfixtures stimmen bytegenau mit den unveränderten Kundendaten überein.

Besonders positiv ist der **nachweisbare substantielle Agentenbeitrag**: Die lokale Ollama-Factory erzeugte den neuen Service-/API-Code (Commit `f6ae55b`), Tests und QA-Ergebnisse. Mehrere fehlerhafte Versuche und die anschließende menschliche Korrektur sind transparent archiviert. Damit habt ihr das wesentliche Lernziel der Wiederverwendung einer bestehenden Factory am dritten Kunden erfüllt.

**Drei konkrete Prioritäten für Termin 10:**

1. **Schreibbereich der Factory absichern.** Eure Tests sperren die zwei bekannten fremden Kundenrepos, aber die allgemeine Scope-Prüfung lässt sich umgehen: Ein beliebiges Verzeichnis mit dem Namensbestandteil `client-03` oder der Datei `app/main.py` wird akzeptiert. Ich konnte dort mit eurem Schreibwerkzeug tatsächlich eine Datei anlegen. Erlaubt nur den vollständig aufgelösten, explizit konfigurierten Produktpfad und nehmt diesen Gegenbeispieltest in die CI auf.
2. **Menschliche Freigaben widerspruchsfrei dokumentieren.** Euer `human_approval_event` am finalen Produktcommit `bb0ec51` trägt strukturiert `changes_requested` und `quality_gate_blocked=true`, bezeichnet den Stand im Freitext aber gleichzeitig als technisch freigegeben. Nach erfolgreicher Nacharbeit braucht es ein eigenes positives, an den Commit gebundenes Freigabeereignis. Das ursprüngliche No-Go bleibt im Audit erhalten.
3. **Kosten und Freeze sauber abgleichen.** Der T9-Stand weist **305,01 Credits** gegenüber **260 Credits Plan** aus. Das ist für den dokumentierten Freeze konsistent, aber zwei spätere CI-Läufe desselben Tages fehlen in der Tagesendabrechnung (**mindestens 307,01 Credits**). Humanzeiten sind nur für zwei Teammitglieder erfasst und überwiegend geschätzt. Unterscheidet künftig klar zwischen Freeze-Snapshot, späterer Nacharbeit und tatsächlichem Aufwand.

**Fazit:** Eine der bisher überzeugendsten tatsächlichen Agenten-Code-Lieferungen im Kurs, mit sehr guter Produktqualität. Für Session 10 ist nicht die Zahl weiterer Agenten entscheidend, sondern dass die vorhandene Factory ausschließlich im autorisierten Kundenbereich arbeitet, Fehler zuverlässig blockiert und nach menschlicher Korrektur eindeutig und nachprüfbar freigibt.