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


if __name__ == "__main__":
    unittest.main()
