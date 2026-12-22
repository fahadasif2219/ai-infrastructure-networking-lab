# Kubernetes Service Path: Cross-Node Troubleshooting

**Status: Verified locally.** One K3s control plane and two workers; cross-node Pod HTTP; Service DNS and HTTP; a selector fault; and recovery after restoring the selector.

## What this lab proves

Can a client on one Kubernetes worker reach a web server on another? If the Service path fails but the Pod IP still works, can we pinpoint the failure without restarting the application or changing the underlying network?

## How the pieces fit together

| Term | What it means | In this lab |
| --- | --- | --- |
| **Multipass VM** | A virtual machine with its own Ubuntu OS, CPU, memory, and virtual interfaces. | One controller VM and two worker VMs on a single laptop. |
| **Kubernetes cluster** | A group of machines managed as one system for scheduling and running workloads. K3s is the Kubernetes distribution used here. | The K3s server on the controller runs the control plane. K3s agents register the other two VMs as workers. |
| **Node** | A machine registered with Kubernetes. It provides the capacity on which Pods run. | Each Multipass VM is also a Kubernetes node. The controller is a node too, but the test workloads are placed on the workers. |
| **Pod** | The smallest unit Kubernetes schedules. It can contain one or more containers, which share the Pod's network identity. | The client Pod runs on worker one; the web Pod runs on worker two. |
| **Container** | A running instance of an image, with the filesystem and runtime settings needed to run its processes. | BusyBox provides the client tools. NGINX runs the web server. |
| **Deployment** | Specifies which Pod template to run and how many replicas to keep available. | The web Deployment maintains one NGINX Pod. |
| **Service & EndpointSlice** | A Service provides a stable in-cluster address. EndpointSlices record its eligible backend addresses and readiness. | A ClusterIP Service named `web` selects the NGINX workload by label. |

Administration and traffic are separate paths:

```text
Administration:
  kubectl on controller → Kubernetes API → scheduler places Pods on workers

Application traffic:
  client Pod on worker 1 → web Service (ClusterIP) → web Pod on worker 2
  client Pod on worker 1 ─── direct Pod IP test ──→ web Pod on worker 2
```

Typing `kubectl exec` on the controller starts the test command **inside the client Pod**. The controller is not acting as an HTTP proxy between the two Pods. A Kubernetes namespace groups API objects; it is not the same as a Linux network namespace and does not block traffic by itself.

## 1. Establish the cluster and workload placement

**Verified environment:** Three Ubuntu 24.04 LTS VMs, K3s `v1.37.4+k3s1`, and containerd. All three nodes reported `Ready`. The names `hpc-gpu01` and `hpc-gpu02` do not imply working GPU access.

For a fresh setup, install one K3s server and join two workers at the same version using a private join token. Confirm `hostname` before running any installation. See the [K3s quick-start](https://docs.k3s.io/quick-start). This exercise uses a single control plane, not high availability. Traefik and the packaged load balancer were disabled; an internal ClusterIP is enough here.

Run from the controller. Change the hostname selectors if your workers have different names:

```bash
sudo k3s kubectl create namespace service-path-lab
sudo k3s kubectl -n service-path-lab apply -f - <<'YAML'
apiVersion: apps/v1
kind: Deployment
metadata:
  name: web
spec:
  replicas: 1
  selector:
    matchLabels:
      app: web
  template:
    metadata:
      labels:
        app: web
    spec:
      nodeSelector:
        kubernetes.io/hostname: hpc-gpu02
      containers:
        - name: nginx
          image: nginx:alpine
          ports:
            - containerPort: 80
          readinessProbe:
            httpGet:
              path: /
              port: 80
---
apiVersion: v1
kind: Pod
metadata:
  name: client
spec:
  nodeSelector:
    kubernetes.io/hostname: hpc-gpu01
  containers:
    - name: tools
      image: busybox:1.36.1
      command: ["sleep", "86400"]
YAML

sudo k3s kubectl -n service-path-lab rollout status deployment/web --timeout=120s
sudo k3s kubectl -n service-path-lab wait --for=condition=Ready pod/client --timeout=120s
sudo k3s kubectl -n service-path-lab get pods -o wide
```

**Observed:** Both Pods were `1/1 Running`, the client on worker one and NGINX on worker two. The NGINX Deployment successfully rolled out.

## 2. Prove direct cross-node HTTP

Capture the current web Pod IP rather than assuming it will stay the same:

```bash
WEB_IP=$(sudo k3s kubectl -n service-path-lab get pods -l app=web -o jsonpath='{.items[0].status.podIP}')
sudo k3s kubectl -n service-path-lab exec client -- wget -S -O /dev/null -T 5 "http://${WEB_IP}/"
```

**Observed:** `HTTP/1.1 200 OK` from NGINX. This proves the application and the direct Pod data path worked before adding a Service. It does not prove Service DNS or identify the encapsulation protocol.

## 3. Add the Service and verify its backend

```bash
sudo k3s kubectl -n service-path-lab expose deployment web --name=web --type=ClusterIP --port=80 --target-port=80
sudo k3s kubectl -n service-path-lab get svc web
sudo k3s kubectl -n service-path-lab get endpointslices -l kubernetes.io/service-name=web
sudo k3s kubectl -n service-path-lab exec client -- nslookup web.service-path-lab.svc.cluster.local
sudo k3s kubectl -n service-path-lab exec client -- wget -S -O /dev/null -T 5 http://web/
```

**Observed:** DNS resolved the web Service to `10.43.52.241`, the EndpointSlice listed `10.42.2.2:80`, and HTTP returned 200. These are disposable lab addresses. If DNS resolves but HTTP fails, check backend membership and direct Pod IP access before changing DNS or the overlay network.

## 4. Break one thing, then verify the fix

Change only the selector on this test Service so it no longer matches `app=web`:

```bash
sudo k3s kubectl -n service-path-lab patch svc web --type=json -p='[{"op":"replace","path":"/spec/selector/app","value":"web-no-match"}]'
```

After EndpointSlice reconciliation, check DNS, Service HTTP, EndpointSlice membership, and direct Pod IP again. **Expected:** DNS can still resolve to the Service IP, the Service has no usable backend, and the direct Pod request still succeeds. Record the actual failure, such as timeout or refusal; don't assume HTTP 503.

Restore the selector and repeat the Service request after the ready endpoint returns:

```bash
sudo k3s kubectl -n service-path-lab patch svc web --type=json -p='[{"op":"replace","path":"/spec/selector/app","value":"web"}]'
sudo k3s kubectl -n service-path-lab get endpointslices -l kubernetes.io/service-name=web
sudo k3s kubectl -n service-path-lab exec client -- wget -S -O /dev/null -T 5 http://web/
```

## Evidence: baseline, fault, recovery

| Check | Baseline | Selector changed | Selector restored |
| --- | --- | --- | --- |
| Web Service DNS | Resolved to `10.43.52.241` | Still resolved to the same IP | Not queried separately; HTTP used the same Service IP |
| EndpointSlice | Backend `10.42.2.2:80` | No endpoints | Same backend returned |
| HTTP via Service | `200 OK` | `wget: download timed out` | `200 OK` |
| Direct HTTP to web Pod | `200 OK` | `200 OK` | Not rerun; Service retest passed |

The decisive evidence was **an empty EndpointSlice while the direct Pod still returned 200**. That ruled out a dead application and supported fixing the selector instead of restarting NGINX or changing DNS. This run documents a timeout, not HTTP 503. A brief controller-side setup mistake was also recovered by disabling only an accidentally created agent service and confirming the original server stayed active; no uninstall was required.

No packet capture was collected for Lab 5b; this proof uses Kubernetes state and application-level probes. No GPU or fabric behavior is claimed.

If sharing a screenshot, use the restored EndpointSlice and HTTP 200, or the compact evidence above. Do not publish node IPs, join tokens, or kubeconfig.

When finished, delete the lab namespace only if you no longer need its test resources. That removes the test client, web Deployment, and Service; it does not remove the K3s cluster:

```bash
sudo k3s kubectl delete namespace service-path-lab
```

[Official Kubernetes Service debugging guide](https://kubernetes.io/docs/tasks/debug/debug-application/debug-service/)
