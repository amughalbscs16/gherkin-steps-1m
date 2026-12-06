"""Checks for lossy projection, provenance failures and source identity."""
from pathlib import Path
import unittest
import uuid

import pyarrow as pa
import pyarrow.parquet as pq

from extract_dataset import (
    SCHEMA, digest, extract_file, git_blob, inspect_dataset,
    parse_text, same_records, source_path,
)


class DatasetChecks(unittest.TestCase):
    def setUp(self):
        self.root = (Path(__file__).resolve().parents[1] /
                     "analysis/dataset_revision_2026_12_05/test_workspace" / uuid.uuid4().hex)
        self.root.mkdir(parents=True)

    def test_arguments_outline_backgrounds_and_rule_tags(self):
        source = '''@feature
Feature: Checkout
  Background:
    Given one user
  @rule
  Rule: Purchasing
    Background:
      Given a basket
    @scenario
    Scenario Outline: Parameters
      When I select "<item>"  twice
        | quantity |
        | 2        |
      Then the payload is
        """
        private argument
        """
      Examples:
        | item |
        | a    |
        | b    |
'''
        status, rows = parse_text(source)
        self.assertEqual(status, "ok")
        self.assertEqual(len(rows), 4)  # Two declarations + two unexpanded Outline steps.
        self.assertEqual([row["is_background"] for row in rows], [True, True, False, False])
        self.assertEqual(rows[2]["text"], 'I select "<item>"  twice')
        self.assertEqual(rows[2]["tags"], ["@feature", "@scenario"])
        self.assertTrue(rows[2]["is_outline"])
        self.assertEqual(rows[3]["text"], "the payload is")
        self.assertNotIn("private argument", str(rows))

    def test_parse_error_distinct_from_empty(self):
        self.assertEqual(parse_text("# only a comment\n"), ("zero_extracted_steps", []))
        # Text under Feature can be a description rather than a step declaration.
        self.assertEqual(parse_text("Feature: Text\n Given description\n"), ("zero_extracted_steps", []))
        self.assertEqual(parse_text("Scenario: Missing feature\n Given a step\n"), ("parse_error", []))

    def test_long_paths_line_endings_and_hash_failure(self):
        relative = "/".join(["folder_" + "x" * 25] * 5) + "/example.feature"
        body = b"Feature: Test\n Scenario: Action\n  Given a value\n"
        entry = {"repo": "owner/project", "commit_sha": "a" * 40,
                 "file_path": relative, "status": "ok", "released_rows": 1,
                 "pinned_git_blob_sha1": git_blob(body)}
        path = source_path(self.root, entry)
        path.parent.mkdir(parents=True)
        path.write_bytes(body.replace(b"\n", b"\r\n"))
        status, converted, rows = extract_file((str(self.root), entry, {}))
        self.assertEqual((status, converted, len(rows)), ("ok", True, 1))
        path.write_bytes(body.replace(b"a value", b"another value"))
        with self.assertRaisesRegex(ValueError, "Source hash mismatch"):
            extract_file((str(self.root), entry, {}))

    def test_duplicate_identity_and_ledger_mismatch_fail(self):
        _, rows = parse_text("Feature: Test\n Scenario: A\n  Given a value\n")
        row = dict(rows[0], repo_slug="owner_project", file_path="a.feature",
                   repo="owner/project", commit_sha="a" * 40,
                   license_spdx="MIT", license_class="permissive")
        path = self.root / "steps.parquet"
        pq.write_table(pa.Table.from_pylist([row, row], schema=SCHEMA), path)
        ledger = {"steps_sha256": digest(path), "files": [], "original_clone_manifest": []}
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            inspect_dataset(path, ledger)
        pq.write_table(pa.Table.from_pylist([row], schema=SCHEMA), path)
        ledger["steps_sha256"] = digest(path)
        with self.assertRaisesRegex(ValueError, "provenance ledger"):
            inspect_dataset(path, ledger)

    def test_comparison_checks_fields_but_not_row_order(self):
        _, rows = parse_text("Feature: Test\n Scenario: A\n  Given a value\n  Then another\n")
        for row in rows:
            row.update(repo_slug="owner_project", file_path="a.feature",
                       repo="owner/project", commit_sha="a" * 40,
                       license_spdx="MIT", license_class="permissive")
        left, right = self.root / "left.parquet", self.root / "right.parquet"
        pq.write_table(pa.Table.from_pylist(rows, schema=SCHEMA), left)
        pq.write_table(pa.Table.from_pylist(rows[::-1], schema=SCHEMA), right)
        self.assertTrue(same_records(left, right))
        rows[0]["tags"].append("@changed")
        pq.write_table(pa.Table.from_pylist(rows, schema=SCHEMA), right)
        self.assertFalse(same_records(left, right))


if __name__ == "__main__":
    unittest.main()
