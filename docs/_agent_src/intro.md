# pyado - Agent Reference

Reference for the pyado package, **generated from the code** by
`scripts/gen_agent_md.py` (do not edit `docs/AGENT.md` by hand; edit the
fragments in `docs/_agent_src/` or the docstrings, then regenerate).  Every
signature, model field and enum value below is read from the installed package,
so it cannot drift.  The prose sections (errors, gotchas) are hand-written and
were checked against the code when this file was generated.

---

## Package overview

`pyado` provides two layers over the Azure DevOps REST API:

1. **OOP layer** (`pyado.oop`) - resource objects with methods; the recommended
   entry point.  The hierarchy is
   `AzureDevOpsService -> Organization -> Project`, and a project exposes five
   **section objects**: `project.repos` (repositories, pull requests, branches,
   tags), `project.boards` (work items, iterations, areas, teams, test plans),
   `project.pipelines` (builds, pipelines, runs, approvals, environments, agent
   queues, releases, library), `project.search` and `project.settings`.  Pull
   requests live under `Repository`.  Properties are cached on first access;
   call `.refresh()` to drop the cache.
2. **Raw layer** (`pyado.raw`) - one typed function per ADO endpoint.  Each takes
   an `ApiCall` first and returns a Pydantic model (never a dict); request
   bodies are Pydantic models too.  The OOP classes are built on it.

Every OOP class is importable from `pyado.oop` **and** from `pyado`.  `pyado`
re-exports the raw models and part of the raw functions; use `pyado.raw` for the
complete set.

```python
from pyado.oop import AzureDevOpsService

svc = AzureDevOpsService(org="myorg", pat="<pat>")
proj = svc.org.get_project("MyProject")
repo = proj.repos.get_repository("my-repo")
build = proj.pipelines.get_build(123)
wi = proj.boards.get_work_item(42)
```

Authentication keywords of `AzureDevOpsService`: `org` or `org_url`, then one
of `pat`, `bearer_token`, `azure_credentials` (any azure-identity credential) or
a ready `session`.  Without arguments it reads `AZURE_DEVOPS_ORG` and
`AZURE_DEVOPS_EXT_PAT`.

**See also:** [quick-reference](reference/quick-reference.md) for a one-page summary,
[the guides](guides/index.md) for worked examples.

## The ApiCall object

`ApiCall` is the credential-and-URL object every raw function takes first.
It is a Pydantic model; construct it once and reuse it, because the
underlying `requests.Session` is what is pooled.

| Field | Meaning |
|---|---|
| `url` | An `https://` URL, normally ending in `/_apis`. |
| `session` | A `requests.Session`; default is an unauthenticated one.  Use `pyado.raw.get_session(pat=... \| bearer_token=... \| azure_credentials=...)`. |
| `parameters` | Query parameters merged into every request. |
| `timeout` | Request timeout in seconds (default 10). |

```python
from pyado import raw

session = raw.get_session(pat="<pat>")
project_call = raw.ApiCall(
    session=session, url="https://dev.azure.com/<org>/<project>/_apis"
)
org_call = raw.ApiCall(session=session, url="https://dev.azure.com/<org>/_apis")
```

`build_call(*segments, parameters=None, version=None)` returns a **new**
`ApiCall` with the segments appended and `api-version` set.  The scoped helpers
below (`get_build_api_call`, `get_work_item_api_call`, ...) are thin wrappers
around it.  Path segments are **not** URL-encoded by `build_call`; do not pass
user-controlled text containing `?`, `#` or `/`.  Some services live on another
host (profile, graph, releases, audit); the functions that need them switch the
host themselves (`ApiCall.with_host`).

The project name in a URL is accepted by most routes, but the `distributedtask`
routes (plans, timelines, logs) need the project **UUID**.
