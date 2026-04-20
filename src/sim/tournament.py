from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from typing import Literal

from config.schema import AlgorithmName, RunConfig, TournamentConfig
from sim.battle import BattleResult, build_dataset, run_battle
from sim.bracket import BracketMatchResult, BracketRound, simulate_double_elimination
from sim.events import AudioCue


StageType = Literal["winners", "losers", "grand_final"]


@dataclass
class TournamentBoardMatch:
    stage: StageType
    round_label: str
    match_index: int
    left: str
    right: str | None
    winner: str | None = None
    loser: str | None = None
    active: bool = False
    bye: bool = False


@dataclass
class TournamentBoardSection:
    title: str
    stage: StageType
    matches: list[TournamentBoardMatch]


@dataclass
class TournamentBoardState:
    title: str
    sections: list[TournamentBoardSection]
    champion: str | None = None


@dataclass
class TournamentTimelineEntry:
    kind: Literal["pause", "battle"]
    caption: str
    board: TournamentBoardState
    hold_frames: int = 0
    battle_result: BattleResult | None = None


@dataclass
class TournamentResult:
    config: TournamentConfig
    dataset: list[int]
    timeline: list[TournamentTimelineEntry]
    audio_cues: list[AudioCue]
    frame_count: int
    champion: str


def _build_match_config(config: TournamentConfig, left: str, right: str, title: str) -> RunConfig:
    battle = config.battle.model_copy(
        update={
            "battle_slots": 2,
            "algorithms": [left, right],
            "layout": "stacked",
            "sequence_mode": "simultaneous",
            "title": title,
        }
    )
    return RunConfig(seed=config.seed, title=title, battle=battle, render=config.render, export=config.export)


def _append_pause(
    timeline: list[TournamentTimelineEntry],
    board: TournamentBoardState,
    caption: str,
    hold_seconds: float,
    fps: int,
) -> int:
    hold_frames = max(1, int(round(hold_seconds * fps)))
    timeline.append(TournamentTimelineEntry(kind="pause", caption=caption, board=deepcopy(board), hold_frames=hold_frames))
    return hold_frames


def _append_battle(
    timeline: list[TournamentTimelineEntry],
    board: TournamentBoardState,
    caption: str,
    battle_result: BattleResult,
) -> int:
    timeline.append(TournamentTimelineEntry(kind="battle", caption=caption, board=deepcopy(board), battle_result=battle_result))
    return len(battle_result.frames)


def _record_match(section: TournamentBoardSection, left: str, right: str | None, match_index: int) -> TournamentBoardMatch:
    match = TournamentBoardMatch(stage=section.stage, round_label=section.title, match_index=match_index, left=left, right=right, bye=right is None)
    section.matches.append(match)
    return match


def _matchup_text(match: BracketMatchResult) -> str:
    return f"{match.left} vs {match.right or 'bye'}"


def _advance_caption(round_data: BracketRound, match: BracketMatchResult) -> str:
    if match.bye:
        return f"{round_data.label}: {match.winner} advances by bye"
    if round_data.stage == "losers":
        return f"{round_data.label} complete: {match.winner} survives, {match.loser} is eliminated"
    if round_data.stage == "grand_final":
        return f"{round_data.label} result: {match.winner} wins"
    return f"{round_data.label} complete: {match.winner} advances, {match.loser} drops to losers"


def run_tournament(config: TournamentConfig) -> TournamentResult:
    dataset = build_dataset(config.seed, config.battle.bar_count)
    board = TournamentBoardState(title=config.title, sections=[])
    timeline: list[TournamentTimelineEntry] = []
    audio_cues: list[AudioCue] = []
    frame_cursor = 0

    def add_pause(caption: str, hold_seconds: float | None = None) -> None:
        nonlocal frame_cursor
        frame_cursor += _append_pause(
            timeline,
            board,
            caption,
            config.matchup_hold_seconds if hold_seconds is None else hold_seconds,
            config.render.fps,
        )

    def add_battle(caption: str, result: BattleResult) -> None:
        nonlocal frame_cursor
        for cue in result.audio_cues:
            audio_cues.append(
                AudioCue(
                    frame_index=frame_cursor + cue.frame_index,
                    algorithm=cue.algorithm,
                    value=cue.value,
                )
            )
        frame_cursor += _append_battle(timeline, board, caption, result)

    def run_match(left: str, right: str, match_title: str) -> BattleResult:
        battle_config = _build_match_config(config, left, right, match_title)
        return run_battle(battle_config)

    bracket = simulate_double_elimination(config, run_match)

    section_matches: dict[tuple[str, int, int], TournamentBoardMatch] = {}
    for round_data in bracket.rounds:
        section = TournamentBoardSection(title=round_data.label, stage=round_data.stage, matches=[])
        board.sections.append(section)
        for match_data in round_data.matches:
            placeholder_right = None if match_data.bye else ""
            match = _record_match(section, "", placeholder_right, match_data.match_index)
            section_matches[(round_data.stage, round_data.round_index, match_data.match_index)] = match

    add_pause(f"{config.title}: bracket preview", hold_seconds=config.intro_hold_seconds)

    for round_data in bracket.rounds:
        for match_data in round_data.matches:
            match_key = (round_data.stage, round_data.round_index, match_data.match_index)
            match = section_matches[match_key]
            match.left = match_data.left
            match.right = match_data.right
            match.active = True
            add_pause(f"{round_data.label}: {_matchup_text(match_data)}")

            match.winner = match_data.winner
            match.loser = match_data.loser
            match.active = False

            if match_data.bye:
                add_pause(_advance_caption(round_data, match_data))
                continue

            if match_data.battle_result is None:
                raise ValueError("Missing battle result for non-bye tournament match")

            add_battle(f"{round_data.label}: {match_data.left} vs {match_data.right}", match_data.battle_result)
            add_pause(_advance_caption(round_data, match_data))

    board.champion = bracket.champion
    add_pause(f"Champion crowned: {bracket.champion}", hold_seconds=config.outro_hold_seconds)

    return TournamentResult(
        config=config,
        dataset=dataset,
        timeline=timeline,
        audio_cues=audio_cues,
        frame_count=frame_cursor,
        champion=bracket.champion,
    )