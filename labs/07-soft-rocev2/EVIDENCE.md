# Verified Soft-RoCEv2 evidence (sanitized console extracts)

## Controlled sweep
Client and responder reported matching results. Per-run settings: RXE rxe0, RC, 1 QP, TX depth 16, CQ moderation 1, RDMA MTU 1024, 1000 iterations.

| Port | Bytes | Peak Gb/s | Avg Gb/s | MsgRate Mpps |
|---:|---:|---:|---:|---:|
| 18601 | 4096 | 0.43 | 0.39 | 0.011815 |
| 18602 | 4096 | 0.54 | 0.38 | 0.011596 |
| 18630 | 4096 | 0.44 | 0.38 | 0.011668 |
| 18631 | 65536 | 0.55 | 0.53 | 0.001011 |
| 18632 | 65536 | 0.56 | 0.55 | 0.001054 |
| 18633 | 65536 | 0.57 | 0.55 | 0.001052 |
| 18634 | 262144 | 0.59 | 0.58 | 0.000276 |
| 18635 | 262144 | 0.59 | 0.58 | 0.000275 |
| 18636 | 262144 | 0.59 | 0.57 | 0.000271 |

On port 18603 the client did not reach the measurement phase:
```text
Unexpected CM event bl blka 8
 Unable to perform rdma_client function
 Unable to init the socket connection
Client stopped
```
The responder was waiting. Manual retry and subsequent tests completed; this does not establish root cause.

## Device-only fault and recovery (December 22)

Before and during fault:
```text
link rxe0/1 state ACTIVE physical_state LINK_UP netdev eth0
2 packets transmitted, 2 received, 0% packet loss, time 1002ms
rtt min/avg/max/mdev = 0.698/1.266/1.834/0.568 ms
```
Deleted only rxe0 on responder, not eth0. Repeat:
```text
2 packets transmitted, 2 received, 0% packet loss, time 1001ms
rtt min/avg/max/mdev = 0.574/1.126/1.678/0.552 ms
 Did not detect devices
 If device exists, check if driver is up
 Unable to find the Infiniband/RoCE device
```
Recreated adapter and verified:
```text
link rxe0/1 state ACTIVE physical_state LINK_UP netdev eth0
```
RDMA latency retest (64 bytes, 100 iterations, fresh service port 18650):
```text
#bytes #iterations t_min[usec] t_max[usec] t_typical[usec] t_avg[usec] t_stdev[usec] 99%[usec] 99.9%[usec]
client:
64      100          99.36       326.45      182.43          183.69      40.82       326.45     326.45
responder:
64      100          81.67       345.31      178.70          183.81      44.40       345.31     345.31
```
Functionality recovered; performance parity has not been demonstrated. No production information or raw credentials included.
