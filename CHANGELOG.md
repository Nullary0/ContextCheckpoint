# Changelog

## Unreleased

* Show which selected fields changed when `receipt` refuses a stale
  checkpoint, so the caller can review the drift in one command.

## 0.7.0 (development)

* Create a separate format 1 receipt with the `receipt` command when the
  selected state matches the saved checkpoint. The supplied summary
  remains an unverified claim.

## 0.6.0 (development)

* Show whether an existing working file changed in content, executable
  bit, or both in the text report.

## 0.5.0 (development)

* Check an optional caller-supplied test receipt against the saved
  snapshot and report current checkout drift separately. Receipt claims
  remain unverified.

## 0.4.0 (development)

* Add an optional local installation and `contextcheckpoint` command.
  No runtime dependencies. The direct script, format 1 manifests and
  existing exit codes remain unchanged.

## 0.3.0 (development)

* Add opt-in `check --json` reports for matches, stale checkpoints and
  failed checks. Report changed fields and unverified claim status
  without including note text or fingerprints.

## 0.2.0 (development)

* Verify a checkpoint from a separate checkout of the same Git bundle.
  The CI fixture checks matching files, index-only changes, worktree
  changes, missing files and a detached HEAD.
* Require the Git worktree root before opening the manifest. Existing
  format 1 checkpoints still work.

## 0.1.0 (development)

* Capture a local format 1 checkpoint with selected Git and worktree
  fingerprints, a decision, the next action and an optional test claim.
* Check the same paths on resume and report branch, commit, index and file
  changes. Reject malformed records and mismatched path selections.
