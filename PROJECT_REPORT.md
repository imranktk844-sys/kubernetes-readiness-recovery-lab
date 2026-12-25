# Project report: Kubernetes Readiness Recovery Lab

## Objective
Practice the operational difference between liveness and readiness using two replicas, observable service eligibility, and an isolated synthetic dependency outage.

## Design
A marker file stands in for availability of a dependency. Each non-root Python service instance owns its own marker. Kubernetes HTTP probes target separate paths; a ClusterIP Service selects both replicas. The drill captures Pod and EndpointSlice state, checks the same container IDs and Pod UIDs, and restores the failed readiness marker in a finally block.

## Verified results
- 12 host tests passed in the actual local environment (see HOST-TESTS.txt).
- Real local HTTP server tests cover healthy, dependency unavailable, restored, unknown paths, and two independent service instances.
- Synthetic Kubernetes snapshots verify baseline, staged failure/recovery, stale EndpointSlices, replaced/restarted containers, extraneous pods, and untrusted namespace rejection.
- Parsed three manifests and checked matching selectors, two replicas, liveness path and readiness path.

## Reproduction
Run python -m unittest -v. For cluster run prerequisites and dedicated kind context, see README.

## Verified cluster result

CI [run 51588068879](https://github.com/imranktk844-sys/kubernetes-readiness-recovery-lab/actions/runs/51588068879) at tested code commit `3c054d8804588be749acd9af2ffc5b76363fa1e9` passed all three jobs. Python 3.10 and 3.12 each passed 12/12 host tests.

| Phase | Ready EndpointSlice targets | Target liveness | Target readiness | Restart counts |
| --- | ---: | ---: | ---: | --- |
| baseline | 2 | 200 | 200 | 0, 0 |
| dependency marker removed | 1 | 200 | 503 | 0, 0 |
| marker restored | 2 | 200 | 200 | 0, 0 |

The kind job log independently confirms both Pod UIDs and container IDs were unchanged across all three phases. The initial CI exposed a transient null EndpointSlice during cluster startup; a regression test and parser fix resolved it. This was a disposable GitHub Actions kind cluster, not a production deployment; eligibility in EndpointSlices is not an end-to-end traffic test.

## Limitations
No production or externally hosted application was deployed. No local Docker/kubectl/kind was available; cluster execution verified in CI. The standalone lab repository is public as of 25 Dec 2026; the reported cluster results remain those of the verified disposable CI lab.
