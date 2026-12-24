# Contributing

Clone the repository, move into the directory, and prepare the checkout.

```sh
make bootstrap
```

It works in the main checkout or a linked worktree, and installs the locked
dependencies with [uv](https://docs.astral.sh/uv/).

Install pre-commit to run quick automatic fixes against your work.

```sh
uv run pre-commit install
```

Run the fast, non-mutating checks (lint, format, types, dependencies, workflows).

```sh
make check
```

Run the full local suite before opening a pull request. It adds the tests, a
package build, and a strict documentation build.

```sh
make verify
```

The tests in `tests/test_geocoder.py` call the Census geocoder for real. They
are marked `live` and are left out of `make test`, `make verify` and routine CI,
because the service is sometimes slow or down. Run them on demand with
`make test-live`, or start the "Live tests" workflow from the Actions tab. No
keys are needed. The other tests use mocks.

## Documentation

The docs are a Sphinx site written in Markdown in `docs/`. Build them with
`make docs-check` (fails on warnings) or preview them with `make serve-docs`.

## Releasing

The version comes from git tags. A maintainer pushes a tag, and the Testing and
distribution workflow publishes to PyPI.
