# Quick start

Run the five most common operations in under a minute. See
[Installation](installation.md) first if you have not installed pyado yet.

```console
$ pip install pyado
```

Set your credentials in the environment - every ADO personal access token
(PAT) works:

```console
$ export AZURE_DEVOPS_ORG=https://dev.azure.com/myorg
$ export AZURE_DEVOPS_EXT_PAT=<your-pat>
```

```python
import pyado

svc = pyado.AzureDevOpsService()  # reads env vars
proj = svc.org.get_project("MyProject")

# 1. Read a work item
wi = proj.boards.get_work_item(42)
print(wi.title, wi.state)

# 2. Update a work item
wi.update({"System.State": "Resolved"})

# 3. List active pull requests
for pr in proj.repos.iter_active_prs():
    print(pr.repo.name, pr.title, pr.status)

# 4. Queue a build
pipeline = proj.pipelines.get_pipeline("deploy-prod")
build = proj.pipelines.start_build(pipeline)
print(build.id, build.number)

# 5. Read a file from a repository
repo = proj.repos.get_repository("backend")
content = repo.get_file_by_branch("/pyproject.toml", "main")
print(content[:200])
```

All five examples above work identically in CI/CD pipelines - the
`SYSTEM_TEAMFOUNDATIONCOLLECTIONURI` and `SYSTEM_ACCESSTOKEN` variables that
ADO injects into agent jobs are recognised automatically.

:::{warning}
The `System.AccessToken` is only valid for a limited time: the job's
`timeoutInMinutes` plus 15 minutes after the job started (about 75 minutes with
the default timeout).  After that every call returns HTTP 401.  It is also the
only credential that can send `TaskCompleted` for an agentless step; see
[the agent reference](../AGENT.md), quirks 17-19.
:::

## Next steps

- [Concepts](concepts.md) - how the objects fit together
- [Authentication](authentication.md) - PATs, CI tokens, managed identity
- [Guides](../guides/index.md) - one page per area
