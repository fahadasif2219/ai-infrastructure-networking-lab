# AI Infrastructure Networking Lab

**Release v0.5: Linux, Kubernetes, local GPU inference, and software RoCEv2.** This portfolio starts with packet-level troubleshooting on a laptop and develops toward Kubernetes, RDMA, GPU operations, and a multi-rack AI fabric design. The release contains verified Linux, Kubernetes, local inference, and software RDMA results; planned modules are not represented as completed work.

## Start here

| Open | What you can review |
| --- | --- |
| [Lab 5a: Linux packet flow](labs/05a-linux-packet-flow/README.md) | Complete commands, two topologies, expected vs. observed results, and cleanup |
| [Packet evidence and incident notes](labs/05a-linux-packet-flow/EVIDENCE.md) | ARP → ICMP, a simulated link outage and recovery, and TTL across a router |
| [Lab 5b: Kubernetes Service path](labs/05b-kubernetes-service-path/README.md) | Three-node K3s, cross-worker HTTP, and a Service selector break/fix |
| [Lab 6: Local GPU inference](labs/06-local-gpu-inference/README.md) | DirectML execution evidence, CPU vs. Radeon latency, and MobileNetV2 throughput |
| [Lab 7: Soft-RoCEv2](labs/07-soft-rocev2/README.md) | RXE transport, repeated throughput sweep, UDP 4791 capture, device failure and recovery |
| [Kubernetes-to-GPU roadmap](ROADMAP.md) | Next milestones, hardware decision points, and the 128-GPU design scope |

![Direct and routed packet paths, with TTL in both directions](labs/05a-linux-packet-flow/lab-5a-topology.svg)

## What this release proves

- A direct Linux veth pair carried traffic between isolated network namespaces: **3 sent, 3 received, 0% loss**.
- The capture showed **broadcast ARP before unicast ICMP**. When the peer was disabled, the local interface stayed administratively UP but showed NO-CARRIER. Restoring the peer restored ping without changing IP addresses.
- In the no-NAT routed path, the **Ethernet headers changed, the IP endpoints stayed the same, and TTL fell from 64 to 63**. A reply is a new packet traveling in the opposite direction.

**Kubernetes incident:** On a three-node K3s cluster, an intentionally mismatched selector removed the web Service backend. DNS kept resolving, Service HTTP timed out, and direct Pod HTTP still returned 200. Restoring the selector restored the same Service request without restarting the web Pod.

**GPU inference:** The integrated Radeon executed MobileNetV2 through DirectML, and both backends agreed on the top prediction. On this laptop, CPU had lower single-photo median latency (3.78 vs. 9.36 ms) and higher throughput at every tested batch size.

**Software RoCEv2:** Two Ubuntu workers transferred host-memory RDMA writes using RXE; a UDP 4791 packet capture independently verified the transport. A controlled 9-run bandwidth sweep measured medians of 0.38, 0.55 and 0.58 Gb/s at 4, 64 and 256 KiB. Removing the receiver RXE adapter broke RDMA while ping stayed healthy; restoring RXE restored 100 RDMA writes (functional recovery, not latency parity).

![Controlled software RDMA throughput sweep](labs/07-soft-rocev2/rdma-bandwidth.png)

**Local validation milestone: complete.** Hardware RDMA, GPU collectives, and the fabric-design capstone remain future work.

Lab 5a used one Ubuntu Multipass VM. Lab 5b used two worker VMs and one control plane on the same laptop. Lab 6 ran on Windows, outside K3s. GPU access inside Linux guests, physical RoCE/InfiniBand, and distributed training are not verified.
