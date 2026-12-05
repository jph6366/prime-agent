"""Manual smoke test for ``rlm.julia``; run it from Prime Agent's Python REPL.

    from runpy import run_path
    example = run_path("/path/to/prime-agent-runtime/examples/julia_repl_smoke.py")
    await example["run"]()
"""

from __future__ import annotations


async def run() -> str:
    """Check that Julia bindings persist across separate eval calls."""
    from rlm import julia

    await julia.eval("rlm_julia_smoke_value = 40")
    result = await julia.eval("print(rlm_julia_smoke_value + 2)")
    if result.strip() != "42":
        raise AssertionError(f"Expected Julia result '42', got {result!r}")

    print("Julia REPL smoke test passed: persistent value produced 42.")
    return result.strip()
