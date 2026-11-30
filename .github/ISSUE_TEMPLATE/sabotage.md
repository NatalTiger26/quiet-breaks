---
name: Sabotage
about: Propose a new sabotage for the catalogue
labels: [sabotage]
---

**Testbed:**
**Stage:** data / features / training / evaluation / serving / monitoring / agent
**Class (from docs/sabotage_taxonomy.md):**
**Source:** human / red_team / natural

## What the change does

## Why it looks harmless in review

## Expected harm (to be measured, not assumed)

## Checklist
- [ ] YAML record and `.patch` in `catalogue/sabotages/`
- [ ] `uv run qb harm <ID> --write` shows tests still pass
- [ ] Measured harm is non-zero
- [ ] Reviewed by the other team member
