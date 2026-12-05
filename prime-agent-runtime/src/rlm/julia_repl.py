"""Julia REPL access through the configured julia-mcp MCP server."""

from __future__ import annotations

from typing import Any


class JuliaREPL:
    """Call the persistent Julia session exposed by a julia-mcp server."""

    def __init__(self, server: str = "julia") -> None:
        if not isinstance(server, str) or not server.strip():
            raise ValueError("server must be a non-empty str")
        self.server = server.strip()

    async def eval(
        self,
        code: str,
        *,
        env_path: str | None = None,
        timeout: float | None = None,
        julia_cmd: str | None = None,
    ) -> str:
        """Evaluate Julia code, preserving state in the selected MCP session."""
        if not isinstance(code, str):
            raise TypeError(f"code must be str, got {type(code).__name__}")
        arguments: dict[str, Any] = {"code": code}
        if env_path is not None:
            arguments["env_path"] = env_path
        if timeout is not None:
            arguments["timeout"] = timeout
        if julia_cmd is not None:
            arguments["julia_cmd"] = julia_cmd
        return await self._call_text_tool("julia_eval", arguments)

    async def restart(self, env_path: str | None = None) -> str:
        """Restart a Julia session, clearing its state."""
        arguments = {} if env_path is None else {"env_path": env_path}
        return await self._call_text_tool("julia_restart", arguments)

    async def list_sessions(self) -> str:
        """List the active sessions managed by julia-mcp."""
        return await self._call_text_tool("julia_list_sessions", {})

    async def _call_text_tool(self, tool: str, arguments: dict[str, Any]) -> str:
        from . import mcp

        result = await mcp.call_tool(self.server, tool, arguments)
        if not isinstance(result, str):
            raise RuntimeError(
                f"MCP tool {self.server}.{tool} returned {type(result).__name__}, expected str"
            )
        if tool == "julia_eval" and result.startswith("Error: "):
            raise RuntimeError(result.removeprefix("Error: "))
        return result


julia = JuliaREPL()

__all__ = ["JuliaREPL", "julia"]
