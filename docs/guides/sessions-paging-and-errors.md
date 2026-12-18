# Sessions, paging, retries and errors

How `pyado` talks to Azure DevOps: one session per service, how list
functions page, what is retried, and which exception you get.

## One session per service

`AzureDevOpsService` owns a `requests.Session` (auth is set on it) and every
object derived from the service shares it, so connections are pooled.  Close it
when you are done:

```python
from pyado import AzureDevOpsService

with AzureDevOpsService(org="myorg", pat=token) as svc:
    project = svc.org.get_project("MyProject")
    ...
# the session is closed here; svc.close() does the same
```

| Argument | Effect |
|---|---|
| `pat=` / `bearer_token=` / `azure_credentials=` | Authentication (at most one). |
| `session=` | Use your own `requests.Session` (custom CA, adapters).  `close()` closes it too. |
| `trust_env=True` | Honour `HTTPS_PROXY`, `REQUESTS_CA_BUNDLE`, `SSL_CERT_FILE` and netrc.  Off by default, so a netrc entry can never override the ADO token. |
| `retries=RetryPolicy(...)` | Retry throttled requests (see below). |

The same flags exist on `pyado.raw.get_session(...)` for the raw layer.

## Paging

`iter_*` functions yield lazily and `list_*` functions collect them.  Both read
**every page** of the listing:

* endpoints that answer `x-ms-continuationtoken` (builds, pipelines,
  environments, variable groups, pipeline runs, git refs, pull request commits,
  graph users and groups) are followed until the header is gone;
* `$top`/`$skip` endpoints (team members, work item revisions, repository
  commits, pull request iteration changes) are followed until an empty page;
* user entitlements follow the `continuationToken` in the body.

To limit the work, pass the function's `top=` (or `search_criteria.top`):
the iterator then stops after that many items.  A throttled page (HTTP 429) is
retried on its own, honouring `Retry-After`, so pages already read are not read
again.

:::{note}
An approvals listing (`iter_approvals`) has no continuation token and is capped
at 250 entries by the server, which may also keep only a rolling window of
recent ones.  Do not read "no approval found" as "no gate is waiting"; cross-check
the build timeline.
:::

## Retries

| What | Retried by | How often |
|---|---|---|
| Connection reset, HTTP 502/503/504 on GET, PUT, DELETE | `ApiCall` itself | up to 3 attempts |
| POST and PATCH after a gateway error | never | they may already have been applied |
| HTTP 429 | `retries=RetryPolicy(...)` only | `max_retries`, `Retry-After` honoured and capped at `max_delay` |

```python
from pyado import AzureDevOpsService, RetryPolicy

svc = AzureDevOpsService(
    org="myorg", pat=token, retries=RetryPolicy(max_retries=5, max_delay=60.0)
)
```

A 429 is retried for every method (the request was rejected before it did
anything).  An exhausted retry surfaces as `AzureDevOpsThrottledError` with
`retry_after_seconds`, never as `requests.exceptions.RetryError`.  `Retry`
bounds one request; there is no total deadline across several calls.

## Errors

| Status | Exception |
|---|---|
| 400 | `AzureDevOpsBadRequestError` |
| 401, 403 | `AzureDevOpsAuthError` (also for a 200 sign-in page: expired token) |
| 404 | `AzureDevOpsNotFoundError` |
| 409 | `AzureDevOpsConflictError` |
| 429 | `AzureDevOpsThrottledError` |
| 5xx | `AzureDevOpsServerError` |
| other | `AzureDevOpsHttpError` |

All derive from `AzureDevOpsHttpError` (`status_code`, `message`).  Missing
things are reported consistently: `get_repository(name)` and the raw `get_*`
functions raise `AzureDevOpsNotFoundError`; the file readers
(`Repository.get_file_by_branch` ...) return `None` for a missing file or
branch; `get_pull_request` without a repository raises `KeyError` when the id
is not in the project.

## Clearing values

PATCH models send only the fields you assigned.  Assign `None` explicitly to
send JSON `null` (clear the value); a field you never assigned is not sent:

```python
from pyado import TeamSettingsPatch

TeamSettingsPatch(default_iteration_macro=None)  # clears the macro
TeamSettingsPatch()  # changes nothing
```

OOP methods that take an optional value use `UNSET` as their default so that
`None` can mean "clear": `iteration.update(start_date=None, finish_date=None)`.
ADO only accepts both iteration dates or neither, so changing one date re-sends
the other.
