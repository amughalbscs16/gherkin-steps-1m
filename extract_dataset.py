"""Inspect the frozen dataset or re-extract its declared source files.

The provenance ledger defines the input set. No live discovery, similarity
analysis, label generation, or test execution takes place in this program.
"""
from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import hashlib
import json
import os
from pathlib import Path, PurePosixPath

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

FIELDS = [
    ("repo_slug", pa.string()), ("file_path", pa.string()), ("line", pa.int64()),
    ("keyword", pa.string()), ("text", pa.string()), ("scenario", pa.string()),
    ("feature", pa.string()), ("tags", pa.list_(pa.string())),
    ("is_background", pa.bool_()), ("is_outline", pa.bool_()),
    ("repo", pa.string()), ("license_spdx", pa.string()),
    ("license_class", pa.string()), ("commit_sha", pa.string()),
]
SCHEMA = pa.schema(FIELDS)
IDENTITY = ["repo", "commit_sha", "file_path", "line"]
FILE_KEY = IDENTITY[:3]


def digest(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def git_blob(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode("ascii") + b"\0" + data).hexdigest()


def parse_text(text):
    """Historical projection of Gherkin AST nodes, preserving its omissions."""
    from gherkin.parser import Parser
    from gherkin.errors import CompositeParserException

    try:
        document = Parser().parse(text)
    except CompositeParserException:
        return "parse_error", []
    feature = document.get("feature")
    if not feature:
        return "zero_extracted_steps", []

    def tags(block):
        return [(tag.get("name") or "").strip()
                for tag in (block.get("tags") or []) if tag.get("name")]

    feature_name = (feature.get("name") or "").strip()
    feature_tags = tags(feature)
    rows = []

    def visit(child):
        if "rule" in child:
            for nested in child["rule"].get("children") or []:
                visit(nested)
            return
        background = "background" in child
        block = child.get("background") if background else child.get("scenario")
        if block is None:
            return
        for step in block.get("steps") or []:
            value = (step.get("text") or "").strip()
            line = int(step.get("location", {}).get("line", 0))
            if not value or line <= 0:
                continue
            keyword = step.get("keyword", "").strip()
            if keyword not in {"Given", "When", "Then", "And", "But", "*"}:
                keyword = keyword.rstrip("*").strip() or "*"
            rows.append({
                "line": line, "keyword": keyword, "text": value,
                "scenario": "" if background else (block.get("name") or "").strip(),
                "feature": feature_name,
                "tags": feature_tags + ([] if background else tags(block)),
                "is_background": background,
                "is_outline": False if background else bool(block.get("examples")),
            })

    for child in feature.get("children") or []:
        visit(child)
    return ("ok" if rows else "zero_extracted_steps"), rows


def source_path(root, entry):
    relative = PurePosixPath(entry["file_path"])
    repo = entry["repo"].split("/")
    if len(repo) != 2 or any(x in {"", ".", ".."} for x in repo):
        raise ValueError("Invalid repository name in ledger")
    if relative.is_absolute() or ".." in relative.parts or "\\" in entry["file_path"]:
        raise ValueError("Unsafe file path in ledger")
    root = Path(root).resolve()
    path = (root / entry["repo"].replace("/", "_") / Path(*relative.parts)).resolve()
    if not path.is_relative_to(root):
        raise ValueError("Source path leaves the requested root")
    if os.name == "nt":
        value = str(path)
        # Several pinned source paths exceed Windows' traditional 260-character limit.
        prefix = "\\\\?\\UNC\\" + value[2:] if value.startswith("\\\\") else "\\\\?\\" + value
        return Path(prefix)
    return path


def extract_file(job):
    root, entry, metadata = job
    path = source_path(root, entry)
    raw = path.read_bytes()  # Missing/unreadable files fail; they are never skipped.
    matched = git_blob(raw) == entry["pinned_git_blob_sha1"]
    if not matched and git_blob(raw.replace(b"\r\n", b"\n")) != entry["pinned_git_blob_sha1"]:
        raise ValueError(f"Source hash mismatch: {entry['repo']}/{entry['file_path']}")
    # Match Path.read_text's universal-newline decoding in the historical extractor.
    text = raw.decode("utf-8", errors="replace").replace("\r\n", "\n").replace("\r", "\n")
    status, rows = parse_text(text)
    if status != entry["status"] or len(rows) != entry["released_rows"]:
        raise ValueError(f"Extraction outcome differs: {entry['repo']}/{entry['file_path']}")
    for row in rows:
        row.update(repo_slug=entry["repo"].replace("/", "_"),
                   repo=entry["repo"], commit_sha=entry["commit_sha"],
                   file_path=entry["file_path"],
                   license_spdx=metadata.get("license_spdx") or "",
                   license_class=metadata.get("license_class", "unknown"))
    return status, not matched, rows


def inspect_dataset(path, ledger, verify_checksum=True):
    if verify_checksum and digest(path) != ledger["steps_sha256"]:
        raise ValueError("Dataset SHA-256 does not match provenance.json")
    table = pq.read_table(path)
    if not table.schema.equals(SCHEMA, check_metadata=False):
        raise ValueError("Dataset schema differs from the documented 14 fields")
    if any(column.null_count for column in table.columns):
        raise ValueError("Unexpected null value")
    identities = table.select(IDENTITY).group_by(IDENTITY).aggregate([])
    if identities.num_rows != table.num_rows:
        raise ValueError("Duplicate repository/commit/path/line identity")
    if pc.min(table["line"]).as_py() <= 0:
        raise ValueError("Invalid source line")
    actual = {
        tuple(row[key] for key in FILE_KEY): row["line_count"]
        for row in table.select(IDENTITY).group_by(FILE_KEY).aggregate([("line", "count")]).to_pylist()
    }
    declared = {tuple(row[key] for key in FILE_KEY): row["released_rows"]
                for row in ledger["files"] if row["released_rows"]}
    ledger_keys = [tuple(row[key] for key in FILE_KEY) for row in ledger["files"]]
    if len(ledger_keys) != len(set(ledger_keys)) or actual != declared:
        raise ValueError("File identities or counts differ from the provenance ledger")
    repositories = table.select(["repo", "commit_sha", "line"]).group_by(
        ["repo", "commit_sha"]).aggregate([("line", "count")]).to_pylist()
    repositories.sort(key=lambda row: row["repo"])
    generated = sum("@generated" in value
                    for chunk in table["tags"].chunks for value in chunk.to_pylist())
    return {
        "rows": table.num_rows, "columns": len(table.column_names),
        "repositories": len(set(table["repo"].to_pylist())),
        "owner_accounts": len({row["repo"].split("/")[0] for row in repositories}),
        "contributing_files": len(actual), "duplicate_occurrence_identities": 0,
        "manifest_repositories": len(ledger["original_clone_manifest"]),
        "local_files_in_ledger": len(ledger["files"]),
        "file_outcomes": dict(sorted(Counter(row["status"] for row in ledger["files"]).items())),
        "background_declarations": pc.sum(table["is_background"]).as_py(),
        "outline_body_occurrences": pc.sum(table["is_outline"]).as_py(),
        "occurrences_with_generated_tag": generated,
        "per_repository_occurrences": repositories,
        "evidence_limit": "Counts and recorded identities; no behavioral labels or independent-origin assertion.",
    }


def same_records(left, right):
    """Compare all fields independently of physical row order and Parquet encoding."""
    keys = [(name, "ascending") for name in IDENTITY]
    a = pq.read_table(left).sort_by(keys).replace_schema_metadata(None)
    b = pq.read_table(right).sort_by(keys).replace_schema_metadata(None)
    return a.equals(b, check_metadata=False)


def extract(args, ledger):
    from importlib.metadata import version
    if version("gherkin-official") != "29.0.0":
        raise ValueError("Re-extraction requires gherkin-official 29.0.0")
    target = args.output.resolve()
    if target.exists():
        raise ValueError("Output already exists; choose a new path")
    partial = target.with_name(target.name + ".partial")
    if partial.exists():
        raise ValueError("Partial output already exists; inspect it before retrying")
    metadata = {row["full_name"]: row for row in ledger["repositories"]}
    jobs = [(str(args.source_root.resolve()), entry, metadata[entry["repo"]]) for entry in ledger["files"]]
    outcomes, line_endings, count, pending = Counter(), 0, 0, []
    with pq.ParquetWriter(partial, SCHEMA, compression="zstd") as writer:
        with ProcessPoolExecutor(max_workers=args.workers) as pool:
            for index, (status, converted, rows) in enumerate(pool.map(extract_file, jobs, chunksize=10), 1):
                outcomes[status] += 1
                line_endings += converted
                count += len(rows)
                pending.extend(rows)
                if len(pending) >= 50000:
                    writer.write_table(pa.Table.from_pylist(pending, schema=SCHEMA))
                    pending.clear()
                if index % 2000 == 0:
                    print(f"Checked {index:,}/{len(jobs):,} files; extracted {count:,} rows", flush=True)
            if pending:
                writer.write_table(pa.Table.from_pylist(pending, schema=SCHEMA))
    report = inspect_dataset(partial, ledger, verify_checksum=False)
    report.update(source_files_checked=len(jobs), file_outcomes=dict(sorted(outcomes.items())),
                  source_files_requiring_crlf_to_lf=line_endings, parser="gherkin-official 29.0.0")
    if args.compare:
        if digest(args.compare) != ledger["steps_sha256"]:
            raise ValueError("Comparison input does not match frozen dataset checksum")
        report["all_14_fields_match_frozen_dataset"] = same_records(partial, args.compare)
        if not report["all_14_fields_match_frozen_dataset"]:
            raise ValueError("Re-extracted records differ from the frozen dataset")
    partial.rename(target)
    return report


def main():
    base = Path(__file__).resolve().parent
    default_data = base / "steps.parquet"
    if not default_data.exists():
        default_data = base / "corpus/steps.parquet"
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--provenance", type=Path, default=base / "provenance.json")
    sub = parser.add_subparsers(dest="command", required=True)
    inspect = sub.add_parser("inspect", help="Check the frozen table and report its inventory")
    inspect.add_argument("--steps", type=Path, default=default_data)
    inspect.add_argument("--output", type=Path, required=True, help="JSON inventory report")
    rebuild = sub.add_parser("extract", help="Re-extract files from pinned local checkouts")
    rebuild.add_argument("--source-root", type=Path, required=True)
    rebuild.add_argument("--output", type=Path, required=True, help="New Parquet output; never overwrites")
    rebuild.add_argument("--compare", type=Path, help="Compare all fields to the frozen table")
    rebuild.add_argument("--report", type=Path, required=True)
    rebuild.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    ledger = json.loads(args.provenance.read_text(encoding="utf-8"))
    if args.command == "inspect":
        report = inspect_dataset(args.steps, ledger)
        report_path = args.output
    else:
        if args.workers < 1:
            parser.error("--workers must be positive")
        report = extract(args, ledger)
        report_path = args.report
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"Verified {report['rows']:,} rows in {report['contributing_files']:,} contributing files.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
