# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

```console
# Install deps
uv sync

# Lint + format check
uv run ruff check src/
uv run ruff format --check src/

# Type checking (both mypy and ty must pass)
uv run mypy src/
uv run ty check src/

# Run a single unit test
uv run pytest tests/raw/test_work_item.py -k test_get_work_item

# Run all unit tests (coverage enforced at 100%); the live tests are skipped
uv run pytest tests/

# Run integration tests (live; some write to the test organisation).
# Needs test.json — see below — and the --integration flag.
uv run pytest tests/integration/ --integration --no-cov

# Run all pre-commit hooks in one shot
uv run prek run -a

# Build docs
uv sync --group docs
uv run --group docs sphinx-build docs docs/_build/html
```

## Architecture

pyado wraps the Azure DevOps REST API with two complementary layers.  **Export rule:** `pyado` re-exports the `oop/` layer plus only the `raw` models, enums and aliases that appear in OOP signatures (so OOP callers need just `import pyado`).  **No raw function is re-exported from `pyado`**; every raw function is used as `pyado.raw.<name>`:

### `raw/` — one function per ADO endpoint

- Each function accepts an `ApiCall` (credential + URL) as its first argument and returns a Pydantic model — never a raw dict.
- Functions accept **fully-built Pydantic request models** and return Pydantic response models. No dict construction, no dict returns.
- `raw/_core.py` defines `ApiCall`, shared primitives, and the HTTP machinery (session caching, retry, error extraction, content-type negotiation).
- Every public raw symbol, functions included, is exported from `raw/__init__.py` (`pyado.raw`).  `pyado/__init__.py` re-exports only the raw types the OOP layer needs (see the export rule above); do not add raw functions to it.

### `oop/` — resource objects (preview layer)

- Every public class is re-exported from `pyado` (`pyado.AzureDevOpsService`) and from `pyado.oop`.  A raw model or enum that a public OOP signature mentions (parameter, return, attribute, or a field of one of those models) is re-exported from `pyado` as well.
- Public classes: `AzureDevOpsService`, `Organization`, `Project`, `Repository`, `PullRequest`, `WorkItem`, `Build`, `Pipeline`, `VariableGroup`, `Team`, `Iteration`, `Area`, `Commit`.
- Hierarchy: `AzureDevOpsService → Organization → Project`, whose section objects `Project.repos` (`ProjectRepos`), `Project.boards` (`ProjectBoards`), `Project.pipelines` (`ProjectPipelines`) and `Project.settings` (`ProjectSettings`) hand out `Repository`, `WorkItem`, `Build`, `Pipeline`, `VariableGroup`, `Team`, etc. Pull requests live under `Repository`.
- Private helpers (`oop/pipelines/_build.py`, `oop/repos/_git.py`, `oop/repos/_pull_request.py`, `oop/pipelines/_variable_group.py`, `oop/boards/_work_item.py`) take primitive arguments, construct Pydantic request models, and call `raw/` functions to interact with the API. All API interaction flows through `raw/`.
- Object properties (`.id`, `.name`, `.info`, `.status`, etc.) are cached on first access; call `.refresh()` to invalidate the cache.

### Test layout

```
tests/
  raw/          Unit tests for the raw layer (no network; 100% coverage required).
  oop/          Unit tests for the OOP layer (no network; 100% coverage required).
  integration/
    raw/        Live-API tests for raw functions (need test.json).
    oop/        Live-API tests for OOP classes (need test.json).
```

Integration tests require a `test.json` file in the repo root with ADO credentials:

```json
{"org": "myorg", "project": "MyProject", "access_token": "<PAT>"}
```

The integration tests are skipped unless `--integration` is given **and**
`test.json` exists (it is looked up in the repository root, not the cwd).
Tests that write clean up after themselves in `finally` blocks and use names
starting with `pyado-it-`.

Each `tests/integration/raw/` module covers one domain (e.g. `test_pull_request_read.py`,
`test_wiki.py`).  The `tests/integration/raw/_support.py` module provides shared
fixtures and helpers (`_take`, `console`).

The `tests/integration/oop/_support.py` module provides `check_oop_coverage`, which
verifies that every public OOP class is referenced in at least one integration test file.

### Adding new functionality

1. Add the HTTP wrapper + Pydantic models to the relevant `raw/<area>/<domain>.py`.
2. Export new public symbols from `raw/__init__.py` and `pyado/__init__.py`.
3. If the endpoint needs payload construction, pagination, or multi-step logic, add a helper in the matching `oop/<area>/_<domain>.py` and a method on the relevant OOP class.
4. Unit tests in `tests/raw/` or `tests/oop/` must keep coverage at 100% — run `uv run pytest tests/` to verify.
5. Update the matching page in `docs/guides/` for any user-facing additions.

## Style

- **Imports are never allowed inside functions** — all imports must be at the top of the module.
- **Double quotes** for strings (not single).
- Google-style docstrings on all public modules, classes, and functions.
- `snake_case` variables/functions, `PascalCase` classes, `UPPER_SNAKE_CASE` constants.
- mypy runs in **strict mode** with `warn_unreachable = true`. No `# type: ignore`.
- ruff uses `select = ["ALL"]` — do not add new ignores without a very good reason.
- 100% branch coverage is enforced; every new code path needs a test.

## Naming conventions (raw layer)

Public `raw/` functions start with one of these prefixes:

- `get_` / `post_` / `put_` / `patch_` / `delete_` — one HTTP call, named after the verb.
- `list_` — returns a `list`; `iter_` — lazily yields items. Provide both for a collection (a paged or multi-call listing).  A single-call function that happens to return a list (`get_boards`, `get_wiki_pages`) keeps `get_`: the prefix names the HTTP call, not the return type.
- `make_` — pure builder that creates a value or request object (no HTTP call), e.g. `make_ref_update`, `make_git_repo_token`.
- `parse_` — pure inverse of a `make_` builder.

Module-internal helpers are `_`-prefixed.

## Re-exports in `__init__.py`

Public symbols in `pyado/__init__.py`, `pyado/raw/__init__.py`, and `pyado/oop/__init__.py` are re-exported via `__all__` (what belongs in `pyado/__init__.py` is set by the export rule in *Architecture*).  Use plain `from x import Y` — **never** `from x import Y as Y`.  mypy's `--no-implicit-reexport` (enabled by strict mode) treats any name listed in `__all__` as a public re-export, so the `as Y` alias is redundant.

## Key design constraints

- `ApiCall` is immutable; construct once and reuse — the underlying `requests.Session` is LRU-cached on the access token, so recreating `ApiCall` on every call defeats connection pooling.
- Multi-field request models are public (no `_` prefix); single-field internal wrappers may be private.
- `oop/repos/_git._full_ref` normalises short branch names (`"main"`) to full refs (`"refs/heads/main"`) — ADO ref mutation APIs require the full form.
- Work item mutations use JSON Patch (RFC 6902) — ADO constraint, not a pyado choice.
