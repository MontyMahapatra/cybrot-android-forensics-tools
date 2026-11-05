# Changelog

Notable project changes are recorded here. Version numbers follow Semantic Versioning where practical.

## 0.2.1 — 2026-11-05

- Added automated regression coverage for case storage, evidence integrity, parser behavior, SQLite viewing, and add-on loading.
- Closed read-only SQLite viewer connections after each operation to avoid holding evidence files open on Windows.
- Added the regression suite to the Windows build workflow.

## 0.2.0 — 2026-10-30

- Added modular Windows desktop shell with a versioned add-on API.
- Added case create/open, SQLite metadata, audit events, and schema migration.
- Added individual file and extracted-folder evidence cataloging with SHA-256 hashes.
- Added read-only Android SQLite analysis for recognized SMS, call, contacts, and Chrome URL-history layouts.
- Added SQLite table viewer, timeline, integrity recheck, evidence catalog, audit viewer, and HTML case reports.
- Added Windows standalone-folder build scripts and release documentation.

## 0.1.0 — 2026-10-30

- Established initial product scope and examiner workflow documentation.
- Added the first case foundation prototype.

