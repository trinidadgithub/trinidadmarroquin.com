+++
title = 'New PVCs Bound Again. Existing Volume Health Stayed Unknown.'
date = 2026-12-16T00:00:00-06:00
draft = false
description = 'After a vCenter rebuild, a stale vSphere CSI datacenter name blocked provisioning while older CNS volumes lacked the recreated storage policy; the two outcomes needed separate checks.'
tags = ['kubernetes', 'vsphere', 'csi', 'storage', 'vcenter', 'gitops', 'operations']
categories = ['field-notes']
+++

After a vCenter rebuild, the storage dashboard showed existing PVC health as **Unknown**, and a new test pod sat Pending. It was tempting to give both symptoms one explanation. The investigation instead found a configuration error that blocked new storage operations and a separate, unresolved discrepancy in the older volumes' CNS metadata.

The change from a vCenter IP address to an FQDN was the reason to investigate; it was **not** evidence that DNS alone caused the storage failures. The rebuilt vCenter also had a different datacenter inventory name. The CSI configuration still pointed at the old name.

## First, Make Sure It Is the Right Cluster

The initial checks targeted production because a local journal was for production. The operator's new test pod was actually in the **operations** cluster. A same-named pod in production was an older, completed test, so checking its status alone gave the wrong answer. Once the context was made explicit, the operations test PVC was Pending and the CSI controllers were logging the same datacenter error seen in production.

For a multi-cluster incident, I want the context on every command and the pod's age alongside its phase:

```bash
kubectl --context <cluster-context> -n <test-namespace> get pod,pvc -o wide
kubectl --context <cluster-context> -n <test-namespace> describe pvc <test-pvc>
kubectl --context <cluster-context> -n vmware-system-csi \
  get configmap vsphere-env-cm \
  -o jsonpath='{.data.VCENTER_VC_DATACENTERS}{"\n"}'
```

The ConfigMap value was still `<old-datacenter>` while a read-only vCenter inventory query showed only `<new-datacenter>`. CSI logs repeatedly reported `datacenter '<old-datacenter>' not found` and `empty List of Node VMs returned from nodeManager`. The test claim waited for external provisioning; an attach attempt for an existing volume also failed to locate a node VM. These observations supported the stale datacenter name as a cause of **new provisioning and some attach failures**. They did not establish why the dashboard labeled old PVC health Unknown.

## A Canary Fixed One Path, Not Both

With the operator's approval, the investigation changed `VCENTER_VC_DATACENTERS` on the operations cluster **only**, saved the old ConfigMap, and rolled the CSI controller Deployment. This was a live patch to an ArgoCD-managed value, not the durable source-of-truth change. The new controllers started cleanly, registered node VMs, and stopped logging the old datacenter error. The previously Pending test PVC became `Bound`; its pod became `Running`.

That is a strong before-and-after check for provisioning. The vCenter comparison answered a different question. After the operations canary, the new test volume had the recreated policy ID and CNS reported `green` health and `compliant` status. The **25 older volumes present in the sampled CNS listing** had empty `storagePolicyId` and no compliance status. Before the restart, CNS had reported their health as `unknown`; afterward the sampled health fields were blank. A blank value is not proof that their health recovered.

```text
                         New test volume       Older CNS volumes sampled
Kubernetes test claim     Bound                 Not the same test
CNS storage policy ID     Present               Empty
CNS compliance            Compliant             Not reported
CNS health                Green                 Unknown before / blank after
```

The storage policies had been recreated after the vCenter rebuild. The contrast between a newly provisioned volume and the older records is consistent with a lost association to the old policy, but the session has no pre-rebuild policy IDs for those volumes and no successful policy re-assignment to demonstrate causation. The source of the dashboard's PVC health display was not verified either. In particular, an early explanation based on absent Kubernetes PVC health annotations was later withdrawn: this controller did not run the health-monitor sidecar that would write them.

The counts also describe different inventories. The 25 older entries are **CNS records**, not a claim that every Kubernetes PVC had a matching CNS entry. The investigation separately found bound PV handles that did not appear in the sampled CNS listing. That discrepancy needs its own storage-owner review; a `Bound` PVC or a running pod does not prove that CNS has a usable record for its backing disk.

## The GitOps Change Arrived Later

At the time of the operations canary, production and UAT still showed the old datacenter setting. The operator asked again several hours later, and fresh checks showed that **all three clusters now had the new value**. ArgoCD was recorded as the last writer of the production and UAT ConfigMaps; their controllers had rolled, the old datacenter errors were absent in the checked window, and a production test PVC that had been Pending became Bound with its test pod Running. The investigator had patched only operations. The session did not independently inspect the Git commit or prove which writer last set the operations value.

This sequence is a reminder to timestamp cross-cluster claims. “Production is still broken” was true at one check, then became stale after another engineer's rollout. It is not a contradiction in the platform state, but it is a reason to re-check before reporting.

Read-only checks for the handoff can stay narrow:

```bash
kubectl --context <cluster-context> -n vmware-system-csi \
  get configmap vsphere-env-cm \
  -o jsonpath='{.data.VCENTER_VC_DATACENTERS}{"\n"}'
kubectl --context <cluster-context> -n vmware-system-csi \
  get deployment vsphere-csi-controller
kubectl --context <cluster-context> -n <test-namespace> get pod,pvc
```

Those checks establish the live configuration, controller status, and test workload state. They do not replace a review of the Git-owned configuration or vCenter/CNS records.

## Stop Before Turning Missing Metadata Into Data Loss

The vSphere Client's “Reapply Policy” action was greyed out, even for administrators. The session did **not** establish why, nor did it show a working policy-assignment path for an older volume. The operator chose to leave existing PVCs in place rather than force a metadata change. A future rebuild and reprovision was discussed, not performed or validated. No evidence here proves it is the only way to resolve the monitoring symptom.

That restraint matters: the examined StorageClass used `reclaimPolicy: Delete`. Deleting a bound claim can cause its dynamically provisioned backing volume to be deleted. Before any replacement, the storage and application owners need to reconcile the PV handle with CNS and the disk, confirm recoverable application data and a tested migration or restore path, and plan the change per workload. Never use a disposable CSI smoke test as permission to delete a production claim.

The verified outcome is deliberately narrower than “storage fixed”: **new provisioning worked again on the tested clusters after the datacenter configuration changed**. Existing-volume policy metadata and the monitoring display remained open; the session contains no old-volume repair, PVC rebuild, or post-rebuild health proof. Splitting those outcomes is the point of the note.

## References

- [Kubernetes persistent volumes and reclaiming](https://kubernetes.io/docs/concepts/storage/persistent-volumes/#reclaiming) — why claim deletion needs a data-protection plan.
- [Kubernetes StorageClass reclaim policy](https://kubernetes.io/docs/concepts/storage/storage-classes/#reclaim-policy) — the default and configured behavior for dynamic provisioning.
- [vSphere CSI CNS ExtendVolume Triage](/field-notes/vsphere-csi-cns-extendvolume-triage/) — a separate attachment and resize investigation using PV-to-CNS correlation.

The cluster, CNS, and rollout observations above come from the retained operator session. The public references describe storage behavior; they do not verify this environment's volume health.
