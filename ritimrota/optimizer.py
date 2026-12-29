"""Route optimization: the Orienteering Problem with Time Windows (OPTW).

Given scored stops and a fixed time budget, the goal is not to visit everything
but to find the set of stops that fits the budget with the highest total score.
The problem is NP-hard, so there are two solvers:

* `solve`       : GRASP (randomized greedy construction + local search). Used by the app.
* `solve_exact` : Subset DP, O(2^n * n^2). Gives the exact optimum on small instances;
                  used in tests and the benchmark to measure the heuristic's quality.

Times are in minutes. Node 0 is the starting point and `nodes[i]` has index i+1.
"""

import random
import time
from collections import defaultdict
from dataclasses import dataclass, field

EPS = 1e-9


@dataclass(frozen=True)
class Node:
    score: float
    visit: float
    group: str = ""
    # Opening intervals. None: always open, (): never open.
    windows: tuple[tuple[float, float], ...] | None = None


@dataclass(frozen=True)
class Visit:
    node: int
    arrive: float
    begin: float  # later than arrive when waiting for opening
    leave: float


@dataclass
class Problem:
    nodes: list[Node]
    travel: list[list[float]]
    budget: float
    round_trip: bool = False
    decay: dict[str, float] = field(default_factory=dict)
    # Extra score per group on the route, so no chosen interest is forgotten.
    variety_bonus: float = 0.0

    def begin_visit(self, node: int, arrive: float) -> float | None:
        """Earliest time the visit can begin, or None if it fits no window."""
        item = self.nodes[node - 1]
        if item.windows is None:
            return arrive
        for opens, closes in item.windows:
            begin = max(arrive, opens)
            if begin + item.visit <= closes + EPS:
                return begin
        return None

    def schedule(self, order: list[int]) -> list[Visit] | None:
        """Builds the timetable. Returns None if the budget or opening hours are violated."""
        now, here, visits = 0.0, 0, []
        for node in order:
            arrive = now + self.travel[here][node]
            begin = self.begin_visit(node, arrive)
            if begin is None:
                return None
            now = begin + self.nodes[node - 1].visit
            if now > self.budget + EPS:
                return None
            visits.append(Visit(node, arrive, begin, now))
            here = node
        if self.round_trip and order and now + self.travel[here][0] > self.budget + EPS:
            return None
        return visits

    def finish(self, order: list[int]) -> float | None:
        visits = self.schedule(order)
        if visits is None:
            return None
        if not visits:
            return 0.0
        return visits[-1].leave + (self.travel[order[-1]][0] if self.round_trip else 0)

    def value(self, order: list[int]) -> float:
        """Total score. Repeats within a group are worth progressively less."""
        groups: dict[str, list[float]] = defaultdict(list)
        for node in order:
            groups[self.nodes[node - 1].group].append(self.nodes[node - 1].score)
        total = self.variety_bonus * len(groups)
        for group, scores in groups.items():
            factor = self.decay.get(group, 1.0)
            for rank, score in enumerate(sorted(scores, reverse=True)):
                total += score * factor**rank
        return total


def _best_insertion(problem: Problem, order: list[int], node: int) -> tuple[float, int] | None:
    """Finds the position that extends the route the least: (new finish, position)."""
    best = None
    for pos in range(len(order) + 1):
        finish = problem.finish(order[:pos] + [node] + order[pos:])
        if finish is not None and (best is None or finish < best[0]):
            best = (finish, pos)
    return best


def _construct(problem: Problem, order: list[int], rng: random.Random, width: int) -> list[int]:
    """Fills the route by picking randomly among the `width` best score/time candidates."""
    order = list(order)
    remaining = [i for i in range(1, len(problem.nodes) + 1) if i not in order]
    while True:
        base_value, base_finish = problem.value(order), problem.finish(order) or 0.0
        options, still_possible = [], []
        for node in remaining:
            insertion = _best_insertion(problem, order, node)
            if insertion is None:
                continue
            still_possible.append(node)
            finish, pos = insertion
            gain = problem.value(order + [node]) - base_value
            options.append((gain / (max(0.0, finish - base_finish) + 1), node, pos))
        if not options:
            return order
        options.sort(reverse=True)
        _, node, pos = rng.choice(options[:width])
        order.insert(pos, node)
        # A stop that does not fit now will not fit a longer route (assumes triangle inequality).
        remaining = [i for i in still_possible if i != node]


def _shorten(problem: Problem, order: list[int]) -> list[int]:
    """Tries to finish the same stops earlier using 2-opt and relocation moves."""
    best, best_finish = order, problem.finish(order) or 0.0
    improved = True
    while improved:
        improved = False
        n = len(best)
        neighbours = [
            best[:i] + best[i : j + 1][::-1] + best[j + 1 :]
            for i in range(n)
            for j in range(i + 1, n)
        ]
        for i in range(n):
            rest = best[:i] + best[i + 1 :]
            neighbours += [rest[:j] + [best[i]] + rest[j:] for j in range(n) if j != i]
        for candidate in neighbours:
            finish = problem.finish(candidate)
            if finish is not None and finish < best_finish - EPS:
                best, best_finish, improved = candidate, finish, True
                break
    return best


def _exchange(problem: Problem, order: list[int]) -> list[int] | None:
    """Swaps one stop for an unvisited one that raises the total value."""
    current, best, best_value = problem.value(order), None, 0.0
    outside = [i for i in range(1, len(problem.nodes) + 1) if i not in order]
    for i in range(len(order)):
        rest = order[:i] + order[i + 1 :]
        for node in outside:
            value = problem.value(rest + [node])
            if value <= max(current, best_value) + EPS:
                continue
            insertion = _best_insertion(problem, rest, node)
            if insertion is not None:
                best = rest[: insertion[1]] + [node] + rest[insertion[1] :]
                best_value = value
    return best


def solve(
    problem: Problem, iterations: int = 30, seed: int = 0, time_limit: float = 1.5
) -> list[int]:
    """Heuristic solution: node indices in visiting order."""
    rng = random.Random(seed)
    deadline = time.monotonic() + time_limit
    best: list[int] = []
    best_key = (0.0, 0.0)
    for iteration in range(iterations):
        # The first round is purely greedy; later ones are randomized for diversity.
        order = _construct(problem, [], rng, width=1 if iteration == 0 else 4)
        while True:
            order = _construct(problem, _shorten(problem, order), rng, width=1)
            swapped = _exchange(problem, order)
            if swapped is None:
                break
            order = swapped
        order = _shorten(problem, order)
        key = (problem.value(order), -(problem.finish(order) or 0.0))
        if key > best_key:
            best, best_key = order, key
        if time.monotonic() > deadline:
            break
    return best


def solve_exact(problem: Problem) -> list[int]:
    """Exact solution. Since waiting is allowed, finishing a set earlier is never worse,
    so keeping only the earliest finish per (set, last stop) is enough."""
    n = len(problem.nodes)
    if n > 15:
        raise ValueError("The exact solver supports at most 15 stops")
    earliest: dict[tuple[int, int], tuple[float, int]] = {}
    layer = [(0, 0, 0.0)]
    best_state, best_value = None, 0.0
    while layer:
        found: dict[tuple[int, int], tuple[float, int]] = {}
        for mask, last, now in layer:
            for node in range(1, n + 1):
                bit = 1 << (node - 1)
                if mask & bit:
                    continue
                begin = problem.begin_visit(node, now + problem.travel[last][node])
                if begin is None:
                    continue
                leave = begin + problem.nodes[node - 1].visit
                state = (mask | bit, node)
                if leave <= problem.budget + EPS and (
                    state not in found or leave < found[state][0]
                ):
                    found[state] = (leave, last)
        earliest.update(found)
        for (mask, last), (leave, _) in found.items():
            if problem.round_trip and leave + problem.travel[last][0] > problem.budget + EPS:
                continue
            value = problem.value([i + 1 for i in range(n) if mask >> i & 1])
            if value > best_value + EPS:
                best_state, best_value = (mask, last), value
        layer = [(mask, last, leave) for (mask, last), (leave, _) in found.items()]

    order: list[int] = []
    while best_state and best_state[0]:
        mask, last = best_state
        order.append(last)
        best_state = (mask ^ (1 << (last - 1)), earliest[best_state][1])
    return order[::-1]
