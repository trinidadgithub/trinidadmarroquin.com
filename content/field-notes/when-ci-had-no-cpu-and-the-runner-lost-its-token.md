+++
title = 'When CI Had No CPU and the Runner Lost Its Token'
date = 2026-12-02T00:00:00-06:00
draft = false
description = 'A GitLab Runner incident with two independent blockers: CPU requests prevented job pods from scheduling, then an expired service-account token stopped the runner from using the Kubernetes API.'
tags = ['gitlab', 'kubernetes', 'rke2', 'cicd', 'scheduling', 'capacity', 'incident-response']
categories = ['field-notes']
+++

On November 5, 2026, an operator reported that CI jobs on a shared GitLab Runner had stopped starting. The runner still appeared online, but job pods were waiting in the engineering RKE2 cluster. The scheduler had an unambiguous complaint:

```text
0/13 nodes are available: 10 Insufficient cpu,
3 node(s) had untolerated taint(s)
```

That was a real capacity problem. It was not the only problem. By the time I investigated, the original runner pod was also getting `Unauthorized` from the Kubernetes API because its mounted service-account token had expired. The two failures overlapped later, but they did not start at the same time and did not have the same remedy.

## The Scheduler Was Counting Requests

The first relevant `Insufficient cpu` event was recorded at approximately 18:18 UTC on November 5. Earlier events for some newly created job pods mentioned an unbound ephemeral PVC while the controller created it; later events on those pods reported CPU pressure. I did not turn a transient PVC-creation message into a storage root cause.

The cluster had ten Ready workers and three tainted control-plane nodes. Each worker offered 6 CPUs *allocatable*. A typical CI job pod requested 2,125 millicores across its build, service, and helper containers:

```text
build       100m
service   2,000m
helper       25m
total     2,125m
```

The scheduler places a pod against *requested* CPU still available on an eligible node. [Kubernetes resource-management documentation](https://kubernetes.io/docs/concepts/configuration/manage-resources-containers/#how-pods-with-resource-requests-are-scheduled) distinguishes requests from actual utilization, while [GitLab's Kubernetes executor reference](https://docs.gitlab.com/runner/executors/kubernetes/#cpu-requests-and-limits) defines the build, service, and helper request settings. Idle-looking CPU utilization is not enough if reservations leave fewer than 2,125m on each worker. Nor can a 2,125m pod combine 1,000m free on one worker with 1,125m on another.

The snapshots changed as jobs came and went. Shortly after I started checking, several workers again had room for a job pod and none was Pending. By 19:09, the most room left on any worker was 2,075m, and the least was 175m; two job pods were Pending. The 2,075m figure was just **50m short** of one standard job request. Those are point-in-time request balances, not a measure of physical CPU utilization or proof that every job was blocked for the entire interval.

Scaling the runner alone could not create a scheduler slot. But CPU pressure no longer explained why the original runner had stopped picking up new work during a moment when slots were available.

## The Runner Was Online, but Its API Calls Were Not Authorized

The old runner's logs repeatedly said `Getting job pod status Unauthorized`. Its Kubernetes service account had pod-access RBAC, so I checked authentication separately. A request from that pod using its mounted token to list pods returned **HTTP 401**. Decoding the token's expiration claim, without publishing the token itself, showed it had expired at **18:51:16 UTC**. That was more than half an hour *after* the first CPU-related scheduling event.

This order matters. An expired token cannot explain the earlier 18:18 scheduler failure. Conversely, freeing worker CPU would not make a token that returned 401 work again. The available evidence proves the token in that pod was expired and rejected; it does not establish *why* a fresh token was not available to the runner. [Kubernetes documents short-lived projected service-account tokens](https://kubernetes.io/docs/concepts/storage/projected-volumes/#serviceaccounttoken-projected-volumes), but token projection, rotation, mounting, and the runner's behavior in this pod would require a separate follow-up. A GitLab UI status of “online” was not a test of the runner's Kubernetes API credentials.

There were still active jobs associated with the old pod. Replacing or deleting it immediately could have interrupted them. Instead, I scaled the GitLab Runner Deployment from one replica to two. The original pod stayed running while the additional pod came up. A read-only Kubernetes API check from the new pod returned **HTTP 200** with its own service-account token, and its logs showed it accepted the reported retry. That retry subsequently succeeded.

This was a limited recovery: new work could flow through the second runner, but the old pod still had an expired token. And as the queue advanced, job pods again encountered `Insufficient cpu`. A second healthy runner was not a capacity expansion.

## What I Would Gate Before Calling It Fixed

For an incident with this shape, I would keep two tracks visible in the handoff:

1. **Can a job pod schedule?** Check `FailedScheduling` events, per-container requests, allocatable CPU, requested CPU on *each* eligible worker, and the taints on excluded nodes. Recheck after the queue starts moving; a briefly empty Pending list does not prove sustained headroom.
2. **Can the runner control that pod?** Check its recent job-poll and pod-status logs, service-account RBAC, token expiration, and an authenticated Kubernetes API response from the affected pod. Treat a 401 as different from a scheduler rejection.

The runner configuration allowed high concurrency, but that number was not a capacity plan. Two additional workers at the existing 6-CPU size were recommended to give the queue more room; at most two 2,125m job requests would fit on an otherwise empty 6-CPU worker before overhead and other pods. That recommendation was not itself evidence that worker capacity had already increased during this recovery check.

The observable result was specific: the new runner accepted a stalled retry and the job succeeded, while CPU-based Pending pods and the old pod's credential problem remained to be addressed. The useful lesson was not “restart the runner” or “add nodes.” It was to check the scheduler's resource boundary and the runner's API boundary independently—even when both failures present to the operator as the same queue of CI jobs that will not start.

## References

- [Kubernetes resource management for Pods and containers](https://kubernetes.io/docs/concepts/configuration/manage-resources-containers/) — requests, allocatable resources, and scheduling.
- [Kubernetes taints and tolerations](https://kubernetes.io/docs/concepts/scheduling-eviction/taint-and-toleration/) — why untolerated control-plane taints exclude nodes.
- [Kubernetes Service Accounts](https://kubernetes.io/docs/concepts/security/service-accounts/) — projected service-account tokens and authentication.
- [Kubernetes projected volumes](https://kubernetes.io/docs/concepts/storage/projected-volumes/#serviceaccounttoken-projected-volumes) — service-account token projection and expiration.
- [GitLab Runner Kubernetes executor](https://docs.gitlab.com/runner/executors/kubernetes/) — job pod containers, CPU requests, and Kubernetes API permissions.

The event timestamps, token expiration, HTTP responses, CPU-request snapshot, and retry outcome are incident observations retained in the operator session; the references above describe the platform behavior behind them.
