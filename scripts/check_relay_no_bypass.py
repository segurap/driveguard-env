"""Offline P1-07 verifier: sensor traffic must cross the relay with zero bypass.

Evaluates a captured endpoint graph (``startup.json`` ``runtime_interfaces`` or an
equivalent ``{"topics": ...}`` document) against the frozen relay inventory. Graph
facts alone do not prove delivery; pair a passing graph with nonzero relay forward
counts before claiming the pass-through gate.
"""

import argparse
import json
from pathlib import Path


def endpoint_nodes(topics, topic, role):
    return {entry["node"] for entry in topics.get(topic, {}).get(role, [])}


def evaluate_target(topics, target, inventory, expect):
    """Return a list of human-readable failures for one inventory target."""
    bridge, relay = inventory["bridge_node"], inventory["relay_node"]
    diagnostic = set(inventory.get("allowed_diagnostic_subscribers", []))
    topic, relay_input = target["topic"], target["relay_input"]
    original_pubs = endpoint_nodes(topics, topic, "publishers")
    original_subs = endpoint_nodes(topics, topic, "subscribers")
    input_pubs = endpoint_nodes(topics, relay_input, "publishers")
    input_subs = endpoint_nodes(topics, relay_input, "subscribers")
    allowed_other = set(target.get("allowed_other_publishers", []))
    failures = []
    missing = set(target.get("required_subscribers", [])) - original_subs
    if missing:
        failures.append("missing required subscribers on " + topic + ": " + ", ".join(sorted(missing)))
    if expect == "direct":
        if bridge not in original_pubs:
            failures.append("bridge does not publish " + topic + " directly")
        if relay in original_pubs | original_subs | input_pubs | input_subs:
            failures.append("relay node unexpectedly present on " + topic + " or " + relay_input)
        if input_pubs or input_subs:
            failures.append("relay input " + relay_input + " unexpectedly has endpoints")
        return failures
    if bridge in original_pubs:
        failures.append("BYPASS: bridge still publishes " + topic + " directly")
    if relay not in original_pubs:
        failures.append("relay does not publish " + topic)
    unexpected_pubs = original_pubs - {relay} - allowed_other
    if unexpected_pubs:
        failures.append("unexpected publishers on " + topic + ": " + ", ".join(sorted(unexpected_pubs)))
    if input_pubs != {bridge}:
        failures.append("relay input " + relay_input + " publishers must be exactly the bridge, found: "
                        + (", ".join(sorted(input_pubs)) or "none"))
    if relay not in input_subs:
        failures.append("relay does not subscribe to " + relay_input)
    unexpected_subs = input_subs - {relay} - diagnostic
    if unexpected_subs:
        failures.append("BYPASS: unexpected relay-input subscribers on " + relay_input + ": "
                        + ", ".join(sorted(unexpected_subs)))
    return failures


def evaluate(topics, inventory, expect):
    if expect not in ("relayed", "direct"):
        raise ValueError("expect must be 'relayed' or 'direct'")
    targets = {}
    for target in inventory["targets"]:
        failures = evaluate_target(topics, target, inventory, expect)
        targets[target["topic"]] = {"relay_input": target["relay_input"], "failures": failures}
    excluded = {entry["topic"] for entry in inventory.get("excluded", [])}
    overlap = excluded & {target["topic"] for target in inventory["targets"]}
    report = {
        "expect": expect,
        "status": "passed" if not overlap and all(not entry["failures"] for entry in targets.values()) else "failed",
        "targets": targets,
        "scope": "Endpoint-graph verification only; delivery requires nonzero relay forward counts",
    }
    if overlap:
        report["inventory_error"] = "excluded topics also listed as targets: " + ", ".join(sorted(overlap))
    return report


def load_topics(path):
    document = json.loads(Path(path).read_text(encoding="utf-8"))
    if "runtime_interfaces" in document:
        document = document["runtime_interfaces"]
    topics = document.get("topics")
    if not isinstance(topics, dict):
        raise ValueError("No endpoint topics found in " + str(path))
    return topics


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--interfaces", required=True, type=Path,
                        help="startup.json or an endpoint-graph JSON with a 'topics' mapping")
    parser.add_argument("--inventory", required=True, type=Path)
    parser.add_argument("--expect", required=True, choices=("relayed", "direct"),
                        help="'relayed' proves the no-bypass gate; 'direct' asserts the pre-relay baseline")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = evaluate(load_topics(args.interfaces), json.loads(args.inventory.read_text(encoding="utf-8")),
                      args.expect)
    report["interfaces"] = str(args.interfaces)
    rendered = json.dumps(report, indent=2)
    if args.output:
        args.output.write_text(rendered + "\n", encoding="utf-8")
    print(rendered)
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
