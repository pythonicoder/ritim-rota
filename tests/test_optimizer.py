import random

import pytest

from ritimrota.optimizer import Node, Problem, solve, solve_exact


def random_problem(seed: int, n: int = 8) -> Problem:
    rng = random.Random(seed)
    points = [(rng.uniform(0, 30), rng.uniform(0, 30)) for _ in range(n + 1)]
    travel = [[((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** 0.5 for b in points] for a in points]
    nodes = []
    for _ in range(n):
        opens = rng.uniform(0, 60)
        windows = ((opens, opens + 80),) if rng.random() < 0.4 else None
        nodes.append(Node(rng.uniform(1, 10), rng.choice([10, 20, 30]), rng.choice("ab"), windows))
    return Problem(nodes, travel, 120, rng.random() < 0.5, {"a": 0.5}, rng.choice([0, 12]))


@pytest.mark.parametrize("seed", range(20))
def test_heuristic_is_feasible_and_close_to_optimal(seed):
    problem = random_problem(seed)
    order, best = solve(problem), solve_exact(problem)
    assert problem.schedule(order) is not None
    assert len(order) == len(set(order))
    assert problem.finish(order) <= problem.budget + 1e-6
    assert problem.value(order) <= problem.value(best) + 1e-6
    assert problem.value(order) >= 0.9 * problem.value(best)


def test_waits_for_opening():
    problem = Problem([Node(5, 10, windows=((30, 60),))], [[0, 5], [5, 0]], 60)
    visit = problem.schedule([1])[0]
    assert (visit.arrive, visit.begin, visit.leave) == (5, 30, 40)


def test_closed_and_unreachable_places_are_skipped():
    nodes = [Node(9, 10, windows=()), Node(9, 10)]
    travel = [[0, 1, 1e6], [1, 0, 1e6], [1e6, 1e6, 0]]
    assert solve(Problem(nodes, travel, 60)) == []


def test_round_trip_counts_the_way_back():
    travel = [[0, 25], [25, 0]]
    assert solve(Problem([Node(5, 10)], travel, 50)) == [1]
    assert solve(Problem([Node(5, 10)], travel, 50, round_trip=True)) == []


def test_repeated_category_loses_value():
    nodes = [Node(10, 1, "cafe"), Node(8, 1, "cafe")]
    problem = Problem(nodes, [[0] * 3] * 3, 60, decay={"cafe": 0.5})
    assert problem.value([1, 2]) == problem.value([2, 1]) == 14


def test_variety_bonus_keeps_every_interest_on_the_route():
    nodes = [Node(9, 20, "history"), Node(9, 20, "history"), Node(3, 20, "cafe")]
    travel = [[0] * 4] * 4
    assert sorted(solve(Problem(nodes, travel, 40))) == [1, 2]
    assert 3 in solve(Problem(nodes, travel, 40, variety_bonus=12))


def test_exact_solver_rejects_large_input():
    with pytest.raises(ValueError):
        solve_exact(Problem([Node(1, 1)] * 16, [[0] * 17] * 17, 10))
