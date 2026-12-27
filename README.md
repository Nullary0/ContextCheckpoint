# ContextCheckpoint

Before you stop work, write down a decision and the next step. When you
return, check whether the commit, branch and files you picked still match.
The CLI works offline with Git and Python. No account or agent is required.

## Try it in a minute

Use Python 3.11 or newer and a recent Git. On Windows, replace `python3`
with `py -3` if needed. Run this in a local folder where you can create
a new checkout and a private JSON file beside it.

```sh
git clone --branch dev https://github.com/Nullary0/ContextCheckpoint.git
cd ContextCheckpoint
python3 -I checkpoint.py capture ../resume.json --path README.md --decision "Keep the short example" --next "Review the exit codes"
python3 -I checkpoint.py check ../resume.json --path README.md
```

Look for `MATCH`. Add a line to the cloned README in your editor, save it
and run the last command again. You should see `STALE` and
`README.md (worktree changed): content`. Review the edit before following the note.

The JSON stays outside the checkout. Choose a new filename for your next
checkpoint. Capture refuses to overwrite an existing file.

## Optional local installation

From the trusted ContextCheckpoint checkout, create and activate a private
virtual environment, then install from the local source:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install .
contextcheckpoint --version
```

On Windows use `py -3 -m venv .venv` and activate with
`.venv\Scripts\Activate.ps1` in PowerShell. Use another location for the
virtual environment if preferred. Building the package may fetch setuptools
and wheel; the installed CLI needs no runtime packages and does not access the
network. With build tools already available, a local wheel can be built with
`python -m pip wheel --no-build-isolation --no-deps --no-index .` and installed
without network access using `python -m pip install --no-index <wheel-file>`.

Run `contextcheckpoint capture` or `contextcheckpoint check` from your own
repository root, outside the tool checkout, with the same arguments below.
Use `python -m pip uninstall contextcheckpoint` to remove it. Direct invocation
with `python3 -I checkpoint.py` still works without installing anything.

## Use it in your project

Run from the root of a trusted local Git checkout with at least one commit.
Point Python at your copy of `checkpoint.py`. For example, if the clone
above sits beside your project and you just ran the parser tests yourself:

```sh
python3 -I ../ContextCheckpoint/checkpoint.py capture ../parser.json --path src/parser.py --path tests/test_parser.py --decision "Reject blank dates" --next "Check leap years" --tests "Parser suite passed with 12 tests"
python3 -I ../ContextCheckpoint/checkpoint.py check ../parser.json --path src/parser.py --path tests/test_parser.py
```

Repeat each reviewed `--path` on check, in any order. The manifest cannot
choose which project files to read. A colleague can check a copy of the JSON
against another checkout if you both agree on the paths. Review it before
sharing. It contains names, fingerprints and plain text.

| Exit | Meaning |
| --- | --- |
| 0 | Capture succeeded, or the selected state matches. |
| 1 | The snapshot is stale. Review the listed changes. |
| 2 | The comparison or capture failed. Check the scope, input file and Git state. |

## What a match tells you

* **Observed** means the CLI read HEAD, the branch (or detached state),
  each selected Git index entry and the SHA-256 digest and executable bit
  of each selected working file. It records missing files too. Staging an
  edit can make a checkpoint stale even if the working bytes stay the same.
* **Claimed** covers your decision, proposed next action and optional test
  summary. Capture records UTC time from the local clock. The test summary
  carries a digest of the recorded snapshot. A change to that snapshot
  makes the claim stale. The CLI never runs tests or commands from notes.
* **Unverified** includes who wrote the manifest, whether anyone ran the
  tests and what changed outside the selected paths. Someone can rewrite
  the JSON and recompute its digest. A checkpoint grants no permission.

The text report says whether a working file changed in content, its user
executable bit, or both. The JSON report keeps the existing worktree
change record.

A match describes the current state. It cannot reveal intervening edits that
were undone. A different branch or commit always counts as a change. The
tool stores no remote address or repository identifier, so two clones can
match. Line endings and executable bits can differ between machines.

For a cross-machine handoff, check out the same commit and branch on both
machines. Transfer the manifest separately. Recreate any selected staged
or uncommitted changes through your normal workflow. The manifest contains
fingerprints, so it cannot carry those changes. Use consistent Git line
ending settings or project attributes if the working bytes should match.

## Read a check report from another tool

Pass `--json` to `check` and keep supplying each reviewed path. This Python
example stops if the report and exit code disagree.

```python
import json
import subprocess
import sys

command = [
    sys.executable, "-I", "checkpoint.py", "check", "--json",
    "../resume.json", "--path", "README.md",
]
# After creating the separate receipt below, uncomment this line.
# command.extend(["--test-receipt", "../receipt.json"])
result = subprocess.run(command, capture_output=True, text=True)
report = json.loads(result.stdout)
expected = {0: "match", 1: "stale", 2: "invalid"}
if report["format"] != 1 or report["status"] != expected.get(result.returncode):
    raise ValueError("Unexpected checkpoint report")
print("Checkout:", report["status"])
if report["status"] in {"match", "stale"}:
    for change in report["observed"]["changes"]:
        print("Observed change:", change)
    print("Embedded test claim:", report["claimed"]["verification"],
          "(" + report["claimed"]["test_snapshot"] + " snapshot)")
    if "test_receipt" in report:
        receipt = report["test_receipt"]
        print("Receipt binding:", receipt["checkpoint_binding"])
        print("Receipt claim:", receipt["verification"])
```

For a comparison, `observed.selected_paths` lists the scope and
`observed.changes` lists changed fields. HEAD and branch entries have a
`field` and `change`. File entries also have a `path` and report `added`,
`removed` or `changed`. A rename appears as removal of the original
selected path. The new name is outside the comparison unless it was also
selected. The report omits file contents, fingerprints,
branch values and notes. `claimed.test_snapshot` is `match`, `stale` or
`absent`. A matching test claim remains unverified and grants no authority.

After the CLI parses the command, a failed check writes a JSON object with
`status: invalid` to stdout and a diagnostic to stderr. Usage errors and
help follow normal CLI behavior.

## Check a separate test receipt

From the project root, capture a new checkpoint before running your tests.
Once you have reviewed the result, create a separate JSON file beside the
manifest. Both files must be outside the checkout. The example below uses
`../resume.json` from the quick start; if you deliberately edited the README
as suggested there, restore it and review the matching snapshot before
using that checkpoint. Use exactly three fields: `format` (integer 1),
`snapshot` (the SHA-256 hex digest of the manifest's `observed` object
encoded as UTF-8 JSON with
`sort_keys=True, separators=(",", ":")` and default ASCII escaping), and
`summary` (a short, public test claim). For example, a caller can create
the receipt with Python:

```python
import hashlib
import json
from pathlib import Path

observed = json.loads(Path("../resume.json").read_text(encoding="utf-8"))["observed"]
canonical = json.dumps(observed, sort_keys=True, separators=(",", ":"))
receipt = {"format": 1, "snapshot": hashlib.sha256(canonical.encode()).hexdigest(),
           "summary": "README review passed"}
with Path("../receipt.json").open("x", encoding="utf-8") as file:
    json.dump(receipt, file)
```

```sh
python3 -I checkpoint.py check ../resume.json --path README.md --test-receipt ../receipt.json --json
```

The receipt is limited to 4 KiB. Keep notes, commands, logs and credentials
out of it. A receipt for a different checkpoint produces `invalid` (exit 2).
A matching receipt adds `test_receipt.checkpoint_binding: match`, even
when the current checkout is stale (exit 1). To judge current state, read
the top-level `status`, not the receipt binding. The receipt always reports
`verification: unverified` and `authoritative: false`; it does not change
the separate `claimed.test_snapshot` field, which concerns `capture --tests`.
The report leaves out the receipt digest and summary. Anyone with write
access can change an unsigned summary. Use an accurate summary of the checks
you actually performed and rerun relevant tests when you need proof.

## Choose files carefully

Select 1 to 64 public, non-sensitive files by exact case, relative to the
repository root. Use forward slashes. You can include modified, staged,
deleted or untracked paths. List old and new names for a rename. The first
version accepts common lowercase source extensions and `.md` or `.txt`.
See [EXTENSIONS in checkpoint.py](checkpoint.py) for the full list.

Directories, globs, hidden paths, links, conflicts, ignored untracked files
and some sensitive names are rejected. The checks are conservative and
can reject harmless names. Use a full checkout and pause editors or builds
that might change files during a scan.

Choose a local directory with private permissions. Never enter credentials,
logs, transcripts, approvals or personal information. Arguments can appear
in shell history. Name and text checks cannot identify every secret.
See [security limits](SECURITY.md) before sharing.

## Background

These [Claude Code](https://github.com/anthropics/claude-code/issues/11455)
and [Codex](https://github.com/openai/codex/issues/29356) reports describe
losing decisions and next steps across sessions. [Babel Context Integrity](https://github.com/boxofrecycling/babel-context-integrity)
checks a structured handoff contract. [AAHP](https://blog.elvatis.com/ai-agents-drift-gates-fix-it/)
covers project handoff conventions and checks. ContextCheckpoint asks a
narrower question you can answer from a local checkout. Do the selected
files still match the state behind this note?

[Contributing](CONTRIBUTING.md) · [Roadmap](ROADMAP.md) · [Changes](CHANGELOG.md) · [MIT](LICENSE)
