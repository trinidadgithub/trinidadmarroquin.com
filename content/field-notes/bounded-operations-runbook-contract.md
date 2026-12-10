+++
title = 'Bounded Operations: A Runbook Contract Reference'
date = 2026-12-09T00:00:00-06:00
draft = false
description = 'A starting design reference for operations contracts: exact targets, bounded authority, approval binding, preflight, concurrency, uncertain outcomes, and independent verification.'
tags = ['automation', 'ai', 'mcp', 'runbooks', 'operations', 'architecture']
categories = ['field-notes']
series = ['From AI Assistant to Operations Platform']
+++

Supporting design reference for [From AI Assistant to Operations Platform](/posts/from-ai-assistant-to-operations-platform/).

An allowed tool is not a complete operational contract. A future executor needs to establish which operation is authorized, against which target, under which conditions, and how its outcome will be checked.

This reference starts the contract discussion raised by the PagerDuty integration. **The controller and schema below are proposed, not implemented capabilities.** The demonstrated integration retrieved incidents; it did not create Jira issues or perform Kubernetes remediation. This document should evolve as actual runbooks, tests, and execution records become available.

## Contract Questions

| Boundary | Questions a runbook must answer |
| --- | --- |
| Operation | Which reviewed implementation and version will run? Which inputs are allowed? |
| Target | Which environment, system, and immutable resource identity are in scope? |
| Authority | Which service identity performs the operation? What can it do outside this request? |
| Preflight | Which observations establish current eligibility, and how fresh must they be? |
| Approval | Who may authorize this operation, with what parameters and expiration? |
| Concurrency | Which other operations must be excluded while it runs? |
| Execution | What bounded side effect is requested, and what timeouts or retries are permitted? |
| Postflight | What observation establishes the intended external state? |
| Uncertainty | What happens if the request may have succeeded but confirmation is unavailable? |
| Evidence | Which intent, decision, attempt, and observation records survive interruption? |

Deterministic code makes the decision path explicit; it does not make its assumptions correct. The contract and its tests must still address real system behavior.

## Example: One Approved QA Deployment Restart

The following YAML is a design sketch, not a supported configuration format or an instruction to execute:

```yaml
contract_version: proposal-1
operation:
  name: restart_deployment
  implementation_version: reviewed-version
target:
  environment: qa
  cluster_identity: verified-cluster-identity
  namespace: example-app
  deployment: example-api
  deployment_uid: captured-at-preflight
parameters:
  reason: approved-recovery-attempt
preflight:
  - verify-target-identity
  - inspect-controller-and-desired-state
  - assess-availability-and-dependent-workloads
approval:
  required: true
  bind_to: [operation, implementation_version, target, parameters, plan_digest]
  expires: required-by-controller
execution:
  concurrency_key: cluster-and-workload-identity
  retries_after_uncertain_result: none
postflight:
  - verify-requested-rollout-observed
  - verify-workload-availability
evidence:
  - preflight-observations
  - approval-and-plan-digest
  - execution-intent-and-attempt
  - postflight-observations
```

The operation registry and executor would enforce this contract independently of the language model. The model could propose inputs and explain evidence; it could not invent an approval or expand the executor's credential scope.

Restart semantics need precise definition. A repeated rollout request can initiate another rollout, so transport retries are not automatically harmless. Workload availability also needs an environment-specific criterion; “the API accepted the patch” is not that criterion.

## Separate an Event Trigger from Mutation Authority

The proposed first workflow is:

```text
PagerDuty acknowledgment
  -> validate event and actor/service eligibility
  -> retrieve context and check existing workflow state
  -> generate and validate a structured Jira draft
  -> authorize issue creation under the applicable policy
  -> create or reconcile the issue
  -> persist the external issue identity and verification
```

An acknowledgment can select work without authorizing Kubernetes remediation. A future Jira workflow also needs a defined duplicate policy: one issue per incident, per acknowledgment, or another business key. That policy must survive repeated deliveries and process restarts. It should not depend on a conversation remembering that a ticket was already created.

## Make Uncertainty an Explicit State

| Observation | Outcome to preserve |
| --- | --- |
| Preflight cannot establish target identity | Not eligible; no execution |
| Target changes materially after approval | Plan stale; revalidate and obtain applicable authorization |
| External API accepts a request but desired state is not yet observed | Pending verification |
| Request may have reached the target, but transport fails | Outcome uncertain; reconcile before retry |
| Postflight independently observes the specified result | Verified outcome within the observation's scope |
| Verification fails or times out | Preserve attempted action and unresolved result; do not report success |

An execution intent and a result record are separate durable events. A crash between an external side effect and a local success write must be recoverable through reconciliation. A retry counter does not solve that ambiguity.

## Earn Each New Capability

Begin with one scoped operation and test wrong-environment rejection, stale identity, expired approval, concurrent attempts, lost responses, and failed postflight. An etcd operation would add membership, quorum, target eligibility, and cluster-health requirements; a generic Deployment-restart contract does not cover those conditions.

When implementation arrives, replace conceptual fields with the actual schema, link its tests and utilities, and record demonstrated limits. Do not imply that one QA success establishes production readiness or that every operation must eventually become autonomous.

## Related References

- [MCP integration verification command index](/field-notes/mcp-integration-verification-reference/)
- [AI Agent Guardrails For Infrastructure Writes](/field-notes/ai-agent-guardrails-for-infrastructure-writes/)
- [The Script Said Success. What Did the Array Say?](/posts/decommissioning-beyond-kubernetes/verified-cleanup/) — intent, uncertain outcomes, and independent reconciliation in an actual cleanup operation.
- [Three Healthy etcd Endpoints. Zero Maintenance Headroom.](/field-notes/etcd-healthy-endpoints-zero-maintenance-headroom/) — why preflight must evaluate the actual operation's quorum requirement.
