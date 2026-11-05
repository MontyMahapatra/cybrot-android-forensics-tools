# ADR 0002 Preserve analysis runs

**Status:** Proposed

## Context

The current `store_analysis_results` operation deletes the existing rows for an evidence/parser pair before inserting a rerun. That prevents comparison and conflicts with the roadmap's requirement to preserve prior results.

## Decision proposal

Represent each analysis execution as a distinct run with a stable identifier, parser identity/version, tool version, start/end timestamps, status, and associated output records. A rerun appends a new run and never deletes prior results as a side effect.

## Consequences

- Case databases need a versioned migration before run IDs become required for new results.
- Existing schema-v2 artifacts need a documented legacy-run mapping.
- The UI will need a way to select or compare runs, which is separate implementation work.
- Retention and export policies must account for case database growth.

## Review gate

Approve the data model and migration plan before implementing the schema change. This ADR does not authorize a database migration by itself.

