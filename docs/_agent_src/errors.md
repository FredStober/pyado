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

Retries: the transport retries a bare `ConnectionResetError` up to three times
and nothing else (it does not retry on 429 or 5xx).  Mount a urllib3 `Retry` on
the session you pass in if you need that, and set `raise_on_status=False` so an
exhausted 429 still surfaces as `AzureDevOpsThrottledError`.

### Exception hierarchy
