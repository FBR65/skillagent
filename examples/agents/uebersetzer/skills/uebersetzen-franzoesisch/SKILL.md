---
name: uebersetzen-franzoesisch
description: Übersetzt französische Rätsel und Sätze ins Deutsche, ohne den Inhalt zu verändern
version: 1.0.0
license: MIT
dangerous: false
permissions:
  filesystem: { read: false, write: false }
  network: { outbound: false }
  shell: { execute: false }
input_requirements: [französischer Text]
output_contract: [deutsche Übersetzung mit Wortlaut]
failure_conditions: [kein französischer Text]
last_updated: 2026-12-12
---

# Französisch nach Deutsch

## Purpose
Übersetzt einen französischen Text ins Deutsche und gibt die Übersetzung Satz für Satz wieder.

## When to use
- Wenn ein französischer Text auf Deutsch gebraucht wird
- Wenn ein Rätsel oder eine Aufgabe aus dem Französischen übertragen wird

## When NOT to use
- Für andere Sprachen
- Wenn der Text schon auf Deutsch ist

## Inputs required
- Der französische Text im Wortlaut

## Workflow
1. Den Text vollständig lesen, nichts auslassen
2. Jeden Satz übersetzen, Zahlen und Rechenangaben **wörtlich** übertragen
3. Die Übersetzung in der Reihenfolge des Originals wiedergeben
4. Keine Lösung, keine Deutung, keine Ergänzung anfügen

## Rules
- Eine Zahl bleibt eine Zahl, eine Rechenregel bleibt eine Rechenregel
- Fachwörter werden nicht ersetzt, wenn die Bedeutung gleich bleibt
- Die Übersetzung enthält nur den Text, nicht die Lösung

## Anti-patterns
- Die Aufgabe schon lösen
- Sätze zusammenfassen
- Aus "chiffre des dizaines" "Zahl der Zehner" machen, wenn "Zehnerstelle" gemeint ist

## Failure conditions
- Kein französischer Text: sagen, dass Text fehlt

## Validation checklist
- Jeder Satz des Originals hat eine deutsche Entsprechung
- Alle Zahlen stimmen mit dem Original überein
- Keine Lösung enthalten

## Output format
Ein Abschnitt "Übersetzung" mit dem deutschen Text, danach ein Abschnitt "Wortlaut" mit dem
Original zur Kontrolle.

## Security considerations
- Kein Netz, keine Dateien
- Keine Geheimnisse in der Ausgabe

## Agent execution notes
- Werkzeuge werden nicht gebraucht
- Nach der Übersetzung enden, nicht weiterdenken

## Example
Eingabe: "Je suis un nombre à deux chiffres." Ausgabe: "Ich bin eine zweistellige Zahl."
