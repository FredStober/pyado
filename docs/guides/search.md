# Search

Code, work item, wiki and package search.

## Search

```python
from pyado.raw import CodeSearchRequest, SearchRequest

# Project-scoped code search
for result in proj.search.search_code(CodeSearchRequest(search_text="ApiCall", top=20)):
    print(result.file_name, result.path, result.repository.name)

# Project-scoped work item search
for result in proj.search.search_work_items(
    SearchRequest(search_text="memory leak", top=10)
):
    print(result.fields.get("System.Id"), result.fields.get("System.Title"))

# Wiki and package search work the same way
for result in proj.search.search_wiki(SearchRequest(search_text="architecture", top=5)):
    print(result.file_name, result.path)
```

## Raw API

The functions below are the lower-level `pyado.raw` layer, for anything the objects above do not cover.

### Search

:::{note}
The ADO Search API uses a separate hostname (`almsearch.dev.azure.com`). Use
`get_search_api_call` to build the scoped call.
:::


```python
from pyado.raw import (
    get_search_api_call,
    post_code_search,
    post_work_item_search,
    post_wiki_search,
    post_package_search,
    CodeSearchRequest,
    SearchRequest,
)

search_api = get_search_api_call(api)  # api is an org-level ApiCall

# Full-text code search
for result in post_code_search(
    search_api,
    CodeSearchRequest(search_text="ApiCall", top=25),
):
    print(result.file_name, result.path, result.repository.name)

# Work item search
for result in post_work_item_search(
    search_api,
    SearchRequest(search_text="memory leak", top=10),
):
    print(result.fields.get("System.Id"), result.fields.get("System.Title"))

# Wiki page search
for result in post_wiki_search(
    search_api,
    SearchRequest(search_text="architecture", top=5),
):
    print(result.file_name, result.path)

# Package search (Azure Artifacts)
for result in post_package_search(
    search_api,
    SearchRequest(search_text="pyado", top=5),
):
    print(result.name, result.feed_name)
```
