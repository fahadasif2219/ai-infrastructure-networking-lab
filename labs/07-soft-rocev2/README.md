# Lab 7 — Soft-RoCEv2 transport validation

**Status: completed locally — transport, bandwidth sweep and intentional functional recovery verified.**

## Engineering question

Can two Linux nodes establish a Reliable Connected (RC) RDMA queue pair over Ethernet, transfer data and produce independent packet evidence? This exercise uses software RXE on two Ubuntu VMs running on a single Windows laptop. It measures host-memory RDMA, not hardware acceleration or distributed GPU training.

```mermaid
flowchart LR
  A["gpu01: client<br/>host memory · 10.97.0.12"] --> B["rxe0 / eth0"]
  B -->|"IPv4 / UDP 4791"| C["Virtual Ethernet"]
  C --> D["eth0 / rxe0"]
  D --> E["gpu02: responder<br/>host memory · 10.97.0.33"]
  D -.-> F["tcpdump"]
```

Both workers use Ubuntu 24.04, kernel 6.8.0-155-generic. The K3s control plane was not involved in the data path. The names GPU01/02 are VM names, not evidence of passed-through GPUs.

**Terms:** RDMA (Remote Direct Memory Access) describes access to registered remote memory using RDMA operations. RoCEv2 transports those operations over IP/UDP/Ethernet. RXE implements the software path, so CPU and virtualization overhead remain. A queue pair (QP) contains send/receive queues; RC is Reliable Connected transport. The RDMA connection manager (rdma_cm) manages connection establishment. Transmit depth limits work outstanding; completion queue moderation changes completion reporting.

## Build and verify

Commands were run from Windows PowerShell using Multipass. The RXE module was initially missing. The matching extra package was available; installing it on each worker and loading the module resolved that prerequisite without a kernel upgrade or reboot.

```powershell
multipass exec hpc-gpu01 -- ip route get 10.97.0.33
multipass exec hpc-gpu02 -- ip route get 10.97.0.12
# Verify both paths use eth0 first.
multipass exec hpc-gpu01 -- sh -c 'sudo apt-get install --no-install-recommends -y linux-modules-extra-$(uname -r)'
multipass exec hpc-gpu02 -- sh -c 'sudo apt-get install --no-install-recommends -y linux-modules-extra-$(uname -r)'
# Check distribution/kernel package availability before installing.
multipass exec hpc-gpu01 -- sudo modprobe rdma_rxe
multipass exec hpc-gpu02 -- sudo modprobe rdma_rxe
multipass exec hpc-gpu01 -- sudo rdma link add rxe0 type rxe netdev eth0
multipass exec hpc-gpu02 -- sudo rdma link add rxe0 type rxe netdev eth0
multipass exec hpc-gpu01 -- rdma link show rxe0/1
multipass exec hpc-gpu02 -- rdma link show rxe0/1
multipass exec hpc-gpu01 -- sudo apt-get install -y perftest
multipass exec hpc-gpu02 -- sudo apt-get install -y perftest
```

Both returned `link rxe0/1 state ACTIVE physical_state LINK_UP netdev eth0`. This is readiness, not end-to-end transfer proof. Do not add an already-existing device a second time.

## Experiment 1: latency baseline

In one PowerShell terminal, start gpu02 first. When waiting, start gpu01 in a separate terminal.
```powershell
# Responder:
multipass exec hpc-gpu02 -- timeout 90s ib_write_lat -d rxe0 -R -s 64 -n 100
# Client, in separate terminal:
multipass exec hpc-gpu01 -- timeout 45s ib_write_lat -d rxe0 -R -s 64 -n 100 10.97.0.33
```

| Run | Client typical (µs) | Client average (µs) | Client max (µs) | Responder typical (µs) |
|---|---:|---:|---:|---:|
| Baseline | 73.24 | 90.19 | 335.24 | 70.97 |
| Repeat with capture | 53.99 | 75.56 | 462.77 | 56.45 |

64-byte messages, 100 iterations, one RC QP, TX depth 1, RDMA MTU 1024. These short tests illustrate variance; they are not production tail-latency estimates.

## Experiment 2: transport evidence

Start in a third terminal and repeat the latency test while listening.
```powershell
multipass exec hpc-gpu02 -- sudo timeout 60s tcpdump -i eth0 -nn -c 6 udp port 4791
```
Selected lines (lab addresses only):
```text
IP 10.97.0.12.55410 > 10.97.0.33.4791: UDP, length 280
IP 10.97.0.33.55410 > 10.97.0.12.4791: UDP, length 280
IP 10.97.0.12.53701 > 10.97.0.33.4791: UDP, length 32
IP 10.97.0.33.53701 > 10.97.0.12.4791: UDP, length 20
6 packets captured
46 packets received by filter
0 packets dropped by kernel
```
The capture plus the working `rxe0` benchmark confirms RoCEv2 traffic. The capture was deliberately capped; zero kernel-reported capture drops do not establish zero network loss. The tool's “Transport type: IB” label is not proof of physical InfiniBand; the device and link type are RXE/Ethernet.

## Experiment 3: bandwidth pilot

```powershell
# Responder:
multipass exec hpc-gpu02 -- timeout 90s ib_write_bw -d rxe0 -R -s 65536 -n 1000 -t 16 --report_gbits
# Client:
multipass exec hpc-gpu01 -- timeout 45s ib_write_bw -d rxe0 -R -s 65536 -n 1000 -t 16 --report_gbits 10.97.0.33
```
| Message size | Average (Gb/s) | Peak (Gb/s) | CQ moderation |
|---|---:|---:|---:|
| 64 KiB | 1.28 | 1.30 | 1 |
| 4 KiB, first | 0.87 | 1.16 | 16 |
| 4 KiB, clean retry | 0.73 | 1.03 | 16 |

One QP, 1000 iterations, TX depth 16. See [pilot data](bandwidth-pilot.csv). These are individual pilots, not a controlled message-size sweep; completion moderation differs. No extrapolation to physical network capacity.

### Observed connection incident
The second trial of an attempted automated sweep failed during RDMA connection establishment (unexpected CM event 8, unable to initialize socket connection); the responder showed it was waiting. The operator suspected a mix-up of client and responder commands. Exact root cause was not independently demonstrated. Stopping the old loop and using a fresh port (18516) with the correct roles succeeded. This is evidence of recovery, not proof of a particular cause. 

## Experiment 4: repeated message-size sweep — completed December 22

Measured nine successful `ib_write_bw` invocations with 1,000 iterations each, one RC QP, TX depth 16 (client), CQ moderation 1, RDMA MTU 1024 bytes, and `rdma_cm`. Both ends reported matching throughput. No concurrent tcpdump. A fresh connection service port was used per invocation. The 4 KiB third trial failed to establish a connection during the automated sequence; the successful manually paced replacement used port 18630. Subsequent trials were run one at a time. The failure is not a zero-throughput point; it did not reach measurement.

| Message size | Trial 1 | Trial 2 | Trial 3 | Median (Gb/s) | Range (Gb/s) |
|---|---:|---:|---:|---:|---:|
| 4 KiB | 0.39 | 0.38 | 0.38 | 0.38 | 0.38–0.39 |
| 64 KiB | 0.53 | 0.55 | 0.55 | 0.55 | 0.53–0.55 |
| 256 KiB | 0.58 | 0.58 | 0.57 | 0.58 | 0.57–0.58 |

![Repeated software RoCEv2 bandwidth: each trial, median, and range](rdma-bandwidth.png)

Median write throughput increased from 0.38 to 0.58 Gb/s across the tested sizes, approximately 53%. Improvement tapered between 64 and 256 KiB. Larger messages can amortize fixed overhead, but the cause of the measured trend was not isolated. These are *successful invocation* results, not failure-rate estimates. The setup incident is recorded separately. Pilot throughput is not combined with this sweep because CQ moderation or experimental conditions differ. No physical NIC throughput, offload, congestion-management, or GPU-memory behavior was measured.

The sweep failed during setup on port 18603 with `Unexpected CM event ... 8`, `Unable to perform rdma_client function`, and `Unable to init the socket connection`. Fresh service ports did not eliminate the problem. A manually paced retry on port 18630 and six subsequent manually paced trials all completed. This documents a real operational symptom and successful workaround without claiming the exact cause was identified.

Raw measurements: [bandwidth-sweep.csv](bandwidth-sweep.csv). Reproduction: [RUNBOOK.md](RUNBOOK.md).

## Experiment 5: isolate loss of the software RDMA device — completed December 22

**Hypothesis:** Removing only receiver RXE should break the RDMA endpoint without disabling its Ethernet interface/IP connectivity.

| Phase | Action and evidence | Result |
|---|---|---|
| Baseline | Client and responder rxe0/1 ACTIVE; client ping to responder, 2/2 packets | 0% loss |
| Inject fault | Delete only responder rxe0, repeat client ping | 2/2, 0% loss |
| Isolate | Attempt ib_write_lat on receiver specifying rxe0 | No devices detected; unable to find InfiniBand/RoCE device |
| Restore | Recreate RXE on existing eth0 and inspect port 1 | ACTIVE / LINK_UP |
| End-to-end retest | Repeat 64-byte, 100-iteration RDMA write latency test using service port 18650 | Completed on both workers |

| Recovery run | Minimum (µs) | Typical (µs) | Average (µs) | Max (µs) |
|---|---:|---:|---:|---:|
| Client | 99.36 | 182.43 | 183.69 | 326.45 |
| Responder | 81.67 | 178.70 | 183.81 | 345.31 |

Client typical latency was higher than earlier 73.24 and 53.99 µs runs. This verifies restoration of **functionality**, not restoration of prior performance. The experiments were separated in time, on shared laptop resources; no causal performance diagnosis was established. If this were a production incident, a repeated performance baseline and telemetry would be required before declaring an SLA restored.

The precise takeaway: healthy IP reachability does not establish healthy RDMA device/transport readiness. Check the device, link state, connection establishment, and actual operations independently.

See [sanitized evidence](EVIDENCE.md) for the failure and successful retest. Only software RDMA is verified; physical RoCEv2, InfiniBand, GPU-direct and multi-host collectives are future validation.


## Primary references
- [Linux RXE](https://github.com/linux-rdma/rdma-core/blob/master/Documentation/rxe.md)
- [RDMA perftest](https://github.com/linux-rdma/perftest)
- [Meta's production RoCE training network](https://engineering.fb.com/2024/08/05/data-center-engineering/roce-network-distributed-ai-training-at-scale/)
