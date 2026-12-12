# Pipelines and YAML runs

Pipeline definitions and YAML pipeline runs.

## Pipeline

```python
# Create a YAML pipeline from a file in a repository.  The queue defaults to
# the project's first agent queue (proj.pipelines.iter_agent_queues()).
pipeline = proj.pipelines.create_pipeline(
    "my-pipeline",
    repository=repo,
    yaml_path="/ci/pipeline.yml",
    branch="main",
    report_build_status=True,
)

# Compile the YAML without running it: returns the final YAML with templates
# expanded (a template error raises AzureDevOpsBadRequestError).
final_yaml = pipeline.preview(branch="feature/x", template_parameters={"env": "dev"})

# Delete the definition (False if it was already gone); see the warning below.
pipeline.delete()

pipeline = proj.pipelines.get_pipeline("deploy-prod")  # by name
pipeline = proj.pipelines.get_pipeline_by_id(99)  # by numeric ID
print(pipeline.id, pipeline.name)

# List
for pipeline in proj.pipelines.iter_pipelines():
    print(pipeline.id, pipeline.name)

# Runs
run = pipeline.start_run(
    template_parameters={"env": "staging", "run_smoke_tests": "true"},
    stages_to_skip=["deploy-prod"],
)
run = pipeline.get_run(run_id=1)
for run in pipeline.iter_runs():
    print(run.id, run.state, run.result)
latest = pipeline.get_latest_run()

# Resource permissions
pipeline.authorize_resource(
    PipelineResourceType.VARIABLE_GROUP,
    resource_id="42",
)

# Approvals (project-level)
for approval in proj.pipelines.iter_approvals():
    print(approval.id, approval.status)
proj.pipelines.approve(approval.id, comment="LGTM")
proj.pipelines.reject(approval.id, comment="Not ready")

# Task groups
for tg in proj.pipelines.iter_task_groups():
    print(tg.id, tg.name)
tg = proj.pipelines.get_task_group("my-deploy-steps")
tg = proj.pipelines.get_task_group_by_id(task_group_uuid)
```

:::{warning}
Never delete a definition under a running build: the build then stays
"cancelling" for 16-85 minutes.  Cancel it and wait for "completed" first.
:::

## Raw API

The functions below are the lower-level `pyado.raw` layer, for anything the objects above do not cover.

### Pipeline runs (YAML pipelines)

The `/pipelines` API covers YAML pipelines and their runs as a separate
resource from the older Builds API. Use this when triggering YAML pipelines
or querying run results by pipeline folder and name.

```python
from pyado.raw import (
    iter_pipelines,
    get_pipeline,
    iter_pipeline_runs,
    get_pipeline_run,
    post_pipeline_run,
    PipelineRunRequest,
)

# List all YAML pipelines
for pipeline in iter_pipelines(api):
    print(pipeline.id, pipeline.folder, pipeline.name)

# Fetch a single pipeline's metadata
pipeline = get_pipeline(api, pipeline_id=42)

# List runs (most recent first)
for run in iter_pipeline_runs(api, pipeline_id=42):
    print(run.id, run.state, run.result)

# Fetch a specific run
run = get_pipeline_run(api, pipeline_id=42, run_id=1)

# Trigger a new run with template parameters
run = post_pipeline_run(
    api,
    pipeline_id=42,
    request=PipelineRunRequest(
        template_parameters={"env": "staging", "run_smoke_tests": "true"},
    ),
)
print(f"Run {run.id} started - state: {run.state}")
```
