# Gherkin Steps 1M

A frozen dataset of **1,113,616 Gherkin step occurrences** from 347 GitHub
repositories. Version 0.2.0 accompanies the five-page paper,
*A Corpus of Gherkin Step Text from 347 GitHub Repositories*.

Repository: https://github.com/amughalbscs16/gherkin-steps-1m

GitHub is the distribution location. No similarity or behavioral-equivalence
labels are supplied.

## Contents and quick start

The dataset has six core files. The repository also contains the paper, a
small test suite and an automated integrity check:

| File | Purpose |
|---|---|
| README.md | Instructions and dataset card (this file) |
| steps.parquet | Unchanged table: 1,113,616 occurrences, 14 columns |
| provenance.json | Original manifest, repository metadata, cached lineage, new file ledger, source excerpts |
| extract_dataset.py | Inventory checks and faithful source re-extraction |
| requirements.txt | Two pinned Python dependencies |
| LICENSES.txt | Project-code license and third-party rights/attribution notice |

Download the fixed v0.2.0 snapshot:

    git clone --branch v0.2.0 --depth 1 https://github.com/amughalbscs16/gherkin-steps-1m.git
    cd gherkin-steps-1m

Alternatively, use GitHub's [v0.2.0 source ZIP](https://github.com/amughalbscs16/gherkin-steps-1m/archive/refs/tags/v0.2.0.zip).
Both include steps.parquet; fetching the upstream projects is unnecessary for
using this frozen table. The SHA-256 recorded in provenance.json identifies the
exact table even if later repository versions are added.

Install the dependencies in a Python environment and check the data. Tested using
CPython 3.14.3, pyarrow 24.0.0 and gherkin-official 29.0.0:

    python -m pip install -r requirements.txt
    python extract_dataset.py inspect --output inventory.json

Inspection works offline after dependency installation. It verifies the frozen
Parquet SHA-256, schema, absence of nulls, uniqueness of full occurrence
identities, and per-file row counts against the ledger. It writes inventory
counts and separate per-repository occurrence totals. Those are dataset sizes,
not repetition metrics. The repository places the frozen
table at steps.parquet. The extractor also supports a corpus/steps.parquet layout.

To read the dataset in Python:

    import pyarrow.parquet as pq
    steps = pq.read_table("steps.parquet")
    print(steps.num_rows)
    print(steps.select(["repo", "file_path", "line", "keyword", "text"]).slice(0, 5).to_pylist())

The accompanying paper is [paper/main.pdf](paper/main.pdf); its editable source
and process figure are beside it. Cite this repository's v0.2.0 snapshot together
with the paper. CITATION.cff supplies the dataset title, authors and version.

## Dataset card: purpose and sampling

The dataset supports exploratory study of Gherkin wording, retrieval of source
locations, and examination of extraction choices. It is not a complete test
suite, a representative sample of independent organizations, or a validated
semantic benchmark. No repetition estimates or maintenance benefits are claimed.

The historical mine_github.py script combines repository search for
language:Gherkin and code searches for Feature:, Scenario:, and Background: in
.feature files. Repository names are deduplicated, archived repositories are
excluded, and a minimum-star filter defaults to ten. Queries are capped at ten
pages of 100 results and cached responses may be reused. The retained manifest
and commits define the snapshot; repeating live search does not reproduce it.
The compact extractor does not repeat discovery or fetch repositories.

## Schema and extraction

All 14 fields are present with no null values. Empty strings and empty tag lists
are meaningful values; they should not be converted automatically to nulls.

| Columns | Arrow type | Meaning |
|---|---|---|
| repo, commit_sha | string | Repository name and pinned commit |
| file_path, line | string, int64 | Relative POSIX path and one-based step-start line |
| repo_slug | string | Historical directory name: repo with slash replaced by underscore |
| keyword, text | string | Stored keyword and outer-whitespace-stripped wording |
| feature, scenario | string | Descriptive names, not unique block IDs; Background scenario is empty |
| tags | list of string | Feature tags followed by Scenario tags; Rule and Examples tags omitted |
| is_background, is_outline | boolean | Source-block flags, without execution expansion |
| license_spdx, license_class | string | Historical repository-level licensing metadata |

Occurrence identity is (repo, commit_sha, file_path, line). Physical row order
and Parquet byte encoding are not part of that identity.

Files are read as UTF-8 with replacement, universal newline conversion, and no
BOM removal. Gherkin 29.0.0 parses Feature/Rule Scenario and Background blocks.
Only nonempty stripped text with a positive source line is retained. Keywords
are stripped; nonstandard keywords also have trailing asterisks removed by the
historical helper. Localized keywords are preserved. Text is not case-folded,
whitespace-collapsed, parameter-masked or semantically normalized. Quoted values,
numbers, punctuation and Outline placeholders remain literal.

Background declarations appear once. Outline bodies are not expanded by Examples
rows; is_outline follows bool(examples), matching the original implementation.
DataTable and DocString payloads, Examples values, Rule names, hooks and
step-definition code are absent. Source lines can order rows within a file but
do not supply full scenario boundaries or runtime state. Literal And/But keywords
are not resolved to their preceding keyword. Equal wording does not establish
equivalent behavior or removable tests.

## Verified inventory and provenance

| Quantity | Count |
|---|---:|
| Repository names in historical manifest | 377 |
| Repositories contributing rows | 347 |
| Local feature files examined | 25,030 |
| Files contributing rows | 23,667 |
| Files with parser errors | 1,085 |
| Parsed files with no retained rows | 278 |
| Retained source occurrences | 1,113,616 |
| Background declarations | 61,214 |
| Outline-body occurrences | 66,020 |
| Steps per repository: minimum / median / maximum | 2 / 373 / 177,607 |

The total is pooled; the last line gives separate repository-size statistics.
All full occurrence identities are unique. The local audit found all 347
contributing HEADs matched the row commits. Every examined file matched its
pinned Git blob directly or after CRLF-to-LF conversion. The compact extractor
reproduced every stored field for all 1,113,616 rows. These are checks of available
local sources, not a fresh upstream acquisition or a guarantee of future access.

The old manifest sum (25,028) omitted six camsys/oneclick files and counted four
Natural directories ending in .feature. The camsys manifest SHA is empty; the
step-table SHA matches the local HEAD. provenance.json retains the original
manifest with one documented local-path redaction and records both reconciliations. Its 25,030 file records include status,
row count, pinned Git blob SHA-1, checkout SHA-256 and line-ending comparison.
The file ledger and local checks are additions to the historical release.

Cached metadata provide 347 distinct GitHub IDs and no declared forks or mirrors.
They do not rule out common ancestry, unregistered mirrors or copying. The 284
owner-account names do not establish organizational independence. Two tutorial
repositories share a commit and contributing paths. Five DataDog clients contain
identical multisets of feature-file contents. Source @generated tags occur on
215,063 rows; 39,338 rows occur under dataset/benign/ in 4shen/webshell. These
signals are not complete classifications of generated, copied or fixture content.
The frozen table retains these rows. It has not been cleaned into independent
project observations.

Two source excerpts in provenance.json show the arguments omitted from rows.
For example, git-town/git-town at commit
78be04edfca83b266766413a2e367bfbb55c72cb, line 7 of
features/append/beam/propose_from_local_branch.feature, has keyword And and text
"the branches". The source has a DataTable with a branch's LOCATIONS value
"local". That value is absent from the row. The excerpt, pinned URL and file
hash permit contextual inspection; the excerpts are not a labeled dataset.

## Re-extract from pinned source bodies

Raw checkouts are not bundled. Supply each repository under a chosen source
root with directory name owner_repo (the historical repo_slug). Restore files
from the commits in provenance.json; do not use current branch tips. A Git fetch
of a recorded commit may fail if the repository or commit is no longer available.

To reconstruct source checkouts, use each distinct repository/commit pair in
provenance.json under files. For example, to obtain the Git Town snapshot:

    git init PATH_TO_RAW/git-town_git-town
    git -C PATH_TO_RAW/git-town_git-town remote add origin https://github.com/git-town/git-town.git
    git -C PATH_TO_RAW/git-town_git-town fetch --depth 1 origin 78be04edfca83b266766413a2e367bfbb55c72cb
    git -C PATH_TO_RAW/git-town_git-town checkout --detach FETCH_HEAD

This example fetches one repository only. Full re-extraction requires every
repository/commit pair declared by the file ledger, including files with zero
retained rows or parser errors. Git must be installed; availability and access to
each upstream commit are outside this dataset's control.

From the dataset repository, after obtaining all pinned sources:

    python extract_dataset.py extract --source-root PATH_TO_RAW --output rebuilt.parquet --compare steps.parquet --report extraction.json

For a corpus/steps.parquet layout, adjust --compare accordingly. Optional --workers
controls process count (default four). No network request is made by this command.
The ledger declares exactly which files to process; extra checkout files are
ignored. Each source body must match the ledger's pinned Git blob, allowing only
checkout CRLF-to-LF conversion for that check. Missing/unreadable files, hash
mismatches, unexpected parser outcomes and row-count differences fail the run.
Windows extended paths are supported. Parsing errors recorded by the original
local audit remain explicit outcomes and do not become invented rows.

The optional --compare check sorts both tables by the full identity and compares
all 14 fields. Parquet compression, metadata and row order may differ even when
records match. Output files must be new; a failed extraction can leave a .partial
file for inspection. One original clone error contains a redacted local checkout-root path, marked
{SOURCE_ROOT}; documentation_redactions records that change. Corpus rows, source
identities and commits were not altered. A hash comparison checks agreement with
recorded local evidence; independently verifying commit-to-file associations
requires inspecting the corresponding Git trees. Neither a ledger nor a checksum
alone proves an external source history.

## Version notice, scope and rights

This version supersedes earlier versions; please use it for citation and reuse.

Historical scripts, claims and working audits are preserved locally for
traceability and excluded from this repository. This GitHub dataset is the
reproduction source for the revised paper. No separate archival deposit is
required by the instructions here.

Project-authored code is Apache-2.0. Source text and excerpts retain applicable
upstream rights and attribution; see LICENSES.txt. Historical license_spdx values
are repository metadata, not determinations for every file. No blanket relicensing
of third-party content is asserted.

## AI assistance disclosure

GPT 6 Astra assisted with artifact inspection, extraction and verification code,
manuscript revision, and reference checking for these updates. The authors retain
responsibility for the final content and interpretation.
