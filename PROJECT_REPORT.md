# Project report: Kubernetes Readiness Recovery Lab

## Objective
Practice the operational difference between liveness and readiness using two replicas, observable service eligibility, and an isolated synthetic dependency outage.

## Design
A marker file stands in for availability of a dependency. Each non-root Python service instance owns its own marker. Kubernetes HTTP probes target separate paths; a ClusterIP Service selects both replicas. The drill captures Pod and EndpointSlice state, checks the same container IDs and Pod UIDs, and restores the failed readiness marker in a finally block.

## Verified results
- 11 host tests passed in the actual local environment (see HOST-TESTS.txt).
- Real local HTTP server tests cover healthy, dependency unavailable, restored, unknown paths, and two independent service instances.
- Synthetic Kubernetes snapshots verify baseline, staged failure/recovery, stale EndpointSlices, replaced/restarted containers, extraneous pods, and untrusted namespace rejection.
- Parsed three manifests and checked matching selectors, two replicas, liveness path and readiness path.

## Reproduction
Run python -m unittest -v. For cluster run prerequisites and dedicated kind context, see README.

## Pending
No local Docker, kubectl or kind executable was available. The actual Kubernetes integration drill, image build and CI run are unverified. No physical/production infrastructure or external cloud deployment was used. Do not treat readiness target eligibility as proof of real network traffic. Finish integration testing before any public release.
