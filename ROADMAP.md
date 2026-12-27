# Roadmap

## Done

- [x] **0.7.0 — Create receipts from the CLI.** The `receipt` command
  repeats the reviewed path scope and writes a separate format 1 claim
  only when the saved and current selected state match.
  On Linux all 22 CLI tests passed. Windows passed 21 and skipped the
  executable-bit test because the filesystem did not expose the change.
  The two-clone portability and installed CLI checks passed on both.
  The macOS job was queued at review time and remains unverified.
  [0.7.0 CI run](https://github.com/Nullary0/ContextCheckpoint/actions/runs/52073585587)

- [x] **0.6.0 — Explain working-file changes.** The text report separates
  content changes from executable-bit changes when both fingerprints exist.
  [Issue #1](https://github.com/Nullary0/ContextCheckpoint/issues/1)

- [x] **0.5.0 — Caller-supplied test receipts.** An optional local receipt
  can identify the checkpoint behind a short test claim. The CLI also
  checks the live snapshot and labels the claim as unverified.

- [x] **0.4.0 — Optional installed command.** The source can build a local
  wheel and install `contextcheckpoint` in a clean virtual environment.
  The installation fixture checks capture, comparison, format 1 compatibility,
  worktree drift and removal. The fixture passed on Linux and Windows.

- [x] **0.3.0 — Structured comparison.** `check --json` reports match, stale
  or invalid. It lists selected fields that changed and identifies test
  claims as unverified. Manifest format 1 and the existing exit codes
  still apply.

- [x] **0.1.0 — Local checkpoints.** Capture a commit, branch and the index
  and working-file fingerprints of explicitly selected paths. On resume,
  repeat the path list and report drift. Notes and optional test results
  are user claims. The test claim carries a digest of the selected snapshot.
  [Prototype](https://github.com/Nullary0/ContextCheckpoint/commit/e3b1c5e806c2ecee62d22f453f276830a12732f4) ·
  [Windows containment fix](https://github.com/Nullary0/ContextCheckpoint/commit/0d7b2dbcee1bc911386c9ee95ad65bd2b1a58987)
- [x] **0.2.0 — Handoff between clones.** Linux generated a synthetic Git
  bundle and checkpoint. Linux and Windows checked it in separate clones.
  Each runner passed all 16 CLI tests and the portability fixture, which
  checked matching state, worktree and index drift, a missing selected
  file and a detached HEAD. Both CLI versions read each other's format 1
  manifests in a local check. The fixture uses LF and a non-executable
  file. The README explains why checkout bytes and modes can differ.
  [Commit](https://github.com/Nullary0/ContextCheckpoint/commit/52f39697a0304e245d214a411c084ddde2616a0e) ·
  [CI run](https://github.com/Nullary0/ContextCheckpoint/actions/runs/52058207226)

## Release readiness

- [x] **Validate the 0.7.0 preview on Linux and Windows.** See the CI evidence above.
- [ ] **Verify macOS separately.** Check the job logs for test counts, skips,
  portability and the installed CLI before claiming support.

The preview is ready for review. The maintainer will decide when to publish.

## Planned

Suggested order. Assign version numbers once the scope is agreed.

1. [ ] **Make common mismatches easier to diagnose.** Use LF/CRLF and rename cases from the research backlog to decide
   whether any messages need work. In a disposable clone,
   a reader should be able to distinguish a changed index, changed
   working file, missing path and branch change. Keep byte and mode
   comparisons exact. Continue to read format 1 manifests.
2. [ ] **Review a manifest before sharing it.** Start with a documented
   human review of the existing JSON. Consider a safe export command
   only if people repeatedly need help doing that review. A synthetic
   example should show which fields leave the machine and how to spot
   sensitive names or notes. Any export must preserve explicit scope,
   bind test claims to the same selected snapshot and omit raw content.
   A human must still decide what can be shared.
3. [ ] **Evaluate structured output with a real consumer.** Ask the
   first editor or script integrator what fields it needs. If useful,
   refine the existing opt-in JSON report. A consumer should parse a
   match, a stale snapshot and an input error without scraping text.
   Keep exit codes stable and label notes and test summaries as
   unverified claims. Leave the current human-readable output as the default.
4. [ ] **Evaluate distribution.** Consider distribution only after reviewing
   the local-installation results and determining how users actually install
   and update the CLI. Keep the direct Python quick start. No publication is
   required to test the installed command.

## Research / validation backlog

Treat these as questions, not commitments. Capture synthetic repros and primary tool docs; make a short build/drop decision after testing.

- [ ] **Portable identity across clones.** Compare checkout paths, detached HEAD, worktrees, LF/CRLF conversions, executable flags, staged/deleted/renamed files on Linux and Windows. Decide which differences have legitimate semantic meaning; do not normalize away real changes solely to avoid stale reports.
- [ ] **Structured evidence consumers.** Test whether a deterministic JSON check report helps a fresh Codex/Claude/local-model session resume from a human-reviewed checkpoint. Define observed versus claimed/unknown fields and measure actual handoff errors. Extend the JSON format only if a consumer needs it; do not copy conversations or grant prior approvals.
- [ ] **Existing handoff tools.** Compare Graphify, handoff-pro, AAHP and Babel Context Integrity on synthetic tasks where a prior decision was rejected or evidence became stale. Identify a narrower useful verification gap; avoid building another session-memory layer.
- [ ] **Test receipt follow-up.** Evaluate whether any real consumer needs suite or version metadata beyond the current short claim. Test changed HEAD/index/worktree and tampered receipts. Require clear unverified claims; never execute arbitrary notes or represent a checksum as proof that tests ran.
- [ ] **Human-reviewed portability/share.** Prototype a small allowlisted manifest or optional ZIP with hashes and stated omissions. Determine if a second user can verify against their authorized clone without leaking paths or secrets. Do not include source files, raw diffs, tokens or transcripts by default.
- [ ] **Workflow ergonomics.** Test a realistic one-minute capture/check workflow, path selection and error recovery. Review the installed command and consider optional templates or history only if they remove friction for repeated legitimate use; do not add background hooks or sync by default.

### Two-clone JSON validation

- [x] A synthetic Linux consumer read format 1 JSON from the CLI at
  [7bf2829](https://github.com/Nullary0/ContextCheckpoint/commit/7bf282999c60e6b0dce0c31098aea93c1714b776).
  A fresh clone matched. The report distinguished an index-only change,
  changed working bytes and a detached HEAD. Both a rename away from the
  selected name and a missing selected file appeared as worktree removal.
  Editing an unsigned receipt summary left its claim unverified and
  non-authoritative on both matching and stale checkouts. A wrong receipt
  snapshot ID made the check invalid.
- [ ] Try the README example with a real consumer before proposing extra
  fields. The current report covers the distinctions exercised here.
  This fixture did not measure handoff errors in an agent session or
  establish whether users need additional test metadata.

### Research findings — 27 Dec 2026: caller-supplied test receipts

**Decision: optional pre-run snapshot receipt is worth prototyping only for a real consumer.** Keep informal `--tests` as an explicitly unverified claim. A receipt can bind a caller-provided result summary to an independently captured pre-run snapshot ID. Require the exact selected path scope; check the receipt's ID against the checkpoint and compare the checkpoint against the current files separately. Do not silently rebind stale receipts; a digest alone cannot prove tests ran, authenticate a summary, or establish that a previous approval applies.

Keep the receipt minimal (format version, snapshot ID, short reviewed summary). No raw logs, commands, credentials, environment dumps, source or transcripts. The selected index and worktree bytes and branch/commit identity are meaningful observations; unselected files, dependency/environment changes, and temporary edits reverted between snapshots are outside the comparison.

Acceptance: matching receipt in a fresh clone retains the unverified label; HEAD/branch/index/worktree drift and missing file remain stale; malformed/wrong-ID/scope mismatch is rejected; tampered unsigned summary stays explicitly unverified; execution-like notes remain inert. Existing format 1 checkpoints continue to work.

Sources: [Git object model](https://git-scm.com/docs/user-manual), [index entries](https://git-scm.com/docs/git-ls-files), [detached HEAD](https://git-scm.com/docs/git-symbolic-ref), [Babel Context Integrity](https://github.com/boxofrecycling/babel-context-integrity), [AAHP maintainer overview](https://blog.elvatis.com/ai-agents-drift-gates-fix-it/).

## Deferred / out of scope

- [ ] **Append-only history.** Revisit after a real handoff workflow
  shows why separate named manifests are insufficient. Any proposal
  needs a retention and deletion policy and a way to check old entries
  without expanding file access. A local history by itself cannot prove
  authorship or prevent tampering.
- [ ] **Outside the project boundary.** Keep collection of transcripts,
  private logs, secrets and tool approvals out of scope. The CLI must
  never execute note text or treat a manifest as authorization. A test
  claim's snapshot digest establishes which state it refers to. The
  result still depends on the person who supplied it.
