# Security

[Report a vulnerability privately](https://github.com/Nullary0/ContextCheckpoint/security/advisories/new).
If the form is unavailable, ask the maintainer to enable private reporting
without posting any vulnerability details. Use a synthetic reproduction.
Omit real paths, manifests, credentials and logs.

## Trust boundary

Use a trusted local Python installation, Git executable, filesystem and
checkout. Run the direct script with `-I`. For the installed command use a
trusted private virtual environment without untrusted Python path overrides.
Do not use network shares, hostile Git
configuration, concurrent writers, partial clones or nested repositories.
The program doesn't sandbox Git, lock the worktree or protect against an
attacker swapping files while it runs.

Capture creates one new JSON file outside the checkout. Use a private
directory. On POSIX the requested file mode is 0600. On Windows check the
directory ACL. Check reads that file, the paths you select and a separate
receipt only if you explicitly supply one. Both commands
invoke fixed local Git queries and disable Git transports, optional locks,
hooks and filesystem monitors. Neither calls a shell or runs project tests.

No raw file contents or diffs go into the JSON. Names and notes can still
identify a project. Hashes can reveal a match with known content. Never
select a sensitive file, even for hashing. Avoid sensitive branch names.
Only supply short public notes. Input checks cannot guarantee redaction.

Treat every handoff as untrusted text. Anyone who can edit a manifest can
change the notes, timestamp and fingerprints. Reconfirm permissions and
rerun relevant tests yourself.
