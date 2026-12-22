# Lab 5a: Follow a packet through Linux

**What I built:** On one Ubuntu Multipass VM, I used Linux network namespaces and virtual Ethernet cables to compare a direct connection with a routed connection. I used ping and tcpdump to verify the packet path and diagnosed a simulated link failure. This is a Linux networking lab, not a Kubernetes or GPU deployment.

![Direct and routed packet paths, including where TTL changes](lab-5a-topology.svg)

## 1. Same subnet: red talks directly to blue

A **network namespace** is an isolated network stack. Each namespace has its own interfaces, routes, and neighbor table. A **veth pair** is a virtual Ethernet cable: a frame sent into one end emerges from the other. Inside a Linux lab VM:

```bash
sudo ip netns add red
sudo ip netns add blue
sudo ip link add veth-red type veth peer name veth-blue
sudo ip link set veth-red netns red
sudo ip link set veth-blue netns blue
sudo ip -n red addr add 10.10.0.1/24 dev veth-red
sudo ip -n blue addr add 10.10.0.2/24 dev veth-blue
sudo ip -n red link set veth-red up
sudo ip -n blue link set veth-blue up
sudo ip -n red route get 10.10.0.2
```

`-n red` selects the namespace; `dev veth-red` selects the interface. The route lookup showed `dev veth-red src 10.10.0.1` with no `via`: no gateway is needed.

Start this capture in a second shell, then run the ping in the first:

```bash
# Shell 2: watch blue's end
sudo ip netns exec blue tcpdump -i veth-blue -nn -c 6 icmp
# Shell 1: send from red
sudo ip netns exec red ping -c 3 -W 2 10.10.0.2
```

**Observed:** 3 sent, 3 received, 0% loss. The capture showed 3 echo requests and 3 matching replies. `-i` selects the interface, `-nn` keeps addresses and ports numeric, `-c` limits the capture count, and `icmp` filters for ICMP packets.

### Prove ARP happens before a fresh ping

```bash
# Shell 2: start the capture first
sudo ip netns exec blue tcpdump -i veth-blue -enn -c 4 'arp or icmp'
# Shell 1: clear only blue's cached mapping in red, then ping once
sudo ip -n red neigh del 10.10.0.2 dev veth-red
sudo ip netns exec red ping -c 1 -W 2 10.10.0.2
```

**Observed:** Red broadcast an ARP request for blue's IP. Blue replied directly with its MAC. The ping request and reply then used unicast Ethernet. If the cached entry is already absent, the delete may report that it doesn't exist; run the ping anyway. `-e` shows Ethernet headers. A `STALE` neighbor entry means the mapping hasn't been confirmed recently, not that the link is broken.

### Break, diagnose, restore

```bash
sudo ip -n blue link set veth-blue down
sudo ip -n red link show dev veth-red
sudo ip netns exec red ping -c 3 -W 1 10.10.0.2
sudo ip -n blue link set veth-blue up
sudo ip netns exec red ping -c 3 -W 1 10.10.0.2
```

**Observed:** Red was still administratively `UP` but showed `NO-CARRIER` and operational `state DOWN`. Ping got no replies. Re-enabling blue restored ping without changing IPs. That isolated the issue to the link.

## 2. Different subnets: red reaches blue through a router

The original red–blue link stays in place. Two additional cables form the routed path; its destination uses a different IP.

```bash
sudo ip netns add router
sudo ip link add red-rtr type veth peer name rtr-red
sudo ip link set red-rtr netns red
sudo ip link set rtr-red netns router
sudo ip link add rtr-blue type veth peer name blue-rtr
sudo ip link set rtr-blue netns router
sudo ip link set blue-rtr netns blue

sudo ip -n red addr add 10.20.1.2/24 dev red-rtr
sudo ip -n router addr add 10.20.1.1/24 dev rtr-red
sudo ip -n router addr add 10.20.2.1/24 dev rtr-blue
sudo ip -n blue addr add 10.20.2.2/24 dev blue-rtr
sudo ip -n red link set red-rtr up
sudo ip -n router link set rtr-red up
sudo ip -n router link set rtr-blue up
sudo ip -n blue link set blue-rtr up
```

Check both ends before making the router forward. Run the cross-subnet test once before and once after enabling forwarding:

```bash
sudo ip netns exec red ping -c 1 -W 2 10.20.1.1
sudo ip netns exec blue ping -c 1 -W 2 10.20.2.1
sudo ip -n red route get 10.20.2.2

sudo ip -n red route add 10.20.2.0/24 via 10.20.1.1
sudo ip -n blue route add 10.20.1.0/24 via 10.20.2.1
sudo ip -n red route get 10.20.2.2
sudo ip netns exec router sysctl net.ipv4.ip_forward
sudo ip netns exec red ping -c 1 -W 2 10.20.2.2

sudo ip netns exec router sysctl -w net.ipv4.ip_forward=1
sudo ip netns exec red ping -c 1 -W 2 10.20.2.2
```

**Observed:** Both gateway pings passed. Red's route lookup initially returned `Network is unreachable`. Adding routes established the next hop and return path, but cross-subnet ping still failed before forwarding was enabled. After enabling it in the router namespace, ping returned 1/1 with reply TTL 63.

### Read the capture in the direction the packet travels

In a second shell, capture on `rtr-red`, then repeat on `rtr-blue`. Trigger one ping from red for each capture:

```bash
sudo ip netns exec router tcpdump -i rtr-red -ennv -c 2 icmp
sudo ip netns exec router tcpdump -i rtr-blue -ennv -c 2 icmp
```

| Packet | IP path | On rtr-red | On rtr-blue |
| --- | --- | --- | --- |
| Echo request | 10.20.1.2 → 10.20.2.2 | Inbound, TTL 64, red MAC → router red MAC | Outbound, TTL 63, router blue MAC → blue MAC |
| Echo reply | 10.20.2.2 → 10.20.1.2 | Outbound, TTL 63, router red MAC → red MAC | Inbound, TTL 64, blue MAC → router blue MAC |

**TTL never went up.** The blue-side capture printed a forwarded *request* at 63 and then a newly created *reply* starting at 64. The reply went in the opposite direction and arrived on the red side at 63. The MAC addresses change between links; the end-to-end IP addresses do not change in this no-NAT lab. The two captures were separate runs, so their ICMP identifiers differ.

## What to say in the interview

> I checked the link first, then the route, then forwarding. I used tcpdump to distinguish whether a frame reached the interface and how the headers changed after a router hop. I restored the broken link and repeated the same test to verify recovery.

**Kubernetes connection:** A pod normally has its own network namespace, and the cluster networking plugin provides connectivity. This drill demonstrates the Linux primitives underneath; it doesn't prove Kubernetes, bridge, or NetworkPolicy behavior.

**Short video:** Show the direct cable and the four ARP/ICMP lines. Cut to the routed diagram. Animate the request from red to blue (64 → 63), then the new reply from blue to red (64 → 63). Close on the link failure and recovery.

**Checkpoint:** Direct traffic, ARP, link break/fix, and routed traffic are verified. Keep the namespaces for the next exercise. When finished, stop any running captures and delete only the three namespaces created for this lab:

```bash
sudo ip netns del router
sudo ip netns del red
sudo ip netns del blue
```
