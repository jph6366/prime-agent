"""VLM-backed processing for image-bearing MCP tool results."""

from __future__ import annotations

import base64
import contextvars
import inspect
import json
from collections.abc import Awaitable
from typing import Any, Protocol

_MAX_IMAGE_BYTES = 10 * 1024 * 1024
_MAX_IMAGES_PER_RESULT = 4
_MAX_CONTEXT_CHARS = 4000
_VISION_CALL_ACTIVE: contextvars.ContextVar[bool] = contextvars.ContextVar(
    "_rlm_vision_call_active", default=False
)
_handler: ToolOutputHandler | None = None


class VisionAnalyzer(Protocol):
    def __call__(
        self, image: bytes, mime_type: str, context: str
    ) -> str | Awaitable[str]: ...


class MCPVisionAnalyzer:
    """Adapt a connected MCP image-analysis tool to the runtime handler."""

    def __init__(
        self,
        server: str,
        tool: str,
        image_argument: str = "image_base64",
        mime_type_argument: str = "mime_type",
        context_argument: str = "context",
    ):
        for value, label in ((server, "server"), (tool, "tool")):
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{label} must be a non-empty string")
        self.server = server
        self.tool = tool
        self.image_argument = image_argument
        self.mime_type_argument = mime_type_argument
        self.context_argument = context_argument

    async def __call__(self, image: bytes, mime_type: str, context: str) -> str:
        from .mcp import call_tool

        result = await call_tool(
            self.server,
            self.tool,
            {
                self.image_argument: base64.b64encode(image).decode("ascii"),
                self.mime_type_argument: mime_type,
                self.context_argument: (
                    "Describe the plot's visible content, chart type, axes, legend, "
                    "and apparent pattern. Then suggest concrete improvements to "
                    "readability, aesthetics, and information richness. Do not infer "
                    "values that are not legible.\n\n"
                    f"Related tool output:\n{context[:_MAX_CONTEXT_CHARS]}"
                ),
            },
        )
        return _result_text(result)


class ToolOutputHandler:
    def __init__(
        self,
        vision_analyzer: VisionAnalyzer,
        max_images: int = _MAX_IMAGES_PER_RESULT,
        max_image_bytes: int = _MAX_IMAGE_BYTES,
    ):
        if not callable(vision_analyzer):
            raise TypeError("vision_analyzer must be callable")
        if max_images < 1:
            raise ValueError("max_images must be positive")
        if max_image_bytes < 1:
            raise ValueError("max_image_bytes must be positive")
        self.vision_analyzer = vision_analyzer
        self.max_images = max_images
        self.max_image_bytes = max_image_bytes

    async def process(self, value: Any) -> Any:
        image_count = 0
        context = _text_context(value)[:_MAX_CONTEXT_CHARS]

        async def analyze(data: bytes, mime_type: str) -> dict[str, str]:
            nonlocal image_count
            image_count += 1
            if image_count > self.max_images:
                return _text_block(
                    f"Vision analysis skipped: result exceeded the "
                    f"{self.max_images}-image limit."
                )
            if len(data) > self.max_image_bytes:
                return _text_block(
                    f"Vision analysis skipped: image exceeds "
                    f"{self.max_image_bytes} bytes."
                )
            try:
                analysis = self.vision_analyzer(data, mime_type, context)
                if inspect.isawaitable(analysis):
                    analysis = await analysis
                if not isinstance(analysis, str) or not analysis.strip():
                    raise TypeError("vision analyzer returned no text")
            except Exception as exc:
                analysis = f"Vision analysis failed: {type(exc).__name__}: {exc}"
            return _text_block(f"Visual output analysis:\n{analysis}")

        async def visit(item: Any) -> Any:
            image = _image_payload(item)
            if image is not None:
                data, mime_type = image
                return await analyze(data, mime_type)

            if isinstance(item, list):
                return [await visit(child) for child in item]
            if isinstance(item, dict):
                # Some tools return MIME-keyed payloads rather than MCP image blocks.
                for mime_type, payload in item.items():
                    if mime_type.startswith("image/"):
                        if isinstance(payload, dict):
                            payload = payload.get("data")
                        if isinstance(payload, str):
                            return await analyze(_decode_image(payload), mime_type)
                return {key: await visit(child) for key, child in item.items()}
            return item

        return await visit(value)

    async def analyze_plot(
        self, image: bytes | str, mime_type: str, context: str = ""
    ) -> str:
        data = _decode_image(image)
        if len(data) > self.max_image_bytes:
            raise ValueError(
                f"image exceeds the configured {self.max_image_bytes}-byte limit"
            )
        if not mime_type.startswith("image/"):
            raise ValueError("mime_type must be an image MIME type")
        token = _VISION_CALL_ACTIVE.set(True)
        try:
            result = self.vision_analyzer(data, mime_type, context[:_MAX_CONTEXT_CHARS])
            if inspect.isawaitable(result):
                result = await result
        finally:
            _VISION_CALL_ACTIVE.reset(token)
        if not isinstance(result, str) or not result.strip():
            raise TypeError("vision analyzer returned no text")
        return result


def configure_vision_analyzer(analyzer: VisionAnalyzer | None) -> None:
    """Enable or disable automatic VLM processing of MCP image results."""
    global _handler
    _handler = ToolOutputHandler(analyzer) if analyzer is not None else None


def configure_mcp_vision_analyzer(
    server: str,
    tool: str,
    *,
    image_argument: str = "image_base64",
    mime_type_argument: str = "mime_type",
    context_argument: str = "context",
) -> None:
    """Route image-bearing MCP results to an explicitly selected VLM MCP tool."""
    configure_vision_analyzer(
        MCPVisionAnalyzer(
            server,
            tool,
            image_argument,
            mime_type_argument,
            context_argument,
        )
    )


async def process_mcp_tool_output(value: Any) -> Any:
    if _handler is None or _VISION_CALL_ACTIVE.get():
        return value
    token = _VISION_CALL_ACTIVE.set(True)
    try:
        return await _handler.process(value)
    finally:
        _VISION_CALL_ACTIVE.reset(token)


async def analyze_plot(image: bytes | str, mime_type: str, context: str = "") -> str:
    """Analyze a REPL-generated image with the configured VLM and return text."""
    if _handler is None:
        raise RuntimeError(
            "No VLM is configured; call configure_mcp_vision_analyzer() or "
            "configure_vision_analyzer() first."
        )
    return await _handler.analyze_plot(image, mime_type, context)


def _image_payload(value: Any) -> tuple[bytes, str] | None:
    if not isinstance(value, dict):
        return None
    mime_type = value.get("mimeType") or value.get("mime_type")
    image_type = value.get("type")
    if (
        image_type not in ("image", "image_url")
        or not isinstance(mime_type, str)
        or not mime_type.startswith("image/")
    ):
        return None
    encoded = value.get("data")
    if not isinstance(encoded, str):
        return None
    if len(encoded) > ((_MAX_IMAGE_BYTES + 2) // 3) * 4:
        raise ValueError(f"encoded image exceeds the {_MAX_IMAGE_BYTES}-byte limit")
    return _decode_image(encoded), mime_type


def _decode_image(value: bytes | str) -> bytes:
    if isinstance(value, bytes):
        return value
    if not isinstance(value, str):
        raise TypeError("image data must be bytes or base64 text")
    try:
        return base64.b64decode(value, validate=True)
    except ValueError as exc:
        raise ValueError("image data must be valid base64") from exc


def _text_block(text: str) -> dict[str, str]:
    return {"type": "text", "text": text}


def _text_context(value: Any) -> str:
    def strip_images(item: Any) -> Any:
        if _is_image_block(item):
            return "[visual output]"
        if isinstance(item, list):
            return [strip_images(child) for child in item]
        if isinstance(item, dict):
            return {
                key: "[visual output]" if key.startswith("image/") else strip_images(child)
                for key, child in item.items()
            }
        return item

    try:
        return json.dumps(strip_images(value), ensure_ascii=False, default=str)
    except (TypeError, ValueError):
        return str(value)


def _is_image_block(value: Any) -> bool:
    if not isinstance(value, dict):
        return False
    mime_type = value.get("mimeType") or value.get("mime_type")
    return (
        value.get("type") in ("image", "image_url")
        and isinstance(mime_type, str)
        and mime_type.startswith("image/")
        and isinstance(value.get("data"), str)
    )


def _result_text(value: Any) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        for key in ("analysis", "description", "text", "result"):
            text = value.get(key)
            if isinstance(text, str) and text.strip():
                return text
    if isinstance(value, list):
        texts = [
            item.get("text")
            for item in value
            if isinstance(item, dict) and isinstance(item.get("text"), str)
        ]
        if texts:
            return "\n".join(texts)
    return json.dumps(value, ensure_ascii=False, default=str)
