+++
title = 'The Plan Could Not Run. The Workers Still Had to Be Added.'
date = 2026-12-02T00:00:00-06:00
draft = false
description = 'How a slow NetBox VM API, existing Terraform drift, and two competing RKE2 upgrade controllers shaped a two-worker capacity expansion.'
tags = ['terraform', 'netbox', 'vsphere', 'kubernetes', 'rke2', 'gitops', 'capacity', 'operations']
categories = ['posts']
+++

The immediate request was capacity. GitLab CI jobs needed 2.125 CPUs each, and the engineering cluster's ten workers had no room for another job pod in the last incident snapshot. Adding two workers of the existing size was a reasonable response. Making two VMs was not the difficult part. The difficult part was reaching a plan that would create *only* those VMs, and then joining them without allowing an old upgrade plan to act on them.

This account follows the November 5–6, 2026 operating session and distinguishes its observed results from later repository documentation. The companion field notes cover the [CI scheduling and runner-token incident](/field-notes/when-ci-had-no-cpu-and-the-runner-lost-its-token/) and the [NetBox VM-response investigation](/field-notes/the-netbox-token-worked-the-vm-response-didnt/) in more detail.

## A Healthy Token Did Not Make a Healthy Plan

The existing Terraform root managed the engineering workers' vSphere VMs *and* their NetBox virtualization records. After a NetBox v2-token authentication error was corrected, Terraform could read the NetBox cluster, but refreshing existing VM records still timed out. An authenticated VM-detail request returned HTTP 200 after **36.59 seconds**; requesting only `id,name` or omitting `config_context` returned in about **0.45 seconds** in individual checks. A longer timeout and `-parallelism=1` did not produce a reliable full plan.

The distinction mattered: the failing plan was not authorization to work around the provider by toggling a boolean. In this root, setting `netbox_enabled = false` for resources already in state would remove their NetBox definitions from the configuration. Terraform could then propose destroying the managed NetBox records. The VM module also depended on NetBox primary-IP data. I needed to separate the *new* capacity from the existing ownership map, not make the existing map disappear. [Terraform state](https://developer.hashicorp.com/terraform/language/state/purpose) is the record that ties a resource address to its real object; changing the configuration changes the plan against that record.

The old root had a second reason to stay out of the expansion apply. A diagnostic plan without refresh proposed replacing seven existing workers because the desired clone DNS-suffix settings did not match their recorded VM shape. That was documented legacy drift, not part of adding two workers. A plan that mixes an urgent capacity addition with replacement of running nodes is the wrong change boundary.

## Put the New VMs in a Separate Ownership Boundary

I first checked the proposed new names and addresses against Kubernetes, vCenter, NetBox, DNS, and network responses. The subsequent expansion plan and preflight found no collisions for the two new workers. Those checks do not replace application-owner decisions or prove an old Terraform state is safe to apply; they establish that the new identities are not already claimed in the checked systems.

A targeted plan from the existing root showed two vSphere creates and no NetBox changes, but it still initialized that root's NetBox provider. A separate root using the shared module also retained a provider dependency even when its NetBox resources were conditionally disabled. For a genuinely independent plan, the expansion needed a small vSphere-only root and its own Terraform state. The old root continued to own its existing workers; the new worker keys were filtered out of its module inputs so **the two roots did not both manage the same VMs**.

The separate plan ran with NetBox credentials unset. Its reviewed output was:

```text
Plan: 2 to add, 0 to change, 0 to destroy
```

Both proposed workers matched the existing 6-vCPU, 32-GB worker size, with a 20-GB OS disk and a 40-GB data disk. A saved plan was inspected for completeness and applyability, and the collision preflight passed with its NetBox, vCenter, DNS, and network checks. The separate root avoided the existing workers' drift and the NetBox VM-detail refresh; it did not make NetBox's response latency disappear.

After the operator approved provisioning, the saved expansion plan was applied. Terraform reported **two added, zero changed, zero destroyed**. Both VMs appeared powered on with the expected disks and guest addresses, and a follow-up plan in that expansion root reported no changes. This established two provisioned VMs in the new state's scope. It did not yet establish two Kubernetes workers or NetBox inventory records. The new root had no NetBox resources at that point; its read-only collision preflight had not registered anything.

## A Ready VM Was Not a Safe RKE2 Join

The first proposed installation path used a server installer, but these were workers. The worker/agent installer was the appropriate path, with its channel and version given explicitly. Existing engineering nodes reported **`v1.34.9+rke2r1`**; the worker installer's defaults targeted an older release. Installing an agent without matching the cluster's release would have introduced another variable into a capacity incident. The [RKE2 agent installation guide](https://docs.rke2.io/install/quickstart#linux-agent-worker-node-installation) also distinguishes joining workers from adding server nodes.

There was a more consequential pre-join finding. The cluster had two upgrade-control paths:

| Owner | Worker target observed during the session |
| --- | --- |
| Legacy Argo-tracked controller and `agent-plan` | `v1.32.8+rke2r1` |
| Rancher-managed worker plan | `v1.34.9+rke2r1` |

The legacy plan selected nodes without the control-plane label and tolerated taints. An existing worker marked complete for that plan was not a test of what would happen to a newly registered worker. A temporary `NoSchedule` taint on the new worker would not, by itself, protect it from an upgrade plan whose job tolerated the taint. The old desired version was a join blocker, not harmless historical YAML.

The legacy controller was scaled to zero and its agent plan changed to select no nodes; the Rancher-managed controller and correct-version worker plan remained in service. The operator also updated the engineering GitOps overlay locally to render the same stop. **At the end of the session that source change was not committed or merged.** A manual sync from the previous Git revision could have restored the old controller settings. The local checkout inspected later still contains that overlay change as an uncommitted modification; that observation is not a fresh live-cluster verification. This is the difference between an effective live brake and a durable source-of-truth change.

## Join One Worker, Then Let It Carry Work

Host access was resolved before installation. The new VMs could reach the engineering supervisor, but initially lacked trust for the internal registry certificate. Their agent configuration was aligned with an existing worker's registry trust, mirror, CIS, and Calico settings. The join token was handled privately, not embedded in an article or Terraform plan.

Each worker was installed at the exact observed RKE2 version with a temporary scheduling guard. I waited for the first to register and become Ready, checked its address and version, and verified Calico, kube-proxy, CSI, and node-exporter before removing the guard and moving to the second. The second worker received the same checks. The closing session snapshot showed **15 of 15 cluster nodes Ready**, both new workers schedulable, and GitLab CI job pods running on each. Rancher reported the cluster Ready and Connected. The CI pods were transient; they had finished and disappeared by a later check, while the nodes remained Ready. Their absence between jobs was not evidence that scheduling had failed again.

The session established that the two VMs were created, joined, and able to run CI jobs. It did **not** establish a sustained reduction in CI queue time, the root cause of the NetBox `config_context` delay, or permanent resolution of the old upgrade-plan source.

## The Inventory Handoff Changed Later

On November 6 the two new VMs still needed NetBox registration. A curl-based manual fallback was documented as a possible handoff, but no NetBox write was performed through that procedure in the session. Later local Terraform documentation, committed on December 1, describes a different outcome: the expansion root now defines the VMs *and* their NetBox VM, interface, IP, and primary-IP resources, using its own GitLab-managed remote state. It says the NetBox records were created through Terraform and advises against repeating the manual curl registration. I can verify that this configuration and documentation exist in the later repository revision; I did not independently query the current NetBox API or run its claimed no-change plan for this article.

That follow-up makes the eventual ownership model clearer without rewriting the Friday record. The original root owns the older workers, the expansion root owns the two additions, and future consolidation would require an explicit state migration. It does not demonstrate that the original full-VM-response timeout was fixed, nor does it settle the unmerged GitOps overlay change.

The expansion succeeded because the work was divided along real ownership lines: a plan for two new VMs, a separate cluster join, a live brake on a conflicting upgrade controller, and an inventory handoff with its own evidence. Two new Ready nodes were an observable result. Treating every dependency as resolved because those nodes became Ready would have been a different—and less trustworthy—conclusion.

## References

- [Terraform state and resource ownership](https://developer.hashicorp.com/terraform/language/state/purpose) — why separate configurations must not claim the same real object.
- [Terraform `plan` behavior](https://developer.hashicorp.com/terraform/cli/commands/plan) — refresh and saved-plan review.
- [RKE2 Linux agent installation](https://docs.rke2.io/install/quickstart#linux-agent-worker-node-installation) — worker join path and supervisor endpoint.
- [Argo CD automated sync policy](https://argo-cd.readthedocs.io/en/stable/user-guide/auto_sync/) — how GitOps desired state can restore live changes.
- [The NetBox Token Worked. The VM Response Didn't.](/field-notes/the-netbox-token-worked-the-vm-response-didnt/) and [When CI Had No CPU and the Runner Lost Its Token](/field-notes/when-ci-had-no-cpu-and-the-runner-lost-its-token/) — the two investigations that led to the expansion.

The exact plan outcomes, node readiness, and CI placement above come from the operating session. The December follow-up is supported by the later Terraform repository documentation; public references explain platform behavior, not these environment-specific outcomes.
