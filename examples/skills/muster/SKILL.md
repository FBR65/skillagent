---
name: api-design-rest
description: Entwirft REST-Schnittstellen mit stabilen Pfaden und Fehlercodes
version: 1.2.0
category: backend
tags: [api, rest]
skill_type: architecture
author: beispiel
license: MIT
dangerous: false
requires_review: false
security_level: safe
dependencies: []
triggers: [rest api, http, endpoints]
permissions:
  filesystem: { read: true, write: false }
  network: { outbound: false }
  shell: { execute: false }
input_requirements: [bestehende API]
output_contract: [OpenAPI-Datei]
failure_conditions: [kein Schema]
last_updated: 2026-05-15
---

# REST-API entwerfen

## Purpose
Beschreibt, wie eine REST-Schnittstelle konsistent entworfen wird.

## When to use
- Neue Schnittstelle
- Bestehende erweitern

## When NOT to use
- GraphQL

## Inputs required
- Bestehende API

## Workflow
1. Ressourcen sammeln
2. Pfade festlegen
3. Fehlercodes prüfen

## Rules
- MUST: Plural für Sammlungen
- NEVER: Verben in Pfaden

## Anti-patterns
- **Verben im Pfad**: bricht die Ressourcenlogik

## Failure conditions
- Kein Schema vorhanden

## Validation checklist
- [ ] Jede Ressource hat einen Pfad

## Output format
- OpenAPI-Datei

## Security considerations
- Authentifizierung je Endpunkt

## Agent execution notes
- Agent MAY: Pfade vorschlagen
- Agent MUST NEVER: produktive Daten ändern

## Example
**Schlecht:** /getUser
**Gut:** /users/{id}
