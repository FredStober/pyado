# Environments, agents and queues

Environments and approvals, agent pools, agent queues and self-hosted agents.

## Environments

```python
# Pipeline environments
for env in proj.pipelines.iter_environments():
    print(env.id, env.name, env.description)

env = proj.pipelines.get_environment("production")

# Create and delete an environment.  A pipeline must be authorised for it
# (else its deployment job waits at Checkpoint.Authorization):
env = proj.pipelines.create_environment("staging", description="Staging slot")
pipeline.authorize_resource(PipelineResourceType.ENVIRONMENT, str(env.id))
env.delete()

# Approval gate checks
for check in env.iter_checks():
    print(check.type.name, check.settings)

# Deployment history
for record in env.iter_deployments(top=10):
    print(record.id, record.result)
```

> **Measured 2026-11-27 (Environments tab):** deployment records cannot be
> written.  `POST` and `PUT` on `environments/{id}/environmentdeploymentrecords`
> answer "does not support http method".  Only a `deployment:` job fills the
> list: a new record appears with the build as `owner`, the stage and job name
> and the times, and the run finishes it.  An environment itself can be created
> with `POST distributedtask/environments` (`{"name": ..., "description": ...}`,
> pyado has no wrapper).  A pipeline must be authorised for the environment
> (`patch_pipeline_permission` with `PipelineResourceType.ENVIRONMENT`) or the
> deployment job waits at "Checkpoint.Authorization" (`inProgress`) until it is.

## Agent queues (project-scoped)

```python
# Agent queues are the project-facing view of org-level agent pools
for queue in proj.pipelines.iter_agent_queues():
    print(queue.id, queue.name, queue.pool_id)
queues = proj.pipelines.list_agent_queues()  # list variant

queue = proj.pipelines.get_agent_queue("Default")  # by name
queue = proj.pipelines.get_agent_queue_by_id(42)  # by numeric ID
```

## Raw API

The functions below are the lower-level `pyado.raw` layer, for anything the objects above do not cover.

### Environments

Pipeline environments are named deployment targets that support approval gates
and deployment history.

```python
from pyado.raw import (
    iter_environments,
    get_environment,
    get_environment_api_call,
    post_environment,
    delete_environment,
    EnvironmentRequest,
    iter_environment_checks,
    iter_environment_deployments,
    EnvironmentId,
)

# List all environments in the project
for env in iter_environments(api):
    print(env.id, env.name, env.description)

# Create / delete (authorise pipelines with patch_pipeline_permission and
# PipelineResourceType.ENVIRONMENT, or deployment jobs wait at
# Checkpoint.Authorization)
created = post_environment(api, EnvironmentRequest(name="staging"))
delete_environment(api, created.id)

# Fetch a single environment
env = get_environment(api, env_id)
env_api = get_environment_api_call(api, env_id)

# Approval gate check configurations
for check in iter_environment_checks(api, env_id):
    print(check.type.name)

# Deployment records
for record in iter_environment_deployments(env_api, top=10):
    print(record.id, record.result)
```

### Agents and queues

#### Agent pools (org-scoped)

Agent pools are org-level resources. Both Microsoft-hosted and self-hosted
pools are returned:

```python
from pyado.raw import (
    iter_agent_pools,
    list_agent_pools,
    get_agent_pool,
    get_agent_pool_api_call,
    iter_agents,
    list_agents,
)

for pool in iter_agent_pools(org_api):
    print(pool.id, pool.name, pool.is_hosted)
pools = list_agent_pools(org_api)  # list variant

pool = get_agent_pool(org_api, pool_id)
pool_api = get_agent_pool_api_call(org_api, pool_id)

for agent in iter_agents(pool_api):
    print(agent.id, agent.name, agent.status)
agents = list_agents(pool_api)  # list variant
```

#### Agent queues (project-scoped)

```python
from pyado.raw import iter_agent_queues, list_agent_queues, get_agent_queue

for queue in iter_agent_queues(api):
    print(queue.id, queue.name)
queues = list_agent_queues(api)  # list variant

queue = get_agent_queue(api, queue_id)
```

#### Writing a self-hosted agent

pyado covers the **agent protocol** (registration, authentication, the message
long-poll, job lock and result) but not task execution: running the steps and
reporting their progress is up to your code.  Progress goes through
`TimelineSession` or the plan/timeline/log calls in `pyado.raw`.

The protocol is undocumented; it follows the open-source
`microsoft/azure-pipelines-agent` and has only been exercised against mocks.
Verify against a throw-away pool before relying on it.

```python
from pathlib import Path

from pyado import AgentSession, JobRequestResult
from pyado.raw import generate_agent_keypair, private_key_from_pem, private_key_to_pem

pool = org.get_agent_pool("my-self-hosted-pool")

# One-time: register with a PAT that may manage the pool, keep the key.
key = generate_agent_keypair()
registration = pool.register_agent("my-agent", key, labels=["gpu"])
Path("agent.pem").write_text(private_key_to_pem(key))
# registration.id, registration.authorization.client_id: store them as well.

# Every start: authenticate as the agent (not with the PAT) and poll.
with AgentSession.open(pool, registration, key) as session:
    for job in session.iter_jobs():  # blocks; empty long-polls are skipped
        plan = job.message.plan  # plan / timeline ids for progress reporting
        try:
            run_steps(job.message)  # your code; call job.renew() every few minutes
            job.finish(JobRequestResult.SUCCEEDED)
        except Exception:
            job.finish(JobRequestResult.FAILED)
            raise

pool.delete_agent(registration.id)  # unregister
```

`job.message` exposes the typed key fields; everything else the server sends
(`steps`, `variables`, `resources`, ...) is in `job.message.model_extra`.
Other message types (for example cancellation) are available through
`session.iter_messages()`.  `cryptography` is a required dependency.
