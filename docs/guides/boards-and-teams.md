# Teams, iterations and areas

Teams, sprint iterations, area paths, boards and team settings.

Area paths and iteration paths are two classification trees owned by the
project. A team does not own nodes in these trees; it subscribes to some of
them:

```{mermaid}
flowchart TD
    Proj[Project] --> AT["Area tree<br/>(classification nodes)"]
    Proj --> IT["Iteration tree<br/>(classification nodes)"]
    Proj --> T[Team]
    T -->|"team field values<br/>(default + include_children)"| AT
    T -->|"team iterations<br/>(add_iteration)"| IT
    T --> B["Boards, columns,<br/>swimlanes, card settings"]
    T --> S["Team settings<br/>(backlog iteration, working days, ...)"]
```

## Team

```python
team = proj.boards.get_team("Backend Team")
print(team.id, team.name)
for team in proj.boards.iter_teams():
    print(team.name)
default_team = proj.get_default_team()

# Sprint iterations
for sprint in team.iter_sprint_iterations():
    print(sprint.name, sprint.attributes.start_date)
for sprint in team.iter_sprint_iterations(
    timeframe_filter=SprintIterationTimeframe.CURRENT
):
    print(sprint.name)

# Area path configuration
field_values = team.list_field_values()  # list[TeamFieldValue]
settings = team.get_field_settings()  # TeamFieldSettings (incl. default path)
print(settings.default_value)
team.set_field_settings(settings)  # write it back

# Assign iteration to team (or remove it)
team.add_iteration(iteration_id)
team.remove_iteration(iteration_id)  # also available as raw.delete_team_iteration

# Members
for member in team.iter_members():
    print(member.identity.display_name)
members = team.list_members()  # returns a list

# Team dashboards
for dashboard in team.iter_dashboards():
    print(dashboard.name)
dashboard = team.get_dashboard(dashboard_id)
widgets = dashboard.widgets
```

## Iteration and Area nodes

```python
# Iteration tree
root = proj.boards.get_iteration_node(depth=2)
for child in root.children:
    print(child.name, child.start_date, child.finish_date)

# Create an iteration
new_iter = proj.boards.create_iteration(
    "Sprint 42",
    start_date=date(2025, 1, 1),
    finish_date=date(2025, 1, 14),
)
# Add iteration to a team
new_iter.add_to_team(team)
team.add_iteration(iteration_id)
proj.boards.add_team_iteration("Backend Team", iteration_id)

# Area tree
root = proj.boards.get_area_node(depth=2)
for child in root.children:
    print(child.name)

new_area = proj.boards.create_area("New Area")

# Change dates: only what you pass is sent.  None clears a date (sent as null).
new_iter.update(finish_date=date(2025, 1, 21))
new_iter.update(start_date=None)

# Delete; work items on the node move to ``reclassify_to``
new_iter.delete(reclassify_to=other_iter)
new_area.delete(reclassify_to=other_area)
```

## Raw API

The functions below are the lower-level `pyado.raw` layer, for anything the objects above do not cover.

### Classification nodes (areas and iterations) - raw API

The raw `pyado.raw.boards.work_item` module exposes direct CRUD for
classification nodes (the tree nodes that back area paths and iteration paths).
The OOP layer (`proj.boards.create_area`, `proj.boards.create_iteration`, …)
uses these internally; use the raw functions when you need finer control or
operate outside the OOP layer.

:::{note}
Root nodes cannot be deleted - ADO rejects the request.
:::

```python
from pyado.raw.boards.work_item import (
    ClassificationNodeUrlType,
    ClassificationNodeRequest,
    ClassificationNodePatchRequest,
    ClassificationNodeAttributes,
    get_classification_node,
    post_classification_node,
    patch_classification_node,
    delete_classification_node,
)

AREAS = ClassificationNodeUrlType.AREAS
ITERATIONS = ClassificationNodeUrlType.ITERATIONS

# Read a node by its relative path (empty string = project root)
node = get_classification_node(project_api, "Platform/DevOps", node_type=AREAS, depth=0)
print(node.id, node.name, node.identifier)  # identifier is the GUID

# Create a child node
node = post_classification_node(
    project_api,
    ClassificationNodeRequest(name="Sprint 42"),
    parent_path="Release 2025",
    node_type=ITERATIONS,
)

# Rename or change dates
node = patch_classification_node(
    project_api,
    "Release 2025/Sprint 42",
    ClassificationNodePatchRequest(
        name="Sprint 43",
        attributes=ClassificationNodeAttributes(
            start_date="2025-01-01",
            finish_date="2025-01-14",
        ),
    ),
    node_type=ITERATIONS,
)

# Delete (root nodes cannot be deleted - ADO rejects the request).  A node that
# work items refer to needs reclassify_id: the numeric id of the node that takes
# them over.
delete_classification_node(
    project_api,
    "Release 2025/Sprint 43",
    node_type=ITERATIONS,
    reclassify_id=other_node.id,
)
```

### Boards and team settings - OOP

`Team` wraps typed models for boards and team settings; no dicts involved.

```python
from pyado import BugsBehavior, TeamSettingsPatch, WorkingDay

team = proj.boards.get_team("My Team")

settings = team.get_settings()  # TeamSettings
print(settings.bugs_behavior, settings.working_days)
team.update_settings(
    TeamSettingsPatch(
        bugs_behavior=BugsBehavior.AS_TASKS,
        working_days=[WorkingDay.MONDAY, WorkingDay.TUESDAY],
    )
)

board = team.list_boards()[0]  # BoardInfo(id, name)
columns = team.get_board_columns(board.id)  # list[BoardColumn]
team.set_board_columns(board.id, columns)  # keep each column's id
rows = team.get_board_rows(board.id)  # list[BoardRow]
cards = team.get_card_settings(board.id)  # CardSettings
team.set_card_settings(board.id, cards)
```

A `TeamSettingsPatch` only sends the fields you assigned.  Assigning `None`
explicitly sends JSON `null` (clears the value); a field you never assigned is
not sent.  The same rule applies to `ClassificationNodePatchRequest` and
`NotificationSubscriptionUpdate`.

### Board configuration - raw API

Board columns, swimlanes, and card settings are managed through
`pyado.raw.boards.board`.  All functions take and return typed models.

:::{important}
All functions require a **team-scoped** `ApiCall`
(`…/{project_id}/{team_id}/_apis`).
:::

```python
from pyado.raw import (
    get_boards,
    get_board_columns,
    put_board_columns,
    get_board_rows,
    put_board_rows,
    get_card_settings,
    put_card_settings,
)

# team_api = ApiCall scoped to {org}/{project_id}/{team_id}/_apis

boards = get_boards(team_api)  # list[BoardInfo]
board_id = next(b.id for b in boards if b.name == "Stories")

columns = get_board_columns(team_api, board_id)  # list[BoardColumn]
for col in columns:
    print(col.name, col.column_type, col.item_limit, col.state_mappings)

# Write the full column list back; existing columns keep their id
put_board_columns(team_api, board_id, columns)

rows = get_board_rows(team_api, board_id)  # list[BoardRow]
put_board_rows(team_api, board_id, rows)

settings = get_card_settings(team_api, board_id)  # CardSettings
put_card_settings(team_api, board_id, settings)
```

:::{tip}
`python_ado_board` in the Terraform provider manages all of this as a single
resource.
:::

### Team settings - raw API

Team work settings (backlog iteration, bugs behaviour, working days, backlog
visibility, iteration subscriptions, area assignments) are managed through
`pyado.raw.boards.team_settings`.

:::{important}
All functions require a **team-scoped** `ApiCall`
(`…/{project_id}/{team_id}/_apis`).
:::

```python
from pyado.raw import (
    BugsBehavior,
    TeamFieldSettings,
    TeamFieldValue,
    TeamSettingsPatch,
    WorkingDay,
    get_team_field_settings,
)
from pyado.raw import (
    get_team_settings,
    patch_team_settings,
    patch_team_field_values,
    get_team_iterations,
    post_team_iteration,
    delete_team_iteration,
)

# Read current settings (TeamSettings)
settings = get_team_settings(team_api)
print(settings.bugs_behavior, settings.working_days)

# Update settings (partial patch - only the fields you assign are sent)
patch_team_settings(
    team_api,
    TeamSettingsPatch(
        bugs_behavior=BugsBehavior.AS_TASKS,
        working_days=[WorkingDay.MONDAY, WorkingDay.FRIDAY],
        backlog_visibilities={
            "Microsoft.EpicCategory": True,
            "Microsoft.FeatureCategory": True,
            "Microsoft.RequirementCategory": True,
        },
    ),
)

# Read area path assignments
field_settings = get_team_field_settings(team_api)
print(field_settings.default_value)  # default area path
for entry in field_settings.values:
    print(entry.value, entry.include_children)

# Write area path assignments
patch_team_field_values(
    team_api,
    TeamFieldSettings(
        default_value="MyProject\\Team A",
        values=[TeamFieldValue(value="MyProject\\Team A", include_children=True)],
    ),
)

# Read iteration subscriptions
iterations = get_team_iterations(team_api)
for it in iterations:  # SprintIterationInfo
    print(it.id, it.name, it.attributes.start_date)

# Subscribe/unsubscribe the team to an iteration node
added = post_team_iteration(
    team_api, iteration_id=UUID("<classification-node-guid>")
)  # SprintIterationInfo
delete_team_iteration(team_api, iteration_id=UUID("<classification-node-guid>"))
```
