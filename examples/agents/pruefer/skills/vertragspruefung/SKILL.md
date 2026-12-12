---
name: vertragspruefung
description: Prüft ein Vertragsdokument aus den Notizen auf Fristen, Beträge und Kündigungsregeln
version: 1.0.0
license: MIT
dangerous: false
permissions:
  filesystem: { read: true, write: true }
  network: { outbound: false }
  shell: { execute: false }
input_requirements: [Vertragstext in den Notizen]
output_contract: [Notiz mit Prüfergebnis]
failure_conditions: [kein Vertrag gefunden]
last_updated: 2026-12-11
---

# Verträge prüfen

## Purpose
Findet in einem Vertrag die Fristen, Beträge und Kündigungsregeln und hält sie fest.

## When to use
- Wenn ein Vertrag geprüft werden soll
- Wenn Fristen aus einem Vertrag gesucht sind

## When NOT to use
- Für mündliche Absprachen
- Für Rechnungen

## Inputs required
- Name der Notiz mit dem Vertragstext

## Workflow
1. Notiz über `read_note` lesen
2. Fristen (Datum), Beträge (Euro) und Kündigungsregeln heraussuchen
3. Ergebnis als Notiz mit `write_note` ablegen, jede Angabe mit Zitatstelle

## Output
- Notiz `<vertrag>-pruefung` mit drei Abschnitten: Fristen, Beträge, Kündigung

## Errors
- Notiz fehlt: sagen, dass sie fehlt, nichts erfinden

## Limits
- Keine Rechtsberatung, nur Fundstellen
- Kein Netz

## Safety
- Schreibt nur in die Notizen, nie in den Skill-Ordner

## Examples
Eingabe: Notiz `mietvertrag`; Ausgabe: Notiz `mietvertrag-pruefung`

## Tests
- `search_notes` findet `mietvertrag`, `read_note` liefert den Text

## Version
1.0.0
