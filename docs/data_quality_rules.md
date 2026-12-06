# Deterministic data quality rules

## Scoring formula

Project score:

`100 - (sum(open finding penalties / asset record count) * 100)`

Penalties:

- Critical: 25
- High: 15
- Medium: 8
- Low: 3
- Informational: 0

The score cannot fall below zero. The denominator is the number of asset records, with a minimum of one. Informational findings do not reduce the score.

## Implemented rules

| Rule ID | Rule | Category | Severity |
|---|---|---|---|
| DQ-001 | Duplicate asset tags | Uniqueness | High |
| DQ-002 | Missing asset parent | Completeness | Medium |
| DQ-003 | Parent reference not found | Referential integrity | Critical |
| DQ-004 | SAP identifier missing | Completeness | Medium |
| DQ-005 | Asset count above contractual limit | Scope | Critical |

Findings are recalculated deterministically from stored records. Human status changes and accepted exceptions are explicitly attributable and retain history.
