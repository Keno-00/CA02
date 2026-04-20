from __future__ import annotations

from pathlib import Path

from config.schema import TournamentConfig
from export.tournament import export_tournament_video
from sim.tournament import TournamentResult, run_tournament


def run_tournament_simulation(config: TournamentConfig) -> Path:
    result = run_tournament(config)
    return export_tournament_video(result)