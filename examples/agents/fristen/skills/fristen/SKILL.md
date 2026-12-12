---
name: protokoll-aus-fristen
description: Liest Fristen aus Notizen und rechnet die verbleibenden Tage bis zum Stichtag
version: 1.0.0
license: MIT
dangerous: false
permissions:
  filesystem: { read: true, write: false }
  network: { outbound: false }
  shell: { execute: true }
input_requirements: [Stichtag als ISO-Datum YYYY-MM-DD]
output_contract: [Datei frist.txt im Ausgabeordner]
failure_conditions: [kein gültiges Datum]
last_updated: 2026-12-11
---

# Fristen zählen

## Purpose
Rechnet aus einem Stichtag die verbleibenden Tage ab heute und legt das Ergebnis ab.

## When to use
- Wenn eine Frist in Tagen genannt werden soll
- Wenn ein Stichtag als Datum vorliegt

## When NOT to use
- Wenn kein Datum vorliegt
- Für Uhrzeiten

## Inputs required
- Stichtag im Format `YYYY-MM-DD`

## Workflow
1. Skript `scripts/frist.py` mit dem Stichtag als Argument starten
2. Ergebnis aus `frist.txt` im Ausgabeordner lesen
3. Die Zahl nennen, ohne Ausschmückung

## Output
- `frist.txt` mit einer Zeile: `Stichtag: <datum>, Tage: <zahl>`

## Errors
- Ungültiges Datum: das Skript endet mit Exitcode 2 und schreibt den Grund

## Limits
- Kein Netz, keine Uhrzeit, keine Feiertage
- Nur Daten ab dem laufenden Tag

## Safety
- Liest und schreibt nur im Ausgabeordner
- Kein Netzzugriff

## Examples
Eingabe `2027-01-12`, Ausgabe `Stichtag: 2027-01-12, Tage: 28`

## Tests
- `python3 scripts/frist.py 2027-01-12` schreibt eine Zeile nach `frist.txt`

## Version
1.0.0
