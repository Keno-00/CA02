from __future__ import annotations

from dataclasses import dataclass

from config.schema import BattleConfig, DEFAULT_ALGORITHMS, RenderConfig, RunConfig
from utils.seeding import build_rng, derive_seed


@dataclass(frozen=True)
class BatchJob:
    config: RunConfig


def build_full_run_jobs(base_seed: int, per_run: int = 10) -> list[BatchJob]:
    jobs: list[BatchJob] = []
    for index in range(per_run):
        seed = derive_seed(base_seed, "batch", index)
        rng = build_rng(seed, "batch_variant")
        slot_count = rng.randint(2, 4)
        algorithms = [DEFAULT_ALGORITHMS[(index + offset) % len(DEFAULT_ALGORITHMS)] for offset in range(slot_count)]
        battle = BattleConfig(
            bar_count=rng.randint(24, 72),
            battle_slots=slot_count,
            algorithms=algorithms,
            layout=rng.choice(["stacked", "side_by_side"]),
            sequence_mode=rng.choice(["sequential", "simultaneous"]),
            title=f"sorting_battle_{index:02d}",
        )
        render = RenderConfig(end_hold_seconds=rng.uniform(1.5, 4.0))
        jobs.append(BatchJob(config=RunConfig(seed=seed, title=battle.title, battle=battle, render=render)))
    return jobs
