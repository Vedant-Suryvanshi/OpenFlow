"""Validate the published practice bank using the Python standard library."""
import json
import os
from pathlib import Path
import re
import sqlite3
from contextlib import closing
import subprocess
import sys
import shutil
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
CONTENT = ROOT / "content"
BANKS = {"dsa": "dsa", "aptitude": "aptitude", "cs": "cs-fundamentals"}


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key {key!r}. Check the object boundary after merging.")
        result[key] = value
    return result


def load_bank(name):
    return json.loads((ROOT / "generated" / f"{name}.json").read_bytes(), object_pairs_hook=unique_keys)


def generate():
    subprocess.run(["node", "scripts/build-catalog.mjs"], cwd=ROOT, check=True)


def validate_id(value, seen):
    # Match practice_answers.exercise_id and avoid inherited keys in JS answer maps.
    if not isinstance(value, str) or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", value):
        raise ValueError(f"Invalid exercise ID: {value!r}")
    if len(value) > 160 or value == "constructor":
        raise ValueError(f"Exercise ID cannot be used for saved progress: {value!r}")
    if value in seen:
        raise ValueError(f"Duplicate exercise ID: {value}")
    seen.add(value)


def check_retained(previous, current):
    removed = set(previous) - set(current)
    if removed:
        raise ValueError(f"Missing exercise IDs after merge: {sorted(removed)}")


class CatalogTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        generate()

    def test_source_parity_and_order(self):
        original = json.loads((ROOT / "scripts/original-order.json").read_bytes(), object_pairs_hook=unique_keys)
        for name, folder in BANKS.items():
            records = {}
            for path in (CONTENT / folder).glob("*/*.json"):
                with self.subTest(path=path):
                    record = json.loads(path.read_bytes(), object_pairs_hook=unique_keys)
                    self.assertEqual(path.stem, record["id"])
                    if record.get("visibility", "practice") == "assessment":
                        continue
                    self.assertNotIn(path.stem, records)
                    records[path.stem] = record
            ids = original[name] + sorted(set(records) - set(original[name]))
            self.assertEqual(load_bank(name), [records[key] for key in ids])

    def test_deterministic_output(self):
        files = [ROOT / "generated" / f"{name}.json" for name in [*BANKS, "assessment"]]
        before = [path.read_bytes() for path in files]
        generate()
        self.assertEqual(before, [path.read_bytes() for path in files])

    def test_two_independent_additions(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            shutil.copytree(CONTENT, root / "content")
            (root / "scripts").mkdir()
            for script in ("build-catalog.mjs", "original-order.json"):
                shutil.copy(ROOT / "scripts" / script, root / "scripts")
            sample = next(path for path in (root / "content/dsa").glob("*/*.json")
                          if json.loads(path.read_bytes()).get("visibility") == "practice")
            record = json.loads(sample.read_bytes())
            added = ["zz-test-beta", "zz-test-alpha"]
            for key in added:
                sample.with_name(key + ".json").write_text(json.dumps(dict(record, id=key)))
            subprocess.run(["node", "scripts/build-catalog.mjs"], cwd=root, check=True)
            ids = [q["id"] for q in json.loads((root / "generated/dsa.json").read_bytes())]
            self.assertEqual([key for key in ids if key in added], sorted(added))
            self.assertEqual([key for key in ids if key not in added], [q["id"] for q in load_bank("dsa")])

    def test_content_contract(self):
        ids = set()
        for name, track in [("dsa", "DSA"), ("aptitude", "Aptitude"), ("cs", "CS fundamentals")]:
            questions = load_bank(name)
            self.assertGreaterEqual(len(questions), 3)
            for q in questions:
                with self.subTest(id=q["id"]):
                    validate_id(q["id"], ids)
                    self.assertEqual(q["track"], track)
                    self.assertEqual(q["visibility"], "practice")
                    self.assertIn(q["level"], ["Easy", "Medium", "Hard"])
                    for field in ["title", "topic", "prompt", "explanation"]:
                        self.assertTrue(q[field].strip())
                    if name == "dsa":
                        self.assertIn(q["level"], ["Easy", "Medium", "Hard"])
                        for field in ["code", "hint", "complexity"]:
                            self.assertTrue(q[field].strip())
                        self.assertIsInstance(q["examples"], list)
                        self.assertGreaterEqual(len(q["examples"]), 2)
                        for example in q["examples"]:
                            self.assertIsInstance(example, list)
                            self.assertEqual(len(example), 2)
                            self.assertIsInstance(example[0], list)
                    elif "referenceSql" in q:
                        self.assertEqual(name, "cs")
                        self.assertIn(q["level"], ["Easy", "Medium", "Hard"])
                        for field in ["code", "options", "answer"]:
                            self.assertNotIn(field, q)
                        for field in ["schema", "sampleRows", "referenceSql"]:
                            self.assertTrue(q[field].strip())
                        self.assertTrue(q["expectedRows"])
                        self.assertTrue(q["expectedColumns"])
                    else:
                        self.assertNotIn("code", q)
                        self.assertIsInstance(q["options"], list)
                        self.assertEqual(len(q["options"]), 4)
                        self.assertEqual(len({option.strip() for option in q["options"]}), 4)
                        self.assertTrue(all(option.strip() for option in q["options"]))
                        self.assertIs(type(q["answer"]), int)
                        self.assertIn(q["answer"], range(4))

    def test_assessment_contract_and_source_parity(self):
        practice = {q["id"] for name in BANKS for q in load_bank(name)}
        expected = {}
        seen = set(practice)
        for path in CONTENT.glob("*/*/*.json"):
            record = json.loads(path.read_bytes(), object_pairs_hook=unique_keys)
            if record.get("visibility") != "assessment":
                continue
            validate_id(record["id"], seen)
            self.assertEqual(path.stem, record["id"])
            self.assertIn(record["track"], ["DSA", "Aptitude", "CS fundamentals"])
            self.assertIn(record["level"], ["Easy", "Medium", "Hard"])
            for field in ["title", "topic", "prompt", "explanation"]:
                self.assertTrue(record[field].strip())
            self.assertNotIn("code", record)
            self.assertNotIn("referenceSql", record)
            self.assertEqual(len({option.strip() for option in record["options"]}), 4)
            self.assertTrue(all(option.strip() for option in record["options"]))
            self.assertIs(type(record["answer"]), int)
            self.assertIn(record["answer"], range(4))
            expected[record["id"]] = record
        self.assertTrue(expected)
        self.assertEqual(load_bank("assessment"), [expected[key] for key in sorted(expected)])

    def test_sql_reference_results(self):
        exercises = {q["id"]: q for q in load_bank("cs") if "referenceSql" in q}
        self.assertTrue({"sql-lab-scores", "sql-empty-workshops"} <= exercises.keys())
        for key, q in exercises.items():
            with self.subTest(id=key), closing(sqlite3.connect(":memory:")) as db:
                db.execute("PRAGMA foreign_keys = ON")
                db.executescript(q["schema"])
                db.executescript(q["sampleRows"])
                db.execute("PRAGMA query_only = ON")
                result = db.execute(q["referenceSql"])
                self.assertEqual([col[0] for col in result.description], q["expectedColumns"])
                self.assertEqual([list(row) for row in result], q["expectedRows"])
                if key == "sql-lab-scores":
                    # Counting every row would incorrectly admit B.
                    self.assertEqual(db.execute(
                        "SELECT COUNT(*), COUNT(score) FROM submissions WHERE lab = 'B'"
                    ).fetchone(), (2, 1))
                if key == "sql-empty-workshops":
                    self.assertEqual(db.execute(
                        "SELECT w.id FROM workshops w LEFT JOIN bookings b ON b.workshop_id = w.id WHERE b.id IS NULL"
                    ).fetchall(), [(3,)])

    def test_reference_solutions(self):
        harness = """
import json, sys
for args, expected in json.load(sys.stdin):
    actual = solve(*args)
    if actual != expected or type(actual) is not type(expected):
        raise AssertionError(f"{args!r}: expected {expected!r}, got {actual!r}")
"""
        for q in load_bank("dsa"):
            with self.subTest(id=q["id"]):
                cases = list(q["examples"])
                if q["id"] == "team-combinations-backtracking":
                    pool = list(range(32))
                    cases.extend([[[pool[::-1], 32], [pool]], [[pool, 33], []]])
                subprocess.run([sys.executable, "-I", "-c", q["code"] + "\n" + harness],
                               input=json.dumps(cases), text=True, check=True, timeout=5)

    def test_progress_ids(self):
        seen = set()
        validate_id("a" * 160, seen)
        for invalid in ["a" * 161, "constructor", "a" * 160, "bad--id"]:
            with self.subTest(id=invalid), self.assertRaises(ValueError):
                validate_id(invalid, seen)

    def test_duplicate_fields_rejected(self):
        with self.assertRaisesRegex(ValueError, "Duplicate JSON key"):
            json.loads('{"id":"first","id":"second"}', object_pairs_hook=unique_keys)

    def test_replacement_cannot_hide_lost_id(self):
        with self.assertRaisesRegex(ValueError, "first"):
            check_retained(["first", "second"], ["second", "new"])

    def _copy_build_workspace(self, temp):
        root = Path(temp)
        shutil.copytree(CONTENT, root / "content")
        (root / "scripts").mkdir()
        for script in ("build-catalog.mjs", "original-order.json"):
            shutil.copy(ROOT / "scripts" / script, root / "scripts")
        return root

    def test_build_catalog_rejects_duplicate_id(self):
        with tempfile.TemporaryDirectory() as temp:
            root = self._copy_build_workspace(temp)
            sample = next(
                path for path in sorted((root / "content/dsa").glob("*/*.json"))
                if json.loads(path.read_bytes()).get("visibility") == "practice"
            )
            record = json.loads(sample.read_bytes())
            duplicate = root / "content/aptitude" / sample.parent.name / sample.name
            duplicate.parent.mkdir(parents=True, exist_ok=True)
            duplicate.write_text(json.dumps(dict(record, track="Aptitude")), encoding="utf-8")
            result = subprocess.run(
                ["node", "scripts/build-catalog.mjs"],
                cwd=root,
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(f"Duplicate exercise ID: {record['id']}", result.stderr)

    def test_build_catalog_rejects_missing_original_id(self):
        with tempfile.TemporaryDirectory() as temp:
            root = self._copy_build_workspace(temp)
            original = json.loads((root / "scripts/original-order.json").read_bytes())
            target_id = original["dsa"][0]
            target = next((root / "content/dsa").glob(f"*/{target_id}.json"))
            target.unlink()
            result = subprocess.run(
                ["node", "scripts/build-catalog.mjs"],
                cwd=root,
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Missing original practice ID in dsa", result.stderr)

    def test_build_catalog_rejects_insufficient_bank_count(self):
        with tempfile.TemporaryDirectory() as temp:
            root = self._copy_build_workspace(temp)
            practice = [
                path for path in sorted((root / "content/dsa").glob("*/*.json"))
                if json.loads(path.read_bytes()).get("visibility") == "practice"
            ]
            for path in practice[2:]:
                path.unlink()
            result = subprocess.run(
                ["node", "scripts/build-catalog.mjs"],
                cwd=root,
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Insufficient exercises in dsa", result.stderr)

    @unittest.skipUnless(os.getenv("CATALOG_BASE_SHA"), "Set CATALOG_BASE_SHA to compare with base")
    def test_preserve_existing_ids(self):
        base = os.environ["CATALOG_BASE_SHA"]
        paths = subprocess.check_output(
            ["git", "ls-tree", "-r", "--name-only", base, "content"], cwd=ROOT, text=True
        ).splitlines()
        for name, folder in BANKS.items():
            current = load_bank(name)
            old = f"content/{name}.json"
            with self.subTest(bank=name):
                if old in paths:
                    # During the transition even a reordered or edited answer must fail.
                    raw = subprocess.check_output(["git", "show", f"{base}:{old}"], cwd=ROOT)
                    self.assertEqual(current, json.loads(raw, object_pairs_hook=unique_keys))
                else:
                    previous = []
                    old_assessment = []
                    for path in paths:
                        if not path.startswith(f"content/{folder}/") or not path.endswith(".json"):
                            continue
                        raw = subprocess.check_output(["git", "show", f"{base}:{path}"], cwd=ROOT)
                        record = json.loads(raw, object_pairs_hook=unique_keys)
                        (old_assessment if record.get("visibility") == "assessment" else previous).append(record["id"])
                    self.assertTrue(previous, f"Missing base catalog for {folder}")
                    check_retained(previous, [q["id"] for q in current])
                    check_retained(old_assessment, [q["id"] for q in load_bank("assessment")])

    def test_readme_points_to_live_counts(self):
        text = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("(https://open-flow-sable.vercel.app/tracks)", text)
        self.assertNotRegex(text, r"\*\*\d+ exercises\*\*")
        for folder in BANKS.values():
            self.assertIn(f"](content/{folder}/)", text)
