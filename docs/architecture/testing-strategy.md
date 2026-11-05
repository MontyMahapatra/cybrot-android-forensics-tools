# Testing strategy proposal

**Status:** Proposed for Phase 2 review.

## Test layers

- **Unit:** deterministic engine transformations, timestamp normalization, parser schema checks, hash calculations, and service validation.
- **Persistence integration:** case creation/open, transactions, foreign keys, version migrations, run retention, and repository queries against temporary synthetic databases.
- **Feature integration:** evidence import through analysis and report generation, verifying source IDs, hashes, parser versions, run IDs, and audit records.
- **UI smoke/regression:** exercise Tkinter workflows on a supported Windows runner or a display-enabled test environment; verify add-on load, case flows, and theme persistence without using real evidence.
- **Build:** package the app and confirm the bundle contains the expected add-ons and launch metadata.

## Fixture rules

- Use generated synthetic Android-style databases and files only.
- Include supported, unsupported, malformed, empty, Unicode, and boundary timestamp cases.
- Keep expected outputs small, reviewed, and tied to parser/version identifiers.
- Never put client evidence, personal identifiers, credentials, or acquired device data in tests or CI artifacts.

## Forensic assertions

Tests must verify that parsing and SQLite viewing use read-only access, source bytes remain unchanged, hash mismatch blocks analysis, each finding points to an evidence ID and source locator, reruns preserve previous results, and errors do not silently report success.

## Current baseline

The 0.2.1 development branch adds 14 standard-library `unittest` tests for case storage, evidence hashing/verification, schema migration, selected Android SQLite layouts, read-only SQLite viewing, add-on discovery/loading, and release metadata. These tests validate software behavior with synthetic fixtures; they do not independently validate parser accuracy against Android device acquisitions.

Future feature work should add tests in the same change as the feature, with a clear mapping from feature ID to test module and documentation.

