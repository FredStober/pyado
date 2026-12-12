# Installation

```console
$ pip install pyado
```

or with [uv](https://docs.astral.sh/uv/):

```console
$ uv add pyado
```

Requires Python 3.11 and an Azure DevOps
[personal access token (PAT)](https://learn.microsoft.com/en-us/azure/devops/organizations/accounts/use-personal-access-tokens-to-authenticate).
The `azure-identity` package is optional; install it only if you need managed
identity or federated workload authentication:

```console
$ pip install pyado[azure-identity]
```

Continue with the [Quick start](quickstart.md).
