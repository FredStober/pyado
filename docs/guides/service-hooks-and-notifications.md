# Service hooks and notifications

Webhook subscriptions and notification subscriptions.

## Service hooks

Service hooks let ADO notify external systems (web hooks, Azure Service Bus,
Slack, …) when events occur in the organisation.

A subscription connects a publisher event to a consumer action:

```{mermaid}
flowchart LR
    Pub["Publisher<br/>(publisher_id, e.g. tfs)"] -->|"event_type<br/>+ publisher_inputs filter"| Sub["Hook subscription"]
    Sub -->|"consumer_id / consumer_action_id<br/>+ consumer_inputs"| Con["Consumer<br/>(e.g. webHooks httpRequest)"]
    Con --> Ext["External system (URL)"]
```

```python
# List all subscriptions
for sub in org.iter_hook_subscriptions():
    print(sub.id, sub.publisher_id, sub.event_type, sub.consumer_id)
subs = org.list_hook_subscriptions()  # list variant

# Fetch a single subscription
sub = org.get_hook_subscription(subscription_uuid)

# Create a web-hook subscription
from pyado.raw import HookSubscriptionCreateRequest

new_sub = org.create_hook_subscription(
    HookSubscriptionCreateRequest(
        publisher_id="tfs",
        event_type="build.complete",
        resource_version="1.0",
        consumer_id="webHooks",
        consumer_action_id="httpRequest",
        publisher_inputs={"projectId": "<project-id>"},
        consumer_inputs={"url": "https://hooks.example.com/ado"},
    )
)
print(new_sub.id)

# Update a subscription
from pyado.raw import HookSubscriptionUpdateRequest

org.update_hook_subscription(
    new_sub.id,
    HookSubscriptionUpdateRequest(
        id=new_sub.id,
        publisher_id=new_sub.publisher_id,
        event_type=new_sub.event_type,
        resource_version="1.0",
        consumer_id=new_sub.consumer_id,
        consumer_action_id=new_sub.consumer_action_id,
        consumer_inputs={"url": "https://hooks.example.com/ado-v2"},
    ),
)

# Delete a subscription
org.delete_hook_subscription(new_sub.id)

# List available publishers
for publisher in org.iter_hook_publishers():
    print(publisher.id, publisher.name)
```

### Raw API

```python
from pyado.raw import (
    iter_hook_subscriptions,
    list_hook_subscriptions,
    get_hook_subscription,
    post_hook_subscription,
    put_hook_subscription,
    delete_hook_subscription,
    iter_hook_publishers,
    list_hook_publishers,
    HookSubscriptionCreateRequest,
    HookSubscriptionUpdateRequest,
)

for sub in iter_hook_subscriptions(org_api):
    print(sub.id, sub.event_type)
```

## Notification subscriptions

Subscriptions are typed end to end: the filter (`Expression`, `Actor` or
`Artifact`), channel, subscriber and scope are models, not dicts.

```python
from pyado import (
    NotificationChannel,
    NotificationFilter,
    NotificationScope,
    NotificationSubscriptionCreate,
    NotificationSubscriptionUpdate,
)

for sub in org.iter_notification_subscriptions():
    print(sub.id, sub.description, sub.status, sub.filter.type if sub.filter else "")

created = org.create_notification_subscription(
    NotificationSubscriptionCreate(
        description="Builds of my project",
        filter=NotificationFilter(
            type="Expression",
            event_type="ms.vss-build.build-completed-event",
        ),
        channel=NotificationChannel(type="EmailHtml"),
        # Without a scope the subscription is not tied to the project:
        scope=NotificationScope(type="project", id=str(proj.id)),
    )
)
org.update_notification_subscription(
    created.id, NotificationSubscriptionUpdate(description="Updated")
)
org.delete_notification_subscription(created.id)
```

Updates send only the fields you assigned; assigning `None` explicitly clears a
value (JSON `null`).

### Raw API

```python
from pyado.raw import (
    iter_notification_subscriptions,
    get_notification_subscription,
    post_notification_subscription,
    patch_notification_subscription,
    delete_notification_subscription,
)

for sub in iter_notification_subscriptions(org_api):
    print(sub.id, sub.description, sub.status)

new_sub = post_notification_subscription(org_api, create_request)
patch_notification_subscription(org_api, new_sub.id, update_request)
delete_notification_subscription(org_api, new_sub.id)
```

::::{note}
Notification subscriptions are org-scoped. Pass an org-level `ApiCall`
(`https://dev.azure.com/{org}/_apis`) - not a project-level one.
::::
