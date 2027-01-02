#!/usr/bin/env python3
"""Offline migration preflight; never connects to or modifies a database."""

import argparse
import json
import re
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERSION = re.compile(r"[0-9]{12}(?:[0-9]{2})?")
NAME = re.compile(r"(?P<version>[0-9]{12}(?:[0-9]{2})?)_(?P<name>[A-Za-z0-9_-]+)\.sql")


@dataclass(frozen=True)
class Migration:
    version: str
    name: str
    sql: str
    filename: str


def load_migrations(directory: Path) -> list[Migration]:
    if not directory.is_dir():
        raise ValueError(f"Migration directory does not exist: {directory}")
    migrations = []
    versions = {}
    for path in sorted(directory.glob("*.sql")):
        match = NAME.fullmatch(path.name)
        if not match:
            raise ValueError(f"Invalid migration filename: {path.name}")
        version, name = match.group("version", "name")
        if version in versions:
            raise ValueError(f"Duplicate migration version {version}: {versions[version]} and {path.name}")
        versions[version] = path.name
        sql = path.read_bytes().decode("utf-8")
        if not sql.strip():
            raise ValueError(f"Empty migration: {path.name}")
        migrations.append(Migration(version, name, sql, path.name))
    if not migrations:
        raise ValueError("No migration SQL files found")
    return migrations


def load_ledger(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError("Ledger must be a JSON array of migration records")
    result = {}
    for row in data:
        if not isinstance(row, dict):
            raise ValueError("Invalid ledger record")
        version, name, statements = (row.get(k) for k in ("version", "name", "statements"))
        if not isinstance(version, str) or not VERSION.fullmatch(version):
            raise ValueError("Invalid ledger version")
        if version in result:
            raise ValueError(f"Duplicate recorded version: {version}")
        if name is not None and (not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", name)):
            raise ValueError(f"Invalid ledger name for version {version}")
        if statements is not None and (
            not isinstance(statements, list)
            or not all(isinstance(statement, str) for statement in statements)
        ):
            raise ValueError(f"Invalid recorded SQL for version {version}")
        result[version] = (name, statements)
    return result


def sql_evidence(local: Migration, statements: list[str] | None) -> str:
    # Exact textual equality is positive evidence, not proof of live schema
    # equivalence. CLI-split statements may differ even when semantically equal.
    if not statements:
        return "SQL unavailable"
    if len(statements) == 1 and statements[0] == local.sql:
        return "exact SQL text"
    return "SQL requires review"


def compare(migrations: list[Migration], ledger: dict) -> tuple[bool, list[str]]:
    matched_versions = set()
    local_names = Counter(migration.name for migration in migrations)
    remote_names = Counter(name for name, _ in ledger.values())
    by_name = {name: version for version, (name, _) in ledger.items()}
    messages = []
    success = True
    for migration in migrations:
        if migration.version in ledger:
            name, statements = ledger[migration.version]
            matched_versions.add(migration.version)
            evidence = sql_evidence(migration, statements)
            if name == migration.name and evidence == "exact SQL text":
                messages.append(f"MATCH {migration.filename}: {evidence}")
            else:
                success = False
                messages.append(f"REVIEW {migration.filename}: recorded name {name!r}; {evidence}")
        else:
            success = False
            if local_names[migration.name] == 1 and remote_names[migration.name] == 1:
                candidate = by_name[migration.name]
                evidence = sql_evidence(migration, ledger[candidate][1])
                messages.append(f"VERSION DRIFT {migration.filename}: recorded {candidate}; {evidence}")
            else:
                messages.append(f"UNMATCHED LOCAL {migration.filename}: not recorded at this version")
    for version in sorted(ledger.keys() - matched_versions):
        success = False
        messages.append(f"UNMATCHED LEDGER {version} ({ledger[version][0] or 'unnamed'})")
    return success, messages


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--migrations", type=Path, default=ROOT / "supabase" / "migrations")
    parser.add_argument("--ledger", type=Path, help="Local JSON export of version, name and statements")
    args = parser.parse_args(argv)
    try:
        migrations = load_migrations(args.migrations)
        print(f"Validated {len(migrations)} migration files: unique, valid filename versions.")
        if args.ledger is None:
            return 0
        success, messages = compare(migrations, load_ledger(args.ledger))
        print("\n".join(messages))
        if not success:
            print("STOP: migration history requires review; do not push migrations.", file=sys.stderr)
            return 1
        print("Recorded migration versions, names and SQL text match. Live schema equivalence and backups still require verification.")
        return 0
    except (OSError, ValueError) as error:
        print(f"Migration preflight failed: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
