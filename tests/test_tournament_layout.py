from config.schema import BattleConfig, TournamentConfig
from render.bracket_layout import build_board_layout
from render.bracket_validator import validate_board_layout
from sim.tournament import run_tournament


def _build_config() -> TournamentConfig:
    return TournamentConfig(
        seed=17,
        title="layout_test",
        entrants=["bubble", "selection", "quick", "heap", "merge", "shell", "comb", "gnome"],
        battle=BattleConfig(
            bar_count=8,
            battle_slots=2,
            algorithms=["bubble", "selection"],
            layout="stacked",
            sequence_mode="simultaneous",
            title="layout_test_match",
        ),
        intro_hold_seconds=0.1,
        matchup_hold_seconds=0.1,
        outro_hold_seconds=0.1,
        reset_grand_final=True,
    )


def test_bracket_layout_stays_inside_canvas() -> None:
    config = _build_config()
    result = run_tournament(config)
    board = result.timeline[-1].board
    layout = build_board_layout(board, config.render.width, config.render.height)

    for group in layout.groups:
        for section in group.sections:
            for match_layout in section.matches:
                rect = match_layout.rect
                assert rect.x >= 0
                assert rect.y >= 0
                assert rect.right <= config.render.width
                assert rect.bottom <= config.render.height


def test_bracket_layout_avoids_vertical_overlap_within_round() -> None:
    config = _build_config()
    result = run_tournament(config)
    board = result.timeline[-1].board
    layout = build_board_layout(board, config.render.width, config.render.height)

    for group in layout.groups:
        for section in group.sections:
            ordered = sorted(section.matches, key=lambda item: item.rect.y)
            for index in range(len(ordered) - 1):
                current = ordered[index].rect
                nxt = ordered[index + 1].rect
                assert current.bottom < nxt.y


def test_bracket_layout_is_deterministic() -> None:
    config = _build_config()
    result = run_tournament(config)
    board = result.timeline[-1].board
    first = build_board_layout(board, config.render.width, config.render.height)
    second = build_board_layout(board, config.render.width, config.render.height)

    assert first == second


def test_bracket_layout_validator_passes_for_generated_layout() -> None:
    config = _build_config()
    result = run_tournament(config)
    board = result.timeline[-1].board
    layout = build_board_layout(board, config.render.width, config.render.height)

    assert validate_board_layout(layout, width=config.render.width, height=config.render.height) == []


def test_bracket_layout_validator_passes_for_ten_entrants() -> None:
    config = TournamentConfig(
        seed=42,
        title="ten_entrants_layout_test",
        entrants=[
            "bubble",
            "cocktail",
            "gnome",
            "insertion",
            "binary_insertion",
            "selection",
            "double_selection",
            "merge",
            "quick",
            "heap",
        ],
        battle=BattleConfig(
            bar_count=12,
            battle_slots=2,
            algorithms=["bubble", "selection"],
            layout="stacked",
            sequence_mode="simultaneous",
            title="layout_test_match",
        ),
        intro_hold_seconds=0.1,
        matchup_hold_seconds=0.1,
        outro_hold_seconds=0.1,
        reset_grand_final=True,
    )
    result = run_tournament(config)
    board = result.timeline[-1].board
    layout = build_board_layout(board, config.render.width, config.render.height)

    assert validate_board_layout(layout, width=config.render.width, height=config.render.height) == []