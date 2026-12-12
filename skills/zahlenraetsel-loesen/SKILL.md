---
name: zahlenraetsel-loesen
description: Löst Zahlenrätsel Schritt für Schritt, prüft jede Bedingung einzeln und nennt die Lösung
version: 1.0.0
license: MIT
dangerous: false
permissions:
  filesystem: { read: false, write: false }
  network: { outbound: false }
  shell: { execute: true }
input_requirements: [Rätseltext auf Deutsch]
output_contract: [Lösung mit Proberechnung]
failure_conditions: [Bedingung nicht eindeutig]
last_updated: 2026-12-12
---

# Zahlenrätsel lösen

## Purpose
Löst ein Zahlenrätsel, indem jede Bedingung einzeln in eine Rechnung übersetzt und am Ende
gegen die Lösung geprüft wird.

## When to use
- Wenn ein Rätsel eine Zahl über Bedingungen beschreibt
- Wenn Stellenzahlen, Vielfache oder Doppelte vorkommen

## When NOT to use
- Für Rätsel ohne Zahlen
- Für Gleichungssysteme mit mehreren Unbekannten ohne Stellenzwang

## Inputs required
- Der Rätseltext auf Deutsch, jede Bedingung einzeln

## Workflow
1. Jede Bedingung als Zeile aufschreiben und in eine Rechnung übersetzen
2. Die Zahl aus den Bedingungen bilden (Stellen getrennt behandeln)
3. Probe: jede Bedingung gegen die gefundene Zahl prüfen, einzeln, mit Ergebnis
4. Ergebnis mit einer Zeile begründen, warum es eindeutig ist

## Rules
- Eine zweistellige Zahl hat genau zwei Stellen: Zehner und Einer
- "Das Doppelte der Zehnerstelle" heißt: Einerstelle = 2 × Zehnerstelle
- Jede Probe wird mit der Zahl selbst gerechnet, nicht nach Gefühl

## Anti-patterns
- Die Lösung raten und die Probe nachträglich passend machen
- Stellen verwechseln (Zehner mit Einer)
- Eine zweite Lösung behaupten, ohne die Bedingung zu prüfen

## Failure conditions
- Bedingungen widersprechen sich: den Widerspruch nennen, keine Zahl erfinden

## Validation checklist
- Jede Bedingung hat eine eigene Probezeile
- Die Zahl hat so viele Stellen, wie verlangt
- Die Lösung ist eine Ziffernfolge, kein Rechenweg als Antwort

## Output format
Drei Abschnitte: "Bedingungen" (je Zeile eine Rechnung), "Probe" (je Bedingung ein Häkchen mit
Rechnung), "Lösung" (die Zahl, fett, ein Satz Begründung).

## Security considerations
- Kein Netz, keine Dateien
- Rechnen im Kopf oder mit einem Skript im Container

## Agent execution notes
- Rechnen darf über `run_skill_script` mit `scripts/probe.py` laufen, wenn die Sandbox an ist
- Sonst im Text rechnen und die Probezeilen hinschreiben

## Example
Bedingungen: Zehner = 3, Einer = 2 × 3 = 6. Zahl 36. Probe: Zehner 3 ✓, Einer 6 = 2 × 3 ✓.
