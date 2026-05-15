from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"


class WorkflowToolTests(unittest.TestCase):
    def run_script(self, *args: str) -> dict:
        completed = subprocess.run(
            [sys.executable, *args],
            cwd=ROOT,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            check=False,
        )
        self.assertEqual(completed.returncode, 0, completed.stdout)
        return json.loads(completed.stdout)

    def run_script_raw(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, *args],
            cwd=ROOT,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            check=False,
        )

    def fake_comfyui(self, root: Path) -> Path:
        comfyui = root / "ComfyUI"
        checkpoint_dir = comfyui / "models" / "checkpoints"
        checkpoint_dir.mkdir(parents=True)
        (comfyui / "main.py").write_text("# fake ComfyUI marker\n", encoding="utf-8")
        (checkpoint_dir / "model.safetensors").write_bytes(b"0" * (1024 * 1024 + 1))
        return comfyui

    def test_preflight_prepares_template_before_analysis(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            comfyui = self.fake_comfyui(Path(tmp))
            report = self.run_script(
                str(SCRIPTS / "preflight_report.py"),
                "cat",
                "--template",
                str(ROOT / "references/comfyui-assistant-v1/workflows/txt2img.json"),
                "--comfyui-path",
                str(comfyui),
                "--model",
                "model.safetensors",
                "--positive",
                "cat",
                "--no-api",
                "--json",
            )

        self.assertTrue(report["can_save"])
        self.assertEqual(report["blockers"], [])
        self.assertEqual(report["analysis"]["string_placeholders"], [])

    def test_preflight_infers_family_from_template_without_task(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            comfyui = self.fake_comfyui(Path(tmp))
            report = self.run_script(
                str(SCRIPTS / "preflight_report.py"),
                "--template",
                str(ROOT / "references/comfyui-assistant-v1/workflows/upscale.json"),
                "--comfyui-path",
                str(comfyui),
                "--model",
                "model.safetensors",
                "--input-image",
                "input.png",
                "--no-api",
                "--json",
            )

        self.assertEqual(report["family"], "upscale")
        self.assertTrue(report["can_save"])
        self.assertEqual(report["missing_user_inputs"], [])
        self.assertEqual(report["analysis"]["string_placeholders"], [])

    def test_image_job_upscale_does_not_require_user_prompt(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            comfyui = self.fake_comfyui(root)
            output_dir = root / "job"
            report = self.run_script(
                str(SCRIPTS / "image_job.py"),
                "--family",
                "upscale",
                "--template",
                str(ROOT / "references/comfyui-assistant-v1/workflows/upscale.json"),
                "--comfyui-path",
                str(comfyui),
                "--model",
                "model.safetensors",
                "--input-image",
                "input.png",
                "--output-dir",
                str(output_dir),
                "--json",
            )
            workflow = json.loads((output_dir / "image_job.workflow.json").read_text(encoding="utf-8"))

        self.assertEqual(report["status"], "prepared")
        self.assertTrue(report["can_save"])
        self.assertEqual(workflow["6"]["inputs"]["text"], "high quality, sharp, detailed image")
        self.assertEqual(workflow["11"]["inputs"]["image"], "input.png")

    def test_image_job_rejects_path_traversal_output_name(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            comfyui = self.fake_comfyui(root)
            completed = self.run_script_raw(
                str(SCRIPTS / "image_job.py"),
                "--family",
                "upscale",
                "--template",
                str(ROOT / "references/comfyui-assistant-v1/workflows/upscale.json"),
                "--comfyui-path",
                str(comfyui),
                "--model",
                "model.safetensors",
                "--input-image",
                "input.png",
                "--output-dir",
                str(root / "job"),
                "--name",
                "../escaped",
                "--json",
            )

        self.assertEqual(completed.returncode, 2, completed.stdout)
        self.assertIn("plain filename", completed.stdout)
        self.assertFalse((root / "escaped.workflow.json").exists())

    def test_compat_recommender_upscale_matches_bundled_template(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            comfyui = self.fake_comfyui(Path(tmp))
            report = self.run_script(
                str(SCRIPTS / "compat_recommender.py"),
                "--family",
                "upscale",
                "--comfyui-path",
                str(comfyui),
                "--limit",
                "1",
                "--json",
            )

        self.assertEqual(report["required_model_categories"], ["checkpoints"])
        self.assertEqual(report["missing_requirements"], [])
        self.assertEqual(report["workflow_candidates"][0]["family"], "upscale")

    def test_exported_python_client_unwraps_prompt_payloads(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            wrapped = root / "wrapped.json"
            wrapped.write_text(
                json.dumps({"prompt": {"1": {"class_type": "SaveImage", "inputs": {}}}}),
                encoding="utf-8",
            )
            output_dir = root / "client"
            self.run_script(
                str(SCRIPTS / "api_exporter.py"),
                str(wrapped),
                "--no-api",
                "--allow-issues",
                "--output-dir",
                str(output_dir),
                "--language",
                "python",
                "--json",
            )

            spec = importlib.util.spec_from_file_location("generated_client", output_dir / "run_workflow.py")
            self.assertIsNotNone(spec)
            self.assertIsNotNone(spec.loader)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)

            self.assertEqual(sorted(module.load_workflow(str(wrapped)).keys()), ["1"])

    def test_api_exporter_rejects_non_workflow_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            not_workflow = root / "not_workflow.json"
            not_workflow.write_text(json.dumps({"foo": "bar"}), encoding="utf-8")
            completed = self.run_script_raw(
                str(SCRIPTS / "api_exporter.py"),
                str(not_workflow),
                "--no-api",
                "--allow-issues",
                "--output-dir",
                str(root / "client"),
                "--json",
            )

        self.assertEqual(completed.returncode, 2, completed.stdout)
        self.assertIn("Expected API-format ComfyUI workflow JSON", completed.stdout)

    def test_batch_runner_allows_prompt_optional_upscale_jobs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            plan = root / "batch.json"
            plan.write_text(
                json.dumps(
                    {
                        "defaults": {
                            "family": "upscale",
                            "template": str(ROOT / "references/comfyui-assistant-v1/workflows/upscale.json"),
                            "model": "model.safetensors",
                        },
                        "jobs": [{"name": "up_1", "input_image": "input.png"}],
                    }
                ),
                encoding="utf-8",
            )
            report = self.run_script(
                str(SCRIPTS / "batch_runner.py"),
                str(plan),
                "--output-dir",
                str(root / "batch"),
                "--dry-run",
                "--json",
            )

        self.assertEqual(report["failed"], 0)
        self.assertEqual(report["results"][0]["status"], "planned")
        command = report["results"][0]["command"]
        self.assertEqual(command[2], "--output-dir")
        self.assertIn("--input-image", command)

    def test_batch_runner_still_rejects_prompt_required_jobs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            plan = root / "batch.json"
            plan.write_text(
                json.dumps({"defaults": {"family": "txt2img"}, "jobs": [{"name": "missing_prompt"}]}),
                encoding="utf-8",
            )
            completed = self.run_script_raw(
                str(SCRIPTS / "batch_runner.py"),
                str(plan),
                "--output-dir",
                str(root / "batch"),
                "--dry-run",
                "--json",
            )

        self.assertEqual(completed.returncode, 1, completed.stdout)
        report = json.loads(completed.stdout)
        self.assertEqual(report["failed"], 1)
        self.assertEqual(report["results"][0]["status"], "invalid")

    def test_workflow_patch_rejects_non_workflow_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            not_workflow = root / "not_workflow.json"
            not_workflow.write_text(json.dumps({"foo": "bar"}), encoding="utf-8")
            completed = self.run_script_raw(
                str(SCRIPTS / "workflow_patch.py"),
                str(not_workflow),
                "--output",
                str(root / "patched.json"),
                "--model",
                "model.safetensors",
            )

        self.assertEqual(completed.returncode, 2, completed.stdout)
        self.assertIn("Expected API-format ComfyUI workflow JSON", completed.stdout)

    def test_workflow_analyzer_reports_bad_json_without_traceback(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bad_json = root / "bad.json"
            bad_json.write_text("{bad json", encoding="utf-8")
            completed = self.run_script_raw(str(SCRIPTS / "workflow_analyzer.py"), str(bad_json), "--json")

        self.assertEqual(completed.returncode, 2, completed.stdout)
        self.assertIn("Failed to analyze workflow", completed.stdout)
        self.assertNotIn("Traceback", completed.stdout)

    def test_preflight_reports_bad_json_without_traceback(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bad_json = root / "bad.json"
            bad_json.write_text("{bad json", encoding="utf-8")
            completed = self.run_script_raw(str(SCRIPTS / "preflight_report.py"), "--workflow", str(bad_json), "--json")

        self.assertEqual(completed.returncode, 2, completed.stdout)
        self.assertIn("Failed to build preflight report", completed.stdout)
        self.assertNotIn("Traceback", completed.stdout)


    def test_interaction_plan_auto_satisfies_checkpoints_from_inputs(self) -> None:
        inputs = {
            "family": "ecommerce_product",
            "positive": "red sneaker",
            "model": "sdxl.safetensors",
        }
        report = self.run_script(
            str(SCRIPTS / "interaction_plan.py"),
            "白底商品图",
            "--inputs",
            json.dumps(inputs),
            "--json",
        )

        self.assertEqual(
            report["auto_satisfied_states"],
            ["task_type_confirmed", "inputs_collected", "model_workflow_selected"],
        )
        self.assertEqual(report["next_checkpoint"]["state"], "prompt_reviewed")
        self.assertEqual(report["provided_inputs"], sorted(inputs.keys()))

    def test_interaction_plan_inputs_combine_with_state(self) -> None:
        report = self.run_script(
            str(SCRIPTS / "interaction_plan.py"),
            "生图 cat in studio",
            "--state",
            "task_type_confirmed",
            "--inputs",
            json.dumps({"positive": "cat in studio"}),
            "--json",
        )
        self.assertEqual(report["completed_states"], ["task_type_confirmed"])
        self.assertIn("inputs_collected", report["auto_satisfied_states"])
        self.assertEqual(report["next_checkpoint"]["state"], "model_workflow_selected")

    def test_preflight_compact_omits_full_analysis(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            comfyui = self.fake_comfyui(Path(tmp))
            report = self.run_script(
                str(SCRIPTS / "preflight_report.py"),
                "cat",
                "--template",
                str(ROOT / "references/comfyui-assistant-v1/workflows/txt2img.json"),
                "--comfyui-path",
                str(comfyui),
                "--model",
                "model.safetensors",
                "--positive",
                "cat",
                "--no-api",
                "--compact",
                "--json",
            )

        self.assertNotIn("analysis", report)
        self.assertNotIn("prompts", report)
        self.assertIn("analysis_summary", report)
        self.assertTrue(report["can_save"])
        self.assertEqual(report["blockers"], [])
        self.assertEqual(report["analysis_summary"]["blockers"], 0)
        self.assertEqual(report["analysis_summary"]["string_placeholders"], 0)


if __name__ == "__main__":
    unittest.main()
