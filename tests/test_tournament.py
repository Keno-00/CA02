from config.schema import BattleConfig, TournamentConfig, build_tournament_render_config
from sim.tournament import run_tournament
from export.tournament import _build_tournament_event_overlay_cues, _resolve_ack_sound, export_tournament_video


def _build_tournament_config() -> TournamentConfig:
    return TournamentConfig(
        seed=11,
        title="tournament_test",
        entrants=["bubble", "selection", "quick", "heap"],
        battle=BattleConfig(
            bar_count=8,
            battle_slots=2,
            algorithms=["bubble", "selection"],
            layout="side_by_side",
            sequence_mode="simultaneous",
            title="tournament_test_match",
        ),
        intro_hold_seconds=0.1,
        matchup_hold_seconds=0.1,
        outro_hold_seconds=0.1,
        reset_grand_final=True,
    )


def test_tournament_builds_bracket_timeline() -> None:
    result = run_tournament(_build_tournament_config())

    assert result.champion in {"bubble", "selection", "quick", "heap"}
    assert result.frame_count > 0
    assert any(entry.kind == "battle" for entry in result.timeline)
    assert any(section.title == "Qualifying" for entry in result.timeline for section in entry.board.sections)
    assert any(section.title.startswith("Losers Round") for entry in result.timeline for section in entry.board.sections)


def test_tournament_uses_landscape_render_defaults() -> None:
    config = _build_tournament_config()
    assert config.render.width == 1920
    assert config.render.height == 1080
    assert build_tournament_render_config(1.5).width == 1920


def test_tournament_export_writes_video(tmp_path) -> None:
    config = _build_tournament_config()
    config.export.output_root = tmp_path
    result = run_tournament(config)
    output_path = export_tournament_video(result)

    assert output_path.exists()
    assert output_path.stat().st_size > 0


def test_tournament_losers_progression_for_eight_entrants() -> None:
    config = _build_tournament_config()
    config.entrants = [
        "bubble",
        "selection",
        "quick",
        "heap",
        "merge",
        "shell",
        "comb",
        "gnome",
    ]
    result = run_tournament(config)

    section_titles = [section.title for entry in result.timeline for section in entry.board.sections]
    losers_round_titles = [title for title in section_titles if title.startswith("Losers Round")]

    assert any(title == "Finals" for title in section_titles)
    assert len(set(losers_round_titles)) >= 4


def test_tournament_prebuilds_full_bracket_before_matches() -> None:
    config = _build_tournament_config()
    config.entrants = ["bubble", "selection", "quick", "heap", "merge", "shell", "comb", "gnome"]
    result = run_tournament(config)

    first_entry = result.timeline[0]
    assert first_entry.kind == "pause"

    section_titles = [section.title for section in first_entry.board.sections]
    assert "Qualifying" in section_titles
    assert "Finals" in section_titles
    assert any(title.startswith("Losers Round") for title in section_titles)

    all_first_frame_matches = [match for section in first_entry.board.sections for match in section.matches]
    assert all(not match.active for match in all_first_frame_matches)
    assert all(match.winner is None for match in all_first_frame_matches)
    assert any(match.left == "" for match in all_first_frame_matches)
    assert all(match.loser is None for match in all_first_frame_matches)


def test_tournament_win_condition_changes_champion_for_two_entrants() -> None:
    faster_config = _build_tournament_config()
    faster_config.entrants = ["bubble", "quick"]
    faster_config.win_condition = "faster"
    faster_result = run_tournament(faster_config)

    longer_config = _build_tournament_config()
    longer_config.entrants = ["bubble", "quick"]
    longer_config.win_condition = "longer"
    longer_result = run_tournament(longer_config)

    assert faster_result.champion in {"bubble", "quick"}
    assert longer_result.champion in {"bubble", "quick"}
    assert faster_result.champion != longer_result.champion


def test_tournament_ack_uses_top_level_assets_path(tmp_path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "assets").mkdir(parents=True, exist_ok=True)
    (tmp_path / "assets" / "ack.mp3").write_bytes(b"ack")

    config = _build_tournament_config()
    config.entrants = ["stalin", "selection"]
    config.battle.algorithms = ["stalin", "selection"]
    result = run_tournament(config)

    ack_sound = _resolve_ack_sound(config)
    assert ack_sound == (tmp_path / "assets" / "ack.mp3").relative_to(tmp_path)

    overlays = _build_tournament_event_overlay_cues(result, ack_sound)
    assert any(cue.sound_path == (tmp_path / "assets" / "ack.mp3").relative_to(tmp_path) for cue in overlays)
