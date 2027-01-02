import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "check_migration_history.py"


class MigrationHistoryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.directory = self.root / "migrations"
        self.directory.mkdir()
        self.ledger = self.root / "ledger.json"
        self.sql = "select 1;\n"
        self.name = "practice_reviews"
        self.version = "202612310001"
        self.filename = f"{self.version}_{self.name}.sql"
        (self.directory / self.filename).write_text(self.sql, encoding="utf-8")

    def run_check(self, rows=None):
        args = [sys.executable, "-I", str(SCRIPT), "--migrations", str(self.directory)]
        if rows is not None:
            self.ledger.write_text(json.dumps(rows), encoding="utf-8")
            args.extend(["--ledger", str(self.ledger)])
        return subprocess.run(args, capture_output=True, text=True, check=False)

    def record(self, **changes):
        return {"version": self.version, "name": self.name, "statements": [self.sql], **changes}

    def test_valid_legacy_and_cli_versions(self):
        (self.directory / "20270101120000_next_feature.sql").write_text("select 2;")
        result = self.run_check()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Validated 2", result.stdout)

    def test_duplicate_version_fails_before_database(self):
        (self.directory / f"{self.version}_private_bookmarks.sql").write_text("select 2;")
        result = self.run_check()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Duplicate migration version", result.stderr)
        self.assertIn(self.filename, result.stderr)
        self.assertIn("private_bookmarks.sql", result.stderr)

    def test_invalid_filename_and_empty_migration_fail(self):
        invalid = self.directory / "not_a_version.sql"
        invalid.write_text("select 2;")
        self.assertIn("Invalid migration filename", self.run_check().stderr)
        invalid.unlink()
        (self.directory / self.filename).write_text("  ")
        self.assertIn("Empty migration", self.run_check().stderr)

    def test_empty_directory_fails(self):
        (self.directory / self.filename).unlink()
        self.assertIn("No migration", self.run_check().stderr)

    def test_exact_ledger_match(self):
        result = self.run_check([self.record()])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("exact SQL text", result.stdout)

    def test_same_sql_different_version_is_blocked(self):
        result = self.run_check([self.record(version="20261231123456")])
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("VERSION DRIFT", result.stdout)
        self.assertIn("exact SQL text", result.stdout)
        self.assertIn("UNMATCHED LEDGER", result.stdout)

    def test_same_version_different_sql_is_blocked_without_printing_sql(self):
        result = self.run_check([self.record(statements=["select 'private fixture';"])])
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("SQL requires review", result.stdout)
        self.assertNotIn("private fixture", result.stdout + result.stderr)

    def test_name_mismatch_and_missing_sql_are_blocked(self):
        for changes in ({"name": "other"}, {"statements": None}, {"statements": ["select 1", ";"]}):
            with self.subTest(changes=changes):
                self.assertNotEqual(self.run_check([self.record(**changes)]).returncode, 0)

    def test_missing_local_or_unexpected_remote_record_blocks(self):
        result = self.run_check([])
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("UNMATCHED LOCAL", result.stdout)
        result = self.run_check([self.record(), self.record(version="20270101120000", name="extra")])
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("UNMATCHED LEDGER", result.stdout)

    def test_invalid_and_duplicate_ledger_records_fail_closed(self):
        for rows in ({"not": "array"}, [self.record(version="bad")], [self.record(statements="sql")], [self.record(), self.record()]):
            with self.subTest(rows=rows):
                self.assertNotEqual(self.run_check(rows).returncode, 0)

    def test_duplicate_names_do_not_infer_version_mapping(self):
        (self.directory / "20270101120000_practice_reviews.sql").write_text("select 2;")
        result = self.run_check([self.record(version="20261231123456")])
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("VERSION DRIFT", result.stdout)


if __name__ == "__main__":
    unittest.main()
