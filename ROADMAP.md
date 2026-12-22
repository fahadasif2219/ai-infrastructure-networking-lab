# GPU Infrastructure Lab: From Linux Packets to a Training Fabric

This project builds from a repeatable packet-level lab to the design of a multi-rack GPU training fabric. The goal is to show how I build, verify, troubleshoot, and document infrastructure, and how I carry that evidence into design decisions at a larger scale.

## Start here

- **Verified:** Lab 5a, Linux packet flow. Direct and routed traffic, ARP, TTL, and a link failure with a verified recovery. See [Lab 5a](labs/05a-linux-packet-flow/README.md).
- **Verified:** [Lab 5b](labs/05b-kubernetes-service-path/README.md), cross-worker Kubernetes HTTP and Service-selector failure and recovery.
- **Verified:** [Lab 6](labs/06-local-gpu-inference/README.md), local Windows inference through Radeon DirectML with CPU comparison.
- **Verified locally:** [Lab 7](labs/07-soft-rocev2/README.md), software host-memory RDMA writes, UDP 4791 capture, repeated throughput sweep and adapter fault recovery.
- **Not yet verified:** GPU visibility in Linux guests, hardware RDMA, NCCL benchmarks, or a physical training fabric.

## Progression and proof

| Stage | Question | Deliverable and evidence | Status |
| --- | --- | --- | --- |
| Linux packet path | Where does the frame stop, and what changes at a router? | Same-subnet and routed topology; ARP/ICMP captures; interface down/up; loss and recovery; TTL and MAC comparison | Verified locally |
| Kubernetes networking | Why is the Service unreachable when the application is healthy? | Cross-node pod-to-Service trace; DNS and EndpointSlice checks; selector failure, restoration, and repeat HTTP test | Verified locally |
| Software RDMA | Can two Linux nodes exchange data using RoCEv2? | Build RXE on two VMs if supported; save an RDMA write result, software-only bandwidth/latency baseline, and UDP 4791 capture; isolate a missing software RDMA device and repeat | Verified locally |
| Local GPU inference | Can the GPU execute a real workload, and when is it faster? | Windows DirectML profile, CPU comparison, image predictions, latency and throughput across batch sizes | Verified locally |
| Multi-GPU operations | Can multiple GPUs communicate, and what topology do they use? | Optional two-GPU rental; record host topology; run NCCL all-reduce for several message sizes and save the results and relevant transport logs | Planned, rental optional |
| Fabric design | How would the same operational checks scale to 128 GPUs? | HLD, link budget, failure-domain analysis, congestion policy, telemetry, rollout and acceptance tests | Design only |

## Current and future equipment

- **Available:** Windows laptop with AMD Ryzen 7 7730U and integrated Radeon tested through DirectML; Ubuntu Multipass VMs with basic connectivity and a verified namespace lab. A worker's name is not evidence of GPU access.
- **Next lab gate:** Evaluate hardware-backed RDMA and collective communication only on compatible hardware. The local RXE sweep and device-only functional recovery are verified. Keep Windows GPU access separate from Kubernetes GPU scheduling.
- **Optional free fallback:** A Colab notebook for one short workload, if a GPU is allocated. It doesn't replace Linux node administration or a multi-node fabric.
- **Optional hourly expansion:** A single host with two GPUs for an intra-host NCCL test. A separate multi-host exercise requires a provider-confirmed RDMA fabric and GPU/NIC support. Prepare the test and maximum spend first, export the evidence, then terminate the instance and check for retained storage charges.

## Capstone: a 128-GPU reference design

Use **16 example hosts × 8 GPUs**. Compare a routed Ethernet/RoCEv2 fabric with InfiniBand. Keep training traffic separate from management and storage in the design. Show the roles of the GPU, host, NIC, leaf, and spine and the path of a collective across racks.

Include an explicit link budget. For example, a leaf with eight 400 Gb/s host-facing links and four 400 Gb/s uplinks has 3.2 Tb/s down and 1.6 Tb/s up, a **2:1** ratio in one direction. After losing an uplink, that example becomes about **2.67:1**. These are illustrative link capacities, not measured throughput or a claim that this is the final leaf configuration.

Show how you would validate a link outage and a congestion event, and what you would check: error and discard counters, congestion marks and pause counters where applicable, link utilization, and collective completion time. Define how to decide whether a change is acceptable and when to revert it. Software RXE results do not establish physical NIC offload, switch behavior, GPUDirect RDMA, or distributed training performance.

## Terms and primary references

- [Linux RDMA / Soft-RoCE](https://github.com/linux-rdma/rdma-core/blob/master/Documentation/rxe.md): a software path for exploring RDMA over Ethernet. [perftest](https://github.com/linux-rdma/perftest) supplies reproducible RDMA microbenchmarks.
- [RoCE protocol overview](https://docs.nvidia.com/doca/sdk/rdma-over-converged-ethernet.pdf): RoCEv1 is Layer 2; RoCEv2 carries RDMA over routable IP/UDP. A supported GPU and RDMA NIC are separate requirements for GPUDirect RDMA.
- [Kubernetes EndpointSlices](https://kubernetes.io/docs/concepts/services-networking/endpoint-slices/): how to inspect the backends associated with a Service.
- [VXLAN RFC 7348](https://www.rfc-editor.org/info/rfc7348/) and [EVPN overlays RFC 8365](https://www.rfc-editor.org/info/rfc8365/): data-center overlay concepts. BGP EVPN and a Kubernetes overlay are not interchangeable.
- [IEEE 802.1Qbb PFC](https://1.ieee802.org/dcb/802-1qbb/) and [ECN RFC 3168](https://www.rfc-editor.org/info/rfc3168/): per-priority link pause and IP-level congestion signaling are different mechanisms.
- [NCCL operations and tests](https://docs.nvidia.com/multi-node-nvlink-systems/multi-node-tuning-guide/nccl.html): validate collective communication separately from application performance.

## What goes into each published lab

1. The question and why it matters in infrastructure operations.
2. Topology, prerequisites, and exact steps to reproduce.
3. Expected vs. observed results, with one or two cropped screenshots or sanitized captures.
4. A fault, what I ruled out, the smallest fix, and a post-change verification.
5. Limits, cleanup, and the next engineering question.

Keep private infrastructure details, credentials, kubeconfigs, tokens, and unreviewed captures out of the public repo. Mark evidence as **verified locally**, **verified on rented hardware**, or **design only**.
