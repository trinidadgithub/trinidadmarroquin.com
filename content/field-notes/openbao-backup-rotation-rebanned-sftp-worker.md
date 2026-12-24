+++
title = 'The OpenBao Backup Worked. Rotation Broke the Next One.'
date = 2026-12-08T00:00:00-06:00
draft = false
description = 'An OpenBao backup timeline in which one successful Raft snapshot upload was followed by broken SFTP retention commands, a recurring worker-IP ban, and failed scheduled backups.'
tags = ['openbao', 'kubernetes', 'backup', 'sftp', 'cronjob', 'incident-response']
categories = ['field-notes']
+++

A green OpenBao backup Job answered one question: *could this run take a snapshot and put it on the SFTP destination?* It did not answer the next one: *would scheduled backups and retention still work after the rotation Job ran?* The next day's evidence separated those answers sharply.

The original failure had already been traced to CrushFTP's persistent bans on two Kubernetes worker egress addresses. The [SFTP investigation](/field-notes/crushftp-banned-kubernetes-worker-sftp-backups/) describes that layer and the targeted ban removal. After that change, a manual backup Job ran on a previously banned worker. It authenticated to OpenBao, generated a Raft snapshot, and uploaded it. The Kubernetes Job reached `Complete`; the destination recorded a successful login and transfer of the same **938,629-byte** file. This was transfer evidence for one backup, not proof of a restore.

At **00:00 UTC** the following scheduled backup also completed. Then the daily rotation Job started at about **03:45 UTC**. That Job failed; the backup Jobs at 04:00, 08:00, and 12:00 failed too. Inspecting only the earlier successful Job would have missed the recurring failure path.

## Separate Snapshot, Transport, and Retention

The earlier failed backup pods had successfully authenticated to OpenBao and written local Raft snapshots. Their SFTP connections closed during upload, so the existence of a local `.snap` file did not mean a remotely retained backup existed. After the ban change, both the manual run and the midnight scheduled run reached the destination. The recurring failure came after rotation was introduced into the sequence.

The useful first pass is to read the two CronJobs and their Jobs separately, then follow one backup log and one rotation log:

```bash
kubectl --context <context> -n <namespace> get cronjobs
kubectl --context <context> -n <namespace> get jobs --sort-by=.metadata.creationTimestamp
kubectl --context <context> -n <namespace> logs job/<backup-job> --all-containers=true --timestamps=true
kubectl --context <context> -n <namespace> logs job/<rotation-job> --all-containers=true --timestamps=true
```

These are illustrative read-only queries. The observed schedules were every four hours for backup and daily for rotation. A `Complete` Job establishes that its container's success condition was met; destination-side file evidence and a restore rehearsal are separate checks. [OpenBao's Raft snapshot documentation](https://openbao.org/docs/commands/operator/raft/#snapshot) describes what a snapshot represents; it does not verify this SFTP copy.

## Rotation Had Two Visible Software Failures

The rotation log showed a path built by **prepending the daily directory to a name that already included that directory**. In sanitized form:

```text
listed:   backups/cluster/daily/snapshot.snap
requested deletion: backups/cluster/daily/backups/cluster/daily/snapshot.snap
```

The SFTP `rm` attempts in the retained logs failed. This was a retention defect: the log did not demonstrate successful pruning of those older remote backups. A safe code review would determine whether an SFTP listing returns basenames or path-qualified names, normalize that contract once, and test the resulting paths without deleting real snapshots. It would not repair the failure by indiscriminately removing files.

Both retained rotation pods also exited with a shell error resembling:

```text
sh: 0
0: bad number
/scripts/rotate.sh: line 101: arithmetic syntax error
```

That establishes an arithmetic failure at the reported line. The script itself was **not available** in the supplied files, so its exact expression cannot be named as the root cause. One *possible* pattern is `COUNT=$(grep -c pattern file || echo 0)`: on no match, `grep -c` prints `0` and returns 1, then `echo 0` adds a second zero. That is a hypothesis for code review, not a reproduction of the deployed rotation script. The malformed deletion path and arithmetic error are independently visible; neither requires guessing the script's implementation.

## The Ban Came Back

The destination configuration recorded a fresh deny entry at **03:45:28 UTC**, labeled `password attempts`, for the worker that ran the rotation pods. The scheduled backup at midnight had worked; the rotation Job began around 03:45; the later backups failed. The order makes the rotation window the highest-priority place to investigate the new ban. It does **not** prove that a failed `rm` counted as a failed password, or which login attempts crossed the server's banning threshold. Separate authenticated SFTP sessions, failed credentials, and the destination's authentication log need to be correlated before assigning that mechanism.

This is why simply removing a second ban would not be a complete recovery. The operator had already shown that removing the original bans let a manual backup succeed. The next scheduled cycle showed a different acceptance test: the backup must survive the rotation window without losing SFTP access, the rotation must prune the *intended* remote names, and a later backup must again be present on the destination. If rotation is paused during investigation, retention and destination capacity become an explicit temporary exception, not a silently working policy.

The source conversation ended with the rotation defects and renewed ban identified, plus follow-up work proposed for the backup owner. It did **not** show a patched `rotate.sh`, a second ban removal, sustained successful scheduled backups, or a restore test. The reusable lesson is to measure the whole backup pipeline across schedules: snapshot creation, remote delivery, retention behavior, authentication side effects, and a fresh successful backup after rotation. A single green Job proved only one link in that chain.

## References

- [OpenBao Raft snapshot operations](https://openbao.org/docs/commands/operator/raft/#snapshot) — snapshot save and restore are distinct operations.
- [Kubernetes CronJobs](https://kubernetes.io/docs/concepts/workloads/controllers/cron-jobs/) — recurring backup and rotation Jobs and their schedule boundaries.
- [The SFTP Port Was Open. CrushFTP Had Banned the Worker.](/field-notes/crushftp-banned-kubernetes-worker-sftp-backups/) — the earlier transport and application-ban evidence.

The Job statuses, timestamps, SFTP command paths, and new deny entry are from the retained operator transcript. The exact trigger of the renewed password-attempt ban remains an open question.
