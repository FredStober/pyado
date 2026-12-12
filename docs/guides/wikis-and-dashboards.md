# Wikis and dashboards

Wikis, wiki pages and dashboards.

## Wikis

```python
from pyado.raw import iter_wikis, get_wiki_pages, WikiId

for wiki in iter_wikis(api):
    print(wiki.id, wiki.name, wiki.type)

pages = get_wiki_pages(api, wiki_id, recursion_level=3)
for page in pages:
    print(page.path, page.is_parent_page)
    for sub_page in page.sub_pages or []:
        print(f"  {sub_page.path}")
```

:::{important}
Updating an existing page needs its current version, which ADO returns in the
`ETag` response header. `get_wiki_page` exposes it as `WikiPageDetail.version`.
:::


```python
from pyado.raw import get_wiki_page, put_wiki_page

page = get_wiki_page(api, wiki_id, "/Overview")
put_wiki_page(api, wiki_id, "/Overview", "# New", version=page.version)
```

## Dashboards

:::{note}
Dashboards are team-scoped. Pass a team-level `ApiCall` (derived from the
team's API endpoint) to the dashboard functions.
:::


```python
from pyado.raw import (
    iter_dashboards,
    get_dashboard,
    get_dashboard_api_call,
)

# team_api is a team-level ApiCall
for dashboard in iter_dashboards(team_api):
    print(dashboard.id, dashboard.name)
    for widget in dashboard.widgets or []:
        print(f"  {widget.name}  {widget.widget_type_id}")

dashboard_api = get_dashboard_api_call(team_api, dashboard_id)
dashboard = get_dashboard(dashboard_api)
```
