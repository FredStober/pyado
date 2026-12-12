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
`pyado`) models every resource as a Python object and is the recommended entry
point. The **raw layer** (`pyado.raw`) is one typed function per endpoint, for
anything the objects do not wrap.

## Where to go next

| | |
|---|---|
| New to pyado | [Installation](getting-started/installation.md), then the [Quick start](getting-started/quickstart.md) |
| Understand the model | [Concepts](getting-started/concepts.md) and [Authentication](getting-started/authentication.md) |
| Do a specific task | [Guides](guides/index.md) |
| Look up a signature | [Quick reference](reference/quick-reference.md), [Object API](reference/oop-api.md), [Raw API](reference/raw-api.md) |
| Compare with `azure-devops` | [Alternatives](alternatives.md) |
| Use pyado from an AI agent | [Agent reference](AGENT.md) |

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
