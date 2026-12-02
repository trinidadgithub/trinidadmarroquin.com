+++
title = "A Slow Ping Wasn't Enough to Blame the Network"
date = 2026-12-02T00:00:00-06:00
draft = false
description = 'A read-only investigation of intermittent RTT spikes across Kubernetes VMs: host placement, misleading ping timing, kernel receive timestamps, and the limits of a CPU-scheduling hypothesis.'
tags = ['networking', 'vsphere', 'kubernetes', 'latency', 'performance', 'troubleshooting', 'observability']
categories = ['posts']
+++

An operator reported high latency between two RKE2 workers in a live data center. I started with the obvious question: was the network path actually slow? The first 50-packet checks showed **zero loss and sub-millisecond average round-trip time (RTT)**. That did not make the report false. Short bursts could still be hidden by an average, and later high-rate pings did show occasional large maxima.

The investigation became less about finding a large ping number and more about finding *where that number came from*. The two workers were VMs on the same ESXi host. The host was busier than its peers. Two other VMs were moved off it during the investigation. Jitter remained. Eventually, independent senders, same-host controls, kernel receive timestamps, and a scheduling probe gave a more useful answer than a host CPU percentage alone: short scheduling stalls were strongly associated with the observed RTT spikes. They did **not** prove that ESXi CPU-ready, rather than guest work or virtual networking, was the sole mechanism.

The investigation made no changes to production configuration or workloads; the guest-side probes wrote temporary measurement captures. The VM migrations were reported by the operator; I compared observations around them rather than initiating them.

## The First Layer Looked Healthy

The reported source and destination were both Ready Kubernetes workers. The route between them was direct on the guest's primary NIC. The interfaces showed the expected MTU and no obvious error or carrier-change pattern. The initial 50-packet ICMP samples had no loss, with averages of approximately **0.20 ms** in one direction and **0.26 ms** in the other. Existing TCP conversations also showed low measured RTT. Prometheus interface counters and the available alerts did not show a sustained link failure.

Those checks answered a narrow question: there was no continuously slow or lossy path during those short samples. They did not test every moment in the operator's report. Increasing the ping rate exposed occasional spikes, including a high maximum in one reverse-direction burst. The averages remained low. A screenshot of the maximum would have supported “there was a delay”; it could not identify whether the delay was on the wire, in a virtual switch, in the guest kernel, or in the process measuring it.

## The Busy Host Was a Lead, Not a Verdict

Both reported workers were placed on one ESXi host. In a one-hour vCenter sample, that host averaged **63.10% CPU**, reached **77.93%**, and was busier than the other three hosts. Other VMs on it were larger CPU consumers than either investigated worker. Per-VM CPU-ready figures were relatively low, with observed maxima of a few percent. Those host-wide averages and ready measurements did not resolve a stall lasting tens of milliseconds.

The operator then reported moving two unrelated VMs off the host. A later 15-minute host average was about **53.1%**. Those are different time windows, so the roughly ten-point difference is evidence of lower sampled load after the move, not a controlled measurement of how much latency the move removed. It was worth repeating the path test under the new placement.

The first post-migration 50-packet run from source to destination still contained an isolated **99 ms** maximum. Longer repeats were mostly sub-millisecond on average, with intermittent smaller outliers; the reverse path looked cleaner in that round. There was no persistent latency regression, but I could not claim the migration had cured the intermittent spikes. I also could not infer that every spike was ESXi scheduler delay just because the host had been busy.

## The Measurement Could Stall Too

At higher ping rates, gaps of roughly **30–75 ms** appeared before some outliers, followed by near-zero gaps as replies were read in a batch. That pattern raises a measurement question: was `ping` delayed before it sent or processed the packet? A userspace timestamp and a userspace read can include the measuring process's own scheduling delay. Loopback pings were clean during a later test, but the processes still failed to maintain their intended high send rate exactly. Neither observation alone proved an ESXi cause.

To separate part of the receive path from userspace wake-up, I inspected a single-process ICMP probe that requested Linux `SO_TIMESTAMPNS` and used `recvmsg()` to retrieve the **kernel receive timestamp**. The probe recorded a userspace timestamp immediately before `sendto()` and paired replies by sequence. Linux's [socket timestamp documentation](https://man7.org/linux/man-pages/man7/socket.7.html) explains that `SCM_TIMESTAMPNS` is delivered with the received packet, before the process necessarily gets around to reading it. This is a better boundary for the receive side; it is still not a physical-wire timestamp or a kernel transmit timestamp.

The tool itself needed scrutiny. An early multi-process attempt had fallback timestamps or mismatched replies and was discarded. A later capture wrote a CSV for each path, but its column called `rtt_us` and its summary called `avg_us` even though the code subtracted two **nanosecond** timestamps without converting them. Reading `19,984,188` as microseconds would invent a 20-second RTT; dividing by one million gives **19.984 ms**. Another attempt streamed per-packet output over SSH and interfered with the sender, so it was replaced by local capture followed by file retrieval. A test result is only as trustworthy as the units and backpressure of the test that produced it.

## A Control Matrix Narrowed the Failure Boundary

The clean two-minute captures sent roughly **6,001 probes per path** at 20 ms intervals. I recomputed these summaries from the saved CSV timestamps, using nanoseconds for the RTT column:

| Path | Median RTT | 90th percentile | RTTs above 5 ms | Maximum |
| --- | ---: | ---: | ---: | ---: |
| Source worker → reported target | 0.114 ms | 0.189 ms | 9 | 19.984 ms |
| Independent worker on another ESXi host → reported target | 0.236 ms | 0.350 ms | 14 | 13.313 ms |
| Worker on the target's ESXi host → source worker, also on that host | 0.130 ms | 0.240 ms | 14 | 24.192 ms |

Every probe in those three saved captures had a matching kernel timestamp; none was recorded as lost. The independent sender saw spikes toward the *same destination* as the original source. The same-host control spiked too, on a path that did not require the external physical network fabric between ESXi hosts. Together these observations make a **fabric-only** explanation inadequate. They do not eliminate virtual-switch or guest networking effects.

I compared the packet times with a separate 10 ms sleep probe on four workers. That probe logged when its wake-up exceeded the requested interval by more than 2 ms. The target worker logged **81 such stalls**, with a maximum of **23.8 ms** in the same two-minute window. The two paths aimed at that worker had **9** and **14** RTT spikes above 5 ms respectively, many clustered within tens of milliseconds of its sleep-probe stalls. The same-host control showed comparable clustering around a stall on its own target. Independent senders and a network-independent sleep measurement made scheduling delay a stronger explanation than a single `ping` maximum had been.

There are limits even here. The sleep probe timestamps the *start* of each sleep, while the excess delay appears at wake-up; an exact matching count depends on how that interval is aligned with a packet's send and receive times. The ICMP probe records a userspace pre-send timestamp, so source scheduling before `sendto()` can still inflate its RTT. Kernel receive timestamping narrows the receive-side ambiguity, not the entire round trip. I would not turn one correlation threshold into a vendor-confirmed root cause.

## Where the Evidence Stopped

The most defensible conclusion is that the intermittent latency was **associated with short host/guest scheduling stalls**, particularly around the destination worker. It was not a sustained, lossy network path. Same-host spikes argue against physical fabric as the sole explanation. The captures do not identify whether the pauses originated in ESXi CPU scheduling, guest CPU contention, interrupt handling, or a host-side virtual-network path. Coarse vCenter CPU-ready samples and low guest steal time do not resolve a 10–20 ms event. A high-resolution host CPU-ready/co-stop trace synchronized with a spike, plus workload and virtual-NIC evidence, would be needed for a more specific claim.

That boundary mattered operationally. Moving VMs lowered the observed host average but did not erase the outliers. The original report's application, metric definition, and exact impact window were not established in the retained record, so these probes cannot measure an application recovery. Changing host power policy or tuning CPU allocation on the strength of a ping maximum would have skipped over measurement artifacts and untested alternatives. The useful output was a repeatable, timestamped pattern and a narrower next question for the virtualization team—not a declaration that the network fabric, host scheduler, or guest was definitively at fault.

## References

- [Linux `socket(7)` timestamp options](https://man7.org/linux/man-pages/man7/socket.7.html) — `SO_TIMESTAMPNS` and `SCM_TIMESTAMPNS` receive-time semantics.
- [Linux kernel timestamping documentation](https://docs.kernel.org/networking/timestamping.html) — software receive timestamps versus transmit and hardware timestamping boundaries.
- [Kubernetes node resource management](https://kubernetes.io/docs/concepts/configuration/manage-resources-containers/) — background on requested CPU versus consumption; the timing analysis here comes from the saved probe captures, not Kubernetes scheduling events.

The host utilization and placement observations came from the incident's read-only vCenter and guest inspection. The numerical kernel-timestamp summaries above were recalculated from retained local captures, not inferred from the documentation links.
