# Lab 5a evidence and incident notes

Run recorded December 21, 2026 in one Ubuntu Multipass VM. These are excerpts and transcriptions of lab output, not screenshots. Capture times, MAC values, and unrelated terminal details are omitted. The IPs below belonged to disposable network namespaces.

## Direct path baseline and address resolution

- Ping summary: `3 packets transmitted, 3 received, 0% packet loss`.
- Route lookup: `10.10.0.2 dev veth-red src 10.10.0.1` with no gateway.
- The first capture had three echo requests and three replies.
- After clearing red's single neighbor entry for blue, the next capture showed:

| Order | Ethernet delivery | Observed message |
| --- | --- | --- |
| 1 | Red → broadcast | ARP who-has 10.10.0.2, tell 10.10.0.1 |
| 2 | Blue → red | ARP reply for 10.10.0.2 |
| 3 | Red → blue | 10.10.0.1 > 10.10.0.2, ICMP echo request |
| 4 | Blue → red | 10.10.0.2 > 10.10.0.1, ICMP echo reply |

## Incident: peer interface disabled

1. **Fault injected:** Brought down only blue's veth interface. The VM connection was not touched.
2. **Evidence:** Red showed `<NO-CARRIER,BROADCAST,MULTICAST,UP>` and `state DOWN`. No replies arrived in the follow-up ping.
3. **Diagnosis:** Red was administratively enabled, but its veth peer was down. Changing IPs or routes would not restore carrier.
4. **Fix and retest:** Brought blue's interface back up. The repeated ping worked. The precise post-fix count was not saved, so no recovery count is claimed.

## Routed path: controls and packet headers

Both gateway pings passed. Before adding a route, red reported `Network is unreachable` for the destination. After adding the forward and return routes, ping still failed until forwarding was enabled in the router namespace. With forwarding enabled, the end-to-end ping recorded **1/1 received, 0% loss, reply TTL 63**.

| Packet | Capture facing red | Capture facing blue |
| --- | --- | --- |
| Request: 10.20.1.2 → 10.20.2.2 | TTL 64; red MAC → router MAC | TTL 63; router MAC → blue MAC |
| Reply: 10.20.2.2 → 10.20.1.2 | TTL 63; router MAC → red MAC | TTL 64; blue MAC → router MAC |

The sides were captured in two separate pings, not as a simultaneous trace of the same packet. Compare direction and fields, not ICMP identifiers. Blue originated a new reply at TTL 64; no individual packet's TTL increased.
