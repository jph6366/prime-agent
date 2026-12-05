"""Use the persistent Julia REPL to solve a small sales-analysis task.

Run from Prime Agent's Python REPL:

    from runpy import run_path
    example = run_path("/path/to/prime-agent-runtime/examples/julia_repl_novel_task.py")
    await example["run"]()
"""

from __future__ import annotations

EXPECTED_ANSWER = "North: 75.0% growth (Q4 revenue EUR 35000)"

JULIA_ANALYSIS = """
julia_repl_novel_sales = [
    (region = "North", period = "Q1", revenue = 10_000, orders = 50),
    (region = "North", period = "Q1", revenue = 10_000, orders = 50),
    (region = "North", period = "Q4", revenue = 17_000, orders = 80),
    (region = "North", period = "Q4", revenue = 18_000, orders = 70),
    (region = "South", period = "Q1", revenue = 12_000, orders = 60),
    (region = "South", period = "Q1", revenue = 8_000, orders = 40),
    (region = "South", period = "Q4", revenue = 18_000, orders = 90),
    (region = "South", period = "Q4", revenue = 12_000, orders = 60),
    (region = "West", period = "Q1", revenue = 15_000, orders = 75),
    (region = "West", period = "Q1", revenue = 5_000, orders = 25),
    (region = "West", period = "Q4", revenue = 20_000, orders = 100),
    (region = "West", period = "Q4", revenue = 14_000, orders = 50),
    (region = "East", period = "Q1", revenue = 8_000, orders = 40),
    (region = "East", period = "Q1", revenue = 7_000, orders = 35),
    (region = "East", period = "Q4", revenue = 40_000, orders = 160),
]

julia_repl_novel_totals = Dict{Tuple{String, String}, Tuple{Int, Int}}()
for row in julia_repl_novel_sales
    key = (row.region, row.period)
    previous = get(julia_repl_novel_totals, key, (0, 0))
    julia_repl_novel_totals[key] = (
        previous[1] + row.revenue,
        previous[2] + row.orders,
    )
end

julia_repl_novel_results = NamedTuple[]
regions = sort(unique([row.region for row in julia_repl_novel_sales]))
for region in regions
    q1 = get(julia_repl_novel_totals, (region, "Q1"), (0, 0))
    q4 = get(julia_repl_novel_totals, (region, "Q4"), (0, 0))
    if q1[1] > 0 && q1[2] >= 100 && q4[2] >= 100
        growth_pct = 100 * (q4[1] / q1[1] - 1)
        push!(
            julia_repl_novel_results,
            (region = region, growth_pct = growth_pct, q4_revenue = q4[1]),
        )
    end
end

sort!(julia_repl_novel_results; by = row -> (-row.growth_pct, row.region))
best = first(julia_repl_novel_results)
julia_repl_novel_answer = string(
    best.region,
    ": ",
    round(best.growth_pct; digits = 1),
    "% growth (Q4 revenue EUR ",
    best.q4_revenue,
    ")",
)
"""


async def run() -> str:
    """Find the eligible region with the highest Q1-to-Q4 revenue growth."""
    from rlm import julia

    await julia.eval(JULIA_ANALYSIS)
    result = await julia.eval("print(julia_repl_novel_answer)")
    answer = result.strip()
    if answer != EXPECTED_ANSWER:
        raise AssertionError(f"Expected {EXPECTED_ANSWER!r}, got {answer!r}")

    print(f"Julia REPL novel-task test passed: {answer}")
    return answer
