# Contributing to RepoMeter

Reproduce a case in a temporary repository, not a private checkout. Please
include your Python and Git versions, operating system, command, exit code,
and a minimal example. Remove personal paths before sharing logs.

## Development

Use Python 3.10+ and Git. Inside an activated virtual environment:

~~~sh
python -m pip install -e .
python -m unittest discover -s tests -v
python tools/build_zipapp.py
python -I -S dist/repometer.pyz --version
~~~

The runtime must stay standard-library only. Keep Git operations read-only.
Never silently discard unsupported entries or missing objects. Add regression
tests for new flags or protocol handling. Changes to JSON should be additive
within schema 1; breaking changes require a schema bump and migration notes.
Keep the English and Chinese usage examples consistent.

## Release checks

- Match the project version in pyproject.toml and src/repometer/__init__.py.
- Run tests against an installed wheel as well as the checkout. Build two
  independent zipapps and compare their bytes (covered by test_release.py).
- From a clean checkout: python -m pip wheel --no-deps . -w dist
- Install the wheel in a fresh environment and check success, budget failure,
  and an invalid revision. Check the report contains no private paths.
- Generate checksums for the wheel, zipapp and a source archive from the
  exact release commit. Keep release assets outside the tracked source tree.
