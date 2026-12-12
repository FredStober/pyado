# Installation

Requires Python 3.11 and an Azure DevOps
[personal access token (PAT)](https://learn.microsoft.com/en-us/azure/devops/organizations/accounts/use-personal-access-tokens-to-authenticate).

::::{tab-set}
:::{tab-item} pip
```console
$ pip install pyado
```
:::
:::{tab-item} uv
```console
$ uv add pyado
```
:::
::::

:::{note}
The `azure-identity` package is optional; install it only if you need managed
identity or federated workload authentication:

```console
$ pip install pyado[azure-identity]
```
:::

Continue with the [Quick start](quickstart.md).
