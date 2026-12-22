# Reproduce the measured sweep and isolated fault

Completed on December 22. Use Windows PowerShell in two windows. Check both RXE links ACTIVE. Start the responder and then the client with the same port and message size. Let both return before beginning the next pair. An automated loop experienced intermittent CM connection setup failure; manually paced invocations completed the measurements.

For the first 4 KiB sample:

```powershell
# Responder:
multipass exec hpc-gpu02 -- timeout 90s ib_write_bw -d rxe0 -R -p 18601 -s 4096 -n 1000 -t 16 -Q 1 --report_gbits
# Client, separate window:
multipass exec hpc-gpu01 -- timeout 45s ib_write_bw -d rxe0 -R -p 18601 -s 4096 -n 1000 -t 16 -Q 1 --report_gbits 10.97.0.33
```

Repeat three successful invocations per size, using these size and port pairs as recorded in the experiment:

| Bytes | Ports on both sides |
|---:|---|
| 4096 | 18601, 18602, 18630 |
| 65536 | 18631, 18632, 18633 |
| 262144 | 18634, 18635, 18636 |

Port 18603 failed at connection setup and was excluded from the measurements. Select fresh unused ports on a future rerun. Keep tcpdump off during timed runs. Verify CQ moderation 1, TX depth 16, MTU 1024 and one QP; retain failures separately. Record median of three average throughput readings and min–max range. The successful samples and configuration are in [bandwidth-sweep.csv](bandwidth-sweep.csv).

## B. Isolate a missing RDMA device

Wait until benchmarks finish. Run the following in Windows PowerShell. This removes ONLY the test RXE device on the responder, not the Ethernet NIC, IP route, kernel module, or K3s network. Run the restore commands even if the expected failure differs.

```powershell
multipass exec hpc-gpu01 -- ping -c 2 -W 2 10.97.0.33
multipass exec hpc-gpu02 -- sudo rdma link delete rxe0
multipass exec hpc-gpu01 -- ping -c 2 -W 2 10.97.0.33
multipass exec hpc-gpu02 -- timeout 10s ib_write_lat -d rxe0 -R -s 64 -n 100
# Save the actual error.
multipass exec hpc-gpu02 -- sudo rdma link add rxe0 type rxe netdev eth0
multipass exec hpc-gpu02 -- rdma link show rxe0/1
```

When ACTIVE, launch the responder and then client in separate PowerShell windows, with the same 64-byte/100 iteration baseline and a fresh matching service port:
```powershell
multipass exec hpc-gpu02 -- timeout 90s ib_write_lat -d rxe0 -R -p 18650 -s 64 -n 100
multipass exec hpc-gpu01 -- timeout 45s ib_write_lat -d rxe0 -R -p 18650 -s 64 -n 100 10.97.0.33
```
Observed on December 22: ping survived, device lookup failed, adapter returned ACTIVE, and 100 writes completed. See [evidence](EVIDENCE.md). Finally verify all K3s nodes still Ready if desired. Real hardware and design capstone are separate.
