from __future__ import annotations

import asyncio
import importlib
import unittest
from unittest import mock

from rlm import JuliaREPL, julia

mcp_module = importlib.import_module("rlm.mcp")


def run(coro):
    return asyncio.run(coro)


class JuliaREPLTests(unittest.TestCase):
    def test_namespace_is_available_from_rlm(self):
        self.assertIsInstance(julia, JuliaREPL)

    def test_eval_forwards_code_and_optional_arguments(self):
        async def call_tool(server, tool, arguments):
            self.assertEqual(server, "julia")
            self.assertEqual(tool, "julia_eval")
            self.assertEqual(
                arguments,
                {
                    "code": "x = 42",
                    "env_path": "/tmp/julia-env",
                    "timeout": 12.5,
                    "julia_cmd": "julia +1.11",
                },
            )
            return "42"

        with mock.patch.object(mcp_module, "call_tool", call_tool):
            result = run(
                julia.eval(
                    "x = 42",
                    env_path="/tmp/julia-env",
                    timeout=12.5,
                    julia_cmd="julia +1.11",
                )
            )
        self.assertEqual(result, "42")

    def test_default_eval_omits_optional_server_arguments(self):
        async def call_tool(server, tool, arguments):
            self.assertEqual((server, tool, arguments), ("julia", "julia_eval", {"code": "1 + 1"}))
            return "2"

        with mock.patch.object(mcp_module, "call_tool", call_tool):
            self.assertEqual(run(julia.eval("1 + 1")), "2")

    def test_management_tools_forward_expected_arguments(self):
        calls = []

        async def call_tool(server, tool, arguments):
            calls.append((server, tool, arguments))
            return "ok"

        repl = JuliaREPL("local-julia")
        with mock.patch.object(mcp_module, "call_tool", call_tool):
            self.assertEqual(run(repl.restart("/tmp/env")), "ok")
            self.assertEqual(run(repl.list_sessions()), "ok")
        self.assertEqual(
            calls,
            [
                ("local-julia", "julia_restart", {"env_path": "/tmp/env"}),
                ("local-julia", "julia_list_sessions", {}),
            ],
        )

    def test_invalid_eval_code_is_rejected(self):
        with self.assertRaisesRegex(TypeError, "code must be str"):
            run(julia.eval(42))

    def test_server_eval_error_is_raised(self):
        async def call_tool(_server, _tool, _arguments):
            return "Error: Julia session has died unexpectedly"

        with mock.patch.object(mcp_module, "call_tool", call_tool):
            with self.assertRaisesRegex(RuntimeError, "Julia session has died unexpectedly"):
                run(julia.eval("1 + 1"))

    def test_non_text_tool_result_is_rejected(self):
        async def call_tool(_server, _tool, _arguments):
            return {"unexpected": "shape"}

        with mock.patch.object(mcp_module, "call_tool", call_tool):
            with self.assertRaisesRegex(RuntimeError, "expected str"):
                run(julia.eval("1 + 1"))


if __name__ == "__main__":
    unittest.main()
