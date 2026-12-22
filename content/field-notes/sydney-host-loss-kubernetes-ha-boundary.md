+++
title = 'The ESXi Host Returned. The Kubernetes API Did Not.'
date = 2026-12-22T00:00:00-06:00
draft = false
description = 'A Sydney RKE2 outage after an ESXi host reset: etcd recovery, disabled vSphere HA, and the limits of partial vCenter event visibility.'
tags = ['kubernetes', 'rke2', 'etcd', 'vsphere', 'incident-response', 'high-availability']
categories = ['field-notes']
+++

The ESXi host was back, and the Kubernetes nodes answered ping. The `syd-1-uat-rke2` API still did not respond, and Rancher reported the cluster unavailable. A host being reachable was not evidence that the VMs, etcd quorum, and control plane had returned together.

This account follows the December 17–22, 2026 investigation. The hardware diagnosis in the vCenter administrator's RCA was **preliminary**, and why vSphere HA had been turned off in the first place remains **under investigation**. All incident times below are UTC: the host failed on **December 17 at about 21:41 UTC**, which was **December 18 at about 08:41 AEDT** in Sydney.

## A Host Reset With a Larger VM Blast Radius

The administrator's preliminary RCA placed the host crash between approximately 21:40:22 and 21:41:45 UTC. The hardware management log recorded an uncorrectable CPU machine check, followed by a power-off and power-on. ESXi recorded no purple screen or crash dump for the event. The host booted again at 21:44:30 and reconnected to vCenter at 21:46:56, with its datastores mounted.

The machine check is strong evidence of a hardware-level reset, **not** a confirmed diagnosis of a defective CPU. The administrator identified hardware fault and older firmware/microcode as possibilities pending the vendor's analysis. The management controller's clock was about six to seven minutes behind; aligning its events with ESXi, vCenter, and monitoring timestamps mattered before building the timeline.

The RCA reports **17 VMs on the host** before the reset. It also reports that the VMs returned gradually, rather than through automatic failover. That is a host-wide count, not an independently verified list of 17 Kubernetes nodes or proof of the final state of every affected VM.

## Check etcd, Not Just VM Power State

The early hypothesis was loss of etcd quorum: a three-member etcd cluster needs **two** members to serve. I initially assumed two members were down. The operator corrected that assumption: one VM was known to be powered off, while two were powered on. A VM's power state, however, did not establish whether its etcd process was serving.

The first attempt to run `etcdctl` on an RKE2 host also misled the investigation. The binary was not installed on the host, and a `crictl` query returned no etcd container. The operator's process listing showed etcd actually running. The working check executed `etcdctl` inside the etcd container using RKE2's explicit containerd socket, rather than treating a missing host binary or an unqualified `crictl` result as an etcd failure.

An etcd member's retained log stopped at 21:40:03, just before the host failure, and resumed after its container started at about 22:47. Its restart log showed service returning to `SERVING` and subsequent writes. By 22:58, the operator's container-based checks showed **all three members started**, one leader, matching Raft term and applied index, and three healthy endpoints responding in roughly **3–5 ms**. The operator then confirmed the cluster healthy in Rancher.

These checks prove the later etcd recovery. They do **not** pinpoint the precise interval of quorum loss or prove that etcd alone explained every minute of API unavailability: no control-plane or API-server logs from the outage were retained in this conversation. The host loss and delayed return of its etcd VMs make quorum loss a plausible explanation, not a fully demonstrated root-cause chain.

## Kubernetes HA Could Not Restart the Missing VMs

A read-only vCenter investigation found a cluster reconfiguration event on **December 18 at 20:05 UTC** that changed vSphere HA from disabled to enabled. The administrator's RCA also records HA as disabled before the host failure. There was no observed HA restart for this incident. The exact reason HA had previously been disabled is **still under investigation**; this record does not identify who disabled it, when they did so, or why.

The vCenter account could see DRS power-on events as VMs returned, but a `DrsVmPoweredOnEvent` is **not** evidence that vSphere HA restarted the VM. HA was enabled **the following day**, after the immediate recovery; it did not bring the cluster back that night. Enabling HA improves the response available for a future host failure, subject to VM restart policy and spare resources. At the later check, HA admission control was off, so the configuration did not reserve capacity for restarting every VM after a host loss.

There was another visibility limit: the read-only account exposed power events for **ten** VMs, while the administrator's host heartbeat reported **17**. Some event entries were permission-restricted. Ten was a floor for what this account could inspect, not evidence that only ten VMs were addressed or that seven remained down. A full-access reconciliation of the host's pre-failure VM inventory, power-on events, and current placement is still needed before making an all-VM recovery claim.

## What This Incident Changed

For a Kubernetes cluster on vSphere, I would verify the layers separately after a host reset:

1. **Host and VM recovery:** establish the corrected timeline, identify the VMs actually affected, and distinguish DRS placement from an HA restart.
2. **Data plane for the control plane:** check etcd membership, leader and endpoint health with the RKE2 container's tools; do not substitute ping or VM power state.
3. **Kubernetes service:** check the API directly and confirm cluster health in Rancher after etcd recovers.
4. **Future failover:** establish whether HA is enabled, why it was disabled if it was, whether the affected VMs are covered, and whether surviving hosts have restart capacity.

The observed end state was a healthy three-member etcd cluster and an operator-confirmed healthy UAT cluster. The vendor's hardware conclusion, the reason for HA's earlier disablement, and the disposition of every VM on the failed host remain open. Those boundaries are part of the incident, not footnotes to omit.

## Related Reading

- [RKE2 Control-Plane Placement Across vSphere Failure Domains](/posts/rke2-control-plane-placement-vsphere-failure-domains/) — the design problem this incident makes concrete.
- [vSphere HA Reset Evidence For Kubernetes Nodes](/field-notes/vsphere-ha-reset-evidence-kubernetes-nodes/) — distinguishing an actual HA reset from other VM power events.
