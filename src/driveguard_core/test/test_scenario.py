from pathlib import Path
import tempfile
import unittest

import yaml

from driveguard_core.scenario import FaultType, load_scenario, scenario_from_mapping


def valid_scenario() -> dict:
    return {
        "schema_version": 1,
        "seed": 0,
        "clock_domain": "simulation",
        "run_start": "autonomous_ready",
        "configuration_identity": "sha256:" + "a" * 64,
        "scenario_id": "shinjuku_baseline_01",
        "autoware_configuration": "reference",
        "initial_pose": {"x": 0.0, "y": 0.0, "z": 0.0, "yaw": 0.0},
        "destination": {"x": 25.0, "y": 4.0, "z": 0.0, "yaw": 0.1},
        "timeout_s": 180.0,
        "evaluation": {
            "stop_speed_threshold_mps": 0.1,
            "stopped_duration_s": 2.0,
            "max_observation_gap_s": 0.5,
            "max_time_to_stop_s": 8.0,
            "max_distance_after_fault_m": 15.0,
            "require_route_completion": True,
        },
    }


class ScenarioParsingTests(unittest.TestCase):
    def test_preserves_versioned_execution_contract(self) -> None:
        data = valid_scenario()
        data["seed"] = 4294967295
        scenario = scenario_from_mapping(data)
        self.assertEqual(scenario.schema_version, 1)
        self.assertEqual(scenario.seed, 4294967295)
        self.assertEqual(scenario.clock_domain, "simulation")
        self.assertEqual(scenario.run_start, "autonomous_ready")
        self.assertEqual(scenario.configuration_identity, data["configuration_identity"])

    def test_rejects_missing_or_unsupported_versions(self) -> None:
        for version in (None, 0, 2, True, 1.0, "1"):
            with self.subTest(version=version):
                data = valid_scenario()
                data["schema_version"] = version
                with self.assertRaisesRegex(ValueError, "schema_version"):
                    scenario_from_mapping(data)
        data = valid_scenario()
        del data["schema_version"]
        with self.assertRaisesRegex(ValueError, "schema_version"):
            scenario_from_mapping(data)

    def test_rejects_invalid_execution_metadata(self) -> None:
        cases = {
            "seed": (None, True, -1, 4294967296, 1.0, "0"),
            "clock_domain": (None, "wall", ""),
            "run_start": (None, "process_launch", ""),
            "configuration_identity": (None, "reference", "sha256:" + "g" * 64),
        }
        for field, values in cases.items():
            for value in values:
                with self.subTest(field=field, value=value):
                    data = valid_scenario()
                    data[field] = value
                    with self.assertRaisesRegex(ValueError, field):
                        scenario_from_mapping(data)
            data = valid_scenario()
            del data[field]
            with self.assertRaisesRegex(ValueError, field):
                scenario_from_mapping(data)

    def test_explicit_null_fault_is_baseline(self) -> None:
        data = valid_scenario()
        data["fault"] = None
        self.assertIsNone(scenario_from_mapping(data).fault)

    def test_parses_baseline_scenario(self) -> None:
        scenario = scenario_from_mapping(valid_scenario())
        self.assertEqual(scenario.scenario_id, "shinjuku_baseline_01")
        self.assertEqual(scenario.autoware_configuration, "reference")
        self.assertIsNone(scenario.fault)
        self.assertTrue(scenario.evaluation.require_route_completion)

    def test_parses_scheduled_message_delay(self) -> None:
        data = valid_scenario()
        data["fault"] = {
            "type": "message_delay", "target_interface": "/sensing/gnss/pose",
            "activation_time_s": 30.0, "duration_s": 5.0, "delay_ms": 250.0,
        }
        scenario = scenario_from_mapping(data)
        self.assertEqual(scenario.fault.fault_type, FaultType.MESSAGE_DELAY)
        self.assertEqual(scenario.fault.delay_ms, 250.0)

    def test_loads_yaml_file(self) -> None:
        content = yaml.safe_dump(valid_scenario())
        with tempfile.TemporaryDirectory() as temporary_directory:
            scenario_path = Path(temporary_directory) / "scenario.yaml"
            scenario_path.write_text(content, encoding="utf-8")
            scenario = load_scenario(scenario_path)
        self.assertEqual(scenario.scenario_id, "shinjuku_baseline_01")

    def test_rejects_unknown_root_fields(self) -> None:
        data = valid_scenario()
        data["fault_typo"] = "gnss_loss"
        with self.assertRaisesRegex(ValueError, "unknown field.*fault_typo"):
            scenario_from_mapping(data)

    def test_rejects_missing_evaluation_criteria(self) -> None:
        data = valid_scenario()
        del data["evaluation"]["stopped_duration_s"]
        with self.assertRaisesRegex(ValueError, "missing required field.*stopped_duration_s"):
            scenario_from_mapping(data)

    def test_rejects_boolean_as_timeout(self) -> None:
        data = valid_scenario()
        data["timeout_s"] = True
        with self.assertRaisesRegex(ValueError, "timeout_s must be a finite number"):
            scenario_from_mapping(data)

    def test_rejects_non_positive_timeout(self) -> None:
        data = valid_scenario()
        data["timeout_s"] = 0
        with self.assertRaisesRegex(ValueError, "timeout_s must be greater than zero"):
            scenario_from_mapping(data)

    def test_rejects_unknown_fault_type(self) -> None:
        data = valid_scenario()
        data["fault"] = {
            "type": "diagnostic_override", "target_interface": "/diagnostics",
            "activation_time_s": 3, "duration_s": 2,
        }
        with self.assertRaisesRegex(ValueError, "fault.type must be one of"):
            scenario_from_mapping(data)

    def test_requires_delay_for_message_delay(self) -> None:
        data = valid_scenario()
        data["fault"] = {
            "type": "message_delay", "target_interface": "/sensing/gnss/pose",
            "activation_time_s": 3, "duration_s": 2,
        }
        with self.assertRaisesRegex(ValueError, "fault.delay_ms must be a finite number"):
            scenario_from_mapping(data)

    def test_rejects_delay_for_other_faults(self) -> None:
        data = valid_scenario()
        data["fault"] = {
            "type": "gnss_loss", "target_interface": "/sensing/gnss/pose",
            "activation_time_s": 3, "duration_s": 2, "delay_ms": 10,
        }
        with self.assertRaisesRegex(ValueError, "only valid for message_delay"):
            scenario_from_mapping(data)

    def test_fault_must_end_before_scenario_timeout(self) -> None:
        data = valid_scenario()
        data["fault"] = {
            "type": "gnss_loss", "target_interface": "/sensing/gnss/pose",
            "activation_time_s": 179, "duration_s": 2,
        }
        with self.assertRaisesRegex(ValueError, "must end before or at"):
            scenario_from_mapping(data)


if __name__ == "__main__":
    unittest.main()
