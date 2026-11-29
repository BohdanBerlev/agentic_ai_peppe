# Team 3 – Feedback zu Termin 7

**94/100 Punkte – sehr starker Tagesstand; formales Tagesziel teilweise erreicht (3/4 Lernziele).**

Ihr habt den HansePack-Angebotsrechner überzeugend vervollständigt. **Alle 64 Produkttests bestanden** in meiner unabhängigen Prüfung. Besonders positiv sind eure echten lokalen Ollama-Läufe, die nachvollziehbaren Produkt-Commits und die vollständigen Tests für Q01–Q14 und E01–E10. Auch die kontrollierte Rabatt-Fehlerinjektion funktioniert: Q03 wird falsch berechnet, das Qualitätsgate verhindert die Freigabe, und ein anschließender Lauf bestätigt wieder den korrekten Stand.

Eure **R-02-Baseline ist reproduzierbar**: Der archivierte Patch erzeugt genau die von euch dokumentierten 28 Testfehler. Wichtig ist aber die Ursache: Die Agentenänderung erweitert nicht nur den Export, sondern über `build_export_payload` auch die reguläre API-Antwort. Die fehlende Multi-File-Fähigkeit erklärt daher nicht allein den Fehler.

**Drei Prioritäten für Termin 8:**

1. **Menschliche Freigaben besser absichern.** Eure Traces enden durchgehend mit `invalid_output` bzw. einer Empfehlung zur Eskalation, werden zum Teil aber anschließend als `approved` markiert. Dokumentiert konkret, welche Warnungen ein Mensch geprüft und warum er den Stand trotzdem freigegeben hat. Trennt außerdem geschätzte von tatsächlich gemessenen Review-Zeiten.
2. **Nur eine Factory-Verbesserung gleichzeitig untersuchen.** Multi-File-Support und JSON-Repair-Retry sind zwei Eingriffe. Fixiert vorher einen wirksamen, unabhängigen R-02-Akzeptanztest und eine konsistente Regressionserwartung, damit ihr die Wirkung später belastbar messen könnt.
3. **HP-V2 kontrolliert ausliefern.** Stellt für die neue Versandregel sicher, dass alle Kundenreferenzen, die Oberfläche und der JSON-Export übereinstimmen; dokumentiert Kosten, Gate und menschliche Freigabe am konkreten Release-Commit.

**Insgesamt ein großer Fortschritt gegenüber Termin 6.** Eure Factory erzeugt inzwischen fachlich korrekte Software und erkennt gezielt eingeschleuste Fehler. Der nächste Qualitätssprung besteht darin, auch Eskalationen, menschliche Freigaben und Optimierungsexperimente genauso streng abzusichern wie die Fachtests.
