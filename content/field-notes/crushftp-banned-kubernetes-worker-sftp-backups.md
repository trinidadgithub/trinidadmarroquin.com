+++
title = 'The SFTP Port Was Open. CrushFTP Had Banned the Worker.'
date = 2026-12-08T00:00:00-06:00
draft = false
description = 'Tracing failed OpenBao snapshot uploads past a successful TCP handshake to persistent CrushFTP worker-IP bans, and validating targeted recovery without weakening global protection.'
tags = ['kubernetes', 'crushftp', 'sftp', 'backup', 'networking', 'incident-response']
categories = ['field-notes']
+++

The OpenBao backup Job could authenticate to OpenBao and create a local Raft snapshot. Uploading it to SFTP failed almost immediately: `Connection closed by remote host`. A TCP port check to the destination succeeded. That was not a contradiction. A TCP listener can accept a connection and still close it before the SSH/SFTP protocol is usable.

The first temptation was to treat this as a firewall problem, especially because the same operations cluster had recently needed an NTP source change. I separated the paths instead. This failure was on an SFTP service port, not UDP/123. A worker-side packet capture showed the connection establishing and the remote end closing it. The network team's observed sessions were allowed; the review of a proposed new firewall rule was about the requested CIDR notation, not evidence that the existing SFTP flows were being denied. Neither a successful `nc` nor an allow log proved SFTP authentication would work.

## Follow the Connection to Its Actual Owner

The destination's SSH daemon was not the service on the SFTP port. The listener belonged to a Java-hosted CrushFTP instance. That shifted the next question from Linux `sshd` and network policy to CrushFTP's own access controls. The evidence became decisive when its application log recorded a denial shaped like this at the same instant the backup pod logged a closed connection:

```text
backup pod: Connection closed by <sftp-host> port <sftp-port>
CrushFTP:   DENIAL ... BANNED IP CONNECTION TERMINATED ... <worker-egress-ip>
```

The pod-side log and server-side denial coincided to within milliseconds for inspected failures. Another worker could reach the SFTP banner; two workers could not. The persistent application configuration contained two exact-IP deny entries for those workers, each labeled `password attempts`, introduced on different dates. An unrelated older deny entry also existed. This was evidence for why the *current* SFTP sessions were closed. It did not prove which workload generated the original failed attempts.

That distinction matters with Kubernetes egress. CrushFTP saw worker source addresses, not the transient backup pod address. A ban on one node's source IP can affect any workload using that egress identity. The two recorded ban timestamps were close to the scheduled backup-rotation time, which made the rotation job a lead; matching clock times alone did not identify its authentication behavior or establish the exact trigger.

The diagnostic commands were deliberately layered. In an authorized investigation, a connection test and a protocol test answer different questions:

```bash
nc -vz -w 5 <sftp-host> <sftp-port>          # TCP handshake only
ssh-keyscan -T 5 -p <sftp-port> <sftp-host> # server SSH banner/key, not login
```

CrushFTP's denial log and a targeted, redacted view of its persistent IP restrictions then answer whether the application itself rejects the source. Avoid publishing a raw `prefs.XML`: it can contain unrelated access settings and secrets. Checking whether a worker IP is in a deny entry is not a reason to print the whole configuration or disable banning.

## Target the Two Bans, Preserve the Rest

After the backup credential was verified with its owner, the operator took an approved maintenance path: preserve a checksum-matched copy of `prefs.XML`, stop CrushFTP, verify the Java process and listeners had actually exited, remove only the **two** exact deny blocks, validate XML syntax and the diff, and start the service again. No broad subnet exemption, global password-hammering change, or unrelated deny removal was part of the change.

The stop itself supplied a trap. `systemctl is-active` said `failed`, but the Java process was gone and its listeners were closed. Its main process had exited with status **143** while the stop script completed successfully. The operator checked the process and sockets before editing offline; a service-state word alone would not have been enough to establish that the configuration was no longer in use. The recorded diff removed only the intended deny entries.

After restart, protocol negotiation worked from all three workers, including the two previously banned addresses. That was stronger than `nc` returning success, but it still was not a backup. The operator ran one manual OpenBao backup Job using the existing CronJob definition. The Job completed on a previously banned worker, the application log reported successful SFTP login and transfer, and both ends reported **938,629 bytes** for that snapshot. A matching size and remote transfer-complete log establish delivery for that attempt; they are not a restore test or an independently compared source/destination hash.

## Why This Was a Temporary Recovery

The next scheduled backup succeeded. After the scheduled rotation Job ran the following morning, a new exact-worker ban appeared and later backups failed again. The record connects the renewed connection failures to the new persistent ban. It does not prove exactly why the rotation's sessions were counted as password attempts; the rotation logs also showed separate path and shell-arithmetic errors. Those require their own analysis before treating another ban removal as a durable fix.

The immediate failure was identified at the application boundary: CrushFTP was terminating SFTP sessions from banned worker addresses. The precise source of the failed password attempts remained unresolved, and the next scheduled run showed the risk of a recurrence. The operational proof chain was TCP allowed → SSH banner denied by the application → exact deny records identified → targeted change → SSH negotiation → remote backup evidence → scheduled-run check. Stopping at any earlier green check would have called this incident closed too soon.

## References

- [OpenBao Raft snapshot command](https://openbao.org/docs/commands/operator/raft/#snapshot) — the local snapshot is one stage of the backup, not remote persistence.
- [Kubernetes CronJobs](https://kubernetes.io/docs/concepts/workloads/controllers/cron-jobs/) — scheduled backup and rotation are distinct recurring workloads.

The denial timestamps, exact-IP entries, service stop behavior, and transfer result are from the operator's retained logs and configuration inspection. No public product page is used as a substitute for that site-specific evidence.
