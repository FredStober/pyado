## Error handling

Every HTTP error raises a subclass of `pyado.exceptions.AzureDevOpsHttpError`,
which carries `status_code` and the ADO error message text:

| Status | Exception |
|---|---|
| 400 | `AzureDevOpsBadRequestError` |
| 401, 403 | `AzureDevOpsAuthError` |
| 404 | `AzureDevOpsNotFoundError` |
| 409 | `AzureDevOpsConflictError` |
| 429 | `AzureDevOpsThrottledError` (has `retry_after_seconds`) |
| 500-599 | `AzureDevOpsServerError` |
| other | `AzureDevOpsHttpError` |

`AzureDevOpsAuthError` is also raised when ADO answers 200 with its sign-in
page (an expired or invalid token).  `AzureDevOpsRefUpdateError` is raised when
a ref update inside an otherwise successful push is rejected, and
`AzureDevOpsSessionError` for misuse of a `TimelineSession` (a missing token,
an expired System token, a refused Stage record).  A 200 response whose body is
not JSON raises `ValueError`.  Pydantic `ValidationError` is raised when a
request model is invalid or when a response does not match its model.

```python
from pyado.exceptions import AzureDevOpsNotFoundError

try:
    item = proj.boards.get_work_item(42)
except AzureDevOpsNotFoundError:
    ...
```

`delete_build_definition` is the exception to "errors raise": it returns `False`
for a 404 (already gone).  A deleted **build** is not a 404 either; `GET` still
answers with `deleted: true`.

Retries: the transport retries GET, PUT and DELETE up to three times on a
connection reset and on HTTP 502, 503 and 504.  POST and PATCH are sent once.
It does not retry on 429 unless you ask for it:

```python
from pyado import AzureDevOpsService, RetryPolicy

svc = AzureDevOpsService(
    org="myorg",
    pat="...",
    retries=RetryPolicy(max_retries=5, backoff_factor=0.5, max_delay=60.0),
)
```

`retries=` mounts a urllib3 `Retry` on the session: HTTP 429 is retried for
every method (the request was rejected, nothing was done), `Retry-After` is
honoured and capped at `max_delay`, and an exhausted retry surfaces as
`AzureDevOpsThrottledError` (with `retry_after_seconds`), not as
`requests.exceptions.RetryError`.  Read errors are not replayed.  Paged listings
retry a throttled page on its own, so a 429 on page N never re-reads pages
1..N-1.  Retries bound each request, not the total time of several calls.

To mount your own adapter instead, pass `session=` and set
`raise_on_status=False` on the `Retry`.  Behind a proxy or custom CA, pass
`trust_env=True` so `HTTPS_PROXY`, `REQUESTS_CA_BUNDLE` and `SSL_CERT_FILE` are
honoured.  Use `with AzureDevOpsService(...) as svc:` (or `svc.close()`) to
release the session.

### Exception hierarchy
