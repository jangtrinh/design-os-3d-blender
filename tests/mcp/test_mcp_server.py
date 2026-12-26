#!/usr/bin/env python3
"""Unit and protocol tests for design-os-3d-blender MCP server."""

import asyncio
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

FIXTURES = Path(__file__).resolve().parents[1] / "execution" / "fixtures"
SRC_DIR = Path(__file__).resolve().parents[2] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from design_os_3d_blender_mcp import server


class TestMCPServerProtocol(unittest.TestCase):
    """Verify MCP protocol surface and sandbox tolerance."""

    def test_tools_registered(self):
        """Ensure all required tools are registered unconditionally."""
        async def check():
            tools = await server.mcp.list_tools()
            tool_names = [t.name for t in tools]
            self.assertIn("blender_runtime_status", tool_names)
            self.assertIn("query_blender_knowledge", tool_names)
            self.assertIn("validate_part_spec", tool_names)
            self.assertIn("execute_blender_pass", tool_names)
        asyncio.run(check())

    def test_prompts_registered(self):
        """Ensure prompts/list returns >= 1 prompt template."""
        async def check():
            prompts = await server.mcp.list_prompts()
            prompt_names = [p.name for p in prompts]
            self.assertIn("design_parametric_part", prompt_names)
            self.assertIn("review_geometry_gate", prompt_names)
        asyncio.run(check())

    def test_resources_registered(self):
        """Ensure resources/list returns >= 1 concrete resource."""
        async def check():
            resources = await server.mcp.list_resources()
            resource_uris = [str(r.uri) for r in resources]
            self.assertIn("blender://knowledge/index", resource_uris)
            self.assertIn("blender://specs/bracket-example", resource_uris)
        asyncio.run(check())

    def test_knowledge_query_tool(self):
        """Verify knowledge query returns structured results."""
        res_raw = server.query_blender_knowledge("bevel")
        res = json.loads(res_raw)
        self.assertEqual(res["query"], "bevel")
        self.assertGreaterEqual(res["total_results"], 1)

    def test_spec_validate_tool(self):
        """Verify part spec validation works with existing fixture."""
        spec_path = "specs/examples/bracket-m3.spec.json"
        res_raw = server.validate_part_spec(spec_path)
        res = json.loads(res_raw)
        self.assertTrue(res["valid"])
        self.assertEqual(len(res["errors"]), 0)

    def validate(self, spec):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "spec.json"
            path.write_text(spec if isinstance(spec, str) else json.dumps(spec), encoding="utf-8")
            return json.loads(server.validate_part_spec(str(path)))

    def test_spec_with_a_wrong_shape_is_invalid_not_a_crash(self):
        """A list root, a text part or a text dimension gets an answer."""
        spec = json.loads((server.SPECS_DIR / "examples" / "bracket-m3.spec.json").read_text(encoding="utf-8"))
        part = spec["parts"][0]
        for name, bad in (
            ("list root", [spec]),
            ("text root", '"spec"'),
            ("number root", "3"),
            ("text part", {**spec, "parts": ["bracket"]}),
            ("parts is an object", {**spec, "parts": {"id": "bracket"}}),
            ("text dimensions", {**spec, "parts": [{**part, "target_dims_mm": "40x20x5"}]}),
            ("two dimensions", {**spec, "parts": [{**part, "target_dims_mm": [40, 20]}]}),
            ("negative dimension", {**spec, "parts": [{**part, "target_dims_mm": [40, -20, 5]}]}),
            ("negative tolerance", {**spec, "parts": [{**part, "tol_mm": -0.2}]}),
            ("zero tolerance", {**spec, "parts": [{**part, "tol_mm": 0}]}),
            ("text tolerance", {**spec, "parts": [{**part, "tol_mm": "0.2"}]}),
            ("infinite tolerance", json.dumps({**spec, "parts": [{**part, "tol_mm": float("inf")}]})),
            ("negative wall", {**spec, "parts": [{**part, "min_wall_mm": -1}]}),
            ("empty id", {**spec, "parts": [{**part, "id": ""}]}),
            ("number object", {**spec, "parts": [{**part, "object": 3}]}),
        ):
            for with_gate in (True, False):
                with self.subTest(name=name, with_gate=with_gate), mock.patch.object(
                        server, "SCRIPTS_DIR", server.REPO_ROOT / ("scripts" if with_gate else "absent")):
                    res = self.validate(bad)
                    self.assertFalse(res["valid"], res)
                    self.assertTrue(res["errors"], res)

    def test_spec_the_gate_would_refuse_is_invalid(self):
        """A spec that would stop the production gate is not called valid."""
        spec = json.loads((server.SPECS_DIR / "examples" / "bracket-m3.spec.json").read_text(encoding="utf-8"))
        spec["parts"].append(dict(spec["parts"][0]))
        res = self.validate(spec)
        self.assertFalse(res["valid"], res)
        self.assertIn("duplicate part id", " ".join(res["errors"]))
        self.assertEqual(res["checked_by"], "production gate")

    def test_spec_check_ignores_a_module_of_the_working_directory(self):
        """A production_gate folder where the server was started is not imported."""
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "production_gate").mkdir()
            (Path(folder) / "production_gate" / "__init__.py").write_text("")
            (Path(folder) / "production_gate" / "spec.py").write_text("raise SystemExit('wrong module')")
            proc = subprocess.run(
                [sys.executable, "-c",
                 f"import sys; sys.path.append({str(server.REPO_ROOT / 'src')!r})\n"
                 "from design_os_3d_blender_mcp import server\n"
                 f"print(server.validate_part_spec({str(server.SPECS_DIR / 'examples' / 'bracket-m3.spec.json')!r}))"],
                cwd=folder, capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertTrue(json.loads(proc.stdout)["valid"], proc.stdout)

    def test_status_names_a_blender_bin_it_could_not_use(self):
        """A wrong BLENDER_BIN is reported even when another Blender is found."""
        with mock.patch.dict(os.environ, {"BLENDER_BIN": "/no/such/blender"}):
            status = json.loads(server.blender_runtime_status())
        self.assertIn("/no/such/blender", status["message"])

    def test_sandbox_zero_blender_survival(self):
        """Ensure server tools survive in environments where Blender is not installed."""
        orig_find = server.find_blender_bin
        try:
            server.find_blender_bin = lambda: None
            status_raw = server.blender_runtime_status()
            status = json.loads(status_raw)
            self.assertFalse(status["blender_available"])
            self.assertIsNone(status["blender_bin"])

            exec_raw = server.execute_blender_pass("dummy_script.py")
            exec_res = json.loads(exec_raw)
            self.assertEqual(exec_res["status"], "error")
            self.assertEqual(exec_res["sentinel"], "AGENT_FAIL")
        finally:
            server.find_blender_bin = orig_find


@unittest.skipUnless(server.find_blender_bin(), "Blender not installed")
class TestExecuteBlenderPass(unittest.TestCase):
    """Run real payloads, so the tool is checked against what Blender prints."""

    def run_pass(self, payload, **kwargs):
        return json.loads(server.execute_blender_pass(str(FIXTURES / payload), **kwargs))

    def test_a_verified_pass_is_reported_as_ok(self):
        res = self.run_pass("payload-emit-ok.py")
        self.assertEqual((res["status"], res["sentinel"], res["returncode"]), ("ok", "AGENT_OK", 0), res)
        self.assertIn("fixture-clean", res["last_line"])

    def test_a_failed_assertion_is_reported_as_fail(self):
        res = self.run_pass("payload-assert-fails.py")
        self.assertEqual((res["status"], res["sentinel"]), ("fail", "AGENT_FAIL"), res)
        self.assertNotEqual(res["returncode"], 0)

    def test_a_printed_ok_is_not_a_verdict(self):
        res = self.run_pass("payload-liar.py")
        self.assertEqual((res["status"], res["sentinel"]), ("fail", "AGENT_FAIL"), res)

    def test_a_missing_blend_file_is_an_error(self):
        res = self.run_pass("payload-emit-ok.py", blend_path="no-such-file.blend")
        self.assertEqual(res["status"], "error", res)
        self.assertIn("no-such-file.blend", res["message"])


if __name__ == "__main__":
    unittest.main()
