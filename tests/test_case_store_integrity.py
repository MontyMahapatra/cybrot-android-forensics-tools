"""Regression tests for evidence snapshots and audit-chain verification."""

import hashlib
import tempfile
import unittest
from pathlib import Path

from cybrot.case_store import (
    create_case,
    import_evidence,
    sha256_file,
    verify_audit_chain,
    verify_evidence,
)


class CaseStoreIntegrityTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.case_dir = self.root / "case"
        self.source = self.root / "sample.bin"
        self.source.write_bytes(b"cybrot-forensic-fixture\x00\x01")
        create_case(
            self.case_dir,
            case_id="TEST-001",
            name="Integrity test",
            examiner="Test Examiner",
        )

    def tearDown(self):
        self.temp.cleanup()

    def test_import_creates_verified_managed_copy_without_modifying_source(self):
        original_hash = hashlib.sha256(self.source.read_bytes()).hexdigest()
        records = import_evidence(self.case_dir, [self.source], "Test Examiner")
        self.assertEqual(len(records), 1)
        record = records[0]
        managed = Path(record["evidence_path"])
        self.assertEqual(record["copy_mode"], "managed_copy")
        self.assertTrue(managed.is_file())
        self.assertEqual(sha256_file(managed), original_hash)
        self.assertEqual(hashlib.sha256(self.source.read_bytes()).hexdigest(), original_hash)
        result = verify_evidence(self.case_dir, record["evidence_id"], "Test Examiner")
        self.assertEqual(result["status"], "match")

    def test_audit_chain_detects_modified_event(self):
        import sqlite3
        from cybrot.case_store import DB_NAME

        self.assertTrue(verify_audit_chain(self.case_dir)["valid"])
        with sqlite3.connect(self.case_dir / DB_NAME) as conn:
            conn.execute("UPDATE audit_events SET action='tampered' WHERE action='case_created'")
        result = verify_audit_chain(self.case_dir)
        self.assertFalse(result["valid"])
        self.assertEqual(result["reason"], "Hash-chain mismatch.")


if __name__ == "__main__":
    unittest.main()
