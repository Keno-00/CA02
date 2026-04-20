from __future__ import annotations

import math
import subprocess
import wave
from array import array
from dataclasses import dataclass
from pathlib import Path

from sim.battle import BattleResult
from sim.events import AudioCue
from sim.tournament import TournamentResult


@dataclass(frozen=True)
class OverlayAudioCue:
    frame_index: int
    sound_path: Path
    max_duration_frames: int | None = None
    gain: float = 0.8


def frequency_for_value(value: int, min_value: int, max_value: int, min_hz: int, max_hz: int) -> float:
    if max_value <= min_value:
        return float(min_hz)
    ratio = (value - min_value) / (max_value - min_value)
    return min_hz + (max_hz - min_hz) * ratio


def _build_audio_track(
    *,
    fps: int,
    total_frames: int,
    end_hold_seconds: float,
    dataset: list[int],
    cues: list[AudioCue],
    min_hz: int,
    max_hz: int,
    output_path: Path,
    frame_offset: int = 0,
    timeline_frames: int | None = None,
    overlay_cues: list[OverlayAudioCue] | None = None,
) -> Path:
    sample_rate = 44100
    timeline_frame_count = max(1, total_frames if timeline_frames is None else timeline_frames)
    total_seconds = max(1.0, timeline_frame_count / fps + float(end_hold_seconds))
    total_samples = int(total_seconds * sample_rate) + sample_rate // 2
    samples = array("f", [0.0]) * total_samples
    min_value = min(dataset)
    max_value = max(dataset)

    for cue in cues:
        frequency = frequency_for_value(
            cue.value,
            min_value,
            max_value,
            min_hz,
            max_hz,
        )
        start_frame = max(0, cue.frame_index + frame_offset)
        start_time = start_frame / max(1, fps)
        start_sample = int(start_time * sample_rate)
        duration_samples = int(sample_rate * 0.05)
        for offset in range(duration_samples):
            position = start_sample + offset
            if position >= total_samples:
                break
            envelope = 1.0 - (offset / max(1, duration_samples))
            tone = math.sin(2 * math.pi * frequency * (offset / sample_rate))
            samples[position] += 0.2 * envelope * tone

    for cue in overlay_cues or []:
        clip = _read_audio_clip_as_mono(cue.sound_path, sample_rate)
        if not clip:
            continue
        if cue.max_duration_frames is not None:
            max_samples = int(max(0, cue.max_duration_frames) * sample_rate / max(1, fps))
            clip = clip[:max_samples]
        if not clip:
            continue
        start_sample = int((max(0, cue.frame_index) / max(1, fps)) * sample_rate)
        for offset, source_sample in enumerate(clip):
            position = start_sample + offset
            if position >= total_samples:
                break
            samples[position] += cue.gain * source_sample

    pcm = array("h")
    for value in samples:
        clipped = max(-1.0, min(1.0, value))
        pcm.append(int(clipped * 32767))

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(output_path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(sample_rate)
        handle.writeframes(pcm.tobytes())
    return output_path


def _read_audio_clip_as_mono(path: Path, target_sample_rate: int) -> list[float] | None:
    if path.suffix.lower() == ".wav":
        wav_data = _read_wav_as_mono(path, target_sample_rate)
        if wav_data is not None:
            return wav_data
    return _decode_audio_with_ffmpeg(path, target_sample_rate)


def _read_wav_as_mono(path: Path, target_sample_rate: int) -> list[float] | None:
    try:
        with wave.open(str(path), "rb") as handle:
            channels = handle.getnchannels()
            sample_width = handle.getsampwidth()
            source_rate = handle.getframerate()
            frame_count = handle.getnframes()
            raw = handle.readframes(frame_count)
    except (FileNotFoundError, wave.Error):
        return None

    if channels <= 0 or sample_width <= 0 or not raw:
        return None

    if sample_width == 1:
        unsigned_data = array("B", raw)
        channel_data = [((value - 128) / 128.0) for value in unsigned_data]
    elif sample_width == 2:
        signed_data = array("h")
        signed_data.frombytes(raw)
        channel_data = [value / 32768.0 for value in signed_data]
    else:
        return None

    if channels == 1:
        mono = channel_data
    else:
        mono = []
        for index in range(0, len(channel_data), channels):
            frame = channel_data[index : index + channels]
            if not frame:
                continue
            mono.append(sum(frame) / len(frame))

    if source_rate == target_sample_rate:
        return mono
    if source_rate <= 0:
        return None

    return _resample_linear(mono, source_rate, target_sample_rate)


def _decode_audio_with_ffmpeg(path: Path, target_sample_rate: int) -> list[float] | None:
    command = [
        "ffmpeg",
        "-v",
        "error",
        "-i",
        str(path),
        "-f",
        "s16le",
        "-ac",
        "1",
        "-ar",
        str(target_sample_rate),
        "-",
    ]
    try:
        result = subprocess.run(command, check=False, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    except FileNotFoundError:
        return None

    if result.returncode != 0 or not result.stdout:
        return None

    aligned_size = len(result.stdout) - (len(result.stdout) % 2)
    if aligned_size <= 0:
        return None

    pcm = array("h")
    pcm.frombytes(result.stdout[:aligned_size])
    return [sample / 32768.0 for sample in pcm]


def _resample_linear(samples: list[float], source_rate: int, target_rate: int) -> list[float]:
    if not samples:
        return []
    if source_rate == target_rate:
        return samples

    source_len = len(samples)
    target_len = max(1, int(round(source_len * (target_rate / source_rate))))
    resampled: list[float] = []
    for index in range(target_len):
        source_position = index * (source_len - 1) / max(1, target_len - 1)
        left_index = int(source_position)
        right_index = min(source_len - 1, left_index + 1)
        fraction = source_position - left_index
        value = samples[left_index] * (1.0 - fraction) + samples[right_index] * fraction
        resampled.append(value)
    return resampled


def build_audio_track(
    result: BattleResult,
    output_path: Path,
    *,
    frame_offset: int = 0,
    timeline_frames: int | None = None,
    overlay_cues: list[OverlayAudioCue] | None = None,
) -> Path:
    return _build_audio_track(
        fps=result.config.render.fps,
        total_frames=len(result.frames),
        end_hold_seconds=float(result.config.render.end_hold_seconds),
        dataset=result.dataset,
        cues=result.audio_cues,
        min_hz=result.config.battle.bar_sound_min_hz,
        max_hz=result.config.battle.bar_sound_max_hz,
        output_path=output_path,
        frame_offset=frame_offset,
        timeline_frames=timeline_frames,
        overlay_cues=overlay_cues,
    )


def build_tournament_audio_track(
    result: TournamentResult,
    output_path: Path,
    *,
    overlay_cues: list[OverlayAudioCue] | None = None,
) -> Path:
    return _build_audio_track(
        fps=result.config.render.fps,
        total_frames=result.frame_count,
        end_hold_seconds=float(result.config.render.end_hold_seconds),
        dataset=result.dataset,
        cues=result.audio_cues,
        min_hz=result.config.battle.bar_sound_min_hz,
        max_hz=result.config.battle.bar_sound_max_hz,
        output_path=output_path,
        overlay_cues=overlay_cues,
    )
