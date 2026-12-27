# Contributing

Start from `dev` and send pull requests there. The maintainer selects tested
candidates for `beta` and stable changes for `main`.

Use Python 3.11 or newer and Git. From the repository root run

```sh
python3 -I -m unittest discover -s tests -v
```

Run the portability check from the same directory. Start with no
`portability` directory, or pass a new directory as the last argument
to both commands.

```sh
python3 -I tests/portable.py export
python3 -I tests/portable.py verify
```

The first command saves a synthetic Git bundle and manifest. The second
clones the bundle into a different temporary directory and checks the handoff.
CI transfers the same Linux-generated fixture to each runner.

Check the number of tests run and any skips. Symlink tests require OS
permission to create links. The tests invoke the CLI in temporary Git
repositories. Keep fixtures synthetic and add a failing example for a bug
before fixing it. Include the command, operating system and result in your
pull request. Avoid adding dependencies for tasks the standard library covers.

Read the [code of conduct](CODE_OF_CONDUCT.md). Report vulnerabilities
[privately](SECURITY.md).
