# Kubernetes Readiness Recovery Lab

AI-assisted intermediate DevOps learning lab. A synthetic dependency outage should remove one replica from service routing without killing its healthy process. Two replicas make the difference visible: one continues to be eligible for traffic while the other fails readiness and recovers.

## What is implemented

- Python standard-library service: /healthz always responds while the process runs; /readyz and / return 503 if an independent marker file is absent. This simulates dependency loss, not a real database.
- Namespace, two-replica Deployment and ClusterIP Service. Liveness and readiness use different endpoints; the container is non-root with a read-only root filesystem and a writable emptyDir for lab state.
- Bounded Python drill checks real Pod Ready conditions and ready EndpointSlice targets, records each pod UID/container ID/restart count, and restores the marker on failure. It refuses an unlabeled namespace and uses only the dedicated kind context.
- Host HTTP tests and synthetic Pod/EndpointSlice fixture checks.

## First run (verified on the host)

With Python 3.10+:

```sh
python -m unittest -v
```

12 tests passed in the current development environment, including real local HTTP responses, independent service instances, stale endpoint data, replacement/restart detection and lab namespace guard. Manifest YAML and selector/probe consistency were checked locally with PyYAML. No cluster was available locally.

## Local Kubernetes drill (requires Docker, kind and kubectl; **not yet run**)

Use a new disposable cluster named readiness-lab; do not use production or an existing shared cluster. See [kind quick start](https://kind.sigs.k8s.io/docs/user/quick-start/) before installing anything.

```sh
kind create cluster --name readiness-lab
docker build -t readiness-recovery-lab:local .
kind load docker-image --name readiness-lab readiness-recovery-lab:local
kubectl --context kind-readiness-lab apply -f lab.yaml
python drill.py
```

Expected result: two ready EndpointSlice targets at baseline; exactly one while the specified replica's /readyz returns 503 and /healthz still returns 200; two again after recovery, with identical Pod UIDs, container IDs and restart counts. This is an assertion to be verified, not recorded cluster output. Inspect with:

```sh
kubectl --context kind-readiness-lab -n readiness-lab get pods
kubectl --context kind-readiness-lab -n readiness-lab get endpointslices -o wide
```

Only after finishing, delete your disposable lab cluster: `kind delete cluster --name readiness-lab`.

## Pending verification

Initial CI run [51587712997](https://github.com/imranktk844-sys/kubernetes-readiness-recovery-lab/actions/runs/51587712997) passed 11 tests in each host matrix job and successfully created a kind cluster, built the image, and applied the manifests. The integration drill failed because an initially empty EndpointSlice reported null endpoints. The parser now treats that transient state as empty and includes a regression test (12 host tests). A new integration verification is pending. The local development environment did not have Docker, kind or kubectl. Host tests are not a substitute for a successful kind run, and endpoint readiness is not an end-to-end network/load test.

Reference: [Kubernetes liveness, readiness and startup probes](https://kubernetes.io/docs/concepts/workloads/pods/probes/).
