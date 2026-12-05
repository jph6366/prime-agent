from __future__ import annotations

import asyncio
import base64
import unittest
from unittest import mock

from rlm import mcp
from rlm.tool_output import (
    ToolOutputHandler,
    configure_vision_analyzer,
    process_mcp_tool_output,
)


def run(coro):
    return asyncio.run(coro)


class ToolOutputTest(unittest.TestCase):
    def tearDown(self):
        configure_vision_analyzer(None)

    def test_mcp_image_results_are_replaced_with_vlm_text(self):
        image_bytes = b"plot-bytes"
        image = {
            "type": "image",
            "mimeType": "image/png",
            "data": base64.b64encode(image_bytes).decode("ascii"),
        }
        calls = []

        async def analyze(data: bytes, mime_type: str, context: str) -> str:
            calls.append((data, mime_type, context))
            return "Bar chart with clear trend; add units to the axis."

        configure_vision_analyzer(analyze)
        with mock.patch.object(
            mcp,
            "_dispatch",
            new=mock.AsyncMock(return_value=[{"type": "text", "text": "created plot"}, image]),
        ):
            result = run(mcp.call_tool("geo", "plot"))

        self.assertEqual(len(result), 2)
        self.assertEqual(result[0]["text"], "created plot")
        self.assertEqual(result[1]["type"], "text")
        self.assertIn("Bar chart with clear trend", result[1]["text"])
        self.assertIn("add units", result[1]["text"])
        self.assertEqual(calls[0][:2], (image_bytes, "image/png"))
        self.assertIn("created plot", calls[0][2])
        self.assertNotIn(image["data"], calls[0][2])

    def test_vision_mcp_call_is_not_recursively_processed(self):
        image = {
            "type": "image",
            "mimeType": "image/png",
            "data": base64.b64encode(b"plot").decode("ascii"),
        }
        dispatch_calls = 0

        async def dispatch(_call, timeout=None):
            nonlocal dispatch_calls
            dispatch_calls += 1
            if dispatch_calls == 1:
                return [image]
            return {"analysis": "Map labels are readable; add a scale bar."}

        async def analyzer(_data: bytes, _mime_type: str, _context: str) -> str:
            result = await mcp.call_tool("vision", "analyze")
            return result["analysis"]

        configure_vision_analyzer(analyzer)
        with mock.patch.object(mcp, "_dispatch", new=dispatch):
            result = run(mcp.call_tool("geo", "plot"))

        self.assertEqual(dispatch_calls, 2)
        self.assertIn("Map labels are readable", result[0]["text"])

    def test_unconfigured_output_is_unchanged(self):
        image = {
            "type": "image",
            "mimeType": "image/png",
            "data": base64.b64encode(b"plot").decode("ascii"),
        }
        output = [image]

        self.assertIs(run(process_mcp_tool_output(output)), output)

    def test_image_limit_replaces_extra_images_with_explicit_text(self):
        image = {
            "type": "image",
            "mimeType": "image/png",
            "data": base64.b64encode(b"plot").decode("ascii"),
        }

        async def analyze(*_args):
            return "Chart analyzed."

        result = run(
            ToolOutputHandler(analyze, max_images=1).process([image, image])
        )

        self.assertIn("Chart analyzed", result[0]["text"])
        self.assertIn("image limit", result[1]["text"])


if __name__ == "__main__":
    unittest.main()
