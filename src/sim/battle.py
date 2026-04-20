from __future__ import annotations

from dataclasses import dataclass

from config.schema import BattleConfig, RunConfig
from utils.seeding import build_rng

from .algorithms import build_algorithm
from .events import AudioCue, SortEvent


@dataclass
class LaneSnapshot:
    algorithm: str
    values: list[int]
    active_indices: tuple[int, ...] = ()
    done: bool = False
    gave_up: bool = False
    last_event: SortEvent | None = None
    started_frame: int | None = None
    finished_frame: int | None = None


@dataclass
class BattleFrame:
    frame_index: int
    lanes: list[LaneSnapshot]


@dataclass
class LaneStats:
    algorithm: str
    comparisons: int = 0
    swaps: int = 0
    overwrites: int = 0
    gave_up: bool = False
    finish_frame: int | None = None


@dataclass
class BattleResult:
    config: RunConfig
    dataset: list[int]
    frames: list[BattleFrame]
    audio_cues: list[AudioCue]
    lane_stats: list[LaneStats]
    finish_order: list[str]


def build_dataset(seed: int, bar_count: int) -> list[int]:
    rng = build_rng(seed, "dataset")
    values = list(range(1, bar_count + 1))
    rng.shuffle(values)
    return values


def _initial_lanes(config: BattleConfig, dataset: list[int]) -> list[LaneSnapshot]:
    return [LaneSnapshot(algorithm=name, values=list(dataset)) for name in config.algorithms]


def _clone_lane(lane: LaneSnapshot) -> LaneSnapshot:
    return LaneSnapshot(
        algorithm=lane.algorithm,
        values=list(lane.values),
        active_indices=lane.active_indices,
        done=lane.done,
        gave_up=lane.gave_up,
        last_event=lane.last_event,
        started_frame=lane.started_frame,
        finished_frame=lane.finished_frame,
    )


def _apply_event_to_values(values: list[int], event: SortEvent) -> None:
    if event.kind == "swap" and len(event.indices) >= 2:
        left, right = event.indices[:2]
        values[left], values[right] = values[right], values[left]
    elif event.kind == "overwrite" and event.indices and event.values:
        values[event.indices[0]] = event.values[0]
    elif event.kind == "purge" and event.indices:
        index = event.indices[0]
        if 0 <= index < len(values):
            del values[index]


def _advance_lane(
    lane: LaneSnapshot,
    event: SortEvent,
    audio_cues: list[AudioCue],
    frame_index: int,
    stats: LaneStats,
) -> None:
    if lane.started_frame is None and event.kind != "done":
        lane.started_frame = frame_index
    lane.active_indices = event.indices
    lane.last_event = event
    if event.kind == "swap" and len(event.indices) >= 2:
        stats.swaps += 1
        audio_cues.append(AudioCue(frame_index=frame_index, algorithm=lane.algorithm, value=lane.values[event.indices[0]]))
        audio_cues.append(AudioCue(frame_index=frame_index, algorithm=lane.algorithm, value=lane.values[event.indices[1]]))
    elif event.kind == "overwrite" and event.indices and event.values:
        stats.overwrites += 1
        audio_cues.append(AudioCue(frame_index=frame_index, algorithm=lane.algorithm, value=event.values[0]))
    elif event.kind in {"compare", "pivot"} and event.indices:
        stats.comparisons += 1
        audio_cues.append(AudioCue(frame_index=frame_index, algorithm=lane.algorithm, value=lane.values[event.indices[0]]))
    elif event.kind == "gave_up":
        stats.gave_up = True
    if event.kind == "done":
        lane.done = True
        if lane.finished_frame is None:
            lane.finished_frame = frame_index
    elif event.kind == "gave_up":
        lane.done = True
        lane.gave_up = True
        if lane.finished_frame is None:
            lane.finished_frame = frame_index
    _apply_event_to_values(lane.values, event)


def _append_finish_sweep(
    lanes: list[LaneSnapshot],
    lane_stats: list[LaneStats],
    frames: list[BattleFrame],
    audio_cues: list[AudioCue],
    start_frame: int,
    sweep_steps: int,
) -> None:
    sorted_values = [list(lane.values) for lane in lanes]
    if not sorted_values:
        return

    for step in range(max(1, sweep_steps)):
        for lane_index, lane in enumerate(lanes):
            lane.values = list(sorted_values[lane_index])
            lane_value_count = len(lane.values)
            if lane_value_count == 0:
                lane.active_indices = ()
                lane.last_event = SortEvent(algorithm=lane.algorithm, kind="done")
                continue
            if sweep_steps <= 1:
                sweep_index = 0
            else:
                sweep_index = round(step * (lane_value_count - 1) / (sweep_steps - 1))
            lane.active_indices = (sweep_index,)
            if lane.started_frame is None:
                lane.started_frame = start_frame
            lane.last_event = SortEvent(algorithm=lane.algorithm, kind="done", indices=(sweep_index,))
            audio_cues.append(AudioCue(frame_index=start_frame + step, algorithm=lane.algorithm, value=lane.values[sweep_index]))

        frames.append(
            BattleFrame(
                frame_index=start_frame + step,
                lanes=[
                    LaneSnapshot(
                        algorithm=lane.algorithm,
                        values=list(lane.values),
                        active_indices=lane.active_indices,
                        done=True,
                        last_event=lane.last_event,
                        started_frame=lane.started_frame,
                        finished_frame=lane.finished_frame,
                    )
                    for lane in lanes
                ],
            )
        )

    for lane, stats in zip(lanes, lane_stats, strict=True):
        if lane.finished_frame is None:
            lane.finished_frame = start_frame + max(0, sweep_steps - 1)
        stats.finish_frame = lane.finished_frame


def run_battle(config: RunConfig) -> BattleResult:
    dataset = build_dataset(config.seed, config.battle.bar_count)
    lane_iterators = []
    for name in config.battle.algorithms:
        algorithm = build_algorithm(name)
        lane_iterators.append(iter(algorithm.trace(list(dataset))))

    lanes = _initial_lanes(config.battle, dataset)
    lane_stats = [LaneStats(algorithm=lane.algorithm) for lane in lanes]
    frames: list[BattleFrame] = []
    audio_cues: list[AudioCue] = []
    finish_order: list[str] = []
    bogo_grace_frames = max(1, int(round(config.battle.bogo_grace_seconds * config.render.fps)))
    lane_activity_frames = [0 for _ in lanes]

    def next_event_for_lane(lane_index: int) -> SortEvent | None:
        lane = lanes[lane_index]
        if lane.algorithm == "bogo" and not lane.done and lane_activity_frames[lane_index] >= bogo_grace_frames:
            return SortEvent(algorithm=lane.algorithm, kind="gave_up")

        try:
            return next(lane_iterators[lane_index])
        except StopIteration:
            return None

    if config.battle.sequence_mode == "sequential":
        frame_index = 0
        for lane_index in range(len(lanes)):
            lane = lanes[lane_index]
            stats = lane_stats[lane_index]
            while True:
                event = next_event_for_lane(lane_index)
                if event is None:
                    break
                _advance_lane(lane, event, audio_cues, frame_index, stats)
                if event.kind not in {"done", "gave_up"}:
                    lane_activity_frames[lane_index] += 1
                if event.kind == "done" and stats.finish_frame is None:
                    stats.finish_frame = frame_index
                    finish_order.append(lane.algorithm)
                elif event.kind == "gave_up" and stats.finish_frame is None:
                    stats.finish_frame = frame_index
                frames.append(BattleFrame(frame_index=frame_index, lanes=[_clone_lane(l) for l in lanes]))
                frame_index += 1
                if event.kind in {"done", "gave_up"}:
                    break
    else:
        frame_index = 0
        lane_finished = [False for _ in lanes]
        completed = False
        while not completed:
            completed = True
            for lane_index in range(len(lanes)):
                if lane_finished[lane_index]:
                    continue
                completed = False
                lane = lanes[lane_index]
                stats = lane_stats[lane_index]
                event = next_event_for_lane(lane_index)
                if event is None:
                    lane_finished[lane_index] = True
                    continue
                _advance_lane(lane, event, audio_cues, frame_index, stats)
                if event.kind not in {"done", "gave_up"}:
                    lane_activity_frames[lane_index] += 1
                if event.kind == "done" and stats.finish_frame is None:
                    stats.finish_frame = frame_index
                    finish_order.append(lane.algorithm)
                    lane_finished[lane_index] = True
                elif event.kind == "gave_up" and stats.finish_frame is None:
                    stats.finish_frame = frame_index
                    lane_finished[lane_index] = True
            frames.append(BattleFrame(frame_index=frame_index, lanes=[_clone_lane(l) for l in lanes]))
            frame_index += 1

    has_give_up = any(lane.gave_up for lane in lanes)
    for lane, stats in zip(lanes, lane_stats, strict=True):
        lane.active_indices = ()
        if lane.gave_up:
            if lane.last_event is None:
                lane.last_event = SortEvent(algorithm=lane.algorithm, kind="gave_up")
            lane.done = True
        else:
            lane.done = True
            lane.last_event = SortEvent(algorithm=lane.algorithm, kind="done")

        if stats.finish_frame is None and lane.finished_frame is not None:
            stats.finish_frame = lane.finished_frame

    if has_give_up:
        frames.append(BattleFrame(frame_index=len(frames), lanes=[_clone_lane(l) for l in lanes]))
    else:
        finish_start = len(frames)
        _append_finish_sweep(lanes, lane_stats, frames, audio_cues, finish_start, sweep_steps=max(8, config.battle.bar_count))
        frames.append(BattleFrame(frame_index=len(frames), lanes=[_clone_lane(l) for l in lanes]))
    return BattleResult(
        config=config,
        dataset=dataset,
        frames=frames,
        audio_cues=audio_cues,
        lane_stats=lane_stats,
        finish_order=finish_order,
    )
