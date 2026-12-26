"""Regression tests for false-positive security claims; no Kubernetes writes."""

import contextlib
import copy
import datetime as dt
import http.server
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "security-probes.py"
spec = importlib.util.spec_from_file_location("security_probes", SCRIPT)
assert spec is not None and spec.loader is not None
probes = importlib.util.module_from_spec(spec)
spec.loader.exec_module(probes)


class NetworkHarness(probes.Probes):
    def __init__(self, results=None):
        super().__init__("default", 1)
        self.results = iter(
            results
            or [
                "connected",
                "connected",
                "timeout",
                "timeout",
                "timeout",
                "connected",
                "connected",
            ]
        )
        self.resources = []
        self.calls = []
        self.baseline = True

    def create(self, resource):
        self.resources.append(resource)

    def get(self, *args):
        if args[0] == "networkpolicies":
            return {
                "items": [{"spec": {"podSelector": {}, "policyTypes": ["Egress"]}}]
                if self.baseline
                else []
            }
        return {"status": {"podIP": "192.0.2.1"}}

    def wait_ready(self, name):
        pass

    def connection(self, client, address):
        self.calls.append((client, address))
        return next(self.results)


class NetworkTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(contextlib.redirect_stdout(io.StringIO()))

    def test_allowed_before_denied_and_healthy_afterwards(self):
        p = NetworkHarness()
        p.network()
        self.assertEqual(len(p.calls), 7)
        self.assertTrue(p.calls[1][0].endswith("-allowed"))
        self.assertTrue(all(c[0].endswith("-denied") for c in p.calls[2:5]))
        self.assertTrue(p.calls[-1][0].endswith("-allowed"))
        pods = [r for r in p.resources if r["kind"] == "Pod"]
        self.assertEqual(len(pods), 3)
        self.assertTrue(
            all(r["spec"]["containers"][0]["image"] == probes.IMAGE for r in pods)
        )
        policies = [r for r in p.resources if r["kind"] == "NetworkPolicy"]
        ingress, egress = policies
        self.assertEqual(
            ingress["spec"]["ingress"][0]["from"][0]["podSelector"],
            {"matchLabels": {probes.LABEL: p.run_id}},
        )
        self.assertEqual(
            egress["spec"]["podSelector"]["matchLabels"]["role"], "allowed"
        )

    def test_successful_unauthorized_connection_fails(self):
        p = NetworkHarness(["connected", "connected", "connected"])
        with self.assertRaisesRegex(probes.ProbeError, "Unauthorized client"):
            p.network()

    def test_refusal_network_and_application_failures_are_not_policy_success(self):
        for outcome in ("refused", "network_error", "application_error", "unknown"):
            with self.subTest(outcome=outcome):
                p = NetworkHarness(["connected", "connected", outcome])
                with self.assertRaisesRegex(
                    probes.ProbeError, "does not prove policy isolation"
                ):
                    p.network()

    def test_unreachable_positive_control_fails_before_negative_probe(self):
        p = NetworkHarness(["connected", "timeout"])
        with self.assertRaisesRegex(probes.ProbeError, "positive control failed"):
            p.network()
        self.assertEqual(len(p.calls), 2)

    def test_receiver_failure_after_timeouts_is_not_success(self):
        p = NetworkHarness(
            ["connected", "connected", "timeout", "timeout", "timeout", "refused"]
        )
        with self.assertRaisesRegex(probes.ProbeError, "positive control failed"):
            p.network()

    def test_missing_default_deny_fails_before_creating_resources(self):
        p = NetworkHarness()
        p.baseline = False
        with self.assertRaisesRegex(
            probes.ProbeError, "No namespace-wide default-deny"
        ):
            p.network()
        self.assertEqual(p.resources, [])

    def test_client_exec_failure_is_not_classified_as_timeout(self):
        p = probes.Probes("default")
        with (
            patch.object(p, "kubectl", side_effect=probes.ProbeError("Forbidden")),
            self.assertRaisesRegex(probes.ProbeError, "Forbidden"),
        ):
            p.connection("client", "192.0.2.1")

    def test_invalid_client_output_fails(self):
        for output in ("", "timed out", "{}", "[]"):
            with (
                self.subTest(output=output),
                patch.object(probes.Probes, "kubectl", return_value=output),
                self.assertRaises(probes.ProbeError),
            ):
                probes.Probes("default").connection("client", "192.0.2.1")


NOW = dt.datetime.now(dt.UTC)


def event(**updates):
    result = {
        "rule": probes.RULE,
        "time": NOW.isoformat(),
        "output_fields": {
            "k8s.ns.name": "default",
            "k8s.pod.name": "probe-runtime",
            "proc.cmdline": "sh -c printf securekube-marker",
        },
    }
    result.update(updates)
    return result


class RuntimeTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(contextlib.redirect_stdout(io.StringIO()))

    def test_fresh_correlated_event_required(self):
        logs = "Falco starting\n" + json.dumps(event())
        self.assertTrue(
            probes.matching_event(
                logs, "default", "probe-runtime", "securekube-marker", NOW
            )
        )

    def test_stale_unrelated_and_malformed_events_do_not_pass(self):
        variants = [
            event(time=(NOW - dt.timedelta(seconds=1)).isoformat()),
            event(rule="Unrelated rule"),
            {},
            [],
            {"time": None},
            event(time="invalid"),
            event(time=NOW.replace(tzinfo=None).isoformat()),
        ]
        for field, value in (
            ("k8s.ns.name", "other"),
            ("k8s.pod.name", "other"),
            ("proc.cmdline", "other command"),
            ("proc.cmdline", None),
        ):
            wrong = copy.deepcopy(event())
            wrong["output_fields"][field] = value
            variants.append(wrong)
        for wrong in variants:
            with self.subTest(wrong=wrong):
                self.assertFalse(
                    probes.matching_event(
                        json.dumps(wrong),
                        "default",
                        "probe-runtime",
                        "securekube-marker",
                        NOW,
                    )
                )

    def test_ready_falco_alone_does_not_pass(self):
        p = probes.Probes("default", timeout=1)
        detector = {
            "metadata": {"name": "falco-node"},
            "spec": {"nodeName": "node1"},
            "status": {"conditions": [{"type": "Ready", "status": "True"}]},
        }
        with (
            patch.object(
                p,
                "get",
                side_effect=[
                    {"items": [detector]},
                    {"metadata": {"uid": "probe-uid"}, "spec": {"nodeName": "node1"}},
                ],
            ),
            patch.object(p, "pod", return_value="probe-runtime"),
            patch.object(p, "wait_ready"),
            patch.object(p, "trigger_shell"),
            patch.object(p, "kubectl", return_value="no event"),
            patch.object(probes.time, "monotonic", side_effect=[0, 2]),
            self.assertRaisesRegex(probes.ProbeError, "No correlated Falco"),
        ):
            p.runtime()

    def test_actual_event_is_polled_after_shell_trigger(self):
        p = probes.Probes("default", timeout=1)
        detector = {
            "metadata": {"name": "falco-node"},
            "spec": {"nodeName": "node1"},
            "status": {"conditions": [{"type": "Ready", "status": "True"}]},
        }

        def logs(*args):
            return json.dumps(
                event(
                    time=(
                        dt.datetime.now(dt.UTC) + dt.timedelta(seconds=1)
                    ).isoformat(),
                    output_fields={
                        "k8s.ns.name": "default",
                        "k8s.pod.name": "probe-runtime",
                        "proc.cmdline": f"sh -c securekube-runtime-{p.run_id}",
                    },
                )
            )

        with (
            patch.object(
                p,
                "get",
                side_effect=[
                    {"items": [detector]},
                    {"metadata": {"uid": "probe-uid"}, "spec": {"nodeName": "node1"}},
                ],
            ),
            patch.object(p, "pod", return_value="probe-runtime"),
            patch.object(p, "wait_ready"),
            patch.object(p, "trigger_shell") as trigger,
            patch.object(p, "kubectl", side_effect=logs) as commands,
        ):
            p.runtime()
            trigger.assert_called_once_with(
                "probe-runtime", f"securekube-runtime-{p.run_id}"
            )
            self.assertTrue(
                any(arg.startswith("--since-time=") for arg in commands.call_args.args)
            )

    def test_missing_detector_fails_before_workload_creation(self):
        p = probes.Probes("default")
        with (
            patch.object(p, "get", return_value={"items": []}),
            patch.object(p, "pod") as pod,
        ):
            with self.assertRaisesRegex(probes.ProbeError, "No ready Falco"):
                p.runtime()
            pod.assert_not_called()

    def test_trigger_allocates_remote_and_local_tty(self):
        p = probes.Probes("default")

        def run(command, **kwargs):
            self.assertIn("-t", command)
            self.assertIn("-i", command)
            self.assertTrue(os.isatty(kwargs["stdin"]))
            self.assertEqual(command[-3:], ["sh", "-c", "printf '%s\\n' marker"])
            return subprocess.CompletedProcess(command, 0, "marker", "")

        with patch.object(probes.subprocess, "run", side_effect=run):
            p.trigger_shell("probe-runtime", "marker")


def talon_event(**updates):
    result = {
        "metadata": {"name": "falco-talon-event", "uid": "event-uid"},
        "eventTime": NOW.isoformat(),
        "involvedObject": {
            "kind": "Pod",
            "name": "probe-runtime",
            "namespace": "default",
            "uid": "original-uid",
        },
        "reason": "falco-talon:action:kubernetes:terminate:success",
        "source": {"component": "falco-talon"},
    }
    result.update(updates)
    return result


class TalonEventTests(unittest.TestCase):
    def matches(self, entry):
        return probes.matching_talon_event(
            [entry], "default", "probe-runtime", "original-uid", NOW
        )

    def test_fresh_success_event_matches_original_uid(self):
        self.assertEqual(self.matches(talon_event()), talon_event())

    def test_v03_event_missing_uid_uses_unique_name_and_namespace(self):
        entry = talon_event()
        entry["involvedObject"].pop("uid")
        self.assertIsNotNone(self.matches(entry))

    def test_stale_wrong_source_failure_and_malformed_events_are_rejected(self):
        entries = [
            talon_event(eventTime=(NOW - dt.timedelta(seconds=1)).isoformat()),
            talon_event(reason="falco-talon:action:kubernetes:terminate:failure"),
            talon_event(reason="falco-talon:action:kubernetes:label:success"),
            talon_event(source={"component": "other-controller"}),
            talon_event(eventTime="bad-time"),
            {},
            {"involvedObject": None},
        ]
        for key, value in (
            ("uid", "different-uid"),
            ("name", "other-pod"),
            ("namespace", "other-namespace"),
            ("kind", "Deployment"),
        ):
            entry = talon_event()
            entry["involvedObject"][key] = value
            entries.append(entry)
        for entry in entries:
            with self.subTest(entry=entry):
                self.assertIsNone(self.matches(entry))


class TalonIncompleteReferenceTests(unittest.TestCase):
    """Actual Talon 0.3 event shape observed in the separate integration lab."""

    def event(self):
        return talon_event(
            involvedObject={"kind": "Pod", "namespace": "default"},
            message=(
                "Status: success\n"
                "Event: shell command=sh -c printf securekube-runtime-test terminal=34816\n"
                "Namespace: default\nPod: probe-runtime\n"
                'Output: the pod "probe-runtime" in the namespace "default" has been terminated\n'
            ),
        )

    def matches(self, event, marker="securekube-runtime-test"):
        return probes.matching_talon_event(
            [event], "default", "probe-runtime", "original-uid", NOW, marker=marker
        )

    def test_message_target_requires_exact_command_marker(self):
        self.assertIsNotNone(self.matches(self.event()))
        self.assertIsNone(self.matches(self.event(), marker=None))
        self.assertIsNone(self.matches(self.event(), marker="securekube-runtime-other"))
        event = self.event()
        event["message"] = event["message"].replace(
            "securekube-runtime-test", "securekube-runtime-test-extra"
        )
        self.assertIsNone(self.matches(event))

    def test_exact_namespace_pod_and_termination_output_are_required(self):
        for text in (
            "Namespace: default",
            "Pod: probe-runtime",
            'Output: the pod "probe-runtime" in the namespace "default" has been terminated',
        ):
            with self.subTest(text=text):
                event = self.event()
                event["message"] = event["message"].replace(text, text + "-other")
                self.assertIsNone(self.matches(event))

    def test_message_never_overrides_conflicting_object_identity(self):
        for key, value in (
            ("name", "another-pod"),
            ("uid", "replacement-uid"),
            ("namespace", "another-namespace"),
        ):
            with self.subTest(key=key):
                event = self.event()
                event["involvedObject"][key] = value
                self.assertIsNone(self.matches(event))

    def test_incomplete_reference_still_requires_fresh_success_from_talon(self):
        for update in (
            {"eventTime": (NOW - dt.timedelta(seconds=1)).isoformat()},
            {"reason": "falco-talon:action:kubernetes:terminate:failure"},
            {"source": {"component": "other-controller"}},
        ):
            with self.subTest(update=update):
                event = self.event()
                event.update(update)
                self.assertIsNone(self.matches(event))


class ActiveDefenseTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(contextlib.redirect_stdout(io.StringIO()))
        self.p = probes.Probes("default", timeout=1)

    def test_success_requires_talon_event_and_original_pod_absence(self):
        with (
            patch.object(self.p, "get", return_value={"items": [talon_event()]}),
            patch.object(self.p, "current_pod", return_value=None),
            patch.object(self.p, "cleanup") as cleanup,
        ):
            self.p.wait_talon_response("probe-runtime", "original-uid", NOW)
            self.assertTrue(self.p.evidence["original_pod_absent"])
            self.assertEqual(self.p.evidence["talon_event_uid"], "event-uid")
            cleanup.assert_not_called()  # Cleanup must never be counted as Talon remediation.

    def test_remaining_running_or_terminating_pod_fails_even_with_success_event(self):
        for phase in ("Running", "Pending", "Failed", "Terminating"):
            with (
                self.subTest(phase=phase),
                patch.object(self.p, "get", return_value={"items": [talon_event()]}),
                patch.object(
                    self.p,
                    "current_pod",
                    return_value={
                        "metadata": {"uid": "original-uid"},
                        "status": {"phase": phase},
                    },
                ),
                patch.object(probes.time, "monotonic", side_effect=[0, 2]),
                self.assertRaisesRegex(
                    probes.ProbeError, "Original pod UID .* remains"
                ),
            ):
                self.p.wait_talon_response("probe-runtime", "original-uid", NOW)

    def test_replaced_pod_cannot_pass(self):
        with (
            patch.object(self.p, "get", return_value={"items": [talon_event()]}),
            patch.object(
                self.p, "current_pod", return_value={"metadata": {"uid": "replacement"}}
            ),
            self.assertRaisesRegex(probes.ProbeError, "different UID"),
        ):
            self.p.wait_talon_response("probe-runtime", "original-uid", NOW)

    def test_disappearance_without_talon_evidence_fails(self):
        with (
            patch.object(self.p, "get", return_value={"items": []}),
            patch.object(self.p, "current_pod", return_value=None),
            patch.object(probes.time, "monotonic", side_effect=[0, 2]),
            self.assertRaisesRegex(probes.ProbeError, "no matching Talon"),
        ):
            self.p.wait_talon_response("probe-runtime", "original-uid", NOW)

    def test_api_failure_is_not_pod_deletion(self):
        with (
            patch.object(self.p, "get", return_value={"items": [talon_event()]}),
            patch.object(
                self.p, "current_pod", side_effect=probes.ProbeError("Forbidden")
            ),
            self.assertRaisesRegex(probes.ProbeError, "Forbidden"),
        ):
            self.p.wait_talon_response("probe-runtime", "original-uid", NOW)

    def test_only_successful_empty_lookup_means_absent(self):
        with patch.object(self.p, "kubectl", return_value=""):
            self.assertIsNone(self.p.current_pod("probe-runtime"))
        for output in ("{}", "[]", "not found", "null"):
            with (
                self.subTest(output=output),
                patch.object(self.p, "kubectl", return_value=output),
                self.assertRaisesRegex(probes.ProbeError, "Invalid Pod response"),
            ):
                self.p.current_pod("probe-runtime")

    def test_unavailable_talon_fails_before_creating_pod(self):
        with (
            patch.object(self.p, "get", return_value={"items": []}),
            patch.object(self.p, "pod") as create,
            self.assertRaisesRegex(probes.ProbeError, "active defense unavailable"),
        ):
            self.p.active_defense()
        create.assert_not_called()

    def test_cleanup_preserves_replacement_uid(self):
        self.p.created = [("pod", "probe-runtime")]
        self.p.pod_uids["probe-runtime"] = "original-uid"
        with (
            patch.object(
                self.p, "current_pod", return_value={"metadata": {"uid": "replacement"}}
            ),
            patch.object(self.p, "kubectl") as command,
            self.assertRaisesRegex(probes.ProbeError, "Replacement pod .* preserved"),
        ):
            self.p.cleanup()
        command.assert_not_called()

    def test_cleanup_uses_original_uid_precondition(self):
        self.p.created = [("pod", "probe-runtime")]
        self.p.pod_uids["probe-runtime"] = "original-uid"
        with (
            patch.object(
                self.p,
                "current_pod",
                return_value={"metadata": {"uid": "original-uid"}},
            ),
            patch.object(self.p, "kubectl") as command,
        ):
            self.p.cleanup()
        self.assertIn("--raw", command.call_args.args)
        self.assertEqual(
            command.call_args.kwargs["payload"]["preconditions"],
            {"uid": "original-uid"},
        )

    def test_active_defense_runs_full_detection_and_response_chain(self):
        def get(*args):
            if args[0] == "pods":
                return {
                    "items": [
                        {
                            "metadata": {"name": "detector"},
                            "spec": {"nodeName": "node1"},
                            "status": {
                                "conditions": [{"type": "Ready", "status": "True"}]
                            },
                        }
                    ]
                }
            if args[0] == "events":
                return {
                    "items": [
                        talon_event(
                            eventTime=(
                                dt.datetime.now(dt.UTC) + dt.timedelta(seconds=1)
                            ).isoformat()
                        )
                    ]
                }
            return {"metadata": {"uid": "original-uid"}, "spec": {"nodeName": "node1"}}

        def logs(*args):
            return json.dumps(
                event(
                    time=(
                        dt.datetime.now(dt.UTC) + dt.timedelta(seconds=1)
                    ).isoformat(),
                    output_fields={
                        "k8s.ns.name": "default",
                        "k8s.pod.name": "probe-runtime",
                        "proc.cmdline": f"sh securekube-runtime-{self.p.run_id}",
                    },
                )
            )

        with (
            patch.object(self.p, "get", side_effect=get),
            patch.object(self.p, "pod", return_value="probe-runtime"),
            patch.object(self.p, "wait_ready"),
            patch.object(
                self.p,
                "trigger_shell",
                side_effect=probes.ProbeError("terminated during exec"),
            ),
            patch.object(self.p, "kubectl", side_effect=logs),
            patch.object(self.p, "current_pod", return_value=None),
        ):
            self.p.active_defense()
        self.assertEqual(self.p.evidence["pod_uid"], "original-uid")
        self.assertTrue(self.p.evidence["original_pod_absent"])
        self.assertIn("trigger_error", self.p.evidence)


class ReportingTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(probes, "require_target"))

    def test_console_and_jsonl_record_match_and_append(self):
        with tempfile.TemporaryDirectory() as temp:
            report = Path(temp) / "results.jsonl"
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                for status in ("PASS", "FAIL"):
                    probes.record_result(
                        "runtime",
                        status,
                        "reason\nwith newline",
                        namespace="default",
                        run_id="run1",
                        evidence={"pod_uid": "original-uid"},
                        report=str(report),
                    )
            records = [json.loads(line) for line in report.read_text().splitlines()]
            self.assertEqual([r["status"] for r in records], ["PASS", "FAIL"])
            self.assertEqual(records[0]["evidence"]["pod_uid"], "original-uid")
            self.assertEqual(records[0]["schema_version"], 1)
            console = [
                json.loads(line)
                for line in output.getvalue().splitlines()
                if line.startswith("{")
            ]
            self.assertEqual(console, records)

    def test_unavailable_component_returns_failure_and_structured_reason(self):
        with tempfile.TemporaryDirectory() as temp:
            report = Path(temp) / "results.jsonl"
            with (
                patch.object(
                    sys,
                    "argv",
                    [str(SCRIPT), "active-defense", "--report", str(report)],
                ),
                patch.object(
                    probes.Probes,
                    "active_defense",
                    side_effect=probes.ProbeError("No ready Talon"),
                ),
                patch.object(probes.Probes, "cleanup"),
                contextlib.redirect_stdout(io.StringIO()),
            ):
                self.assertEqual(probes.main(), 1)
            record = json.loads(report.read_text())
            self.assertEqual(record["status"], "FAIL")
            self.assertIn("No ready Talon", record["message"])

    def test_report_write_error_cannot_produce_final_pass(self):
        output = io.StringIO()
        with (
            tempfile.TemporaryDirectory() as temp,
            patch.object(sys, "argv", [str(SCRIPT), "network", "--report", temp]),
            patch.object(probes.Probes, "network"),
            patch.object(probes.Probes, "cleanup"),
            contextlib.redirect_stdout(output),
        ):
            self.assertEqual(probes.main(), 1)
        record = json.loads(output.getvalue().splitlines()[-1])
        self.assertEqual(record["status"], "FAIL")
        self.assertIn("Cannot write JSONL", record["message"])


class ExecutionTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(probes, "require_target"))
        self.enterContext(contextlib.redirect_stdout(io.StringIO()))

    def test_pod_uid_is_captured_from_create_response(self):
        p = probes.Probes("default")
        with patch.object(
            p, "kubectl", return_value='{"metadata":{"uid":"created-uid"}}'
        ) as command:
            p.create({"kind": "Pod", "metadata": {"name": "probe"}})
        self.assertEqual(p.pod_uids["probe"], "created-uid")
        self.assertEqual(p.created, [("pod", "probe")])
        self.assertEqual(command.call_args.args[-2:], ("-o", "json"))

    def test_unknown_creation_uid_is_reported_without_unsafe_cleanup(self):
        p = probes.Probes("default")
        with (
            patch.object(p, "kubectl", return_value="{}"),
            self.assertRaisesRegex(probes.ProbeError, "inspect probe manually"),
        ):
            p.create({"kind": "Pod", "metadata": {"name": "probe"}})
        self.assertEqual(p.created, [])

    def test_cleanup_attempts_all_owned_resources(self):
        p = probes.Probes("default")
        p.created = [("pod", "own-one"), ("pod", "own-two")]
        with patch.object(
            p, "kubectl", side_effect=[probes.ProbeError("unavailable"), ""]
        ) as command:
            with self.assertRaises(probes.ProbeError):
                p.cleanup()
            self.assertEqual(command.call_count, 2)

    def test_main_returns_failure_and_cleans_up_after_failed_probe(self):
        with (
            patch.object(sys, "argv", [str(SCRIPT), "network"]),
            patch.object(
                probes.Probes,
                "network",
                side_effect=probes.ProbeError("Unauthorized client"),
            ),
            patch.object(probes.Probes, "cleanup") as cleanup,
        ):
            self.assertEqual(probes.main(), 1)
            cleanup.assert_called_once()

    def test_main_returns_failure_on_cleanup_error(self):
        with (
            patch.object(sys, "argv", [str(SCRIPT), "network"]),
            patch.object(probes.Probes, "network"),
            patch.object(
                probes.Probes,
                "cleanup",
                side_effect=probes.ProbeError("cleanup failed"),
            ),
        ):
            self.assertEqual(probes.main(), 1)

    def test_kubectl_failure_preserves_error(self):
        failed = subprocess.CompletedProcess([], 1, "", "Forbidden: cannot exec")
        with (
            patch.object(probes.subprocess, "run", return_value=failed),
            self.assertRaisesRegex(probes.ProbeError, "Forbidden: cannot exec"),
        ):
            probes.Probes("default").kubectl("exec", "probe")


class SimulatorIntegrationTests(unittest.TestCase):
    """The Bash score must include only successful probe exit codes."""

    def setUp(self):
        self.directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (self.directory / "kubectl").write_text(
            "#!/bin/sh\n"
            'while [ "$1" = --kubeconfig ] || [ "$1" = --context ]; do shift 2; done\n'
            'if [ "$1" = apply ]; then cat >/dev/null; '
            'echo "$ADMISSION_OUTPUT" >&2; exit "$ADMISSION_STATUS"; fi\n'
            "echo test-context\n"
        )
        (self.directory / "python3").write_text(
            "#!/bin/sh\n"
            'case "$1" in *cluster-command.py) exec "$REAL_PYTHON" "$@";; esac\n'
            'if [ "$2" = record ]; then exec "$REAL_PYTHON" "$@"; fi\n'
            'if [ "$2" = network ]; then code=$NETWORK_STATUS; else code=$RUNTIME_STATUS; fi\n'
            'if [ "$code" = 0 ]; then status=PASS; else status=FAIL; fi\n'
            '"$REAL_PYTHON" "$1" record --check "$2" --status "$status" --message fixture || exit 1\n'
            'exit "$code"\n'
        )
        for script in self.directory.iterdir():
            script.chmod(0o755)

    def run_simulator(
        self,
        network=0,
        runtime=0,
        admission_status=1,
        admission_output="admission webhook validation.gatekeeper.sh denied the request",
        report=None,
    ):
        self.report = self.directory / "results.jsonl"
        self.report.write_text("")
        return subprocess.run(
            ["bash", str(SCRIPT.with_name("simulate-attacks.sh"))],
            env={
                **os.environ,
                "PATH": f"{self.directory}:{os.environ['PATH']}",
                "REAL_PYTHON": sys.executable,
                "KUBECONFIG": str(self.directory / "results.jsonl"),
                "KUBE_CONTEXT": "test-context",
                "NETWORK_STATUS": str(network),
                "RUNTIME_STATUS": str(runtime),
                "ADMISSION_STATUS": str(admission_status),
                "ADMISSION_OUTPUT": admission_output,
                "SECUREKUBE_RESULTS_FILE": str(report or self.report),
            },
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )

    def test_probe_failures_prevent_an_eight_of_eight_score(self):
        for network, runtime, expected_score in (
            (1, 0, 7),
            (0, 1, 7),
            (1, 1, 6),
            (0, 0, 8),
        ):
            with self.subTest(network=network, runtime=runtime):
                result = self.run_simulator(network, runtime)
                self.assertEqual(
                    result.returncode, int(expected_score != 8), result.stderr
                )
                self.assertIn(f"Checks Verified:   {expected_score}", result.stdout)
                self.assertEqual(
                    "ALL 8 SECURITY CHECKS PASSED" in result.stdout, expected_score == 8
                )
                records = [
                    json.loads(line) for line in self.report.read_text().splitlines()
                ]
                self.assertEqual(len(records), 8)
                self.assertEqual(len({r["run_id"] for r in records}), 1)
                self.assertEqual(
                    sum(r["status"] == "PASS" for r in records), expected_score
                )

    def test_permission_webhook_and_api_errors_are_not_policy_rejections(self):
        for message in (
            "Forbidden: cannot create pods",
            "failed calling webhook: connection refused",
            "connection refused",
            "invalid YAML",
        ):
            with self.subTest(message=message):
                result = self.run_simulator(admission_output=message)
                self.assertEqual(result.returncode, 1)
                self.assertIn("Checks Verified:   2", result.stdout)
                records = [
                    json.loads(line) for line in self.report.read_text().splitlines()
                ]
                self.assertTrue(all(r["status"] == "FAIL" for r in records[:6]))

    def test_success_exit_with_denial_text_is_not_a_rejection(self):
        result = self.run_simulator(admission_status=0)
        self.assertEqual(result.returncode, 1)
        self.assertIn("Checks Verified:   2", result.stdout)

    def test_report_failure_prevents_success_summary(self):
        result = self.run_simulator(report=self.directory)
        self.assertEqual(result.returncode, 1)
        self.assertNotIn("ALL 8 SECURITY CHECKS PASSED", result.stdout)
        self.assertIn("Reporting Errors: 6", result.stdout)


class ClientIntegrationTests(unittest.TestCase):
    """Execute the actual in-container HTTP client against a local receiver."""

    def start_receiver(self, response):
        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.end_headers()
                self.wfile.write(response)

            def log_message(self, *args):
                pass

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return server

    def client(self, port):
        result = subprocess.run(
            [sys.executable, "-c", probes.CLIENT, "127.0.0.1", "expected", str(port)],
            capture_output=True,
            text=True,
            timeout=5,
            check=True,
        )
        return json.loads(result.stdout)["result"]

    def test_real_receiver_returns_expected_token(self):
        server = self.start_receiver(b"expected")
        self.assertEqual(self.client(server.server_port), "connected")

    def test_wrong_response_is_application_error(self):
        server = self.start_receiver(b"wrong endpoint")
        self.assertEqual(self.client(server.server_port), "application_error")

    def test_closed_listener_is_refused_not_timeout(self):
        server = http.server.HTTPServer(
            ("127.0.0.1", 0), http.server.BaseHTTPRequestHandler
        )
        port = server.server_port
        server.server_close()
        self.assertEqual(self.client(port), "refused")


if __name__ == "__main__":
    with contextlib.redirect_stdout(io.StringIO()):
        unittest.main()
