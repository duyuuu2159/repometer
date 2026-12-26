> **Development has moved.** [Open the maintained project](https://github.com/duyuuu2159/opensource-lab/tree/main/kits/repometer). This repository preserves the original versions and history.

# RepoMeter

[简体中文](README.zh-CN.md) · [JSON contract](docs/report.md) · [Contributing](CONTRIBUTING.md) · [MIT](LICENSE)

**Put a size budget on the next commit, not the working folder.**
RepoMeter counts the logical bytes of regular files in Git's index or a
revision. Check staged changes locally, then apply the same limits in CI.

Suppose you delete a 100 MiB archive and add an 80 MiB video. The repository
shrinks by 20 MiB. Should the video pass review? These two limits let you decide:

~~~console
$ repometer --against HEAD --max-growth 0 --max-file-growth 5MiB --top 0
RepoMeter / OVER BUDGET

83,886,080 B across 1 regular files

Skipped: 0 excluded, 0 symlinks, 0 submodules

Net: -20,971,520 B (+83,886,080 B / -104,857,600 B); 1 added, 1 removed

- PASS max_growth: -20,971,520 B (limit 0 B)
- FAIL max_file_growth: 83,886,080 B (limit 5,242,880 B) @ media/demo.mp4
~~~

The per-path limit catches an addition even when a deletion hides it in the net total.

## Start in a checkout

Requirements: Python 3.10+ and a modern Git on PATH. No third-party Python
runtime dependencies. From this source checkout, choose **one**:

~~~sh
# A. Install the command, preferably inside an activated virtual environment.
python -m pip install .
repometer /path/to/repository --max-total 200MiB --max-file 5MiB

# B. Build a portable file using only Python's standard library.
python tools/build_zipapp.py
python dist/repometer.pyz /path/to/repository --top 5
~~~

A prebuilt `repometer.pyz` runs directly with Python, without pip. To install
a local release wheel offline, run
`python -m pip install --no-index --no-deps repometer-1.0.0-py3-none-any.whl`.

## Common tasks

Add `--lang zh` to a text or Markdown report for Chinese rankings and per-check overages. JSON, SARIF and GitHub annotations are unchanged.

~~~sh
# Current index vs last commit: no unstaged or untracked content.
repometer --against HEAD --max-growth 2MiB --max-file-growth 1MiB

# Compare two local commits regardless of what is staged.
repometer --source HEAD --against HEAD~1 --format markdown

# Emit GitHub Actions annotations; a failed budget still exits with status 1.
repometer --max-file 5MiB --format github

# Ignore generated paths on both sides; output stable JSON.
repometer --exclude 'vendor/*' --exclude '*.map' --format json > sizes.json

# Set a count budget without displaying rankings.
repometer --max-files 10000 --top 0

# Share a versioned policy; explicit flags override matching file values.
repometer . --budget-file .repometer.json --against HEAD

# Emit SARIF for GitHub code scanning or another CI annotation consumer.
repometer --source HEAD --against HEAD~1 --max-file-growth 5MiB --format sarif > repometer.sarif
~~~

A `.repometer.json` profile can keep local and CI policy in sync:

~~~json
{
  "max_total": "200MiB",
  "max_file": "20MiB",
  "max_files": 10000,
  "max_growth": "10MiB",
  "max_file_growth": "4MiB"
}
~~~

The file must be a UTF-8 JSON object. Byte limits accept nonnegative integer
bytes or size strings; `max_files` must be a nonnegative integer. Unknown or
duplicate fields and invalid values fail closed. Explicit `--max-*` flags
override only the matching values from the file.

The optional directory locates the repository. Even from nested directories,
measurements cover **the whole repository**, with root-relative paths.
The default source is the index. `--source REV` and `--against REV` accept
resolvable Git tree revisions. On a first commit, omit `--against HEAD`.

## Policy

Every threshold is inclusive: an exact match passes. Leave any limit unset
to disable it. Plain integers are bytes. Use integer suffixes B, KB, KiB, MB,
MiB, GB, GiB, TB, TiB (case-insensitive). 1 KB = 1,000 B; 1 KiB = 1,024 B.
Fractional sizes are rejected.

| Limit | Checks |
| --- | --- |
| `--max-total SIZE` | Sum of all regular file sizes |
| `--max-file SIZE` | Largest regular file |
| `--max-files N` | Number of regular paths, including empty files |
| `--max-growth SIZE` | Net byte increase vs `--against` |
| `--max-file-growth SIZE` | Largest positive change at one path vs `--against` |
| `--budget-file JSON` | Load versioned limits; explicit `--max-*` flags take precedence |

Use `--format github` in Actions to emit an error annotation for each failed
budget, including the offending file where applicable. Passing checks and runs
without configured budgets emit a notice. Workflow-command data is escaped so
filenames cannot inject additional annotations; the normal 0/1/2 exit statuses
are unchanged.

Exit **0** = measured and passed (including no budgets); **1** = measured but
over budget; **2** = invalid input or unable to measure. A failed budget still
prints its report. A measurement error writes to stderr, not a partial report.

## What is counted

- Logical uncompressed Git blob length per regular path, **not** disk allocation,
  packfile compression, clone size, historical revisions or checkout size. Git
  LFS pointers count as pointer blobs, not the external payloads.
- Queries unique object IDs in one Git batch. Identical files at different
  paths are charged once per path. Renames count as removal plus addition;
  no rename detection. Zero-byte entries affect counts but not growth.
- Excludes symlinks and gitlinks (submodules) with separate counts. No following
  links. Intent-to-add index entries may count as empty paths. Merge conflicts
  in the measured index abort the check, even for excluded paths.
- Repeat `--exclude GLOB` for case-sensitive patterns on full repo-relative
  paths using forward slashes. Quote patterns. Python fnmatch semantics apply:
  `*` crosses slashes, so `vendor/*` covers all descendants.
- `--top N` limits *each displayed ranking*, never the policy evaluation.
  Default 10. Ties sort by path. Formats: text, JSON, Markdown, GitHub annotations and SARIF 2.1.0.
  SARIF emits one `error` result per failed budget and points to the largest
  offending path when the check is path-specific. A passing report has no results.

## CI

Install the trusted wheel on the runner and fetch both revisions. For example,
after a checkout with sufficient history and a locally installed CLI:

~~~yaml
- name: Check PR size
  shell: bash
  env:
    BASE_REV: ${{ github.event.pull_request.base.sha }}
    HEAD_REV: ${{ github.event.pull_request.head.sha }}
  run: |
    repometer --source "$HEAD_REV" --against "$BASE_REV" \
      --max-total 200MiB --max-file-growth 5MiB \
      --format markdown >> "$GITHUB_STEP_SUMMARY"
~~~

This compares the supplied trees directly, not a computed merge base. Protect
the policy and CLI from proposed changes if they gate merges. RepoMeter's own
[workflow](.github/workflows/ci.yml) runs tests and checks the committed tree.

## Trust and privacy

RepoMeter runs Git with argument arrays, not shell strings. It asks Git for
metadata and sizes rather than reading working file contents. It sets
`GIT_OPTIONAL_LOCKS=0` and `GIT_NO_LAZY_FETCH=1`; keep required objects local.
Git behavior depends on its version, configuration and environment (including
`GIT_INDEX_FILE`). Use trusted Git binaries and repositories. This is not a
sandbox or a network isolation mechanism. Reports contain filenames; review
them before publishing.

Run `python -m unittest discover -s tests -v` after installing. See
[CONTRIBUTING.md](CONTRIBUTING.md) for the release procedure.
