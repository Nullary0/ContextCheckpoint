"""Transfer a synthetic Git bundle and checkpoint between CI runners."""

import argparse
import os
from pathlib import Path
import subprocess
import sys
import tempfile

CLI = Path(__file__).resolve().parents[1] / "checkpoint.py"
PATH = "main.py"


def git(repo, *args):
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
    return run(
        repo,
        ["git", "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
         "-c", "core.autocrlf=false", *args],
        env=env,
    ).strip()


def run(cwd, command, *, expected=0, env=None):
    result = subprocess.run(
        command, cwd=cwd, env=env, capture_output=True, text=True, timeout=30,
    )
    if result.returncode != expected:
        raise RuntimeError(f"Expected exit {expected}, got {result.returncode}\n"
                           f"{result.stdout}{result.stderr}")
    return result.stdout


def cli(repo, manifest, command, *args, expected=0):
    return run(repo, [sys.executable, "-I", CLI, command, manifest, "--path", PATH, *args],
               expected=expected)


def export(artifact, scratch):
    artifact.mkdir()
    seed = scratch / "seed"
    seed.mkdir()
    git(seed, "init", "-b", "trunk")
    (seed / ".gitattributes").write_bytes(b"*.py text eol=lf\n")
    (seed / PATH).write_bytes(b"print(1)\n")
    git(seed, "add", ".")
    git(seed, "commit", "-m", "Synthetic portability fixture")
    git(seed, "bundle", "create", str(artifact / "demo.bundle"), "trunk")
    git(scratch, "clone", "--branch", "trunk", str(artifact / "demo.bundle"), "sender")
    cli(scratch / "sender", artifact / "resume.json", "capture",
        "--decision", "Keep LF checkout", "--next", "Review selected file",
        "--tests", "Synthetic claim")
    print("Exported a bundle and format 1 checkpoint from a fresh sender checkout.")


def verify(artifact, scratch):
    git(scratch, "clone", "--branch", "trunk", str(artifact / "demo.bundle"), "recipient")
    repo = scratch / "recipient"
    selected = repo / PATH
    manifest = artifact / "resume.json"

    def check(*markers, expected=1):
        result = cli(repo, manifest, "check", expected=expected)
        if any(marker not in result for marker in markers):
            raise RuntimeError(f"Expected {markers!r} in report:\n{result}")
        print(", ".join(markers))

    check("MATCH", "matching snapshot", expected=0)
    receipt = scratch / "receipt.json"
    cli(repo, manifest, "receipt", "--output", receipt, "--summary", "Synthetic claim")
    result = cli(repo, manifest, "check", "--test-receipt", receipt)
    if "Test receipt matches the checkpoint snapshot. Test execution is unverified." not in result:
        raise RuntimeError("Recipient could not check its receipt against the sender checkpoint.")
    selected.write_bytes(b"print(2)\n")
    check("main.py (worktree changed)", "stale snapshot")
    refused = scratch / "stale.json"
    cli(repo, manifest, "receipt", "--output", refused, "--summary", "Synthetic claim", expected=1)
    if refused.exists():
        raise RuntimeError("Recipient created a receipt for a stale checkpoint.")
    print("Created a receipt in a matching clone and refused one after worktree drift.")
    git(repo, "add", PATH)
    selected.write_bytes(b"print(1)\n")
    check("main.py (index changed)", "stale snapshot")
    git(repo, "restore", "--staged", PATH)
    selected.unlink()
    check("main.py (worktree removed)")
    git(repo, "restore", PATH)
    git(repo, "switch", "--detach")
    check("branch 'trunk' -> None", "(detached)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("export", "verify"))
    parser.add_argument("artifact", nargs="?", type=Path, default=Path("portability"))
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        action = export if args.mode == "export" else verify
        action(args.artifact.resolve(), Path(tmp))
