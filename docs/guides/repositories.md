# Repositories, files and commits

Repositories, refs, branches, tags, single-file edits and multi-file commits.

```mermaid
flowchart LR
    Repo[Repository] --> Refs[Refs]
    Repo --> Commits[Commits]
    Refs --> Branches["Branches: refs/heads/..."]
    Refs --> Tags["Tags: refs/tags/..."]
    Branches --> Commits
    Tags --> Commits
```

Branches and tags are both refs that point at a commit SHA. The OOP layer
accepts short branch names (`"main"`) and normalises them to the full form
(`"refs/heads/main"`) that the ADO ref mutation APIs require; names that
already start with `refs/heads/` are left unchanged.

## Repository

```python
repo = proj.repos.get_repository("myrepo")  # by name
repo = proj.repos.get_repository_by_id(repo_uuid)  # by UUID
print(repo.name, repo.default_branch, repo.web_url)

# List all repos
for repo in proj.repos.iter_repositories():
    print(repo.name)

# File content
text = repo.get_file_by_branch("/config.json", "main")
text = repo.get_file_by_commit("/config.json", "abc123")
raw_bytes = repo.get_file_bytes_by_branch("/image.png", "main")
# All four return None when the file (or branch) does not exist.

# Git refs
for ref in repo.iter_refs(name_filter="heads/release/"):
    print(ref.name, ref.object_id)

# Branch management
repo.create_branch("feature/new-branch", from_commit="abc123")
repo.delete_branch("feature/old-branch", current_commit="def456")

# Single-file commit helpers
repo.commit_file_delete("main", "/old_config.json", "chore: remove old config")
repo.commit_file_rename("main", "/a.json", "/b.json", "refactor: rename config")

# Ahead/behind statistics
stats = repo.get_statistics("feature/my-branch")
print(stats.ahead_count, stats.behind_count)

# Commits
for commit in repo.iter_commits(branch="main", top=10):
    print(commit.id, commit.message)
commit = repo.get_commit("abc123")

# Diff between two commits
for change in repo.iter_commit_diff("abc123", "def456"):
    print(change.change_type, change.item.path)

# Ancestry check - is "abc123" reachable from "def456"?
if repo.is_ancestor("abc123", "def456"):
    print("def456 descends from abc123")

# ACL
acl = repo.list_acl()
```

## Tag

```python
# List tags in a repository
for ref in repo.iter_git_tags():  # yields GitRef
    print(ref.name, ref.object_id)

# List tags as Tag objects (project-level convenience)
for tag in proj.repos.iter_git_tags("myrepo"):
    print(tag.name, tag.full_name, tag.commit_id)
tags = proj.repos.list_git_tags("myrepo")  # list variant

# Create a lightweight tag
repo.create_git_tag("v1.2.3", "abc123")

# Delete a tag
repo.delete_git_tag("v1.2.3", "abc123")  # requires current commit SHA

# Work with Tag objects
tag = next(proj.repos.iter_git_tags("myrepo"))
commit = tag.get_commit()  # resolves annotated tags automatically
info = tag.get_annotated_info()  # None for lightweight tags
tag.delete()  # removes the tag from the repo
```

## Committing files

```python
from pyado import AddFile, EditFile, DeleteFile, RenameFile

# Push a single commit (fetches current HEAD automatically)
result = repo.commit(
    "main",
    "chore: update config",
    [
        EditFile("/config.json", '{"key": "value"}'),
        DeleteFile("/old_config.json"),
        AddFile("/new_file.txt", "hello"),
        RenameFile("/a.json", "/b.json"),
    ],
)
print(result.commits[0].commit_id)

# Advanced: build ref updates and commits manually
ref_update = pyado.raw.make_ref_update("main", current_head_sha)
commit = pyado.GitPushCommit(
    comment="msg", changes=[...]
)  # see "Pushing multiple changes"
result = repo.push_commits([ref_update], [commit])
```

## Raw API

The functions below are the lower-level `pyado.raw` layer, for anything the objects above do not cover.

### Repository

#### Listing repositories

```python
from pyado.raw import iter_repository_details, list_repository_details

for repo in iter_repository_details(api):
    print(repo.id, repo.name, repo.default_branch)
    if repo.parent_repository:
        print(f"  forked from {repo.parent_repository.name}")
repos = list_repository_details(api)  # list variant
```

#### Repository info and file listing

```python
from pyado.raw import (
    get_repository_info,
    iter_repository_items,
    list_repository_items,
    RecursionLevel,
)

# Full repository metadata (size, links, fork info, etc.)
info = get_repository_info(repo_api)
print(info.size, info.web_url)

# List files/folders at the repository root
items = list_repository_items(repo_api)
for item in items:
    print(item.path, item.is_folder)

# Recursive listing scoped to a branch
items = list_repository_items(
    repo_api, branch="main", recursion_level=RecursionLevel.ONE_LEVEL
)
```

#### Reading file content

```python
from pyado.raw import (
    VersionDescriptorType,
    get_repository_api_call,
    get_repository_item_bytes,
)

repo_api = get_repository_api_call(api, repo_id)

# File at a specific commit SHA or branch
content = get_repository_item_bytes(
    repo_api, "/src/config.json", "abc123", VersionDescriptorType.COMMIT
)

# Returns bytes; decode as needed
print(content.decode())
```

#### Commit diff

`iter_commit_diff` paginates automatically and skips folder entries, yielding
only file-level changes.

:::{note}
**How pagination stops.** The ADO diff endpoint does not return a total count.
Instead it sets an `allChangesIncluded` flag in the response when the current
page is the last one.  `iter_commit_diff` inspects this flag after each page
and stops without issuing a redundant empty request.  Each page request passes
a `$skip` offset equal to the total number of entries (including folder entries)
seen so far, because ADO counts folders in the offset even though pyado filters
them out of the results.
:::

```python
from pyado.raw import get_commit_diff_page

# ADO returns one page at a time; iterate until allChangesIncluded is True
skip = 0
while True:
    page = get_commit_diff_page(
        repo_api, base_commit="abc123", target_commit="def456", skip=skip
    )
    for change in page.changes:
        if change.item and not change.item.is_folder:
            print(change.change_type, change.item.path)
    skip += len(page.changes)
    if page.all_changes_included:
        break
```

:::{tip}
**OOP shortcut:** `repo.iter_commit_diff("abc123", "def456")` handles
pagination and folder filtering automatically.
:::

#### Fetching a single commit

```python
from pyado.raw import get_commit_by_id

commit = get_commit_by_id(repo_api, "abc123")
print(commit.commit_id, commit.comment, commit.author.name)
```

#### Last commit touching a file

Useful for cache invalidation or audit trails - find the most recent commit
that modified a specific file via `get_repository_commits`:

```python
from pyado.raw import get_repository_commits, GitCommitSearchCriteria

commits = get_repository_commits(
    repo_api,
    GitCommitSearchCriteria(
        item_path="/config/pipeline.json",
        to_commit_id="def456",
        top=1,
    ),
)
sha = commits[0].commit_id if commits else None
```

#### Refs (branches and tags)

```python
from pyado.raw import GitRefFilter, iter_refs

# All refs
for ref in iter_refs(repo_api):
    print(ref.name, ref.object_id)

# Only branches matching a prefix
for ref in iter_refs(repo_api, GitRefFilter(name_filter="heads/release/")):
    print(ref.name)
```

#### Repository ACL

Access control lists (ACLs) govern which identities can read, write, or
administer a repository. `get_git_acl` reads the raw security namespace
entries; `make_git_acl_token` builds the security token string used to
scope the query.

```python
from pyado.raw import get_git_acl, make_git_acl_token
import uuid

project_id = uuid.UUID("<project-uuid>")
repo_id = uuid.UUID("<repo-uuid>")

# Token for the whole project (all repos)
token = make_git_acl_token(project_id)

# Token scoped to one repository
token = make_git_acl_token(project_id, repo_id)

# Read the ACL (requires an org-level ApiCall - no project segment, no /_apis suffix)
acl = get_git_acl(org_base_api_call, project_id)
acl = get_git_acl(org_base_api_call, project_id, repo_id)
```

#### Branch management

```python
from pyado.raw import GitRefFilter, GitRefUpdate, iter_refs, post_repository_refs

# Create a new branch from an existing commit
post_repository_refs(
    repo_api,
    [
        GitRefUpdate(
            name="refs/heads/feature/new-branch",
            old_object_id="0000000000000000000000000000000000000000",
            new_object_id="abc123",
        )
    ],
)

# Delete a branch (requires the current HEAD SHA for optimistic concurrency)
current_sha = next(
    ref.object_id
    for ref in iter_refs(repo_api, GitRefFilter(name_filter="heads/feature/old-branch"))
)
post_repository_refs(
    repo_api,
    [
        GitRefUpdate(
            name="refs/heads/feature/old-branch",
            old_object_id=current_sha,
            new_object_id="0000000000000000000000000000000000000000",
        )
    ],
)
```

### Git push

pyado lets you push file changes to ADO repositories programmatically in a
single API call - no local git required. This is useful for automation that
generates or modifies files directly in ADO (config updates, generated code,
release notes, …).

#### Building change objects

Four OOP helpers from `pyado` create the change descriptors:

```python
from pyado import AddFile, EditFile, DeleteFile, RenameFile

AddFile("/path/to/new.json", '{"key": "value"}')  # create new file
EditFile("/path/to/existing.py", new_content)  # overwrite existing file
DeleteFile("/path/to/old.txt")  # delete a file
RenameFile("/path/a.json", "/path/b.json")  # rename without changing content
```

These return objects that can be passed to `repo.commit(...)` (OOP layer) or
converted to `GitPushChange` for direct use with `post_push`.

#### `make_ref_update` and `ZERO_SHA`

```mermaid
flowchart LR
    A[Read current HEAD SHA] --> B["make_ref_update(branch, sha)"]
    B --> C[post_push]
    C -->|branch unchanged| D[Push accepted]
    C -->|branch moved| E[Conflict error: re-read HEAD and retry]
```

`make_ref_update` builds the ref-update descriptor for a branch. It needs the
current HEAD SHA because ADO uses *optimistic concurrency* for all ref
mutations: you tell ADO what SHA you expect the branch to be at right now, and
ADO rejects the push if the branch has moved since you read that SHA.  This
means two concurrent pushes to the same branch cannot silently overwrite each
other - one will succeed and the other will receive a conflict error and must
re-read the new HEAD before retrying.

```python
from pyado.raw import GitRefFilter, iter_refs, make_ref_update

current_sha = next(
    ref.object_id for ref in iter_refs(repo_api, GitRefFilter(name_filter="heads/main"))
)
ref_update = make_ref_update("main", current_sha)
```

:::{note}
When pushing to a branch that does not yet exist, use `ZERO_SHA` as the
old commit.  `ZERO_SHA` (`"000...0"`) is git's conventional null SHA meaning
"this ref does not exist yet" - ADO creates the branch only if it is absent,
and rejects the push if it already exists.
:::


```python
from pyado.raw import ZERO_SHA, make_ref_update

ref_update = make_ref_update("feature/new-branch", ZERO_SHA)
```

#### Pushing multiple changes

The raw `post_push` function accepts a `GitPushRequest` model directly:

```python
from pyado.raw import (
    get_repository_api_call,
    GitRefFilter,
    iter_refs,
    make_ref_update,
    post_push,
    GitPushRequest,
    GitPushCommit,
    GitPushChange,
    GitPushNewContent,
    GitPushContentType,
)

repo_api = get_repository_api_call(api, repo_id)
current_sha = next(
    ref.object_id for ref in iter_refs(repo_api, GitRefFilter(name_filter="heads/main"))
)

result = post_push(
    repo_api,
    GitPushRequest(
        ref_updates=[make_ref_update("main", current_sha)],
        commits=[
            GitPushCommit(
                comment="chore: update generated config",
                changes=[
                    GitPushChange(
                        change_type="add",
                        item={"path": "/config/new.json"},
                        new_content=GitPushNewContent(
                            content='{"created": true}',
                            content_type=GitPushContentType.raw_text,
                        ),
                    ),
                    GitPushChange(
                        change_type="edit",
                        item={"path": "/config/settings.json"},
                        new_content=GitPushNewContent(
                            content='{"key": "value"}',
                            content_type=GitPushContentType.raw_text,
                        ),
                    ),
                    GitPushChange(
                        change_type="delete",
                        item={"path": "/config/old.json"},
                    ),
                ],
            )
        ],
    ),
)
print(result.push_id, result.commits[0].commit_id)
```

:::{tip}
**OOP shortcut:** `repo.commit("main", "chore: update", [EditFile(...), DeleteFile(...)])` handles
fetching the current HEAD SHA and building the `GitPushRequest` automatically.
:::

### Annotated git tags

```python
from pyado.raw import (
    get_repository_api_call,
    post_annotated_tag,
    get_annotated_tag,
    iter_tags,
    delete_git_tag,
    AnnotatedTagRequest,
    TagName,
)

repo_api = get_repository_api_call(api, repo_id)

# Create an annotated tag
tag = post_annotated_tag(
    repo_api,
    AnnotatedTagRequest(
        name="v1.2.3",
        tagged_object={"objectId": "abc123", "objectType": "commit"},
        message="Release 1.2.3",
    ),
)
print(tag.name, tag.object_id)

# Fetch an existing annotated tag
tag = get_annotated_tag(repo_api, tag_object_id)

# List all tags in the repository
for tag_ref in iter_tags(repo_api):
    print(tag_ref.name, tag_ref.object_id)

# Delete a tag: pass the object id the ref currently points at.  For an
# annotated tag the REST API also creates a refs/tags/ ref, whose object is the
# tag object, not the commit.
delete_git_tag(repo_api, "v1.2.3", tag_ref.object_id)
```
