"""SQLite-backed case metadata and evidence provenance."""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import shutil
import tempfile
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from cybrot import __version__

DB_NAME = "cybrot_case.sqlite3"
SCHEMA_VERSION = 4


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@contextmanager
def _connect(case_dir: Path) -> Iterator[sqlite3.Connection]:
    db_path = case_dir / DB_NAME
    if not db_path.is_file():
        raise FileNotFoundError(f"No Cybrot case database found in {case_dir}")
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
    finally:
        conn.close()


def create_case(case_dir: Path, *, case_id: str, name: str, examiner: str,
                organization: str = "", notes: str = "") -> dict[str, Any]:
    case_dir = case_dir.expanduser().resolve()
    if not case_id.strip() or not name.strip() or not examiner.strip():
        raise ValueError("Case ID, case name, and examiner are required.")
    case_dir.mkdir(parents=True, exist_ok=True)
    for folder in ("evidence", "exports", "logs"):
        (case_dir / folder).mkdir(exist_ok=True)
    db_path = case_dir / DB_NAME
    if db_path.exists():
        raise FileExistsError(f"A Cybrot case already exists in {case_dir}")

    case = {
        "case_uuid": str(uuid.uuid4()), "case_id": case_id.strip(),
        "name": name.strip(), "examiner": examiner.strip(),
        "organization": organization.strip(), "notes": notes.strip(),
        "created_at": utc_now(), "app_version": __version__,
        "schema_version": SCHEMA_VERSION,
    }
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        conn.executescript("""
            CREATE TABLE case_metadata (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
            CREATE TABLE evidence_items (
                evidence_id TEXT PRIMARY KEY,
                source_path TEXT NOT NULL,
                evidence_path TEXT,
                file_name TEXT NOT NULL,
                file_size INTEGER NOT NULL,
                modified_at TEXT,
                imported_at TEXT NOT NULL,
                examiner TEXT NOT NULL,
                sha256 TEXT,
                hash_status TEXT NOT NULL,
                copy_mode TEXT NOT NULL DEFAULT 'reference',
                duplicate_of TEXT REFERENCES evidence_items(evidence_id)
            );
            CREATE TABLE audit_events (
                event_id TEXT PRIMARY KEY,
                occurred_at TEXT NOT NULL,
                actor TEXT NOT NULL,
                action TEXT NOT NULL,
                details_json TEXT NOT NULL,
                previous_hash TEXT,
                event_hash TEXT
            );
            CREATE TABLE parsed_artifacts (
                artifact_id TEXT PRIMARY KEY,
                evidence_id TEXT NOT NULL REFERENCES evidence_items(evidence_id),
                artifact_type TEXT NOT NULL,
                title TEXT NOT NULL,
                event_time TEXT,
                source_locator TEXT NOT NULL,
                parser_id TEXT NOT NULL,
                parser_version TEXT NOT NULL,
                parsed_at TEXT NOT NULL,
                record_json TEXT NOT NULL
            );
            CREATE INDEX idx_evidence_hash ON evidence_items(sha256);
            CREATE INDEX idx_audit_time ON audit_events(occurred_at);
            CREATE INDEX idx_artifact_time ON parsed_artifacts(event_time);
            CREATE INDEX idx_artifact_type ON parsed_artifacts(artifact_type);
        """)
        conn.executemany("INSERT INTO case_metadata(key, value) VALUES (?, ?)",
                         [(key, json.dumps(value, ensure_ascii=False)) for key, value in case.items()])
        _audit(conn, case["examiner"], "case_created", {"case_id": case["case_id"]})
        conn.commit()
    except Exception:
        conn.close()
        db_path.unlink(missing_ok=True)
        raise
    conn.close()
    return case


def _audit(conn: sqlite3.Connection, actor: str, action: str, details: dict[str, Any]) -> None:
    event_id, occurred_at = str(uuid.uuid4()), utc_now()
    details_json = json.dumps(details, ensure_ascii=False, sort_keys=True)
    columns = {row[1] for row in conn.execute("PRAGMA table_info(audit_events)")}
    if {"previous_hash", "event_hash"}.issubset(columns):
        previous = conn.execute("SELECT event_hash FROM audit_events ORDER BY rowid DESC LIMIT 1").fetchone()
        previous_hash = previous[0] if previous else "0" * 64
        payload = {"event_id": event_id, "occurred_at": occurred_at, "actor": actor,
                   "action": action, "details_json": details_json, "previous_hash": previous_hash}
        event_hash = hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True,
            separators=(",", ":")).encode("utf-8")).hexdigest()
        conn.execute("""INSERT INTO audit_events
            (event_id, occurred_at, actor, action, details_json, previous_hash, event_hash)
            VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (event_id, occurred_at, actor, action, details_json, previous_hash, event_hash))
    else:
        conn.execute("INSERT INTO audit_events (event_id, occurred_at, actor, action, details_json) VALUES (?, ?, ?, ?, ?)",
                     (event_id, occurred_at, actor, action, details_json))


def open_case(case_dir: Path) -> dict[str, Any]:
    case_dir = case_dir.expanduser().resolve()
    with _connect(case_dir) as conn:
        rows = conn.execute("SELECT key, value FROM case_metadata").fetchall()
        case = {row["key"]: json.loads(row["value"]) for row in rows}
        version = case.get("schema_version", 1)
        if version > SCHEMA_VERSION:
            raise ValueError("This case uses an unsupported schema version.")
        if version < SCHEMA_VERSION:
            _migrate_schema(conn, version)
            case["schema_version"] = SCHEMA_VERSION
    case["directory"] = str(case_dir)
    return case


def _migrate_schema(conn: sqlite3.Connection, version: int) -> None:
    if version < 2:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS parsed_artifacts (
                artifact_id TEXT PRIMARY KEY,
                evidence_id TEXT NOT NULL REFERENCES evidence_items(evidence_id),
                artifact_type TEXT NOT NULL,
                title TEXT NOT NULL,
                event_time TEXT,
                source_locator TEXT NOT NULL,
                parser_id TEXT NOT NULL,
                parser_version TEXT NOT NULL,
                parsed_at TEXT NOT NULL,
                record_json TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_artifact_time ON parsed_artifacts(event_time);
            CREATE INDEX IF NOT EXISTS idx_artifact_type ON parsed_artifacts(artifact_type);
        """)
        conn.execute("UPDATE case_metadata SET value=? WHERE key='schema_version'",
                     (json.dumps(2),))
        examiner_row = conn.execute("SELECT value FROM case_metadata WHERE key='examiner'").fetchone()
        actor = json.loads(examiner_row[0]) if examiner_row else "Cybrot"
        _audit(conn, actor, "case_schema_migrated", {"from_version": version, "to_version": 2})
        conn.commit()
    if version < 3:
        columns = {row[1] for row in conn.execute("PRAGMA table_info(evidence_items)")}
        if "evidence_path" not in columns:
            conn.execute("ALTER TABLE evidence_items ADD COLUMN evidence_path TEXT")
        conn.execute("UPDATE case_metadata SET value=? WHERE key='schema_version'",
                     (json.dumps(3),))
        examiner_row = conn.execute("SELECT value FROM case_metadata WHERE key='examiner'").fetchone()
        actor = json.loads(examiner_row[0]) if examiner_row else "Cybrot"
        _audit(conn, actor, "case_schema_migrated", {"from_version": 2, "to_version": 3})
        conn.commit()

    if version < 4:
        columns = {row[1] for row in conn.execute("PRAGMA table_info(audit_events)")}
        if "previous_hash" not in columns:
            conn.execute("ALTER TABLE audit_events ADD COLUMN previous_hash TEXT")
        if "event_hash" not in columns:
            conn.execute("ALTER TABLE audit_events ADD COLUMN event_hash TEXT")
        previous_hash = "0" * 64
        rows = conn.execute("SELECT event_id, occurred_at, actor, action, details_json FROM audit_events ORDER BY rowid").fetchall()
        for row in rows:
            payload = {"event_id": row["event_id"], "occurred_at": row["occurred_at"],
                       "actor": row["actor"], "action": row["action"],
                       "details_json": row["details_json"], "previous_hash": previous_hash}
            event_hash = hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True,
                separators=(",", ":")).encode("utf-8")).hexdigest()
            conn.execute("UPDATE audit_events SET previous_hash=?, event_hash=? WHERE event_id=?",
                         (previous_hash, event_hash, row["event_id"]))
            previous_hash = event_hash
        conn.execute("UPDATE case_metadata SET value=? WHERE key='schema_version'", (json.dumps(4),))
        examiner_row = conn.execute("SELECT value FROM case_metadata WHERE key='examiner'").fetchone()
        actor = json.loads(examiner_row[0]) if examiner_row else "Cybrot"
        _audit(conn, actor, "case_schema_migrated", {"from_version": 3, "to_version": 4})
        conn.commit()



def verify_audit_chain(case_dir: Path) -> dict[str, Any]:
    """Verify the local SHA-256 hash chain; this is tamper-evident, not immutable."""
    with _connect(case_dir) as conn:
        columns = {row[1] for row in conn.execute("PRAGMA table_info(audit_events)")}
        if not {"previous_hash", "event_hash"}.issubset(columns):
            return {"valid": False, "checked_events": 0, "reason": "Audit hash-chain migration is required."}
        rows = conn.execute("SELECT event_id, occurred_at, actor, action, details_json, previous_hash, event_hash FROM audit_events ORDER BY rowid").fetchall()
    previous_hash = "0" * 64
    for index, row in enumerate(rows, start=1):
        payload = {"event_id": row["event_id"], "occurred_at": row["occurred_at"],
                   "actor": row["actor"], "action": row["action"],
                   "details_json": row["details_json"], "previous_hash": previous_hash}
        calculated = hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True,
            separators=(",", ":")).encode("utf-8")).hexdigest()
        if row["previous_hash"] != previous_hash or row["event_hash"] != calculated:
            return {"valid": False, "checked_events": index - 1,
                    "failed_event_id": row["event_id"], "reason": "Hash-chain mismatch."}
        previous_hash = row["event_hash"]
    return {"valid": True, "checked_events": len(rows), "head_hash": previous_hash}


def get_evidence(case_dir: Path, evidence_id: str) -> dict[str, Any] | None:
    with _connect(case_dir) as conn:
        row = conn.execute("SELECT * FROM evidence_items WHERE evidence_id=?", (evidence_id,)).fetchone()
        return dict(row) if row else None


def store_analysis_results(case_dir: Path, evidence_id: str, *, parser_id: str,
                           parser_version: str, records: list[dict[str, Any]],
                           actor: str) -> None:
    parsed_at = utc_now()
    with _connect(case_dir) as conn:
        conn.execute("DELETE FROM parsed_artifacts WHERE evidence_id=? AND parser_id=?",
                     (evidence_id, parser_id))
        for record in records:
            conn.execute("""INSERT INTO parsed_artifacts
                (artifact_id, evidence_id, artifact_type, title, event_time, source_locator,
                 parser_id, parser_version, parsed_at, record_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (str(uuid.uuid4()), evidence_id, record["artifact_type"], record["title"],
                 record.get("event_time"), record["source_locator"], parser_id,
                 parser_version, parsed_at,
                 json.dumps(record.get("details", {}), ensure_ascii=False, sort_keys=True)))
        _audit(conn, actor, "evidence_analyzed", {
            "evidence_id": evidence_id, "parser_id": parser_id,
            "parser_version": parser_version, "record_count": len(records),
        })
        conn.commit()


def list_artifacts(case_dir: Path, *, limit: int = 5000) -> list[dict[str, Any]]:
    with _connect(case_dir) as conn:
        rows = conn.execute("""SELECT p.*, e.file_name, e.source_path
            FROM parsed_artifacts p JOIN evidence_items e USING(evidence_id)
            ORDER BY CASE WHEN p.event_time IS NULL THEN 1 ELSE 0 END, p.event_time DESC
            LIMIT ?""", (limit,)).fetchall()
        result = []
        for row in rows:
            item = dict(row)
            item["details"] = json.loads(item.pop("record_json"))
            result.append(item)
        return result


def list_evidence(case_dir: Path) -> list[dict[str, Any]]:
    with _connect(case_dir) as conn:
        return [dict(row) for row in conn.execute(
            "SELECT * FROM evidence_items ORDER BY imported_at DESC, file_name")]


def list_audit_events(case_dir: Path, limit: int = 200) -> list[dict[str, Any]]:
    with _connect(case_dir) as conn:
        return [dict(row) for row in conn.execute(
            "SELECT * FROM audit_events ORDER BY occurred_at DESC LIMIT ?", (limit,))]


def record_event(case_dir: Path, actor: str, action: str, details: dict[str, Any]) -> None:
    with _connect(case_dir) as conn:
        _audit(conn, actor, action, details)
        conn.commit()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify_evidence(case_dir: Path, evidence_id: str, actor: str) -> dict[str, Any]:
    """Rehash a referenced file and record the comparison in the case audit log."""
    with _connect(case_dir) as conn:
        row = conn.execute("SELECT * FROM evidence_items WHERE evidence_id=?", (evidence_id,)).fetchone()
        if row is None:
            raise KeyError(f"Evidence item not found: {evidence_id}")
        record = dict(row)

    source = Path(record.get("evidence_path") or record["source_path"])
    observed = None
    if not source.is_file():
        status = "missing"
    else:
        try:
            before = source.stat()
            observed = sha256_file(source)
            after = source.stat()
            stable = (before.st_size == after.st_size and before.st_mtime_ns == after.st_mtime_ns)
            if not stable:
                status = "changed_during_check"
            elif not record["sha256"]:
                status = "no_baseline_hash"
            elif observed == record["sha256"]:
                status = "match"
            else:
                status = "mismatch"
        except OSError as exc:
            status = f"error: {exc}"

    result = {
        "evidence_id": evidence_id, "source_path": record["source_path"],
        "evidence_path": str(source), "expected_sha256": record["sha256"],
        "observed_sha256": observed, "status": status, "checked_at": utc_now(),
    }
    record_event(case_dir, actor, "evidence_integrity_check", result)
    return result


def _copy_and_hash(source: Path, destination: Path) -> tuple[str, os.stat_result]:
    """Copy an evidence source into the case store while hashing the copied bytes."""
    import os

    destination.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=".cybrot-", suffix=".partial", dir=destination.parent)
    temp_path = Path(temp_name)
    digest = hashlib.sha256()
    try:
        with source.open("rb") as src, os.fdopen(fd, "wb") as dst:
            before_fd = os.fstat(src.fileno())
            while chunk := src.read(1024 * 1024):
                digest.update(chunk)
                dst.write(chunk)
            dst.flush()
            os.fsync(dst.fileno())
            after_fd = os.fstat(src.fileno())
        after_path = source.stat()
        stable = (
            before_fd.st_size == after_fd.st_size == after_path.st_size
            and before_fd.st_mtime_ns == after_fd.st_mtime_ns == after_path.st_mtime_ns
            and before_fd.st_ino == after_fd.st_ino
        )
        if not stable:
            raise RuntimeError("Source changed while evidence was being copied; import was rejected.")
        observed = digest.hexdigest()
        if sha256_file(temp_path) != observed:
            raise RuntimeError("Managed evidence copy failed its post-copy SHA-256 verification.")
        temp_path.replace(destination)
        return observed, before_fd
    except Exception:
        temp_path.unlink(missing_ok=True)
        destination.unlink(missing_ok=True)
        raise


def import_evidence(case_dir: Path, paths: list[Path], examiner: str) -> list[dict[str, Any]]:
    """Create verified managed evidence copies; original source files remain untouched."""
    imported: list[dict[str, Any]] = []
    try:
        with _connect(case_dir) as conn:
            for item in paths:
                source = item.expanduser().resolve(strict=True)
                if not source.is_file():
                    raise ValueError(f"Only individual files can be imported for now: {source}")
                evidence_id = str(uuid.uuid4())
                destination = (case_dir / "evidence" / evidence_id / source.name).resolve()
                try:
                    destination.relative_to((case_dir / "evidence").resolve())
                except ValueError as exc:
                    raise ValueError("Evidence destination escaped the case evidence directory.") from exc
                digest, source_stat = _copy_and_hash(source, destination)
                row = conn.execute("SELECT evidence_id FROM evidence_items WHERE sha256=? LIMIT 1",
                                   (digest,)).fetchone()
                duplicate = row["evidence_id"] if row else None
                record = {
                    "evidence_id": evidence_id, "source_path": str(source),
                    "evidence_path": str(destination), "file_name": source.name,
                    "file_size": source_stat.st_size,
                    "modified_at": datetime.fromtimestamp(source_stat.st_mtime, timezone.utc).isoformat(timespec="seconds"),
                    "imported_at": utc_now(), "examiner": examiner, "sha256": digest,
                    "hash_status": "complete", "copy_mode": "managed_copy", "duplicate_of": duplicate,
                }
                try:
                    conn.execute("""INSERT INTO evidence_items
                        (evidence_id, source_path, evidence_path, file_name, file_size, modified_at,
                         imported_at, examiner, sha256, hash_status, copy_mode, duplicate_of)
                        VALUES (:evidence_id, :source_path, :evidence_path, :file_name, :file_size,
                         :modified_at, :imported_at, :examiner, :sha256, :hash_status, :copy_mode, :duplicate_of)""", record)
                    _audit(conn, examiner, "evidence_imported", {
                        "evidence_id": evidence_id, "source_path": str(source),
                        "evidence_path": str(destination), "sha256": digest,
                        "copy_mode": "managed_copy", "duplicate_of": duplicate,
                    })
                except Exception:
                    destination.unlink(missing_ok=True)
                    raise
                imported.append(record)
            conn.commit()
    except Exception:
        for record in imported:
            managed_path = Path(record["evidence_path"])
            managed_path.unlink(missing_ok=True)
            try:
                managed_path.parent.rmdir()
            except OSError:
                pass
        raise
    return imported
