+++
title = "The VMs Were Built. The Cluster Wasn't Yet."
date = 2026-12-23T00:00:00-06:00
draft = false
description = 'A new RKE2 production cluster crossed Terraform, cloud-init, Ansible, a distant registry mirror, etcd bootstrap, API load balancing, DNS, and Rancher before 17 nodes were Ready.'
tags = ['kubernetes', 'rke2', 'vsphere', 'terraform', 'ansible', 'etcd', 'dns', 'rancher', 'operations']
categories = ['posts']
+++

Nineteen VMs in vCenter were not yet a Kubernetes cluster. The production deployment at **Site A** still needed RKE2 to bootstrap, three etcd members and three masters to join, a stable API endpoint, DNS records, and a Rancher agent that could actually connect. Each handoff had its own definition of success. Several looked finished just before the next layer exposed a gap.

This journal follows the December 14–16, 2026 deployment session. The closing checks showed **17 of 17 Kubernetes nodes Ready**, working API load balancers, and a running Rancher cluster agent. That is an observed production-cluster outcome, not a claim about long-term workload performance or a second test-environment deployment. The test configuration existed, but its VLANs were not ready.

## Start With a Build Boundary

The initial request was configuration only: prepare independent Terraform roots for Site A's production and test environments, validate them, and make **no infrastructure changes**. The intended shape for each was three etcd nodes, three masters, three monitors, eight workers, and two API load balancers: **19 VMs, 17 Kubernetes nodes**. The configuration used an Ubuntu 24.04 vSphere template and the existing shared VM module. Read-only vCenter queries confirmed the expected datacenter objects, networks, folders, resource pools, datastores, and template; checks found no existing VMs using the proposed names or addresses.

The first-boot details mattered. A previous [time-synchronization investigation](/field-notes/ntp-service-active-cluster-clocks-unsynchronized/) had shown why “NTP enabled” was not enough. The module gained an input for two site-local internal time sources and a cloud-init drop-in that set both `NTP` and `FallbackNTP` to them. The operator compared the intended shape with a pasted configuration from a live master in another cluster. This was a **new-node** provision, not a change to clocks on an existing cluster; the new seed later reported `NTPSynchronized=yes`.

The requested second disk was **80 GB on every VM**. Before the build, the operator also chose **20 GB for every OS disk**, matching the template rather than the copied role-specific 20-, 40-, and 75-GB sizes. The module's cloud-init code prepared the second disk for `/var/lib/rancher` and moved pod and container logs there. That explains the sizing intent; the session did not include a post-build, per-node audit of filesystem usage. `terraform fmt` and `terraform validate` passed for both roots. The initial no-plan instruction meant the plan-based collision guardrail could not yet run.

When the operator later attempted a production plan, it first failed vSphere authentication: the generated, git-ignored input had a blank password. That error did not mean vCenter was unavailable. The operator subsequently built the production VMs, and a read-only inventory of the vCenter production folder showed the expected **19** VM names and addresses. The retained conversation does **not** include a successful Terraform apply transcript or a final saved-plan total, so the VM inventory—not an invented plan result—is the evidence for that handoff. A matching Ansible inventory and cluster variables were then prepared from the observed VMs.

## The API Timeout Was Downstream of a Slow First Start

The first Ansible cluster run failed on a familiar-looking symptom: the **16 nodes after the seed** waited **300 seconds** for its API on port 6443 and timed out. Changing the API hostname or assuming a firewall fault would have missed the sequence on the seed node. Its first RKE2 runtime-image pull through the configured internal registry mirror ended with an HTTP/2 stream error. On a later start, the pull succeeded, but extracting the runtime took long enough that the API came up only *after* the other nodes' wait had expired.

Checks showed the seed serving again, with its readiness endpoint healthy and the registration and API ports reachable from other nodes. DNS and time synchronization worked in the checks made. The configured mirror resolved to an endpoint at **Site B**, not Site A. That made the remote path a strong suspect for slow first pulls. It was not a proven network root cause: there was no controlled throughput comparison or packet capture, and an HTTP/2 stream error alone does not identify the failing hop. [RKE2's registry documentation](https://docs.rke2.io/install/private_registry) describes how `registries.yaml` directs image pulls to configured mirrors; it does not establish what failed on this particular path.

On the next playbook run, the second etcd node showed the same extraction/stream error and sat in `activating` without a usable containerd socket. A read-only path check measured about **225 ms** to the mirror and a path MTU of **1407** at one hop. Those numbers added context, not proof of the mechanism. The operator stopped the waiting Ansible run before the hung service was cleared and restarted on that node, then reran the play. Pre-staging an image tarball or exporting cached images from another node was discussed as an alternative, **not performed**. The other nodes progressed without it.

That distinction matters for the next deployment: the restart got this cluster moving, but did not repair the distant registry dependency. The Rancher agent would encounter the same slow first-pull path later.

## A Recap With No Failed Hosts Still Missed a Master

The completed cluster play's recap showed `failed=0`, but one master had `unreachable=1`. The cluster check showed **16 of 17 nodes Ready**. On the missing master, the configuration file had been written, yet `rke2-server` had never started. Ansible had lost SSH after the configuration step and skipped the remaining work on that host. The reason for the connection loss was not established.

It was tempting to rerun the entire bootstrap play. By then the seed etcd member had been changed back to **etcd-only**, as intended by the final play. The bootstrap phase's API wait still assumed that seed would serve port 6443. Replaying that phase against a now-healthy, different cluster shape would have recreated the timeout rather than repaired the one missing master.

Instead, the missing master's existing configuration was used to start its RKE2 service, enable it at boot, and finish the utility setup that the interrupted play had missed. It joined through the registration endpoint. The next checks showed **three masters, three etcd nodes, three monitors, eight workers—all 17 Ready**. The observed labels, taint, and running control-plane pods matched the other masters. Some setup on this one host was completed directly rather than through a clean full-playbook recap; `17/17 Ready` is the stronger evidence for the cluster state, not a retroactive claim that Ansible had reached every task.

## A VIP Was Not Yet a Usable Name

The two API load balancers were configured separately. HAProxy and keepalived ran on both; one held the virtual IP while the other stood by. The VIP answered on **9345**, the RKE2 registration port, and **6443**, the Kubernetes API port. [RKE2's HA installation guidance](https://docs.rke2.io/install/ha) describes why a stable registration address matters and distinguishes those two ports.

The load-balancer playbook did **not** create DNS records. During read-only checks, two older API names for a *different* site code happened to resolve to the new VIP. That was initially ambiguous: it did not show that the playbook had written DNS. The operator confirmed those records had been created manually months before. Site A's intended API name, already used in the cluster configuration and TLS SAN, still did not resolve; neither did the 19 VM hostnames.

With authorization, the intended API A record and the **19 VM A records** were added and checked on both site domain controllers. The reverse zone was a different permission boundary: an ordinary dynamic PTR update was refused. After the operator obtained a Kerberos ticket, the secure update succeeded, and the two site controllers showed the corresponding PTRs. The old wrong-site records were left alone. A workstation resolver briefly returned stale results during replication; querying the authoritative site controllers and querying a local resolver were not interchangeable checks.

Here the VM, VIP, and DNS handoffs had all succeeded on their own terms. They had not been accomplished by one Terraform or Ansible command.

## The Rancher Import Error Was Local to `kubectl`

The first attempt to apply Rancher's import manifest failed while trying to fetch the OpenAPI schema from **`localhost:8080`**. It looked like another API outage. In fact the non-root shell lacked access to a usable RKE2 kubeconfig, so `kubectl` had fallen back to its default endpoint. The Rancher URL was reachable. Repeating the apply with the RKE2 kubeconfig explicitly supplied to a privileged `kubectl` created the cluster-agent resources. [RKE2's cluster access guidance](https://docs.rke2.io/cluster_access) documents the kubeconfig path and the need to pass it to client tools.

The first Rancher cluster-agent image pull took **4 minutes 44 seconds**. Later checks showed an agent `1/1 Running`, with no errors in its recent logs, and the operator confirmed the cluster was ready in Rancher. The final check again reported **17/17 nodes Ready**. Rancher was still starting some Fleet, Helm, and additional agent pods at that precise snapshot; “imported and connected” did not establish that every downstream component or application had finished settling.

## What I Would Carry Into the Next Build

This was a successful **production** cluster deployment at Site A. It was not a one-step success. A vCenter inventory proved the VMs existed; seed-node readiness explained the 300-second waits; a node count caught the missed master; the VIP and DNS checks established a stable endpoint; and the Rancher agent confirmed the last registration handoff. None of those observations substitutes for the others.

The remaining work was bounded. The test environment had validated Terraform configuration but waited on its network, so no test cluster was built in this session. The distant registry mirror still slowed new pulls; a local mirror or pre-staged images remained proposals, not fixes shown here. Old DNS aliases remained for separate ownership review. At the session close, Site A's Terraform branch and Ansible inventory were working local artifacts, not commits I could cite as merged deployment records. Those limits do not weaken the production outcome; they keep it from silently expanding into claims about the test environment, registry remediation, or long-term workload health.

## References

- [RKE2 High Availability installation](https://docs.rke2.io/install/ha) — fixed registration address, API and registration ports, and node-readiness verification.
- [RKE2 Private Registry Configuration](https://docs.rke2.io/install/private_registry) — how configured mirrors affect containerd image pulls.
- [RKE2 Cluster Access](https://docs.rke2.io/cluster_access) — kubeconfig path and explicit client configuration.
- [The NTP Service Was Active. The Cluster Clocks Were Not Synchronized.](/field-notes/ntp-service-active-cluster-clocks-unsynchronized/) — the earlier operational finding carried into Site A's first-boot configuration.

The counts, failure sequence, and closing checks above come from the December 14–16 operating session; public references describe the underlying tools, not these environment-specific outcomes.
