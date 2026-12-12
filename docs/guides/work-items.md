# Work items

Fetch, query (WIQL), create, update, tag, comment on, link and attach files to work items.

Every mutation is sent to ADO as a JSON Patch document. The OOP `WorkItem`
builds the patch from plain arguments, and the raw layer takes the operations
directly:

```{mermaid}
flowchart LR
    A["wi.update(fields)<br/>wi.add_link(...)<br/>wi.add_tag(...)"] -->|builds| B["JsonPatchAdd /<br/>JsonPatchRemove list"]
    C["raw: patch_work_item(wi_api, ops)"] --> B
    B -->|"PATCH (JSON Patch)"| D[Azure DevOps]
    D --> E[Updated WorkItem]
```

## WorkItem

```python
wi = proj.boards.get_work_item(153)

# Properties (no API call after construction)
print(wi.id, wi.title, wi.state, wi.type)
print(wi.area_path, wi.iteration_path, wi.assigned_to)
print(wi.get_field("Microsoft.VSTS.Common.Priority"))

# Iterate by WIQL
for wi in proj.boards.iter_work_items(
    "SELECT [System.Id] FROM WorkItems WHERE [System.State] = 'Active'"
):
    print(wi.title)

# Batch fetch (efficient when you have IDs already)
items = proj.boards.list_work_items_by_ids([123, 456, 789])

# Create
wi = proj.boards.create_work_item(
    "Task",
    fields={
        "System.Title": "Investigate memory leak",
        "System.AssignedTo": "jane@example.com",
    },
)

# Update
wi.update({"System.State": "Resolved"})
wi.update(
    {"System.Description": "## Fix\nSee PR #42."},
    multiline_fields_format={"System.Description": "markdown"},
)
wi.refresh()

# Tags
wi.add_tag("reviewed")
wi.remove_tag("needs-work")
tags = wi.list_tags()

# Comments
comment = wi.add_comment("Confirmed in staging.", comment_format="markdown")
wi.update_comment(comment.id, "Confirmed - closing.")
wi.remove_comment(comment.id)
for comment in wi.iter_comments():
    print(comment.created_by.display_name, comment.text)

# Attachments
ref = wi.add_attachment("report.html", open("report.html", "rb").read())
print(ref.url)

# Links between work items
parent = wi.get_parent()
for child in wi.iter_children():
    print(child.title)
wi.add_link(other_wi, WorkItemRelationType.CHILD)
for rel in wi.iter_relations():
    print(rel.rel, rel.url)
wi.remove_link(rel)  # remove by matching rel + url

# Artifact links
wi.link_pull_request(pr)
wi.link_build(build)
wi.link_commit(repo, "abc123")

# Move to a different iteration or area
wi.move(iteration_path="MyProject\\Sprint 42")
wi.move(area_path="MyProject\\Team A")
wi.move(iteration_path="MyProject\\Sprint 42", area_path="MyProject\\Team A")

# Delete (soft - restorable from Recycle Bin for 30 days)
wi.delete()

# Destroy permanently (skips the Recycle Bin; cannot be undone)
wi.delete(destroy=True)
```

### Relation types

`WorkItemRelationType` names the relation strings used by `add_link` and
returned by `iter_relations`. Hierarchy and dependency links come in forward
and reverse pairs; adding one side makes ADO show the opposite side on the
other work item.

| Member | Relation string | Meaning |
|---|---|---|
| `PARENT` / `CHILD` | `System.LinkTypes.Hierarchy-Reverse` / `-Forward` | Hierarchy |
| `PREDECESSOR` / `SUCCESSOR` | `System.LinkTypes.Dependency-Reverse` / `-Forward` | Dependency |
| `DUPLICATE_OF` / `DUPLICATE` | `System.LinkTypes.Duplicate-Reverse` / `-Forward` | Duplicates |
| `RELATED` | `System.LinkTypes.Related` | Symmetric link |
| `TESTS` / `TESTED_BY` | `Microsoft.VSTS.Common.TestedBy-Reverse` / `-Forward` | Test links |
| `ARTIFACT_LINK` | `ArtifactLink` | `vstfs://` URL for pull requests, builds, commits |
| `ATTACHED_FILE` | `AttachedFile` | Uploaded attachment |
| `HYPERLINK` | `Hyperlink` | External URL |

```{mermaid}
flowchart TD
    P["Parent work item"] -->|"CHILD (Hierarchy-Forward)"| C["Child work item"]
    C -->|"PARENT (Hierarchy-Reverse)"| P
    C -.->|"RELATED"| S["Sibling work item"]
    C -->|"ARTIFACT_LINK"| A["PR / build / commit"]
    C -->|"ATTACHED_FILE"| F["Attachment"]
```

## WIT query folders

```python
tree = proj.boards.get_query_tree(depth=2)
folder = proj.boards.get_query_folder(folder_id="<uuid>", depth=1)
```

## Work item types

```python
# All work item types in the project process
for wit in proj.boards.iter_work_item_types():
    print(wit.name, wit.reference_name, wit.color)
    for state in wit.iter_states():
        print(f"  state: {state.name}  ({state.state_category})")
    for field in wit.iter_fields():
        print(f"  field: {field.name}  ({field.field_type})")

wit = proj.boards.get_work_item_type("Task")

# Work item type categories (e.g. "Microsoft.RequirementCategory")
for cat in proj.boards.iter_work_item_type_categories():
    print(cat.name, [t.name for t in cat.work_item_types])
```

## Raw API

The functions below are the lower-level `pyado.raw` layer, for anything the objects above do not cover.

### Work items

#### Fetching work items

`post_work_items_batch` fetches full work item data in one request (up to 200
IDs per call, the ADO API limit):

```python
from pyado.raw import (
    WorkItemBatchRequest,
    get_work_item_api_call,
    get_work_item,
    post_work_items_batch,
)

items = post_work_items_batch(api, WorkItemBatchRequest(ids=[123, 456, 789]))
for item in items:
    print(item.id, item.fields["System.Title"], item.fields.get("System.State"))
```

To fetch a single item and include its relations (parent links, attached files, …):

```python
from pyado.raw import WorkItemExpand

wi_api = get_work_item_api_call(api, 123)
item = get_work_item(wi_api, expand=WorkItemExpand.RELATIONS)

for relation in item.relations or []:
    print(relation.rel, relation.url)
```

To limit which fields come back (useful for large batches where you only need
a few columns):

```python
items = post_work_items_batch(
    api, WorkItemBatchRequest(ids=ids, fields=["System.Id", "System.Title"])
)
for item in items:
    print(item.id, item.fields["System.Title"])
```

#### Querying with WIQL

WIQL (Work Item Query Language) is ADO's SQL-like query language. Use
`post_wiql` to run a query and get back a list of `WorkItemRef` objects. The
refs only contain IDs; pass them to `post_work_items_batch` to get full data:

```python
from pyado.raw import WorkItemBatchRequest, post_wiql, post_work_items_batch

refs = post_wiql(
    api,
    "SELECT [System.Id] FROM WorkItems "
    "WHERE [System.TeamProject] = @project "
    "  AND [System.State] = 'Active' "
    "ORDER BY [System.CreatedDate] DESC",
)
ids = [ref.id for ref in refs]
for item in post_work_items_batch(api, WorkItemBatchRequest(ids=ids)):
    print(item.id, item.fields["System.Title"])
```

#### Creating work items

`post_work_item` takes the work item type and a list of JSON Patch
operations (`JsonPatchAdd`). Every ADO field reference name is a
`/fields/<name>` path. Relations (parent links, artifact links, …) can be added
at creation time with a `/relations/-` operation:

```python
from pyado.raw import JsonPatchAdd, WorkItemRelation, post_work_item

parent_link = WorkItemRelation(
    rel="System.LinkTypes.Hierarchy-Reverse",  # parent link
    url="https://dev.azure.com/org/project/_workitems/edit/100",
)
task = post_work_item(
    api,
    "Task",
    [
        JsonPatchAdd(path="/fields/System.Title", value="Investigate memory leak"),
        JsonPatchAdd(
            path="/fields/System.Description",
            value="Heap grows unbounded under load.",
        ),
        JsonPatchAdd(path="/fields/System.AreaPath", value="MyProject\\Backend"),
        JsonPatchAdd(path="/fields/System.AssignedTo", value="jane@example.com"),
        JsonPatchAdd(
            path="/relations/-",
            value=parent_link.model_dump(mode="json", exclude_defaults=True),
        ),
    ],
)
print(f"Created #{task.id}")
```

#### Updating work items

`patch_work_item` takes a list of JSON Patch operations. Add a
`/multilineFieldsFormat/<field>` operation to tell ADO to render a text field as
markdown.

:::{note}
**Why the unusual API shape?** ADO's Work Item Tracking API uses [JSON Patch]
(RFC 6902) for all mutations - not a regular JSON body.  Every field value and
every relation is expressed as an `{"op": "add", "path": "/fields/…", "value": …}`
operation.  The raw layer takes the operations as `JsonPatchAdd` / `JsonPatchRemove`
models; the OOP layer (`WorkItem.update`) builds them from a plain `fields`
dict.  Operations of the form `/multilineFieldsFormat/<field>` tell ADO which
format to use when rendering multiline text in the UI.
:::

[JSON Patch]: https://jsonpatch.com/

```python
from pyado.raw import JsonPatchAdd, get_work_item_api_call, patch_work_item

wi_api = get_work_item_api_call(api, 123)

patch_work_item(
    wi_api,
    [
        JsonPatchAdd(path="/fields/System.State", value="Resolved"),
        JsonPatchAdd(
            path="/fields/System.Description",
            value="## Fix\nReverted the offending commit.",
        ),
        JsonPatchAdd(
            path="/multilineFieldsFormat/System.Description", value="markdown"
        ),
    ],
)
```

#### Tags

Tags on a work item are stored internally as a semicolon-and-space-separated
string in the `System.Tags` field (e.g. `"bug; hotfix; reviewed"`). Read the
current tags from `item.fields["System.Tags"]` and write them back with
`patch_work_item`:

```python
from pyado.raw import (
    JsonPatchAdd,
    get_work_item,
    get_work_item_api_call,
    patch_work_item,
)

wi_api = get_work_item_api_call(api, 123)

# Read
item = get_work_item(wi_api)
current_tags = [
    t.strip() for t in (item.fields.get("System.Tags") or "").split(";") if t.strip()
]

# Add a tag (case-insensitive dedup)
if "reviewed" not in [t.lower() for t in current_tags]:
    current_tags.append("reviewed")
patch_work_item(
    wi_api,
    [JsonPatchAdd(path="/fields/System.Tags", value="; ".join(current_tags))],
)
```

:::{tip}
`wi.add_tag("reviewed")` and `wi.remove_tag("hotfix")` on a `WorkItem` object
do this automatically.
:::

#### Comments

Comments support plain text and markdown:

```python
from pyado.raw import (
    get_work_item_api_call,
    iter_work_item_comments,
    post_work_item_comment,
)

wi_api = get_work_item_api_call(api, 123)

# Read all comments
for comment in iter_work_item_comments(wi_api):
    print(comment.created_by.display_name, comment.text)

# Post a new comment
post_work_item_comment(
    wi_api,
    "Confirmed in staging. Closing.",
    comment_format="markdown",
)
```

#### Mailing work items

`ProjectBoards.send_mail` mails a table of work items through the ADO work
item mail service (the same service as *Email query* in the web UI):

```python
proj.boards.send_mail(
    "Sprint review items",
    "Please have a look before Friday.\nhttps://example.com/agenda",
    [user_identity_id],  # identity IDs (UUID) of the recipients
    work_item_ids=[123, 456],
    fields=["System.State", "System.AssignedTo"],  # ID and Title come first
    cc=[another_identity_id],
)

# Or select the work items with a WIQL query
proj.boards.send_mail(
    "Open bugs",
    "Weekly list.",
    [user_identity_id],
    wiql="SELECT [System.Id] FROM workitems WHERE [System.State] = 'Active'",
)
```

Behaviour of Azure DevOps Services (the service is barely documented, and the
REST reference omits some of this):

The sender and template
: The sender is the authenticated user, and the mail uses a fixed ADO template
  ("... sent you a work item with a note") followed by a table of the selected
  work items.  It is not a free-form mailer.

Recipients
: Recipients must be ADO identities.

Selection
: At least one of `work_item_ids` or `wiql` is required.  Selecting by WIQL
  changes the mail text to "shared a work item query".

Columns
: `fields` sets the table columns.  HTML fields such as `System.Description`
  are flattened to text and can make the mail very long, so avoid them.

:::{warning}
Plaintext `email_addresses` and `unresolved_entity_ids` are accepted by the
request model but ADO answers them with HTTP 500 (`TF400969` / `TF400898`).
Use identity IDs.
:::

:::{important}
The note is **plain text**: newlines are kept and URLs are auto-linked, but
HTML tags and markdown are shown literally.  (The REST reference calls the
body "HTML"; that is wrong.)
:::

The raw layer exposes the full request as `pyado.raw.WorkItemMailRequest`
(with `EmailRecipients`) for `post_send_mail`.

#### Attaching files

Attachment is a two-step operation. First, upload the file bytes to ADO's
attachment store (returns a permanent URL). Then add an `AttachedFile` relation
to the work item via a patch.

```{mermaid}
sequenceDiagram
    participant C as Caller
    participant S as ADO attachment store
    participant W as Work item
    C->>S: post_work_item_attachment_upload(filename, bytes)
    S-->>C: WorkItemAttachmentRef (permanent url)
    C->>W: patch_work_item(add /relations/- AttachedFile url)
    W-->>C: updated work item
```

:::{warning}
**Partial failure.** If the second step fails after the file has already been
uploaded, the file exists in the attachment store but is not linked to any work
item.  Retrying the call uploads a second copy - ADO does not de-duplicate by
content.  The orphaned upload does no harm; it is simply inaccessible.
:::

```python
import pathlib
from pyado.raw import (
    get_work_item_api_call,
    post_work_item_attachment_upload,
    patch_work_item,
    JsonPatchAdd,
    WorkItemRelation,
)

wi_api = get_work_item_api_call(api, 123)
report = pathlib.Path("report.html").read_bytes()

# Step 1 - upload
ref = post_work_item_attachment_upload(api, filename="report.html", content=report)
print(ref.url)  # permanent download URL

# Step 2 - link to the work item
attachment = WorkItemRelation(
    rel="AttachedFile", url=ref.url, attributes={"comment": "Test report"}
)
patch_work_item(
    wi_api,
    [
        JsonPatchAdd(
            path="/relations/-",
            value=attachment.model_dump(mode="json", exclude_defaults=True),
        )
    ],
)
```

::::{tip}
`wi.add_attachment("report.html", content)` does both steps in one call.
::::

#### Linking a pull request to a work item

ADO's artifact URL format for a pull request is
`vstfs:///Git/PullRequestId/{project_id}%2F{repo_id}%2F{pr_id}`.
Add an `ArtifactLink` relation via `patch_work_item`:

```python
from pyado.raw import (
    JsonPatchAdd,
    WorkItemRelation,
    get_work_item_api_call,
    patch_work_item,
)

artifact_url = f"vstfs:///Git/PullRequestId/{project_id}%2F{repo_id}%2F{pr_id}"
wi_api = get_work_item_api_call(api, work_item_id)
link = WorkItemRelation(
    rel="ArtifactLink",
    url=artifact_url,
    attributes={"comment": "PR that fixes this"},
)
patch_work_item(
    wi_api,
    [
        JsonPatchAdd(
            path="/relations/-",
            value=link.model_dump(mode="json", exclude_defaults=True),
        )
    ],
)
```

:::{tip}
`wi.link_pull_request(pr)` constructs the artifact URL and patches the
relation automatically.
:::

**Linking a build** (`wi.link_build(build)`, relation
`vstfs:///Build/Build/{id}`, name `Build`).

:::{note}
The link is stored on the work item (`rel` `ArtifactLink`) and the build's own
`build/builds/{id}/workitems` endpoint (`build.iter_work_item_ids()`) lists the
work item right away, although the build has no commit that mentions it.  So the
REST view of "related work items" of a build does include ArtifactLinks.
:::

#### Sprint iterations

```python
from pyado.raw import iter_sprint_iterations

# All sprints for the default team
for sprint in iter_sprint_iterations(api):
    print(sprint.name, sprint.attributes.start_date, sprint.attributes.finish_date)

# Only the current sprint
for sprint in iter_sprint_iterations(api, timeframe_filter="current"):
    print(sprint.name)
```
