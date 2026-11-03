"""No-bypass verification must reject direct wiring, taps and foreign endpoints."""
import json
from pathlib import Path
import unittest

from check_relay_no_bypass import evaluate

ROOT = Path(__file__).resolve().parents[1]
BRIDGE, RELAY, OBSERVER = "/bridge", "/relay", "/observer"


def inventory(**target_changes):
    target = dict(topic="/sensing/example", type="sensor_msgs/msg/Imu", reliable=True, depth=10,
                  relay_input="/driveguard/relay/sensing/example",
                  required_subscribers=["/consumer"], allowed_other_publishers=[])
    target.update(target_changes)
    return {"inventory_version": 1, "bridge_node": BRIDGE, "relay_node": RELAY,
            "allowed_diagnostic_subscribers": [OBSERVER], "targets": [target], "excluded": []}


def graph(original_pubs, original_subs, input_pubs=(), input_subs=()):
    def endpoints(publishers, subscribers):
        return {"publishers": [{"node": node} for node in publishers],
                "subscribers": [{"node": node} for node in subscribers]}
    return {"/sensing/example": endpoints(original_pubs, original_subs),
            "/driveguard/relay/sensing/example": endpoints(input_pubs, input_subs)}


class NoBypassEvaluationTests(unittest.TestCase):
    def test_direct_baseline_passes_direct_and_fails_relayed(self):
        topics = graph([BRIDGE], ["/consumer"])
        self.assertEqual(evaluate(topics, inventory(), "direct")["status"], "passed")
        report = evaluate(topics, inventory(), "relayed")
        self.assertEqual(report["status"], "failed")
        self.assertTrue(any("BYPASS: bridge still publishes" in failure
                            for failure in report["targets"]["/sensing/example"]["failures"]))

    def test_correct_relay_wiring_passes_relayed_and_fails_direct(self):
        topics = graph([RELAY], ["/consumer"], input_pubs=[BRIDGE], input_subs=[RELAY])
        self.assertEqual(evaluate(topics, inventory(), "relayed")["status"], "passed")
        self.assertEqual(evaluate(topics, inventory(), "direct")["status"], "failed")

    def test_bridge_and_relay_both_publishing_original_is_bypass(self):
        topics = graph([RELAY, BRIDGE], ["/consumer"], input_pubs=[BRIDGE], input_subs=[RELAY])
        report = evaluate(topics, inventory(), "relayed")
        self.assertEqual(report["status"], "failed")

    def test_unexpected_tap_on_relay_input_is_bypass(self):
        topics = graph([RELAY], ["/consumer"], input_pubs=[BRIDGE], input_subs=[RELAY, "/rogue"])
        failures = evaluate(topics, inventory(), "relayed")["targets"]["/sensing/example"]["failures"]
        self.assertTrue(any("BYPASS: unexpected relay-input subscribers" in failure for failure in failures))

    def test_diagnostic_observer_on_relay_input_is_allowed(self):
        topics = graph([RELAY], ["/consumer"], input_pubs=[BRIDGE], input_subs=[RELAY, OBSERVER])
        self.assertEqual(evaluate(topics, inventory(), "relayed")["status"], "passed")

    def test_missing_required_subscriber_fails_both_modes(self):
        for expect, pubs, input_pubs, input_subs in (("direct", [BRIDGE], (), ()),
                                                     ("relayed", [RELAY], [BRIDGE], [RELAY])):
            topics = graph(pubs, [], input_pubs=input_pubs, input_subs=input_subs)
            report = evaluate(topics, inventory(), expect)
            self.assertEqual(report["status"], "failed", expect)

    def test_allowed_coexisting_publisher_passes_and_unknown_fails(self):
        allowed = inventory(allowed_other_publishers=["/sensing/gnss_poser"])
        topics = graph([RELAY, "/sensing/gnss_poser"], ["/consumer"], input_pubs=[BRIDGE], input_subs=[RELAY])
        self.assertEqual(evaluate(topics, allowed, "relayed")["status"], "passed")
        self.assertEqual(evaluate(topics, inventory(), "relayed")["status"], "failed")

    def test_foreign_publisher_on_relay_input_fails(self):
        topics = graph([RELAY], ["/consumer"], input_pubs=[BRIDGE, "/rogue"], input_subs=[RELAY])
        self.assertEqual(evaluate(topics, inventory(), "relayed")["status"], "failed")

    def test_missing_relay_input_endpoints_fail_relayed_mode(self):
        topics = graph([RELAY], ["/consumer"])
        failures = evaluate(topics, inventory(), "relayed")["targets"]["/sensing/example"]["failures"]
        self.assertTrue(any("publishers must be exactly the bridge" in failure for failure in failures))

    def test_target_listed_as_excluded_invalidates_inventory(self):
        document = inventory()
        document["excluded"] = [{"topic": "/sensing/example", "reason": "conflict"}]
        topics = graph([RELAY], ["/consumer"], input_pubs=[BRIDGE], input_subs=[RELAY])
        report = evaluate(topics, document, "relayed")
        self.assertEqual(report["status"], "failed")
        self.assertIn("inventory_error", report)

    def test_unknown_expectation_rejected(self):
        with self.assertRaises(ValueError):
            evaluate({}, inventory(), "faulted")


class FrozenInventoryConsistencyTests(unittest.TestCase):
    """The frozen inventory must stay consistent with the qualified bridge routes."""

    @classmethod
    def setUpClass(cls):
        cls.inventory = json.loads((ROOT / "config/dds/relay-inventory.json").read_text(encoding="utf-8"))
        cls.routes = {route["topic"]: route for route in json.loads(
            (ROOT / "config/dds/windows-bridge-routes.json").read_text(encoding="utf-8"))["routes"]}

    def test_every_target_matches_an_allowlisted_to_local_route(self):
        for target in self.inventory["targets"]:
            route = self.routes.get(target["topic"])
            self.assertIsNotNone(route, target["topic"])
            self.assertEqual(route["direction"], "to_local", target["topic"])
            for key in ("type", "reliable", "depth"):
                self.assertEqual(route[key], target[key], target["topic"] + " " + key)

    def test_relay_inputs_are_unique_prefixed_and_not_existing_routes(self):
        prefix = self.inventory["relay_input_prefix"] + "/"
        inputs = [target["relay_input"] for target in self.inventory["targets"]]
        self.assertEqual(len(inputs), len(set(inputs)))
        for target in self.inventory["targets"]:
            self.assertTrue(target["relay_input"].startswith(prefix), target["relay_input"])
            self.assertNotEqual(target["relay_input"], target["topic"])
            self.assertNotIn(target["relay_input"], self.routes)

    def test_ground_truth_and_clock_are_never_relay_targets(self):
        targets = {target["topic"] for target in self.inventory["targets"]}
        self.assertFalse({"/driveguard/ground_truth", "/clock"} & targets)
        excluded = {entry["topic"] for entry in self.inventory["excluded"]}
        self.assertLessEqual({"/driveguard/ground_truth", "/clock"}, excluded)

    def test_relay_routes_variant_is_base_routes_plus_inventory_remaps(self):
        relay_routes = json.loads(
            (ROOT / "config/dds/windows-bridge-routes-relay.json").read_text(encoding="utf-8"))
        remaps = {target["topic"]: target["relay_input"] for target in self.inventory["targets"]}
        self.assertEqual(len(relay_routes["routes"]), len(self.routes))
        for route in relay_routes["routes"]:
            base = dict(self.routes[route["topic"]])
            expected_input = remaps.pop(route["topic"], None)
            if expected_input is not None:
                base["local_topic"] = expected_input
            self.assertEqual(route, base, route["topic"])
        self.assertEqual(remaps, {}, "every inventory target must be remapped in the relay routes")


if __name__ == "__main__":
    unittest.main()
