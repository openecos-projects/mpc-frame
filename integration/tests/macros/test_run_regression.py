import json
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

import yaml


REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPOSITORY_ROOT / "integration/scripts"))

import run_regression  # noqa: E402


class ReferenceConfigurationTest(unittest.TestCase):
    def test_unsupported_memory_map_is_rejected(self):
        reference = REPOSITORY_ROOT / "integration/reference"
        config = (reference / "config/memory.yml").read_text()
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for key, value in [("reset.pc", 0x31000000), ("regions.flash.base", 0),
                               ("regions.psram.size", 24 * 1024 * 1024)]:
                memory = yaml.safe_load(config)
                section, field = key.rsplit(".", 1)
                node = memory
                for part in section.split("."):
                    node = node[part]
                node[field] = value
                (root / "memory.yml").write_text(yaml.safe_dump(memory))
                result = subprocess.run([sys.executable, str(reference / "scripts/gen_soc_pkg.py"),
                                         "--memory", "memory.yml", "--output", "soc_pkg.sv"],
                                        cwd=root, capture_output=True, text=True)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("reference RTL requires " + key, result.stderr)
                self.assertFalse((root / "soc_pkg.sv").exists())

    def test_custom_assembly_must_include_reference(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "assembly.lock.json").write_text('{"reference":false}')
            config = root / "obj_dir_FrameTop/.build-config"
            result = subprocess.run(["make", "-C", str(REPOSITORY_ROOT / "integration/reference/dv/verilator"),
                                     f"BUILD_DIR={root}", f"FRAME_ASSEMBLY_DIR={root}", str(config)],
                                    capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("reference simulation requires slot 0", result.stderr)
            self.assertFalse(config.exists())


class ReferenceManifestTest(unittest.TestCase):
    def test_loads_reference_test(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            manifest = root / "tests.json"
            manifest.write_text(
                json.dumps(
                    {
                        "tests": [
                            {
                                "name": "boot",
                                "image": "boot.bin",
                                "max_cycles": 10,
                                "uart_stop_text": "done",
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )
            tests = run_regression.load_reference_tests(manifest, root)
            self.assertEqual(tests[0].name, "boot")
            self.assertIn("MAX_CYCLES=10", tests[0].variables)

    def test_requires_acceptance_condition(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            manifest = root / "tests.json"
            for extra in ({}, {"uart_stop_text": ""}, {"gpio_expect": ""}):
                manifest.write_text(json.dumps({"tests": [
                    {"name": "boot", "image": "boot.bin", **extra}]}))
                with self.assertRaises(ValueError):
                    run_regression.load_reference_tests(manifest, root)

    def test_rejects_image_outside_reference_root(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            reference_root = root / "reference"
            reference_root.mkdir()
            manifest = reference_root / "tests.json"
            manifest.write_text(
                json.dumps({"tests": [{"name": "bad", "image": "../bad.bin"}]}),
                encoding="utf-8",
            )
            with self.assertRaises(ValueError) as context:
                run_regression.load_reference_tests(manifest, reference_root)
            self.assertIn("path escapes", str(context.exception))


class ReferenceRunnerTest(unittest.TestCase):
    def test_run_timeout_records_failure(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            runner = run_regression.RegressionRunner(root, trace=False)
            log = root / "timeout.log"
            self.assertFalse(
                runner.run(
                    "timeout-case",
                    ["bash", "-c", "sleep 5"],
                    log,
                    timeout=1,
                )
            )
            self.assertIn("TIMEOUT after 1s", log.read_text(encoding="utf-8"))

    def test_reference_stops_if_assembly_validation_fails(self):
        runner = run_regression.RegressionRunner(REPOSITORY_ROOT, trace=False)
        with patch.object(runner, "make", return_value=False) as make, patch.object(runner, "run") as run:
            runner.reference("boot")
            make.assert_called_once()
            self.assertEqual(make.call_args.args[1], "integrate")
            run.assert_not_called()

    def test_reference_timeout_is_optional(self):
        parser = run_regression._parser()
        args = parser.parse_args(["reference"])
        self.assertIsNone(args.timeout)

    def test_skips_simulation_after_software_build_failure(self):
        class FailingSoftwareRunner(run_regression.RegressionRunner):
            def __init__(self, root):
                super().__init__(root, trace=False)
                self.run_names = []

            def make(self, name, target, log_path, **variables):
                return True

            def run(self, name, command, log_path, timeout=None):
                self.run_names.append(name)
                return not name.endswith("/software")

        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            reference_root = root / "integration/reference"
            reference_root.mkdir(parents=True)
            (reference_root / "tests.json").write_text(
                json.dumps(
                    {
                        "tests": [
                            {
                                "name": "gpio",
                                "image": "build/gpio.bin",
                                "uart_stop_text": "gpio ok",
                                "build": {
                                    "app": "gpio",
                                    "drivers": ["sys_uart", "gpio"],
                                    "link_target": "xip",
                                },
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )

            runner = FailingSoftwareRunner(root)
            runner.reference()

            self.assertEqual(runner.run_names, ["reference/gpio/software"])


if __name__ == "__main__":
    unittest.main()
