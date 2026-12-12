# Process templates

Work process templates, work item types, states, fields, rules and behaviors.

A process is an org-level object. An inherited process extends a parent
process (`parent_process_type_id`) and customises its work item types,
states, fields, rules and behaviors; projects use one process:

```{mermaid}
flowchart TD
    Parent["Parent process<br/>(e.g. Agile)"] -->|"parent_process_type_id"| Proc["Inherited process"]
    Proc --> WIT["Work item types"]
    Proc --> Beh["Behaviors<br/>(backlog levels)"]
    WIT --> St["States"]
    WIT --> Fl["Fields"]
    WIT --> Ru["Rules"]
    Proj["Project"] -.->|"template_type_id"| Proc
```

## Process info

`get_process_info` collects composite information about a project's work
process template in one call: process metadata, all work item types (with
states, rules, and fields), portfolio backlog behaviors, and project-level
field definitions.

The process template UUID is available via
`ProjectInfo.capabilities.process_template.template_type_id` (use
`raw.get_project()` or `proj.settings.get_project_info()` to fetch it):

```python
from pyado.raw import (
    ApiCall,
    get_session,
    get_project,
    get_process_info,
    ProcessDetail,
)

# Build org-level and project-level API calls
session = get_session(pat="<your-pat>")
org_api = ApiCall(session=session, url="https://dev.azure.com/<org>/_apis/")
proj_api = ApiCall(session=session, url="https://dev.azure.com/<org>/<project>/_apis/")

# Get the template type ID from the project info
project_info = get_project(org_api, "MyProject")
template_id = project_info.capabilities.process_template.template_type_id

process: ProcessDetail = get_process_info(org_api, proj_api, template_id)

print(process.name, process.customization_type)  # "Agile", "inherited"

for wit in process.work_item_types:
    print(wit.name)
    for state in wit.states:
        print(f"  {state.name}  ({state.state_category})")
    for field in wit.fields:
        print(f"  {field.name}  required={field.is_required}")

for behavior in process.behaviors:
    print(behavior.name, behavior.rank)

for field in process.project_fields:
    print(field.name, field.reference_name, field.field_type)
```

:::{tip}
`proj.settings.get_process_info()` fetches the template type ID from the
project info automatically.
:::

## Process templates

ADO work process templates define the work item types, states, fields, rules,
and behaviors available in a project. The OOP `Process` object exposes full
CRUD for all of these at org scope.

### Listing and fetching processes

```python
# Enumerate all process templates in the organisation
for process in org.iter_processes():
    print(process.id, process.name, process.description)
processes = org.list_processes()  # list variant

# Fetch by UUID
process = org.get_process(process_uuid)
print(process.name)

# Re-fetch after external changes
process.refresh()
```

### Creating and deleting a process

```python
from pyado.raw import ProcessCreateRequest

new_process = org.create_process(
    ProcessCreateRequest(
        name="MyInheritedAgile",
        parent_process_type_id=agile_process_uuid,
        description="Agile + custom fields",
    )
)

new_process.delete()
```

### Work item type mutations

```python
from pyado.raw import ProcessWorkItemTypeCreateRequest, ProcessWorkItemTypeUpdateRequest

# Create a custom work item type
wit = process.create_work_item_type(
    ProcessWorkItemTypeCreateRequest(name="Defect", description="A software defect")
)
print(wit.reference_name)

# Update
process.update_work_item_type(
    wit.reference_name,
    ProcessWorkItemTypeUpdateRequest(description="Updated description"),
)

# Delete
process.delete_work_item_type(wit.reference_name)
```

### State, field, and rule mutations

```python
from pyado.raw import (
    ProcessWorkItemTypeStateCreateRequest,
    ProcessWorkItemTypeFieldAddRequest,
    ProcessWorkItemTypeRuleCreateRequest,
)

# Add a state
state = process.create_work_item_type_state(
    "Custom.Defect",
    ProcessWorkItemTypeStateCreateRequest(name="Triaged", state_category="Proposed"),
)

# Add a field
field = process.add_work_item_type_field(
    "Custom.Defect",
    ProcessWorkItemTypeFieldAddRequest(reference_name="Microsoft.VSTS.Common.Priority"),
)

# Create a rule
rule = process.create_work_item_type_rule(
    "Custom.Defect",
    ProcessWorkItemTypeRuleCreateRequest(name="...", conditions=[...], actions=[...]),
)
```

### Behavior mutations

```python
from pyado.raw import ProcessBehaviorCreateRequest, ProcessBehaviorUpdateRequest

behavior = process.create_behavior(
    ProcessBehaviorCreateRequest(name="MyBacklog", color="0000FF")
)

process.update_behavior(
    behavior.reference_name,
    ProcessBehaviorUpdateRequest(name="MyBacklog", color="FF0000"),
)

process.delete_behavior(behavior.reference_name)
```
