#!/usr/bin/env python3
"""Create, verify, and restore NEXUS AI single-instance SQLite/data backups.

The archive contains the authentication DB, the app DB, and the account-scoped
users/ tree. Provider credentials remain encrypted in SQLite; the Fernet key is
never included and must be preserved separately.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sqlite3
import stat
import sys
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

FORMAT_NAME = "nexus-ai-backup"
FORMAT_VERSION = 1
SQLITE_SUFFIXES = {".db", ".sqlite", ".sqlite3"}
SKIP_DIRS = {".git", "__pycache__", "node_modules", ".venv", "venv"}
SKIP_SUFFIXES = {".pyc", ".pyo", ".db-wal", ".db-shm", ".sqlite-wal", ".sqlite-shm", ".sqlite3-wal", ".sqlite3-shm"}


class BackupError(RuntimeError):
    """Raised when a backup cannot be created, verified, or safely restored."""


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _is_sqlite_path(path: Path) -> bool:
    return path.suffix.lower() in SQLITE_SUFFIXES


def _safe_relative(value: str) -> PurePosixPath:
    relative = PurePosixPath(value)
    if relative.is_absolute() or not relative.parts or any(part in {"", ".", ".."} or ":" in part for part in relative.parts):
        raise BackupError(f"Unsafe path in backup manifest: {value!r}")
    if "\\" in value or "\x00" in value:
        raise BackupError("Backup contains an invalid path.")
    return relative


def _sqlite_snapshot(source: Path, destination: Path) -> None:
    source_connection = None
    destination_connection = None
    try:
        source_connection = sqlite3.connect(str(source), timeout=30)
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination_connection = sqlite3.connect(str(destination), timeout=30)
        source_connection.backup(destination_connection, pages=256, sleep=0.05)
        result = destination_connection.execute("PRAGMA integrity_check").fetchone()
        if not result or result[0] != "ok":
            raise BackupError(f"SQLite integrity check failed for {source.name}.")
        destination_connection.commit()
    except sqlite3.Error as exc:
        raise BackupError(f"Could not snapshot SQLite database {source.name}: {type(exc).__name__}.") from exc
    finally:
        if destination_connection is not None:
            destination_connection.close()
        if source_connection is not None:
            source_connection.close()


def _validate_sqlite(path: Path) -> None:
    connection = None
    try:
        connection = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True, timeout=15)
        result = connection.execute("PRAGMA integrity_check").fetchone()
        if not result or result[0] != "ok":
            raise BackupError(f"SQLite integrity check failed for {path.name}.")
    except sqlite3.Error as exc:
        raise BackupError(f"SQLite validation failed for {path.name}: {type(exc).__name__}.") from exc
    finally:
        if connection is not None:
            connection.close()


def _candidate_files(users_root: Path, excluded_sources: set[Path]) -> list[Path]:
    if not users_root.exists():
        return []
    if users_root.is_symlink() or not users_root.is_dir():
        raise BackupError("The users data path must be a real directory, not a symlink.")
    files: list[Path] = []
    for current in sorted(users_root.rglob("*")):
        if any(part in SKIP_DIRS for part in current.relative_to(users_root).parts):
            continue
        if current.is_symlink():
            raise BackupError(f"Symlinks are not supported in the users data tree: {current.name}")
        if current.is_file():
            if current.resolve() in excluded_sources:
                continue
            if current.name == ".env" or current.name.startswith(".env."):
                continue
            if current.suffix.lower() in SKIP_SUFFIXES:
                continue
            files.append(current)
    return files


def create_backup(output: str | Path, data_dir: str | Path, auth_db: str | Path, app_db: str | Path) -> dict:
    output_path = Path(output).expanduser().resolve()
    data_root = Path(data_dir).expanduser().resolve()
    auth_path = Path(auth_db).expanduser().resolve()
    app_path = Path(app_db).expanduser().resolve()
    users_root = data_root / "users"

    if auth_path == app_path:
        raise BackupError("Authentication and application database paths must be different.")
    if output_path.exists():
        raise BackupError("Backup output already exists; choose a new file name.")
    if data_root.exists() and output_path.is_relative_to(data_root):
        raise BackupError("Store the backup outside NEXUS_DATA_DIR.")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_sources: list[tuple[Path, str, str]] = []
    if auth_path.is_file():
        output_sources.append((auth_path, "nexus_auth.db", "authentication"))
    if app_path.is_file():
        output_sources.append((app_path, "nexus.db", "application"))

    excluded = {auth_path, app_path}
    for source in _candidate_files(users_root, excluded):
        relative = source.relative_to(users_root).as_posix()
        output_sources.append((source, f"users/{relative}", "account_data"))

    if not output_sources:
        raise BackupError("No NEXUS AI databases or account data were found to back up.")

    restore_names = [name for _, name, _ in output_sources]
    if len(restore_names) != len(set(restore_names)):
        raise BackupError("Backup sources map to duplicate restore paths.")

    with tempfile.TemporaryDirectory(prefix=".nexus-backup-", dir=output_path.parent) as temp_name:
        temp_root = Path(temp_name)
        payload_root = temp_root / "payload"
        payload_root.mkdir(mode=0o700)
        entries = []

        for source, restore_path, role in output_sources:
            if source.is_symlink() or not source.is_file():
                raise BackupError(f"Backup source is not a regular file: {source.name}")
            _safe_relative(restore_path)
            staged = payload_root / restore_path
            staged.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            kind = "sqlite" if _is_sqlite_path(source) else "file"
            if kind == "sqlite":
                _sqlite_snapshot(source, staged)
            else:
                shutil.copyfile(source, staged)
            os.chmod(staged, 0o600)
            entries.append({
                "archive_path": f"payload/{restore_path}",
                "restore_path": restore_path,
                "kind": kind,
                "role": role,
                "size_bytes": staged.stat().st_size,
                "sha256": _sha256(staged),
            })

        manifest = {
            "format": FORMAT_NAME,
            "version": FORMAT_VERSION,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "entries": entries,
            "notes": [
                "Provider credentials remain encrypted inside the database files.",
                "The NEXUS_ENCRYPTION_KEY is not included; preserve the same key separately.",
            ],
        }
        manifest_path = temp_root / "manifest.json"
        manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        staged_archive = temp_root / "backup.zip"
        with zipfile.ZipFile(staged_archive, "x", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
            archive.write(manifest_path, "manifest.json")
            for entry in entries:
                archive.write(payload_root / entry["restore_path"], entry["archive_path"])
        os.replace(staged_archive, output_path)
    os.chmod(output_path, 0o600)
    return {"backup": str(output_path), "entries": len(entries), "size_bytes": output_path.stat().st_size,
            "created_at": manifest["created_at"], "format_version": FORMAT_VERSION}


def verify_backup(backup: str | Path) -> dict:
    backup_path = Path(backup).expanduser().resolve()
    if not backup_path.is_file():
        raise BackupError("Backup archive was not found.")
    with zipfile.ZipFile(backup_path, "r") as archive:
        infos = archive.infolist()
        names = [item.filename for item in infos]
        if len(names) != len(set(names)):
            raise BackupError("Backup archive contains duplicate file entries.")
        if len(infos) > 10000:
            raise BackupError("Backup archive contains too many entries.")
        if "manifest.json" not in names:
            raise BackupError("Backup manifest is missing.")
        manifest_info = archive.getinfo("manifest.json")
        if manifest_info.file_size > 1024 * 1024:
            raise BackupError("Backup manifest exceeds the 1 MiB safety limit.")
        try:
            manifest = json.loads(archive.read("manifest.json"))
        except (ValueError, UnicodeDecodeError, zipfile.BadZipFile) as exc:
            raise BackupError("Backup manifest is invalid.") from exc
        if not isinstance(manifest, dict):
            raise BackupError("Backup manifest must be a JSON object.")
        if manifest.get("format") != FORMAT_NAME or manifest.get("version") != FORMAT_VERSION:
            raise BackupError("Backup format or version is unsupported.")
        entries = manifest.get("entries")
        if not isinstance(entries, list) or not entries:
            raise BackupError("Backup manifest has no data entries.")
        if len(entries) > 10000:
            raise BackupError("Backup manifest contains too many entries.")
        expected = {"manifest.json"}
        restore_names = set()
        total_size = 0
        with tempfile.TemporaryDirectory(prefix="nexus-verify-") as temp_name:
            temp_root = Path(temp_name)
            for entry in entries:
                if not isinstance(entry, dict):
                    raise BackupError("Backup manifest contains an invalid entry.")
                restore_path = _safe_relative(str(entry.get("restore_path", "")))
                restore_name = restore_path.as_posix()
                if restore_name in restore_names:
                    raise BackupError("Backup manifest contains duplicate restore paths.")
                restore_names.add(restore_name)
                role = entry.get("role")
                kind = entry.get("kind")
                if role not in {"authentication", "application", "account_data"}:
                    raise BackupError("Backup manifest contains an unknown data role.")
                if (role == "authentication" and (restore_name != "nexus_auth.db" or kind != "sqlite")) or \
                   (role == "application" and (restore_name != "nexus.db" or kind != "sqlite")) or \
                   (role == "account_data" and not restore_name.startswith("users/")):
                    raise BackupError("Backup manifest data role does not match its restore path.")
                if kind not in {"sqlite", "file"}:
                    raise BackupError("Backup manifest contains an unknown entry type.")
                archive_path = str(entry.get("archive_path", ""))
                expected_archive = f"payload/{restore_name}"
                if archive_path != expected_archive:
                    raise BackupError("Backup manifest contains an inconsistent archive path.")
                expected.add(archive_path)
                if archive_path not in names:
                    raise BackupError("A file listed in the backup manifest is missing.")
                info = archive.getinfo(archive_path)
                unix_mode = info.external_attr >> 16
                if stat.S_ISLNK(unix_mode):
                    raise BackupError("Symlinks are not permitted in backup archives.")
                if info.file_size > 4 * 1024 * 1024 * 1024:
                    raise BackupError("A backup entry exceeds the 4 GiB safety limit.")
                total_size += info.file_size
                if total_size > 20 * 1024 * 1024 * 1024:
                    raise BackupError("Backup exceeds the 20 GiB total safety limit.")
                staged = temp_root / restore_path
                staged.parent.mkdir(parents=True, exist_ok=True)
                digest = hashlib.sha256()
                size = 0
                with archive.open(archive_path, "r") as src, staged.open("wb") as dst:
                    for block in iter(lambda: src.read(1024 * 1024), b""):
                        digest.update(block)
                        size += len(block)
                        dst.write(block)
                if digest.hexdigest() != entry.get("sha256") or size != int(entry.get("size_bytes", -1)):
                    raise BackupError(f"Backup integrity check failed for {restore_path.name}.")
                if kind == "sqlite":
                    if restore_path.suffix.lower() not in SQLITE_SUFFIXES:
                        raise BackupError("SQLite backup entry has a non-database file extension.")
                    _validate_sqlite(staged)
        if set(names) != expected:
            raise BackupError("Backup archive contains unlisted files.")
    return {"valid": True, "entries": len(entries), "created_at": manifest.get("created_at"),
            "format_version": FORMAT_VERSION, "size_bytes": backup_path.stat().st_size}


def restore_backup(backup: str | Path, target_data_dir: str | Path, confirm: bool = False) -> dict:
    if not confirm:
        raise BackupError("Restore requires --confirm-restore.")
    manifest_summary = verify_backup(backup)
    backup_path = Path(backup).expanduser().resolve()
    raw_target = Path(target_data_dir).expanduser()
    if raw_target.is_symlink():
        raise BackupError("Restore target must not be a symlink.")
    target = raw_target.resolve()
    if target == Path(target.anchor):
        raise BackupError("Refusing to restore into the filesystem root.")
    if target.exists():
        if target.is_symlink() or not target.is_dir():
            raise BackupError("Restore target must be a directory.")
        if any(target.iterdir()):
            raise BackupError("Restore target must be empty; move or back up existing data first.")
    target.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix=".nexus-restore-", dir=target.parent) as temp_name:
        stage_root = Path(temp_name)
        staged_data = stage_root / "data"
        staged_data.mkdir(mode=0o700)
        with zipfile.ZipFile(backup_path, "r") as archive:
            manifest = json.loads(archive.read("manifest.json"))
            for entry in manifest["entries"]:
                relative = _safe_relative(entry["restore_path"])
                destination = staged_data.joinpath(*relative.parts)
                destination.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
                digest = hashlib.sha256()
                with archive.open(entry["archive_path"], "r") as src, destination.open("wb") as dst:
                    for block in iter(lambda: src.read(1024 * 1024), b""):
                        digest.update(block)
                        dst.write(block)
                if digest.hexdigest() != entry["sha256"] or destination.stat().st_size != int(entry["size_bytes"]):
                    raise BackupError(f"Backup changed during restore: {relative.name}.")
                os.chmod(destination, 0o600)
                if entry["kind"] == "sqlite":
                    _validate_sqlite(destination)
        if target.exists():
            target.rmdir()
        os.replace(staged_data, target)
    return {"restored": True, "target_data_dir": str(target), "entries": manifest_summary["entries"],
            "next_step": f"Set NEXUS_DATA_DIR={target}, NEXUS_AUTH_DB={target / 'nexus_auth.db'}, and NEXUS_DB_PATH={target / 'nexus.db'}. Reuse the original NEXUS_ENCRYPTION_KEY."}


def _default_paths() -> tuple[Path, Path, Path]:
    data_dir = Path(os.getenv("NEXUS_DATA_DIR", ".")).expanduser().resolve()
    auth_db = Path(os.getenv("NEXUS_AUTH_DB", str(data_dir / "nexus_auth.db"))).expanduser().resolve()
    app_db = Path(os.getenv("NEXUS_DB_PATH", "nexus.db")).expanduser().resolve()
    return data_dir, auth_db, app_db


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Safely back up, verify, and restore NEXUS AI persistent data.")
    commands = parser.add_subparsers(dest="command", required=True)
    backup = commands.add_parser("backup", help="Create a consistent SQLite and account-data backup.")
    backup.add_argument("--output", required=True, help="New .zip archive path, outside NEXUS_DATA_DIR.")
    backup.add_argument("--data-dir", help="NEXUS_DATA_DIR override.")
    backup.add_argument("--auth-db", help="NEXUS_AUTH_DB override.")
    backup.add_argument("--app-db", help="NEXUS_DB_PATH override.")
    verify = commands.add_parser("verify", help="Verify archive checksums and SQLite integrity.")
    verify.add_argument("backup", help="Backup .zip file.")
    restore = commands.add_parser("restore", help="Restore into a new or empty data directory.")
    restore.add_argument("backup", help="Verified backup .zip file.")
    restore.add_argument("--target-data-dir", required=True, help="New or empty destination directory.")
    restore.add_argument("--confirm-restore", action="store_true", help="Confirm the data restore operation.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "backup":
            defaults = _default_paths()
            result = create_backup(args.output, args.data_dir or defaults[0],
                                   args.auth_db or defaults[1], args.app_db or defaults[2])
        elif args.command == "verify":
            result = verify_backup(args.backup)
        else:
            result = restore_backup(args.backup, args.target_data_dir, args.confirm_restore)
        print(json.dumps(result, indent=2))
        return 0
    except (BackupError, OSError, zipfile.BadZipFile, KeyError, TypeError, ValueError) as exc:
        print(f"NEXUS backup error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
