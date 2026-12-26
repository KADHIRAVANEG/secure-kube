#!/usr/bin/env python3
"""Evidence-based network and Falco probes used by make attack (stdlib only)."""

import argparse
import datetime as dt
import json
import os
import pty
import re
import subprocess
import time
import uuid
from pathlib import Path
from typing import Any

IMAGE = "docker.io/library/python:3.13-alpine"
LABEL = "securekube.io/probe"
RULE = "Terminal shell in container"

# The receiver returns a unique token, so a proxy/error page cannot pass the control.
SERVER = """
import http.server, sys
token = sys.argv[1].encode()
class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(token)
    def log_message(self, *args):
        pass
http.server.HTTPServer(('0.0.0.0', 8080), Handler).serve_forever()
"""
CLIENT = """
import http.client, json, sys
connection = http.client.HTTPConnection(sys.argv[1], int(sys.argv[3]) if len(sys.argv) > 3 else 8080, timeout=3)
try:
    connection.request('GET', '/')
    response = connection.getresponse()
    body = response.read(256).decode()
    result = 'connected' if response.status == 200 and body == sys.argv[2] else 'application_error'
except TimeoutError:
    result = 'timeout'
except ConnectionRefusedError:
    result = 'refused'
except OSError:
    result = 'network_error'
except http.client.HTTPException:
    result = 'application_error'
finally:
    connection.close()
print(json.dumps({'result': result}))
"""


class ProbeError(RuntimeError):
    """Verification failed or its prerequisites were not met."""


class Probes:
    def __init__(self, namespace: str, timeout: int = 60) -> None:
        self.namespace = namespace
        self.timeout = timeout
        self.run_id = uuid.uuid4().hex[:12]
        self.created: list[tuple[str, str]] = []
        self.pod_uids: dict[str, str] = {}
        self.evidence: dict[str, Any] = {}

    def kubectl(self, *args: str, payload: Any = None) -> str:
        try:
            result = subprocess.run(
                [
                    "kubectl",
                    *(
                        [
                            "--kubeconfig",
                            os.environ["KUBECONFIG"],
                            "--context",
                            os.environ["KUBE_CONTEXT"],
                        ]
                        if os.environ.get("KUBE_CONTEXT")
                        and os.environ.get("KUBECONFIG")
                        else []
                    ),
                    "--request-timeout=10s",
                    *args,
                ],
                input=json.dumps(payload) if payload is not None else None,
                capture_output=True,
                text=True,
                timeout=20,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise ProbeError(f"kubectl execution failed: {exc}") from exc
        if result.returncode:
            raise ProbeError(
                f"kubectl {' '.join(args)} failed: {result.stderr.strip()}"
            )
        return result.stdout

    def get(self, *args: str) -> Any:
        try:
            return json.loads(self.kubectl("get", *args, "-o", "json"))
        except json.JSONDecodeError as exc:
            raise ProbeError("kubectl returned invalid JSON") from exc

    def create(self, resource: dict[str, Any]) -> None:
        output = self.kubectl(
            "create", "-n", self.namespace, "-f", "-", "-o", "json", payload=resource
        )
        if resource["kind"] == "Pod":
            try:
                uid = json.loads(output)["metadata"]["uid"]
                if not isinstance(uid, str) or not uid:
                    raise ValueError("empty UID")
                self.pod_uids[resource["metadata"]["name"]] = uid
            except (ValueError, KeyError, TypeError) as exc:
                raise ProbeError(
                    f"Cannot capture created pod UID; inspect {resource['metadata']['name']} manually"
                ) from exc
        self.created.append((resource["kind"].lower(), resource["metadata"]["name"]))

    def cleanup(self) -> None:
        errors = []
        for kind, name in reversed(self.created):
            try:
                if kind == "pod" and name in self.pod_uids:
                    # UID preconditions prevent deleting a replacement pod if a
                    # controller/operator reuses the test name during cleanup.
                    current = self.current_pod(name)
                    if not current:
                        continue
                    if current["metadata"]["uid"] != self.pod_uids[name]:
                        raise ProbeError(
                            f"Replacement pod {name} preserved: UID differs from test pod"
                        )
                    self.kubectl(
                        "delete",
                        "--raw",
                        f"/api/v1/namespaces/{self.namespace}/pods/{name}",
                        "-f",
                        "-",
                        payload={
                            "apiVersion": "v1",
                            "kind": "DeleteOptions",
                            "preconditions": {"uid": self.pod_uids[name]},
                        },
                    )
                    continue
                self.kubectl(
                    "delete",
                    kind,
                    name,
                    "-n",
                    self.namespace,
                    "--ignore-not-found",
                    "--wait=false",
                )
            except ProbeError as exc:
                errors.append(str(exc))
        if errors:
            raise ProbeError("; ".join(errors))

    def current_pod(self, name: str) -> dict[str, Any] | None:
        output = self.kubectl(
            "get", "pod", name, "-n", self.namespace, "--ignore-not-found", "-o", "json"
        )
        if not output.strip():
            return None  # Only a successful, empty --ignore-not-found response means absent.
        try:
            pod = json.loads(output)
            if not isinstance(pod, dict) or not pod.get("metadata", {}).get("uid"):
                raise ValueError("Pod UID missing")
            return pod
        except (ValueError, TypeError, AttributeError) as exc:
            raise ProbeError("Invalid Pod response while verifying deletion") from exc

    def pod(self, role: str, command: list[str]) -> str:
        name = f"security-probe-{self.run_id}-{role}"
        self.create(
            {
                "apiVersion": "v1",
                "kind": "Pod",
                "metadata": {
                    "name": name,
                    "labels": {LABEL: self.run_id, "role": role},
                },
                "spec": {
                    "restartPolicy": "Never",
                    "automountServiceAccountToken": False,
                    "securityContext": {"seccompProfile": {"type": "RuntimeDefault"}},
                    "containers": [
                        {
                            "name": "probe",
                            "image": IMAGE,
                            "command": command,
                            "securityContext": {
                                "runAsNonRoot": True,
                                "runAsUser": 10001,
                                "allowPrivilegeEscalation": False,
                                "readOnlyRootFilesystem": True,
                                "capabilities": {"drop": ["ALL"]},
                            },
                            "resources": {
                                "requests": {"cpu": "10m", "memory": "32Mi"},
                                "limits": {"cpu": "100m", "memory": "64Mi"},
                            },
                            "readinessProbe": (
                                {"tcpSocket": {"port": 8080}, "periodSeconds": 1}
                                if role == "receiver"
                                else {"exec": {"command": ["python3", "-c", "pass"]}}
                            ),
                        }
                    ],
                },
            }
        )
        return name

    def wait_ready(self, name: str) -> None:
        deadline = time.monotonic() + self.timeout
        while True:
            pod = self.get("pod", name, "-n", self.namespace)
            if any(
                c["type"] == "Ready" and c["status"] == "True"
                for c in pod.get("status", {}).get("conditions", [])
            ):
                return
            if (
                pod.get("status", {}).get("phase") in ("Failed", "Succeeded")
                or time.monotonic() >= deadline
            ):
                raise ProbeError(f"Probe pod {name} did not become ready")
            time.sleep(1)

    def policy(self, suffix: str, spec: dict[str, Any]) -> None:
        self.create(
            {
                "apiVersion": "networking.k8s.io/v1",
                "kind": "NetworkPolicy",
                "metadata": {
                    "name": f"security-probe-{self.run_id}-{suffix}",
                    "labels": {LABEL: self.run_id},
                },
                "spec": spec,
            }
        )

    def connection(self, client: str, address: str) -> str:
        output = self.kubectl(
            "exec",
            "-n",
            self.namespace,
            client,
            "-c",
            "probe",
            "--",
            "python3",
            "-c",
            CLIENT,
            address,
            self.run_id,
        )
        try:
            return str(json.loads(output)["result"])
        except (json.JSONDecodeError, KeyError, TypeError) as exc:
            raise ProbeError(
                f"Client returned invalid probe output: {output!r}"
            ) from exc

    def require_connection(self, client: str, address: str) -> None:
        result = self.connection(client, address)
        if result != "connected":
            raise ProbeError(f"Receiver positive control failed: {result}")

    def network(self) -> None:
        policies = self.get("networkpolicies", "-n", self.namespace)["items"]
        if not any(
            p["spec"].get("podSelector") == {}
            and "Egress" in p["spec"].get("policyTypes", [])
            and not p["spec"].get("egress")
            for p in policies
        ):
            raise ProbeError(
                f"No namespace-wide default-deny egress policy in {self.namespace}"
            )
        selector = {"matchLabels": {LABEL: self.run_id, "role": "receiver"}}
        # Grant receiver ingress from BOTH clients, isolating the variable to egress.
        self.policy(
            "ingress",
            {
                "podSelector": selector,
                "policyTypes": ["Ingress"],
                "ingress": [
                    {
                        "from": [
                            {"podSelector": {"matchLabels": {LABEL: self.run_id}}}
                        ],
                        "ports": [{"protocol": "TCP", "port": 8080}],
                    }
                ],
            },
        )
        self.policy(
            "allowed",
            {
                "podSelector": {"matchLabels": {LABEL: self.run_id, "role": "allowed"}},
                "policyTypes": ["Egress"],
                "egress": [
                    {
                        "to": [{"podSelector": selector}],
                        "ports": [{"protocol": "TCP", "port": 8080}],
                    }
                ],
            },
        )
        receiver = self.pod("receiver", ["python3", "-u", "-c", SERVER, self.run_id])
        allowed = self.pod("allowed", ["python3", "-c", "import time; time.sleep(600)"])
        denied = self.pod("denied", ["python3", "-c", "import time; time.sleep(600)"])
        for name in (receiver, allowed, denied):
            self.wait_ready(name)
        address = self.get("pod", receiver, "-n", self.namespace)["status"].get("podIP")
        if not address:
            raise ProbeError("Receiver has no Pod IP")
        self.require_connection(receiver, "127.0.0.1")
        self.require_connection(allowed, address)
        print(
            "PASS: receiver reachable; explicitly allowed client received the expected response"
        )
        for _ in range(3):
            result = self.connection(denied, address)
            if result == "connected":
                raise ProbeError(
                    "Unauthorized client reached the receiver: egress isolation failed"
                )
            if result != "timeout":
                raise ProbeError(
                    f"Denied probe returned {result}; this does not prove policy isolation"
                )
        self.require_connection(receiver, "127.0.0.1")
        self.require_connection(allowed, address)
        print(
            "PASS: denied client timed out 3 times while receiver and allowed path stayed healthy"
        )
        print(
            "Evidence is consistent with egress isolation; no packet-drop telemetry was collected."
        )

    def active_defense(self) -> None:
        self.runtime(require_response=True)

    def runtime(self, require_response: bool = False) -> None:
        if require_response:
            talon = self.get(
                "pods", "-n", "falco", "-l", "app.kubernetes.io/name=falco-talon"
            )
            if not any(pod_ready(p) for p in talon["items"]):
                raise ProbeError(
                    "No ready Falco Talon responder; active defense unavailable"
                )
            # Check event-reading permission before creating a workload or triggering an alert.
            self.get("events", "-n", self.namespace)
        detectors = self.get(
            "pods", "-n", "falco", "-l", "app.kubernetes.io/name=falco"
        )["items"]
        ready = [p for p in detectors if pod_ready(p)]
        if not ready:
            raise ProbeError("No ready Falco detector; cannot verify runtime detection")
        name = self.pod("runtime", ["python3", "-c", "import time; time.sleep(600)"])
        self.wait_ready(name)
        pod = self.get("pod", name, "-n", self.namespace)
        uid = pod["metadata"]["uid"]
        if name in self.pod_uids and self.pod_uids[name] != uid:
            raise ProbeError(
                "Test pod UID changed before the trigger; preserving the replacement"
            )
        self.pod_uids[name] = uid
        node = pod["spec"]["nodeName"]
        self.evidence.update(pod=name, pod_uid=uid, namespace=self.namespace, node=node)
        detector = next(
            (p["metadata"]["name"] for p in ready if p["spec"]["nodeName"] == node),
            None,
        )
        if not detector:
            raise ProbeError(f"No ready Falco detector on probe node {node}")
        # Read access must work before the trigger; inability to read is never success.
        self.kubectl("logs", "-n", "falco", detector, "-c", "falco", "--tail=1")
        since = dt.datetime.now(dt.UTC)
        marker = f"securekube-runtime-{self.run_id}"
        try:
            self.trigger_shell(name, marker)
        except ProbeError as exc:
            # Talon may terminate the pod while exec is still attached. A nonzero
            # exec is never evidence, but a later correlated alert can still be.
            self.evidence["trigger_error"] = str(exc)
            print(f"INFO: {exc}; still requiring a correlated Falco event")
        deadline = time.monotonic() + self.timeout
        while True:
            logs = self.kubectl(
                "logs",
                "-n",
                "falco",
                detector,
                "-c",
                "falco",
                f"--since-time={since.isoformat().replace('+00:00', 'Z')}",
            )
            if matching_event(logs, self.namespace, name, marker, since):
                print(
                    f"PASS: fresh Falco '{RULE}' event matched pod {name} and command {marker}"
                )
                self.evidence.update(
                    falco_rule=RULE,
                    command_marker=marker,
                    falco_since=since.isoformat(),
                )
                if require_response:
                    self.wait_talon_response(name, uid, since)
                return
            if time.monotonic() >= deadline:
                raise ProbeError(
                    f"No correlated Falco '{RULE}' event within {self.timeout}s"
                )
            time.sleep(1)

    def wait_talon_response(self, name: str, uid: str, since: dt.datetime) -> None:
        deadline = time.monotonic() + self.timeout
        response: dict[str, Any] | None = None
        while True:
            events = self.get(
                "events",
                "-n",
                self.namespace,
                "--field-selector",
                "involvedObject.kind=Pod",
            )
            response = (
                matching_talon_event(
                    events["items"],
                    self.namespace,
                    name,
                    uid,
                    since,
                    marker=f"securekube-runtime-{self.run_id}",
                )
                or response
            )
            pod = self.current_pod(name)
            if pod and pod["metadata"]["uid"] != uid:
                raise ProbeError(
                    "Test pod was replaced with a different UID; cannot attribute remediation"
                )
            if response and pod is None:
                self.evidence.update(
                    talon_event=response["metadata"]["name"],
                    talon_event_uid=response["metadata"]["uid"],
                    talon_target_uid=response["involvedObject"].get("uid"),
                    talon_target_reference=(
                        "involvedObject"
                        if response["involvedObject"].get("name")
                        else "message-and-command-marker"
                    ),
                    original_pod_absent=True,
                )
                print(
                    f"PASS: fresh Talon termination success event observed; original pod UID {uid} is absent"
                )
                return
            if time.monotonic() >= deadline:
                if pod is not None:
                    raise ProbeError(
                        f"Original pod UID {uid} remains; automated termination was not verified"
                    )
                raise ProbeError(
                    "Pod disappeared but no matching Talon termination success event was observed"
                )
            time.sleep(1)

    def trigger_shell(self, name: str, marker: str) -> None:
        # kubectl needs a real TTY on stdin even in noninteractive CI. The remote
        # shell receives a PTY, satisfying the Falco rule's proc.tty != 0 condition.
        master, slave = pty.openpty()
        try:
            result = subprocess.run(
                [
                    "kubectl",
                    *(
                        [
                            "--kubeconfig",
                            os.environ["KUBECONFIG"],
                            "--context",
                            os.environ["KUBE_CONTEXT"],
                        ]
                        if os.environ.get("KUBE_CONTEXT")
                        and os.environ.get("KUBECONFIG")
                        else []
                    ),
                    "--request-timeout=10s",
                    "exec",
                    "-i",
                    "-t",
                    "-n",
                    self.namespace,
                    name,
                    "-c",
                    "probe",
                    "--",
                    "sh",
                    "-c",
                    f"printf '%s\\n' {marker}",
                ],
                stdin=slave,
                capture_output=True,
                text=True,
                timeout=20,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise ProbeError(f"Terminal shell trigger failed: {exc}") from exc
        finally:
            os.close(slave)
            os.close(master)
        if result.returncode:
            raise ProbeError(f"Terminal shell trigger failed: {result.stderr.strip()}")


def pod_ready(pod: dict[str, Any]) -> bool:
    return not pod["metadata"].get("deletionTimestamp") and any(
        c["type"] == "Ready" and c["status"] == "True"
        for c in pod.get("status", {}).get("conditions", [])
    )


def matching_talon_event(
    events: list[dict[str, Any]],
    namespace: str,
    name: str,
    uid: str,
    since: dt.datetime,
    marker: str | None = None,
) -> dict[str, Any] | None:
    for event in events:
        try:
            target = event["involvedObject"]
            # Talon 0.3 can omit both name and UID from involvedObject. Its
            # message still carries exact target lines and the triggering
            # command. Require all three plus the fresh timestamp in that case.
            lines = event.get("message", "").splitlines()
            event_line = next(
                (line for line in lines if line.startswith("Event: ")), ""
            )
            message_target = (
                not target.get("name")
                and marker is not None
                and f"Namespace: {namespace}" in lines
                and f"Pod: {name}" in lines
                and f'Output: the pod "{name}" in the namespace "{namespace}" has been terminated'
                in lines
                and re.search(rf"(?<![\w-]){re.escape(marker)}(?![\w-])", event_line)
                is not None
            )
            timestamp = (
                event.get("eventTime")
                or event.get("lastTimestamp")
                or event["metadata"]["creationTimestamp"]
            )
            if (
                target.get("kind") == "Pod"
                and target.get("namespace") == namespace
                and (target.get("name") == name or message_target)
                and target.get("uid", uid) == uid
                and event.get("reason", "").startswith("falco-talon:")
                and event["reason"].endswith(":kubernetes:terminate:success")
                and (
                    event.get("source", {}).get("component") == "falco-talon"
                    or event.get("reportingComponent")
                    == "falcosecurity.org/falco-talon"
                )
                and dt.datetime.fromisoformat(timestamp) >= since
                and event["metadata"]["name"]
                and event["metadata"]["uid"]
            ):
                return event
        except (KeyError, TypeError, ValueError, AttributeError):
            continue
    return None


def matching_event(
    logs: str, namespace: str, pod: str, marker: str, since: dt.datetime
) -> bool:
    for line in logs.splitlines():
        try:
            event = json.loads(line)
            fields = event.get("output_fields", {})
            timestamp = dt.datetime.fromisoformat(event["time"])
            if (
                event.get("rule") == RULE
                and fields.get("k8s.ns.name") == namespace
                and fields.get("k8s.pod.name") == pod
                and marker in fields.get("proc.cmdline", "")
                and timestamp >= since
            ):
                return True
        except (ValueError, KeyError, TypeError, AttributeError):
            continue  # Falco also writes startup text; only matching JSON is evidence.
    return False


def record_result(
    check: str,
    status: str,
    message: str,
    *,
    namespace: str,
    run_id: str,
    evidence: dict[str, Any] | None = None,
    report: str | None = None,
) -> None:
    record = {
        "schema_version": 1,
        "timestamp": dt.datetime.now(dt.UTC).isoformat(),
        "run_id": run_id,
        "check": check,
        "status": status,
        "message": message,
        "namespace": namespace,
        "evidence": evidence or {},
    }
    encoded = json.dumps(record, sort_keys=True)
    if report:
        try:
            with Path(report).open("a", encoding="utf-8") as stream:
                stream.write(encoded + "\n")
        except OSError as exc:
            raise ProbeError(f"Cannot write JSONL report {report}: {exc}") from exc
    print(f"{status}: {check}: {message}")
    print(encoded)


def require_target(parser):
    config = os.environ.get("KUBECONFIG", "")
    context = os.environ.get("KUBE_CONTEXT", "")
    if (
        not config
        or not context
        or not Path(config).is_absolute()
        or not Path(config).is_file()
    ):
        parser.error("Set an absolute KUBECONFIG and explicit KUBE_CONTEXT")
    check = subprocess.run(
        ["kubectl", "--kubeconfig", config, "config", "current-context"],
        capture_output=True,
        text=True,
        check=False,
    )
    if check.returncode or check.stdout.strip() != context:
        parser.error("kubeconfig current context differs from KUBE_CONTEXT")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "probe", choices=["network", "runtime", "active-defense", "record"]
    )
    parser.add_argument("--namespace", default="default")
    parser.add_argument(
        "--timeout", type=int, default=60, help="Falco event wait seconds (1-300)"
    )
    parser.add_argument(
        "--report",
        default=os.environ.get("SECUREKUBE_RESULTS_FILE"),
        help="Append JSONL results to this file (also printed to stdout)",
    )
    parser.add_argument("--check", default="admission")
    parser.add_argument("--status", choices=["PASS", "FAIL"], default="FAIL")
    parser.add_argument("--message", default="No verification evidence supplied")
    args = parser.parse_args()
    if not 1 <= args.timeout <= 300:
        parser.error("--timeout must be between 1 and 300 seconds")
    if args.probe != "record":
        require_target(parser)
    probes = Probes(args.namespace, args.timeout)
    status = 0
    message = "Check completed with the required evidence"
    if args.probe == "record":
        try:
            record_result(
                args.check,
                args.status,
                args.message,
                namespace=args.namespace,
                run_id=os.environ.get("SECUREKUBE_RUN_ID", probes.run_id),
                report=args.report,
            )
        except ProbeError as exc:
            record_result(
                args.check,
                "FAIL",
                str(exc),
                namespace=args.namespace,
                run_id=os.environ.get("SECUREKUBE_RUN_ID", probes.run_id),
            )
            return 1
        return 0
    try:
        getattr(probes, args.probe.replace("-", "_"))()
    except (
        ProbeError,
        OSError,
        KeyError,
        TypeError,
        ValueError,
        KeyboardInterrupt,
    ) as exc:
        message = str(exc) or "interrupted"
        status = 1
    finally:
        try:
            probes.cleanup()
        except ProbeError as exc:
            message += f"; cleanup incomplete: {exc}"
            status = 1
    try:
        record_result(
            args.probe,
            "FAIL" if status else "PASS",
            message,
            namespace=args.namespace,
            run_id=os.environ.get("SECUREKUBE_RUN_ID", probes.run_id),
            evidence=probes.evidence,
            report=args.report,
        )
    except ProbeError as exc:
        record_result(
            args.probe,
            "FAIL",
            str(exc),
            namespace=args.namespace,
            run_id=os.environ.get("SECUREKUBE_RUN_ID", probes.run_id),
            evidence=probes.evidence,
        )
        return 1
    return status


if __name__ == "__main__":
    raise SystemExit(main())
