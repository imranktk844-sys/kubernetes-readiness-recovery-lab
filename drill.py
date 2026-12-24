"""Run only against a dedicated kind-readiness-lab context, never production."""
import json
import subprocess
import time
import sys

CONTEXT = "kind-readiness-lab"
NAMESPACE = "readiness-lab"
SELECTOR = "app=readiness-demo"

def kubectl(*args):
    return subprocess.run(
        ["kubectl", "--context", CONTEXT, "-n", NAMESPACE, *args],
        check=True, text=True, capture_output=True, timeout=20,
    ).stdout

def capture_pods():
    return json.loads(kubectl("get", "pod", "-l", SELECTOR, "-o", "json"))

def capture_slices():
    return json.loads(kubectl("get", "endpointslice", "-l",
                              "kubernetes.io/service-name=readiness-demo", "-o", "json"))

def pod_states(doc):
    result = {}
    for pod in doc["items"]:
        meta, status = pod["metadata"], pod["status"]
        if meta.get("deletionTimestamp"):
            continue
        cs = [c for c in (status.get("containerStatuses") or []) if c["name"] == "app"]
        if len(cs) != 1 or not cs[0].get("containerID"):
            continue
        c = cs[0]
        result[meta["name"]] = {
            "uid": meta["uid"], "container_id": c["containerID"],
            "restarts": c["restartCount"],
            "ready": any(x["type"] == "Ready" and x["status"] == "True"
                         for x in (status.get("conditions") or [])),
        }
    return result

def endpoint_names(doc):
    ready = set()
    for slice_ in doc["items"]:
        for ep in (slice_.get("endpoints") or []):
            ref, condition = ep.get("targetRef", {}), ep.get("conditions", {})
            if (ref.get("kind") == "Pod" and ref.get("namespace", NAMESPACE) == NAMESPACE
                    and condition.get("ready") is True and not condition.get("terminating", False)):
                ready.add(ref["name"])
    return ready

def identity(states):
    return {name: (state["uid"], state["container_id"], state["restarts"])
            for name, state in states.items()}

def matches(states, endpoints, expected, original=None):
    if len(states) != 2 or any(s["restarts"] != 0 for s in states.values()):
        return False
    if original is not None and identity(states) != original:
        raise RuntimeError("Pod/container identity or restart count changed")
    actual = {name for name, state in states.items() if state["ready"]}
    return actual == expected == endpoints

def wait_for(expected=None, original=None, seconds=90):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        states, endpoints = pod_states(capture_pods()), endpoint_names(capture_slices())
        wanted = set(states) if expected is None else expected
        if matches(states, endpoints, wanted, original):
            return states, endpoints
        time.sleep(1)
    raise TimeoutError("Pod Ready and EndpointSlice readiness did not converge")

def marker(pod, action):
    if action not in ("remove", "restore"):
        raise ValueError("invalid action")
    cmd = ("from pathlib import Path; Path('/state/ready').unlink(missing_ok=True)"
           if action == "remove" else
           "from pathlib import Path; Path('/state/ready').touch(exist_ok=True)")
    kubectl("exec", pod, "-c", "app", "--", "python", "-B", "-c", cmd)

def status(pod, path):
    # Probe the target container locally, without a port-forward.
    if path not in ("/healthz", "/readyz"):
        raise ValueError("invalid path")
    code = """import sys, urllib.request, urllib.error
try:
    with urllib.request.urlopen('http://127.0.0.1:8080'+sys.argv[1], timeout=3) as r:
        print(r.status)
except urllib.error.HTTPError as e:
    print(e.code)
"""
    return int(kubectl("exec", pod, "-c", "app", "--", "python", "-B", "-c", code, path).strip())

def record(label, states, endpoints, probe):
    print(json.dumps({"phase": label, "ready_endpoints": sorted(endpoints),
                      "pods": states, "target_http": probe}, sort_keys=True), flush=True)

def verify():
    # Refuse unknown contexts and unlabeled namespaces. Never creates or deletes resources.
    ns = json.loads(kubectl("get", "namespace", NAMESPACE, "-o", "json"))
    if ns["metadata"].get("labels", {}).get("app.kubernetes.io/part-of") != "readiness-recovery-lab":
        raise RuntimeError("Not the dedicated lab namespace")
    baseline, ready = wait_for()
    original = identity(baseline)
    target = sorted(ready)[0]
    healthy = {"/healthz": 200, "/readyz": 200}
    probe = {path: status(target, path) for path in healthy}
    if probe != healthy:
        raise RuntimeError("Target was not healthy")
    record("baseline", baseline, ready, probe)
    try:
        marker(target, "remove")
        expected = ready - {target}
        dropped, endpoints = wait_for(expected, original)
        probe = {path: status(target, path) for path in healthy}
        if probe != {"/healthz": 200, "/readyz": 503}:
            raise RuntimeError("Expected readiness-only failure")
        record("readiness-failed", dropped, endpoints, probe)
    finally:
        marker(target, "restore")
    recovered, endpoints = wait_for(ready, original)
    probe = {path: status(target, path) for path in healthy}
    if probe != healthy:
        raise RuntimeError("Target did not recover")
    record("recovered", recovered, endpoints, probe)

if __name__ == "__main__":
    try:
        verify()
    except (subprocess.SubprocessError, OSError, ValueError, KeyError, RuntimeError) as e:
        print(f"Lab verification failed: {e}", file=sys.stderr)
        sys.exit(1)
