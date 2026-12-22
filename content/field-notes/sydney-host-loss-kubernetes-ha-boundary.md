+++
title = 'The ESXi Host Returned. The Kubernetes API Did Not.'
date = 2026-12-22T00:00:00-06:00
draft = false
description = 'A Sydney RKE2 outage after an ESXi host reset: etcd recovery, disabled vSphere HA, and checking failover settings in vCenter.'
tags = ['kubernetes', 'rke2', 'etcd', 'vsphere', 'incident-response', 'high-availability']
categories = ['field-notes']
+++

The ESXi host was back, and the Kubernetes nodes answered ping. The `syd-1-uat-rke2` API still did not respond, and Rancher reported the cluster unavailable. A host being reachable was not evidence that the VMs, etcd quorum, and control plane had returned together.

The host failed on **December 17 at about 21:41 UTC**, which was **December 18 at about 08:41 AEDT** in Sydney. The operational question here is what happened to the Kubernetes cluster when its underlying host and VMs went down, and why returning the host did not immediately return the API.

## A Host Reset With a Larger VM Blast Radius

The host stopped responding around 21:41 UTC. It booted again at 21:44:30 and reconnected to vCenter at 21:46:56, with its datastores mounted.

The host's last pre-failure heartbeat counted **17 VMs**. That is a host-wide count, not 17 Kubernetes nodes. Those VMs returned gradually, not through an observed automatic HA failover. The short host outage and the longer VM recovery were different intervals.

## Check etcd, Not Just VM Power State

The early hypothesis was loss of etcd quorum: a three-member etcd cluster needs **two** members to serve. I initially assumed two members were down. The operator corrected that assumption: one VM was known to be powered off, while two were powered on. A VM's power state, however, did not establish whether its etcd process was serving.

The first attempt to run `etcdctl` on an RKE2 host also misled the investigation. The binary was not installed on the host, and a `crictl` query returned no etcd container. The operator's process listing showed etcd actually running. The working check executed `etcdctl` inside the etcd container using RKE2's explicit containerd socket, rather than treating a missing host binary or an unqualified `crictl` result as an etcd failure.

An etcd member's retained log stopped at 21:40:03, just before the host failure, and resumed after its container started at about 22:47. Its restart log showed service returning to `SERVING` and subsequent writes. By 22:58, the operator's container-based checks showed **all three members started**, one leader, matching Raft term and applied index, and three healthy endpoints responding in roughly **3–5 ms**. The operator then confirmed the cluster healthy in Rancher.

These checks prove the later etcd recovery. They do **not** pinpoint the precise interval of quorum loss or prove that etcd alone explained every minute of API unavailability: no control-plane or API-server logs from the outage were retained in this conversation. The host loss and delayed return of its etcd VMs make quorum loss a plausible explanation, not a fully demonstrated root-cause chain.

## vSphere HA Was Not Available to Restart the VMs

Read-only vCenter events showed vSphere HA disabled during the failure and a cluster reconfiguration on **December 18 at 20:05 UTC** changing it from disabled to enabled. There was no observed HA restart during the incident.

The vCenter account could see DRS power-on events as VMs returned, but a `DrsVmPoweredOnEvent` is **not** evidence that vSphere HA restarted the VM. HA was enabled **the following day**, after the immediate recovery; it did not bring the cluster back that night. As [Broadcom explains](https://techdocs.broadcom.com/us/en/vmware-cis/vsphere/vsphere/8-0/vsphere-availability/creating-and-using-vsphere-ha-clusters/how-vsphere-ha-works.html), vSphere HA monitors hosts in an HA cluster and attempts to restart VMs from a failed host on alternate hosts. That VM-level mechanism complements, rather than replaces, Kubernetes quorum and control-plane checks.

At the later check, HA admission control was off. Broadcom's [vSphere HA admission control guidance](https://techdocs.broadcom.com/us/en/vmware-cis/vsphere/vsphere/8-0/vsphere-availability/creating-and-using-vsphere-ha-clusters/vsphere-ha-admission-control.html) says that without it there is no assurance enough resources remain to restart the expected number of VMs after a failure. Enabling HA alone does not establish reserved failover capacity.

The read-only account exposed power events for **ten** VMs, while the host heartbeat counted **17** before the reset. Some events were permission-restricted. Ten was the visible subset, not proof that seven VMs remained down; the available events do not establish the final state of every VM.

## Check HA Settings in vCenter

In the vSphere Client, select the cluster, open **Configure → vSphere Availability → Edit**, and review **Failures and responses** for the host-failure behavior and **Admission Control** for the number of host failures the cluster is configured to tolerate and how failover capacity is defined. Broadcom documents these controls in [Configuring vSphere Availability Settings](https://techdocs.broadcom.com/us/en/vmware-cis/vsphere/vsphere/8-0/vsphere-availability/creating-and-using-vsphere-ha-clusters/configuring-cluster-settings.html) and [Configure Admission Control](https://techdocs.broadcom.com/us/en/vmware-cis/vsphere/vsphere/8-0/vsphere-availability/creating-and-using-vsphere-ha-clusters/configuring-cluster-settings/configure-admission-control.html). Check the affected VMs' restart settings and the surviving hosts' available capacity as well; a setting's presence is not a failover test.

## What This Incident Changed

For a Kubernetes cluster on vSphere, I would verify the layers separately after a host reset:

1. **Host and VM recovery:** establish the corrected timeline, identify the VMs actually affected, and distinguish DRS placement from an HA restart.
2. **Data plane for the control plane:** check etcd membership, leader and endpoint health with the RKE2 container's tools; do not substitute ping or VM power state.
3. **Kubernetes service:** check the API directly and confirm cluster health in Rancher after etcd recovers.
4. **Future failover:** check HA status, host-failure response, VM restart settings, admission control, and capacity on surviving hosts.

The observed end state was a healthy three-member etcd cluster and an operator-confirmed healthy UAT cluster. The lesson is not merely to turn HA on: verify the VM restart path, then independently verify etcd and the Kubernetes API.

## References

- Broadcom, [How vSphere HA Works](https://techdocs.broadcom.com/us/en/vmware-cis/vsphere/vsphere/8-0/vsphere-availability/creating-and-using-vsphere-ha-clusters/how-vsphere-ha-works.html) — host monitoring and VM restart on alternate hosts.
- Broadcom, [Configuring vSphere Availability Settings](https://techdocs.broadcom.com/us/en/vmware-cis/vsphere/vsphere/8-0/vsphere-availability/creating-and-using-vsphere-ha-clusters/configuring-cluster-settings.html) — failure responses and admission-control settings in the vSphere Client.
- Broadcom, [Configure Admission Control](https://techdocs.broadcom.com/us/en/vmware-cis/vsphere/vsphere/8-0/vsphere-availability/creating-and-using-vsphere-ha-clusters/configuring-cluster-settings/configure-admission-control.html) — the vCenter navigation path and failover-capacity options.
- Broadcom, [vSphere HA Admission Control](https://techdocs.broadcom.com/us/en/vmware-cis/vsphere/vsphere/8-0/vsphere-availability/creating-and-using-vsphere-ha-clusters/vsphere-ha-admission-control.html) — why disabled admission control provides no assurance of restart capacity.

## Related Reading

- [RKE2 Control-Plane Placement Across vSphere Failure Domains](/posts/rke2-control-plane-placement-vsphere-failure-domains/) — the design problem this incident makes concrete.
- [vSphere HA Reset Evidence For Kubernetes Nodes](/field-notes/vsphere-ha-reset-evidence-kubernetes-nodes/) — distinguishing an actual HA reset from other VM power events.
