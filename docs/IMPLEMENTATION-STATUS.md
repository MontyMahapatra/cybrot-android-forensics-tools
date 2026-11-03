# Cybrot Android Forensics — Implementation Status

## Approved architecture

- **Desktop:** Hybrid, incremental. Preserve the existing Python forensic engine and add a clearer presentation/service boundary before considering a toolkit migration. The current dark workstation theme remains on Tkinter; this is not yet a completed UI-framework abstraction.
- **Evidence:** Hybrid. SQLite stores case metadata and provenance. Managed, per-evidence copies live under the case's \`evidence/\` directory. The original source path is retained.
- **Development:** Preserve existing functionality and migrate in small, reviewable changes.

## Implemented in this branch

### Evidence snapshot baseline

- Evidence import now creates a managed copy under \`<case>/evidence/<evidence-id>/\`.
- The copy is hashed while streaming; the source file is checked for size, modification-time and file-identity stability during the copy.
- The managed copy is independently rehashed before it is accepted.
- Original source paths and managed-copy paths are stored separately.
- Android SQLite parsing now reads the managed copy when one exists, with fallback to the original path for legacy cases.
- Schema migration adds \`evidence_path\`; existing referenced evidence remains readable and is not silently copied or rewritten.

### Audit integrity

- Schema v4 adds a SHA-256 hash chain to audit events.
- Existing audit events are backfilled in row order during migration.
- \`verify_audit_chain()\` checks event content, linkage and the current chain head.
- This is **tamper-evident, not immutable**: an administrator who can rewrite the database and recompute every hash can replace the chain. Signed checkpoints or an independently controlled append-only destination remain required for stronger assurance.

### Desktop UI

- Introduced a centralized dark palette for the existing Tkinter workstation.
- Updated notebook, buttons, entries, labels, progress bars and evidence tables for dark presentation.
- Evidence-import background jobs now capture case path and examiner on the UI thread, preventing a case switch from redirecting an in-flight import.

### Add-on loading

- Add-on IDs, names and versions receive basic manifest validation.
- Duplicate add-on IDs are rejected.
- Failed imports are removed from \`sys.modules\`.
- **Add-ons still execute in-process with the user's permissions.** Validation is not a sandbox and does not make untrusted add-ons safe.

### Regression tests added

- Managed-copy hash and original-source preservation.
- Evidence integrity recheck.
- Audit-chain tamper detection.

Run locally with:

\`\`\`bash
python -m unittest discover -s tests -v
\`\`\`

Tests have been added but were not executed in this remote GitHub-only editing session.

## Still outstanding from the audit roadmap

1. External signed audit checkpoints and independent audit export.
2. File-system access controls, storage encryption/key management and explicit evidence-store health checks.
3. Stronger source identity/race checks for network and unusual file systems.
4. Full transactional cleanup and recovery tests for interrupted multi-file imports.
5. Add-on signing/allowlisting and isolated subprocess execution with a permission protocol.
6. A real UI/service adapter boundary and an evaluated Qt migration; dark styling alone is not that boundary.
7. Android device acquisition through a documented, consent-based ADB workflow.
8. Parser registry, immutable analysis-run history and broader validated artifact coverage.
9. CI, Windows runtime tests, fixture corpus and forensic validation evidence.
10. Signed, provenance-rich report exports.

## Forensic-use warning

A managed copy reduces dependence on a mutable source path, but the current case folder is still writable by the local account. Do not describe this version as write-protected, court-certified, or independently tamper-proof. Preserve the original acquisition media, maintain external chain-of-custody records, and validate the exported evidence and audit head hash independently.
