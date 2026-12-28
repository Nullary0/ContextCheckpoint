"""ContextCheckpoint: compare explicit local Git snapshots across sessions."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
from datetime import datetime, timezone

VERSION = "0.7.0"
MAX_MANIFEST = 64 * 1024
MAX_RECEIPT = 4096
EXTENSIONS = {
    ".c", ".cpp", ".cs", ".css", ".go", ".h", ".html", ".java", ".js", ".jsx",
    ".md", ".py", ".rb", ".rs", ".sh", ".ts", ".tsx", ".txt",
}
SENSITIVE = re.compile(
    r"password|passwd|credential|secret|token|private|api[-_ ]?key|bearer|"
    r"authorization|cookie|\.env|id_rsa|gh[pousr]_|github_pat_|AKIA[A-Z0-9]{16}|"
    r"sk-[\w-]{12,}|://\S+@|[A-Za-z0-9_-]{32,}", re.I,
)
PRIVATE_PATH = re.compile(
    r"transcript|chat|session|approval|history|(?:^|[./_-])(?:keys?|auth|logs?|env)(?:$|[./_-])",
    re.I,
)
OID = r"(?:[a-f0-9]{40}|[a-f0-9]{64})"


class Invalid(Exception):
    pass


def require(condition, message="Invalid checkpoint. Review the file and capture again."):
    if not condition:
        raise Invalid(message)


def public_text(value):
    require(isinstance(value, str) and 0 < len(value) <= 300 and value.strip()
            and value.isprintable() and not SENSITIVE.search(value),
            "Use short, printable, non-sensitive text only.")
    return value


def validate_paths(names):
    require(1 <= len(names) <= 64 and len(set(names)) == len(names),
            "Select 1 to 64 distinct paths.")
    for name in names:
        parts = public_text(name).split("/")
        require(Path(name).suffix in EXTENSIONS and not PRIVATE_PATH.search(name)
                and all(re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9_. -]*", p)
                        and not p.endswith((".", " "))
                        and not re.fullmatch(r"(?i)(con|prn|aux|nul|com\d|lpt\d)(\..*)?", p)
                        for p in parts),
                "Unsupported or sensitive path. Use a public source or document path.")


def git(*args, allowed=(0,)):
    # Do not inherit Git overrides, credentials or tracing. No status, diff or filters.
    env = {k: os.environ[k] for k in ("PATH", "SystemRoot", "WINDIR") if k in os.environ}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
               GIT_ALLOW_PROTOCOL="", GIT_NO_LAZY_FETCH="1", GIT_TERMINAL_PROMPT="0")
    result = subprocess.run(
        ["git", "--no-optional-locks", "--literal-pathspecs", "-c", "core.fsmonitor=false",
         "-c", "core.hooksPath=" + os.devnull, *args],
        env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=15,
    )
    require(result.returncode in allowed,
            "Git failed. Run from a trusted repository root with a commit and full checkout.")
    return result.stdout.rstrip(b"\n").decode("utf-8")


def require_worktree_root():
    require(git("rev-parse", "--show-prefix") == ""
            and git("rev-parse", "--is-inside-work-tree") == "true",
            "Run at the root of your Git worktree.")


def identity():
    head = git("rev-parse", "--verify", "HEAD^{commit}")
    branch = git("symbolic-ref", "-q", "HEAD", allowed=(0, 1)).removeprefix("refs/heads/")
    return head, public_text(branch) if branch else None


def regular(path):
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1
            and not getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT,
            "Select a regular local file without links.")
    return info


def fingerprint(name):
    path = Path(name)
    for folder in reversed(path.parents):
        if folder == Path("."):
            continue
        try:
            info = folder.lstat()
        except FileNotFoundError:
            break
        require(stat.S_ISDIR(info.st_mode)
                and not getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
                and not (folder / ".git").exists(), "Unsafe directory or nested repository.")

    entry = git("ls-files", "--stage", "-z", "--", name)
    index = None
    if entry:
        index, _, actual = entry.partition("\t")
        require(actual == name + "\0" and re.fullmatch(r"100(?:644|755) " + OID + " 0", index),
                "Use the exact case of one regular, conflict-free file.")
    try:
        info = regular(path)
    except FileNotFoundError:
        return {"index": index, "worktree": None}

    if not index:
        require(git("ls-files", "-z", "--others", "--exclude-standard", "--", name)
                == name + "\0", "Ignored or unsupported untracked file.")
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    mode = "x" if info.st_mode & stat.S_IXUSR else "-"
    return {"index": index, "worktree": mode + digest}


def observe(names):
    head, branch = identity()
    paths = {name: fingerprint(name) for name in sorted(names)}
    require(identity() == (head, branch), "HEAD moved during the check. Try again.")
    return {"head": head, "branch": branch, "paths": paths}


def snapshot_id(snapshot):
    canonical = json.dumps(snapshot, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()


def capture(args, file):
    decision, action = public_text(args.decision), public_text(args.next)
    tests = public_text(args.tests) if args.tests else None
    observed = observe(args.path)
    for name, item in observed["paths"].items():
        if not item["index"] and not item["worktree"]:
            entry = git("ls-tree", "-z", observed["head"], "--", name)
            require(entry.startswith(("100644 ", "100755 ")), "Selected path has no Git or local file.")
    evidence = {"summary": tests, "snapshot": snapshot_id(observed)} if tests else None
    record = {
        "format": 1, "utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "observed": observed,
        "claimed": {"decision": decision, "next": action, "tests": evidence},
    }
    write_json(file, record, MAX_MANIFEST, "Checkpoint too large.")
    print(f"Captured {len(args.path)} path(s). Tests and notes are unverified claims.")
    return 0


def write_json(file, record, limit, too_large):
    data = (json.dumps(record, indent=2) + "\n").encode()
    require(len(data) <= limit, too_large)
    flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, "O_BINARY", 0)
    with os.fdopen(os.open(file, flags, 0o600), "wb") as stream:
        stream.write(data)


def unique(pairs):
    result = dict(pairs)
    require(len(pairs) == len(result))
    return result


def fields(obj, *keys):
    require(isinstance(obj, dict) and obj.keys() == set(keys))


def read_json(file, limit):
    regular(file)
    with file.open("rb") as stream:
        data = stream.read(limit + 1)
    require(len(data) <= limit)
    return json.loads(data.decode(), object_pairs_hook=unique)


def read_record(file, names):
    record = read_json(file, MAX_MANIFEST)
    fields(record, "format", "utc", "observed", "claimed")
    require(type(record["format"]) is int and record["format"] == 1)
    datetime.strptime(record["utc"], "%Y-%m-%dT%H:%M:%SZ")
    old, notes = record["observed"], record["claimed"]
    fields(old, "head", "branch", "paths")
    require(re.fullmatch(OID, old["head"]))
    if old["branch"] is not None:
        public_text(old["branch"])
    require(isinstance(old["paths"], dict) and old["paths"].keys() == set(names),
            "Scope mismatch. Repeat the same reviewed --path selections.")
    for item in old["paths"].values():
        fields(item, "index", "worktree")
        require(item["index"] is None or re.fullmatch(r"100(?:644|755) " + OID + " 0", item["index"]))
        require(item["worktree"] is None or re.fullmatch(r"[x-][0-9a-f]{64}", item["worktree"]))
    fields(notes, "decision", "next", "tests")
    public_text(notes["decision"])
    public_text(notes["next"])
    if notes["tests"] is not None:
        fields(notes["tests"], "summary", "snapshot")
        public_text(notes["tests"]["summary"])
        require(notes["tests"]["snapshot"] == snapshot_id(old),
                "Test claim does not match the recorded snapshot.")
    return record


def snapshot_changes(old, now):
    changes = []
    for key in ("head", "branch"):
        if old[key] != now[key]:
            changes.append({"field": key, "change": "changed"})
    for name in sorted(old["paths"]):
        before = old["paths"][name]
        after = now["paths"][name]
        for key in ("index", "worktree"):
            if before[key] != after[key]:
                change = "added" if not before[key] else "removed" if not after[key] else "changed"
                changes.append({"path": name, "field": key, "change": change})
    return changes


def print_changes(changes, old, now, *, stream, show_refs=False):
    for item in changes:
        key, change = item["field"], item["change"]
        if "path" in item:
            name = item["path"]
            detail = ""
            if key == "worktree" and change == "changed":
                before = old["paths"][name][key]
                after = now["paths"][name][key]
                if before[0] == after[0]:
                    detail = ": content"
                elif before[1:] == after[1:]:
                    detail = ": executable bit"
                else:
                    detail = ": content and executable bit"
            print(f"  {name} ({key} {change}){detail}", file=stream)
        elif show_refs:
            print(f"  {key} {ascii(old[key])} -> {ascii(now[key])}", file=stream)
        else:
            print(f"  {key} changed", file=stream)


def create_receipt(args, file):
    summary = public_text(args.summary)
    output = local_json(args.output)
    saved = read_record(file, args.path)["observed"]
    now = observe(args.path)
    changes = snapshot_changes(saved, now)
    if changes:
        print("Checkpoint is stale. No receipt written.", file=sys.stderr)
        print_changes(changes, saved, now, stream=sys.stderr)
        return 1
    record = {"format": 1, "snapshot": snapshot_id(saved), "summary": summary}
    write_json(output, record, MAX_RECEIPT, "Test receipt too large.")
    print("Created a test receipt. The summary is an unverified claim.")
    return 0


def json_report(status, **fields):
    print(json.dumps({"format": 1, "status": status, **fields}, sort_keys=True))


def check(args, file):
    record = read_record(file, args.path)
    old, notes = record["observed"], record["claimed"]
    receipt = None
    if args.test_receipt is not None:
        receipt = read_json(local_json(args.test_receipt), MAX_RECEIPT)
        fields(receipt, "format", "snapshot", "summary")
        require(type(receipt["format"]) is int and receipt["format"] == 1)
        public_text(receipt["summary"])
        require(receipt["snapshot"] == snapshot_id(old),
                "Test receipt does not match the recorded snapshot.")
    now = observe(args.path)
    changes = snapshot_changes(old, now)

    if args.json:
        json_report(
            "stale" if changes else "match",
            **({"test_receipt": {"checkpoint_binding": "match", "verification": "unverified",
                                "authoritative": False}} if receipt else {}),
            observed={"selected_paths": sorted(args.path), "changes": changes},
            claimed={
                "verification": "unverified",
                "test_snapshot": ("stale" if changes else "match") if notes["tests"] else "absent",
                "authoritative": False,
            },
        )
        return int(bool(changes))

    print("STALE" if changes else "MATCH", "against checkpoint", record["utc"])
    print("Observed HEAD", now["head"], "branch", ascii(now["branch"]) if now["branch"] else "(detached)")
    print("Observed paths", ", ".join(sorted(args.path)))
    print_changes(changes, old, now, stream=sys.stdout, show_refs=True)
    print("Claimed decision", ascii(notes["decision"]))
    print("Claimed next action", ascii(notes["next"]))
    if notes["tests"]:
        print("Claimed tests", ascii(notes["tests"]["summary"]),
              "(stale snapshot)" if changes else "(matching snapshot)")
    if receipt:
        print("Test receipt matches the checkpoint snapshot. Test execution is unverified.")
    print("Unverified: tests, notes, authorship and unselected files. No authorization granted.")
    return int(bool(changes))


def local_json(file):
    require(not str(file).startswith(("//", "\\\\")) and file.suffix == ".json"
            and not file.parent.resolve(strict=True).is_relative_to(Path.cwd().resolve(strict=True)),
            "Choose a local .json file outside the repository.")
    return file


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--version", action="version", version=VERSION)
    commands = parser.add_subparsers(dest="command", required=True)
    for command in ("capture", "check", "receipt"):
        sub = commands.add_parser(command, allow_abbrev=False)
        sub.add_argument("manifest", type=Path, help="local JSON file outside the repository")
        sub.add_argument("--path", action="append", required=True, help="public file, repeat for each")
        if command == "capture":
            sub.add_argument("--decision", required=True, help="short public decision")
            sub.add_argument("--next", required=True, help="proposed next action")
            sub.add_argument("--tests", help="optional public test result summary")
        elif command == "receipt":
            sub.add_argument("--output", type=Path, required=True, help="new JSON file outside the repository")
            sub.add_argument("--summary", required=True, help="short public test claim")
        else:
            sub.add_argument("--json", action="store_true", help="print a JSON check report")
            sub.add_argument("--test-receipt", type=Path, help="optional local JSON test receipt")
    args = parser.parse_args()
    try:
        validate_paths(args.path)
        require_worktree_root()
        file = local_json(args.manifest)
        if args.command == "receipt":
            return create_receipt(args, file)
        return (capture if args.command == "capture" else check)(args, file)
    except Invalid as exc:
        print(exc, file=sys.stderr)
    except FileExistsError:
        kind = "Test receipt" if args.command == "receipt" else "Checkpoint"
        print(f"{kind} already exists. Choose a new filename.", file=sys.stderr)
    except (OSError, ValueError, TypeError, RecursionError, RuntimeError, subprocess.TimeoutExpired):
        print("Could not verify local files, Git or manifest. Check inputs.", file=sys.stderr)
    if args.command == "check" and args.json:
        json_report("invalid")
    return 2


if __name__ == "__main__":
    sys.exit(main())
