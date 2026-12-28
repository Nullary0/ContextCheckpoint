"""Exercise the installed command from a clean environment and remove it."""

import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import venv

# Resolve shared fixture helpers from this trusted test directory under -I.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from portable import git, run

CLI = Path(__file__).resolve().parents[1] / "checkpoint.py"


def smoke(wheel, scratch):
    env = scratch / "venv"
    venv.EnvBuilder(with_pip=True).create(env)
    scripts = env / ("Scripts" if sys.platform == "win32" else "bin")
    python = scripts / ("python.exe" if sys.platform == "win32" else "python")
    command = scripts / ("contextcheckpoint.exe" if sys.platform == "win32" else "contextcheckpoint")
    run(scratch, [python, "-I", "-m", "pip", "install", "--no-index", "--no-deps", wheel])
    version = run(scratch, [command, "--version"]).strip()
    if version != run(scratch, [sys.executable, "-I", CLI, "--version"]).strip():
        raise RuntimeError("Installed CLI version differs from the direct script.")

    repo = scratch / "project"
    repo.mkdir()
    git(repo, "init", "-b", "trunk")
    path = repo / "main.py"
    path.write_bytes(b"print(1)\n")
    git(repo, "add", "main.py")
    git(repo, "commit", "-m", "Installation fixture")
    note = ["--path", "main.py", "--decision", "Keep parser", "--next", "Review errors"]
    manifest = scratch / "resume.json"
    direct = [sys.executable, "-I", CLI]
    run(repo, [*direct, "capture", manifest, *note])
    report = json.loads(run(repo, [command, "check", "--json", manifest, "--path", "main.py"]))
    if report["status"] != "match":
        raise RuntimeError("Installed CLI could not check a direct-script manifest.")
    receipt = scratch / "receipt.json"
    run(repo, [command, "receipt", manifest, "--path", "main.py", "--output", receipt,
               "--summary", "Smoke test claim"])
    report = json.loads(run(repo, [command, "check", "--json", manifest, "--path", "main.py",
                                  "--test-receipt", receipt]))
    if report["test_receipt"]["verification"] != "unverified":
        raise RuntimeError("Installed CLI did not mark the receipt as unverified.")
    second = scratch / "installed.json"
    run(repo, [command, "capture", second, *note])
    run(repo, [*direct, "check", second, "--path", "main.py"])
    path.write_bytes(b"print(2)\n")
    report = json.loads(run(repo, [command, "check", "--json", manifest, "--path", "main.py"], expected=1))
    if report["observed"]["changes"] != [{"field": "worktree", "path": "main.py", "change": "changed"}]:
        raise RuntimeError("Installed CLI did not report the expected drift.")
    stale = scratch / "stale.json"
    run(repo, [command, "receipt", manifest, "--path", "main.py", "--output", stale,
               "--summary", "Smoke test claim"], expected=1)
    if stale.exists():
        raise RuntimeError("Installed CLI created a receipt for a stale checkpoint.")
    run(scratch, [python, "-I", "-m", "pip", "uninstall", "-y", "contextcheckpoint"])
    if command.exists():
        raise RuntimeError("Installed entry point remains after uninstall.")
    print(f"Installed {version}; checked both manifest directions, detected drift and removed the CLI.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wheel", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        smoke(args.wheel.resolve(strict=True), Path(tmp))
