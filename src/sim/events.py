from __future__ import annotations

from dataclasses import dataclass
from typing import Literal


EventKind = Literal["compare", "swap", "overwrite", "pivot", "purge", "gave_up", "done"]


@dataclass(frozen=True)
class SortEvent:
    algorithm: str
    kind: EventKind
    indices: tuple[int, ...] = ()
    values: tuple[int, ...] = ()


@dataclass(frozen=True)
class AudioCue:
    frame_index: int
    algorithm: str
    value: int
