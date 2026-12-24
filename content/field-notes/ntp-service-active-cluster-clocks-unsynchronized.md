+++
title = 'The NTP Service Was Active. The Cluster Clocks Were Not Synchronized.'
date = 2026-12-08T00:00:00-06:00
draft = false
description = 'An RKE2 fleet time-synchronization investigation: service state versus clock state, failed public NTP, measured offsets, internal sources, and control-plane maintenance gates.'
tags = ['kubernetes', 'rke2', 'ntp', 'time-synchronization', 'etcd', 'operations']
categories = ['field-notes']
+++

I started by checking whether an RKE2 worker was running NTP. `systemd-timesyncd` was active, and `timedatectl` said NTP was enabled. The same output said the **system clock was not synchronized**. Its selected Ubuntu NTP server had a packet count of zero. An active time service was not an active time source.

The first read-only checks were small:

```bash
timedatectl status
timedatectl show -p NTP -p NTPSynchronized -p CanNTP
timedatectl timesync-status
systemd-analyze cat-config systemd/timesyncd.conf
```

The distinction is `NTP=yes` versus `NTPSynchronized=no`. The effective configuration did not specify an enterprise `NTP=` source; the node was trying the Ubuntu public fallback. Journals showed repeated UDP/123 timeouts to public IPv4 servers. The selected IPv6 server was unroutable from that node, but IPv6 alone could not explain the failure: IPv4 attempts timed out too. We did not have a packet-path capture establishing which firewall or device dropped them.

## One Worker Was Not the Whole Scope

The operator's initial per-node status table showed the same combination—NTP enabled, synchronization false, public fallback selected—on **all 12 nodes** of this operations cluster: three etcd, three control-plane, three worker, and three monitor nodes. That established a fleet condition in the sampled cluster, not an enterprise-wide outage. Two older clusters inspected separately were synchronized to public NTP, so I did not generalize the failure to every site or blame the time daemon itself.

Retained journals showed earlier successful contacts on the first worker. Across the 12 nodes, the last apparent stretch of repeated timeouts began in a roughly **52-minute span on July 21**, with later timeouts continuing through the December investigation. That is a useful window for the network team to inspect policy changes. It is **not** proof that every clock had been continuously unsynchronized since July: routine successful polls need not create the same journal entry, and retention and daemon restarts change what the logs can show. A file timestamp under `/var/lib/systemd/timesync/` was not a substitute for a recorded successful synchronization either.

I also checked the fleet-audit tool before trusting its summary. Its status query invoked `ssh -n ... 'bash -s'` **and** tried to feed the remote script through a heredoc. `ssh -n` redirects stdin away from the heredoc, so the collected `status.txt` for an inspected node was empty; the resulting `UNKNOWN` fields and `TIMESYNCD_NOT_ACTIVE` labels were not valid current-state measurements. Its separately fetched journal still contained historical events. The initial per-node `timedatectl` table and individual host checks, not those broken status fields, supported the synchronization finding. When a loop must protect its input file, `ssh -n host 'timedatectl ...'` works for a direct remote command; a remote `bash -s` that consumes a script on stdin must instead be supplied that script intentionally.

## Measure the Correction Before Applying It

The operator chose two internal time sources and measured them from each node before changing configuration. The local offset probe used the NTP timestamps `t1` (client send), `t2` (server receive), `t3` (server send), and `t4` (client receive):

```text
estimated offset = ((t2 - t1) + (t3 - t4)) / 2
network delay    = (t4 - t1) - (t3 - t2)
```

The probe checked response mode, stratum, leap status, and the echoed originate timestamp. These are estimates from a client/server exchange, not a guarantee about one-way delay. The three workers initially measured approximately **3.85, 19.91, and 43.64 seconds ahead** of the internal sources. Other surveyed nodes included control-plane and etcd offsets of tens of seconds. That magnitude changed the maintenance decision: a multi-second clock correction on a busy worker deserved a canary and workload gate; on an etcd voter or API server it deserved a quorum and leadership gate as well.

The observed worker configuration used a drop-in rather than modifying the packaged file. The following is a *redacted shape* of that configuration; substitute only approved, reachable internal sources:

```ini
# /etc/systemd/timesyncd.conf.d/99-enterprise-ntp.conf
[Time]
NTP=
NTP=<internal-ntp-a> <internal-ntp-b>
FallbackNTP=
FallbackNTP=<internal-ntp-a> <internal-ntp-b>
```

After a controlled restart of `systemd-timesyncd` on the canary, the journal recorded contact and initial synchronization with an internal server. `timedatectl` then showed `NTPSynchronized=yes` and a nonzero packet count. The worker remained Ready, its RKE2 agent active, and representative system pods running. The other two workers received the same staged checks. Later samples showed their offsets down to microseconds or sub-millisecond levels. A first post-restart sample on one worker still displayed a roughly 20-second offset after one packet; I waited for additional polls rather than treating the first `yes` as the end of validation.

## Control-Plane Time Has a Different Blast Radius

The cluster's later survey showed several control-plane and etcd nodes still tens of seconds off while the workers had been corrected. For server roles, I would check etcd membership and endpoint health on the *remaining* members before taking any one down, then confirm the Kubernetes API and leader-election leases during its return. The session exposed a useful trap: stopping `rke2-server` on one control-plane host did not immediately stop its static control-plane containers. A single `systemctl` result did not describe all processes still serving that role.

A `/readyz` failure through the Rancher proxy also had to be separated from a direct check against the surviving API servers. After the controlled maintenance of one master, the operator observed it synchronized and returned to service. Later, the operator reported the etcd servers completed, and a three-member listing with a healthy queried endpoint was captured. The transcript does not include a single complete, post-remediation NTP and application-health table for all 12 nodes. I would not turn those role-specific checks into an independently verified claim that every node's time and every workload remained healthy indefinitely.

What this investigation changed for me was the definition of “NTP enabled.” For a Kubernetes fleet, I want the selected source, successful exchanges, current synchronized state, and measured offset—not just a running service. For an etcd or control-plane correction, I also want the *other* members healthy before a step and the repaired member verified afterward. The historical July timeout pattern was a strong lead for network-policy review; the internal-source canary was a verified recovery path for the workers. Those are related observations, not the same proof.

## References

- [systemd `timesyncd.conf` and drop-in precedence](https://www.freedesktop.org/software/systemd/man/latest/timesyncd.conf.html) — `NTP=`, `FallbackNTP=`, and list-reset behavior.
- [etcd maintenance headroom](/field-notes/etcd-healthy-endpoints-zero-maintenance-headroom/) — related control-plane quorum investigation.

The fleet status, offsets, and post-canary observations above come from the operator's retained session output and local audit/offset files; public references describe the mechanisms, not this environment's clocks.
