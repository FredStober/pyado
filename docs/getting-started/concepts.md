# Concepts

## The object hierarchy

pyado wraps every ADO resource as a Python object (`pyado.oop`, re-exported from
the top-level `pyado` package). Instead of constructing `ApiCall` objects
yourself, you navigate a hierarchy:

```{mermaid}
flowchart TD
    S[AzureDevOpsService] --> O[Organization]
    O --> P[Project]
    O --> PR[Process]
    P --> R["repos: ProjectRepos"]
    P --> B["boards: ProjectBoards"]
    P --> PL["pipelines: ProjectPipelines"]
    P --> SE["search: ProjectSearch"]
    P --> ST["settings: ProjectSettings"]
    PL --> L["library: PipelineLibrary"]
```

The same tree with the resources each section hands out:

```text
AzureDevOpsService
└── Organization
    ├── agent pools, graph groups/users, user entitlements
    ├── hook subscriptions + publishers
    ├── work process templates  → Process  (WITs, states, fields, rules, behaviors)
    └── Project
        ├── .repos       → ProjectRepos   (repositories, pull requests, branches, tags)
        ├── .boards      → ProjectBoards  (work items, iterations, areas, teams)
        ├── .pipelines   → ProjectPipelines (builds, runs, approvals, environments,
        │                                    agent queues, service endpoints,
        │                                    task groups)
        │   └── .library → PipelineLibrary (variable groups, secure files)
        ├── .search      → ProjectSearch  (code, work item, wiki, package search)
        └── .settings    → ProjectSettings (policies, process info)
```

:::{tip}
Back-navigation (`build.project`, `pr.repo.org`, etc.) is always zero-cost.
Objects obtained from different factory paths share identity when they
represent the same ADO resource: `build.project is wi.project` is guaranteed.
:::

Enum types and Pydantic models used as arguments to OOP methods come from
`pyado.raw`:

```python
from pyado.raw import (
    PullRequestVote,
    PullRequestStatusState,
    PullRequestStatusContext,
    PullRequestThreadStatus,
    WorkItemRelationType,
    PipelineResourceType,
    SprintIterationTimeframe,
    VariableInfo,
)
```

## Cached properties

Properties such as `.id`, `.name`, `.info` and `.status` are fetched on first
access and cached. Call `.refresh()` to drop the cache and re-fetch.

## Pagination

Every `iter_*` method is a plain generator that fetches the next page when the
iterator advances; the matching `list_*` method collects everything. Write a
`for` loop and get all items.

## Errors

Failed calls raise a subclass of `AzureDevOpsError` (for example
`AzureDevOpsNotFoundError`). See the [exception list](../AGENT.md) in the agent
reference for the full set.

## When to use the raw layer

The objects are built on `pyado.raw`, which has one function per endpoint, takes
an `ApiCall` first and returns Pydantic models. Use it for endpoints the objects
do not wrap; see [The raw layer](../guides/raw-layer.md).

```{mermaid}
sequenceDiagram
    participant U as Your code
    participant O as oop object
    participant R as raw function
    participant A as ApiCall
    participant D as Azure DevOps
    U->>O: proj.boards.get_work_item(42)
    O->>R: raw function(ApiCall, request model)
    R->>A: build_call(path segments)
    A->>D: HTTP request via cached session
    D-->>R: JSON
    R-->>O: Pydantic model
    O-->>U: WorkItem (cached)
```
