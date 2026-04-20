from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, model_validator

AlgorithmName = Literal[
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
    "shell",
    "comb",
    "odd_even",
    "bogo",
    "stalin",
    "pancake",
    "counting",
    "radix",
    "bucket",
]
LayoutName = Literal["stacked", "side_by_side"]
SequenceMode = Literal["sequential", "simultaneous"]
TournamentWinCondition = Literal["faster", "longer"]
RenderOrientation = Literal["portrait", "landscape"]

DEFAULT_ALGORITHMS: list[AlgorithmName] = ["bubble", "quick"]
SUPPORTED_ALGORITHMS: list[AlgorithmName] = [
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
    "shell",
    "comb",
    "odd_even",
    "bogo",
    "stalin",
    "pancake",
    "counting",
    "radix",
    "bucket",
]


class RenderConfig(BaseModel):
    width: int = Field(default=1080, ge=480, le=2160)
    height: int = Field(default=1920, ge=640, le=3840)
    fps: int = Field(default=60, ge=24, le=120)
    end_hold_seconds: float = Field(default=2.0, ge=0.0, le=30.0)
    antialias: bool = True


class BattleIntroConfig(BaseModel):
    enabled: bool = True
    prompt_text: str = "Which will finish first?"
    name_vs_step_seconds: float = Field(default=0.7, ge=0.05, le=10.0)
    algorithm_image_step_seconds: float = Field(default=0.7, ge=0.05, le=10.0)
    prompt_hold_seconds: float = Field(default=1.2, ge=0.0, le=30.0)
    assets_root: Path = Path("assets/intro")
    images_dir: str = "images"
    sounds_dir: str = "sounds"
    name_sound_file: str = "name.wav"
    vs_sound_file: str = "vs.wav"
    prompt_sound_file: str = "prompt.wav"

    @model_validator(mode="before")
    @classmethod
    def _migrate_legacy_step_seconds(cls, data: object) -> object:
        if not isinstance(data, dict):
            return data

        normalized = dict(data)
        legacy_step_seconds = normalized.get("step_seconds")
        if legacy_step_seconds is not None:
            normalized.setdefault("name_vs_step_seconds", legacy_step_seconds)
            normalized.setdefault("algorithm_image_step_seconds", legacy_step_seconds)
        return normalized

    @model_validator(mode="after")
    def _normalize_prompt_text(self) -> "BattleIntroConfig":
        if not self.prompt_text.strip():
            self.prompt_text = "Which will finish first?"
        return self

    @property
    def step_seconds(self) -> float:
        return self.name_vs_step_seconds


def build_tournament_render_config(end_hold_seconds: float = 2.0) -> RenderConfig:
    return build_render_config(end_hold_seconds=end_hold_seconds, orientation="landscape")


def build_render_config(
    end_hold_seconds: float = 2.0,
    orientation: RenderOrientation = "portrait",
) -> RenderConfig:
    if orientation == "landscape":
        return RenderConfig(width=1920, height=1080, end_hold_seconds=end_hold_seconds)
    return RenderConfig(width=1080, height=1920, end_hold_seconds=end_hold_seconds)


class BattleConfig(BaseModel):
    bar_count: int = Field(default=48, ge=8, le=256)
    battle_slots: int = Field(default=2, ge=2, le=8)
    algorithms: list[AlgorithmName] = Field(default_factory=lambda: list(DEFAULT_ALGORITHMS))
    layout: LayoutName = "stacked"
    sequence_mode: SequenceMode = "sequential"
    title: str = "sorting_battle"
    intro: BattleIntroConfig = Field(default_factory=BattleIntroConfig)
    audio_enabled: bool = True
    bar_sound_min_hz: int = Field(default=220, ge=55, le=2000)
    bar_sound_max_hz: int = Field(default=880, ge=110, le=4000)
    bogo_grace_seconds: float = Field(default=6.0, ge=0.2, le=120.0)

    @model_validator(mode="after")
    def _normalize_algorithms(self) -> "BattleConfig":
        if self.battle_slots < 2:
            raise ValueError("battle_slots must be at least 2")

        normalized: list[AlgorithmName] = []
        source = list(self.algorithms) or list(DEFAULT_ALGORITHMS)
        for index in range(self.battle_slots):
            normalized.append(source[index % len(source)])
        self.algorithms = normalized
        return self


class ExportConfig(BaseModel):
    output_root: Path = Path("outputs")
    keep_frames: bool = False
    video_bitrate: str = "8M"
    encoder_backend: Literal["auto", "cpu"] = "auto"
    ffmpeg_threads: int = Field(default=0, ge=0, le=256)


class RunConfig(BaseModel):
    seed: int = Field(ge=0, le=2**32 - 1)
    title: str = "sorting_battle"
    battle: BattleConfig
    render: RenderConfig = Field(default_factory=RenderConfig)
    export: ExportConfig = Field(default_factory=ExportConfig)


class TournamentConfig(BaseModel):
    seed: int = Field(ge=0, le=2**32 - 1)
    title: str = "sorting_tournament"
    entrants: list[AlgorithmName] = Field(default_factory=lambda: list(DEFAULT_ALGORITHMS))
    battle: BattleConfig = Field(
        default_factory=lambda: BattleConfig(
            battle_slots=2,
            algorithms=list(DEFAULT_ALGORITHMS[:2]),
            layout="side_by_side",
            sequence_mode="simultaneous",
            title="sorting_tournament_match",
        )
    )
    render: RenderConfig = Field(default_factory=build_tournament_render_config)
    export: ExportConfig = Field(default_factory=ExportConfig)
    intro_hold_seconds: float = Field(default=2.0, ge=0.0, le=30.0)
    matchup_hold_seconds: float = Field(default=1.0, ge=0.0, le=30.0)
    outro_hold_seconds: float = Field(default=2.0, ge=0.0, le=30.0)
    reset_grand_final: bool = True
    win_condition: TournamentWinCondition = "faster"

    @model_validator(mode="after")
    def _normalize_entrants(self) -> "TournamentConfig":
        if len(self.entrants) < 2:
            raise ValueError("entrants must contain at least two algorithms")
        return self
