# pyado

**Typed, Pydantic-backed Python bindings for the Azure DevOps REST API - no raw
dicts, no string parsing, full IDE completion.**

```python
import pyado

proj = pyado.AzureDevOpsService().org.get_project("MyProject")

for pr in proj.repos.iter_active_prs():
    print(pr.repo.name, pr.title, pr.status)

build = proj.pipelines.start_build(proj.pipelines.get_pipeline("deploy-prod"))
```

pyado offers two layers. The **object layer** (`pyado.oop`, re-exported from
`pyado` with the raw models and enums it needs) models every resource as a Python object and is the recommended entry
point. The **raw layer** (`pyado.raw`) is one typed function per endpoint, for
anything the objects do not wrap.

```{mermaid}
flowchart LR
    You["Your code"] --> OOP["pyado.oop<br/>resource objects"]
    OOP --> Raw["pyado.raw<br/>one function per endpoint"]
    You -.->|"endpoints the objects do not wrap"| Raw
    Raw --> ADO[("Azure DevOps<br/>REST API")]
```

## Where to go next

::::{grid} 1 2 2 3
:gutter: 3

:::{grid-item-card} Installation
:link: getting-started/installation
:link-type: doc

Install pyado and set up a personal access token.
:::

:::{grid-item-card} Quick start
:link: getting-started/quickstart
:link-type: doc

The five most common operations in under a minute.
:::

:::{grid-item-card} Concepts and authentication
:link: getting-started/concepts
:link-type: doc

The object hierarchy, caching, pagination, and how credentials are resolved.
:::

:::{grid-item-card} Guides
:link: guides/index
:link-type: doc

Task-oriented pages, one per area.
:::

:::{grid-item-card} Reference
:link: reference/quick-reference
:link-type: doc

Signatures: [Quick reference](reference/quick-reference.md), [Object API](reference/oop-api.md), [Raw API](reference/raw-api.md).
:::

:::{grid-item-card} Alternatives
:link: alternatives
:link-type: doc

Compare pyado with the official `azure-devops` package.
:::

:::{grid-item-card} For AI agents
:link: AGENT
:link-type: doc

Agent reference with gotchas, type details and enums.
:::
::::

```{toctree}
---
hidden:
maxdepth: 1
caption: Getting started
---

getting-started/installation
getting-started/quickstart
getting-started/authentication
getting-started/concepts
```

```{toctree}
---
hidden:
maxdepth: 1
caption: Guides
---

guides/index
```

```{toctree}
---
hidden:
maxdepth: 1
caption: Reference
---

reference/quick-reference
reference/oop-api
reference/raw-api
reference/agent-api
alternatives
```

```{toctree}
---
hidden:
maxdepth: 1
caption: For AI agents
---

AGENT
```

```{toctree}
---
hidden:
maxdepth: 1
caption: Project
---

contributing
Code of Conduct <codeofconduct>
License <license>
Releases <https://github.com/fredstober/pyado/releases>
```
