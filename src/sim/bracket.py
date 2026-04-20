from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Callable, Literal

from config.schema import TournamentConfig
from sim.battle import BattleResult


StageType = Literal["winners", "losers", "grand_final"]
RoundPhase = Literal["standard", "minor", "major", "grand", "reset"]


@dataclass
class BracketMatchResult:
    stage: StageType
    round_index: int
    match_index: int
    left: str
    right: str | None
    winner: str
    loser: str | None
    bye: bool
    battle_result: BattleResult | None


@dataclass
class BracketRound:
    stage: StageType
    round_index: int
    phase: RoundPhase
    label: str
    matches: list[BracketMatchResult]


@dataclass
class BracketSimulation:
    rounds: list[BracketRound]
    champion: str


def _next_power_of_two(value: int) -> int:
    if value <= 1:
        return 1
    return 1 << (value - 1).bit_length()


def _pairwise(names: list[str | None]) -> list[tuple[str | None, str | None]]:
    pairs: list[tuple[str | None, str | None]] = []
    for index in range(0, len(names), 2):
        left = names[index]
        right = names[index + 1] if index + 1 < len(names) else None
        pairs.append((left, right))
    return pairs


def _winners_label(round_index: int, total_rounds: int) -> str:
    if total_rounds == 1:
        return "Finals"
    if round_index == 1:
        return "Qualifying"
    if round_index == total_rounds:
        return "Finals"
    if round_index == total_rounds - 1:
        return "Semifinals"
    return f"Winners Round {round_index}"


def _losers_label(round_index: int) -> str:
    return f"Losers Round {round_index}"


def _play_round(
    stage: StageType,
    round_index: int,
    phase: RoundPhase,
    label: str,
    participants: list[str],
    run_match: Callable[[str, str, str], BattleResult],
    title_prefix: str,
    win_condition: str,
) -> tuple[BracketRound | None, list[str], list[str]]:
    if not participants:
        return None, [], []

    slots: list[str | None] = list(participants)
    if len(slots) % 2 != 0:
        slots.append(None)

    winners: list[str] = []
    losers: list[str] = []
    matches: list[BracketMatchResult] = []

    for match_index, (left, right) in enumerate(_pairwise(slots), start=1):
        if left is None and right is None:
            continue

        if left is None:
            left = right
            right = None

        if left is None:
            continue

        if right is None:
            winners.append(left)
            matches.append(
                BracketMatchResult(
                    stage=stage,
                    round_index=round_index,
                    match_index=match_index,
                    left=left,
                    right=None,
                    winner=left,
                    loser=None,
                    bye=True,
                    battle_result=None,
                )
            )
            continue

        match_title = f"{title_prefix}_{stage}_{round_index:02d}_{match_index:02d}"
        battle_result = run_match(left, right, match_title)
        winner = battle_result.finish_order[0] if win_condition == "faster" else battle_result.finish_order[-1]
        loser = right if winner == left else left
        winners.append(winner)
        losers.append(loser)
        matches.append(
            BracketMatchResult(
                stage=stage,
                round_index=round_index,
                match_index=match_index,
                left=left,
                right=right,
                winner=winner,
                loser=loser,
                bye=False,
                battle_result=battle_result,
            )
        )

    if not matches:
        return None, winners, losers

    return BracketRound(stage=stage, round_index=round_index, phase=phase, label=label, matches=matches), winners, losers


def simulate_double_elimination(
    config: TournamentConfig,
    run_match: Callable[[str, str, str], BattleResult],
) -> BracketSimulation:
    seeded_size = _next_power_of_two(len(config.entrants))
    winners_pool: list[str | None] = list(config.entrants) + [None] * (seeded_size - len(config.entrants))
    active_slots = max(1, seeded_size)
    winners_round_total = max(1, int(math.log2(active_slots)))

    rounds: list[BracketRound] = []
    losers_carry: list[str] = []
    losers_round_index = 1

    for winners_round_index in range(1, winners_round_total + 1):
        current_winners = [name for name in winners_pool if name is not None]
        winners_label = _winners_label(winners_round_index, winners_round_total)
        winners_round, winners_survivors, dropped_losers = _play_round(
            stage="winners",
            round_index=winners_round_index,
            phase="standard",
            label=winners_label,
            participants=current_winners,
            run_match=run_match,
            title_prefix=config.title,
            win_condition=config.win_condition,
        )
        if winners_round is not None:
            rounds.append(winners_round)

        winners_pool = winners_survivors
        is_last_winners_round = winners_round_index == winners_round_total

        if winners_round_index == 1:
            if len(dropped_losers) > 1:
                losers_round, next_carry, _ = _play_round(
                    stage="losers",
                    round_index=losers_round_index,
                    phase="minor",
                    label=_losers_label(losers_round_index),
                    participants=dropped_losers,
                    run_match=run_match,
                    title_prefix=config.title,
                    win_condition=config.win_condition,
                )
                if losers_round is not None:
                    rounds.append(losers_round)
                    losers_round_index += 1
                losers_carry = next_carry
            else:
                losers_carry = list(dropped_losers)
            continue

        major_inputs = list(losers_carry) + list(dropped_losers)
        if len(major_inputs) > 1:
            major_round, major_winners, _ = _play_round(
                stage="losers",
                round_index=losers_round_index,
                phase="major",
                label=_losers_label(losers_round_index),
                participants=major_inputs,
                run_match=run_match,
                title_prefix=config.title,
                win_condition=config.win_condition,
            )
            if major_round is not None:
                rounds.append(major_round)
                losers_round_index += 1
            losers_carry = major_winners
        else:
            losers_carry = major_inputs

        if not is_last_winners_round and len(losers_carry) > 1:
            minor_round, minor_winners, _ = _play_round(
                stage="losers",
                round_index=losers_round_index,
                phase="minor",
                label=_losers_label(losers_round_index),
                participants=losers_carry,
                run_match=run_match,
                title_prefix=config.title,
                win_condition=config.win_condition,
            )
            if minor_round is not None:
                rounds.append(minor_round)
                losers_round_index += 1
            losers_carry = minor_winners

    winners_champion = winners_pool[0] if winners_pool else None
    if winners_champion is None:
        raise ValueError("Failed to determine winners-bracket champion")

    champion = winners_champion
    if losers_carry:
        finalist = losers_carry[0]
        grand_round, grand_winner, _ = _play_round(
            stage="grand_final",
            round_index=1,
            phase="grand",
            label="Grand Finals",
            participants=[winners_champion, finalist],
            run_match=run_match,
            title_prefix=config.title,
            win_condition=config.win_condition,
        )
        if grand_round is not None:
            rounds.append(grand_round)
        champion = grand_winner[0] if grand_winner else winners_champion

        if config.reset_grand_final and champion == finalist:
            reset_round, reset_winner, _ = _play_round(
                stage="grand_final",
                round_index=2,
                phase="reset",
                label="Grand Finals Reset",
                participants=[winners_champion, finalist],
                run_match=run_match,
                title_prefix=config.title,
                win_condition=config.win_condition,
            )
            if reset_round is not None:
                rounds.append(reset_round)
            champion = reset_winner[0] if reset_winner else champion

    return BracketSimulation(rounds=rounds, champion=champion)