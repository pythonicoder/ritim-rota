"""Compares the heuristic solver with the exact solution and a simple greedy method.

    python scripts/benchmark.py [number of instances]
"""

import random
import sys
import time

from ritimrota.optimizer import Node, Problem, solve, solve_exact


def make_problem(rng: random.Random, n: int) -> Problem:
    points = [(rng.uniform(0, 35), rng.uniform(0, 35)) for _ in range(n + 1)]
    travel = [[((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** 0.5 for b in points] for a in points]
    nodes = []
    for _ in range(n):
        opens = rng.uniform(0, 100)
        windows = ((opens, opens + 90),) if rng.random() < 0.4 else None
        nodes.append(Node(rng.uniform(1, 10), rng.choice([10, 15, 30]), rng.choice("abc"), windows))
    return Problem(nodes, travel, 180, rng.random() < 0.5, {"a": 0.85, "b": 0.6, "c": 0.3}, 12)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    count = int(sys.argv[1]) if len(sys.argv) > 1 else 40
    rng = random.Random(42)
    methods = {
        "Single greedy + local search": lambda p: solve(p, iterations=1),
        "GRASP (used by the app)": solve,
    }
    problems = [make_problem(rng, 11) for _ in range(count)]
    started = time.perf_counter()
    best = [p.value(solve_exact(p)) for p in problems]
    print(f"{count} instances, 11 candidate stops, 180 min budget\n")
    print(f"{'Method':<38}{'Avg quality':>12}{'Worst':>10}{'Optimum':>10}{'Time/inst.':>13}")
    exact_ms = (time.perf_counter() - started) / count * 1000
    print(f"{'Exact (DP)':<38}{'100.0%':>12}{'100.0%':>10}{count:>7}/{count}{exact_ms:>10.0f} ms")
    for name, method in methods.items():
        started = time.perf_counter()
        ratios = [p.value(method(p)) / b if b else 1 for p, b in zip(problems, best, strict=True)]
        elapsed = (time.perf_counter() - started) / count * 1000
        hits = sum(r > 1 - 1e-6 for r in ratios)
        mean, worst = f"{100 * sum(ratios) / count:.1f}%", f"{100 * min(ratios):.1f}%"
        print(f"{name:<38}{mean:>12}{worst:>10}{hits:>7}/{count}{elapsed:>10.0f} ms")


if __name__ == "__main__":
    main()
