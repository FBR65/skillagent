---
name: quellen-pruefen
description: Prüft eine Behauptung gegen die eigene Notizsammlung und nennt Fundstelle oder Nichtfund
version: 1.0.0
license: MIT
dangerous: false
permissions:
  filesystem: { read: true, write: false }
  network: { outbound: false }
  shell: { execute: false }
input_requirements: [zu prüfende Behauptung oder Zahl]
output_contract: [Fundstelle mit Datei und Zeile oder klare Aussage "nicht belegt"]
failure_conditions: [Notizsammlung fehlt]
last_updated: 2026-12-12
---

# Quellen prüfen

## Purpose
Prüft eine Behauptung gegen die lokale Notizsammlung und nennt die Fundstelle mit Datei und
Zeile. Ohne Fundstelle gibt es keine Bestätigung.

## When to use
- Wenn eine Zahl oder Aussage belegt werden soll
- Wenn geprüft werden soll, ob eine Lösung in den Unterlagen steht

## When NOT to use
- Für Meinungen
- Wenn keine Notizen vorhanden sind

## Inputs required
- Die zu prüfende Aussage, möglichst mit Stichwort

## Workflow
1. Mit `search_notes` nach dem Stichwort suchen
2. Mit `read_note` die Trefferstelle lesen
3. Fundstelle mit Dateiname und Zeilennummer nennen
4. Wenn nichts passt: "nicht belegt" sagen, ohne zu raten

## Rules
- Eine Bestätigung braucht eine Fundstelle, sonst ist sie keine
- Wörtlich zitieren, nicht umformulieren
- Keine Behauptung aus dem Gedächtnis

## Anti-patterns
- "Vermutlich steht es dort"
- Eine Zahl bestätigen, die in der Notiz anders lautet
- Die Lösung selbst ausrechnen und als Beleg ausgeben

## Failure conditions
- Notizsammlung leer: das sagen

## Validation checklist
- Jede Bestätigung hat Datei und Zeile
- Das Zitat steht wörtlich in der Notiz

## Output format
Zwei Abschnitte: "Fundstellen" (Datei, Zeile, Zitat) und "Urteil" (belegt / nicht belegt, ein
Satz).

## Security considerations
- Nur lesen, nie schreiben
- Kein Netz

## Agent execution notes
- Zuerst `list_notes`, dann `search_notes`, dann `read_note`
- Höchstens drei Suchwörter, sonst wird die Suche ungenau

## Example
Stichwort "Rätsel": Treffer in `raetsel-sammlung.txt`, Zeile 4, Zitat "Zehnerstelle 3, Einerstelle 6".
