import pytest

from config.schema import SUPPORTED_ALGORITHMS
from sim.algorithms import build_algorithm


NEW_ALGORITHMS = [
    "cocktail",
    "gnome",
    "binary_insertion",
    "double_selection",
    "comb",
    "odd_even",
    "pancake",
    "counting",
    "radix",
    "bucket",
]


def test_bubble_sort_traces_to_sorted_output() -> None:
    algorithm = build_algorithm("bubble")
    values = [4, 1, 3, 2]
    events = list(algorithm.trace(values))
    assert values == [1, 2, 3, 4]
    assert events[-1].kind == "done"
    assert any(event.kind == "swap" for event in events)


def test_merge_sort_traces_to_sorted_output() -> None:
    algorithm = build_algorithm("merge")
    values = [5, 2, 4, 1, 3]
    events = list(algorithm.trace(values))
    assert values == [1, 2, 3, 4, 5]
    assert events[-1].kind == "done"


@pytest.mark.parametrize("name", NEW_ALGORITHMS)
def test_new_algorithms_are_registered_and_sort(name: str) -> None:
    assert name in SUPPORTED_ALGORITHMS
    algorithm = build_algorithm(name)
    values = [6, 1, 5, 2, 4, 3]
    events = list(algorithm.trace(values))
    assert values == [1, 2, 3, 4, 5, 6]
    assert events[-1].kind == "done"


def test_bogo_sort_is_registered_and_emits_terminal_event() -> None:
    assert "bogo" in SUPPORTED_ALGORITHMS
    algorithm = build_algorithm("bogo")
    values = [6, 1, 5, 2, 4, 3]
    events = list(algorithm.trace(values))
    assert events[-1].kind in {"done", "gave_up"}


def test_stalin_sort_emits_purge_events() -> None:
    algorithm = build_algorithm("stalin")
    values = [3, 1, 4, 2, 5]
    events = list(algorithm.trace(values))
    assert any(event.kind == "purge" for event in events)
    assert events[-1].kind == "done"
    assert values == [3, 4, 5]
