from __future__ import annotations

import math
import subprocess
import wave
from array import array
from pathlib import Path

from PIL import Image

from config.schema import BattleConfig, BattleIntroConfig, RunConfig
from export.audio import OverlayAudioCue, build_audio_track
from export.video import _build_event_overlay_cues, _resolve_ack_sound
from render.battle_intro import build_battle_intro_plan
from sim.battle import run_battle


def _write_test_tone(path: Path, *, frequency: float = 440.0, seconds: float = 0.08) -> None:
    sample_rate = 44100
    count = int(sample_rate * seconds)
    pcm = array("h")
    for index in range(count):
        sample = math.sin(2 * math.pi * frequency * (index / sample_rate))
        pcm.append(int(sample * 12000))

    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(sample_rate)
        handle.writeframes(pcm.tobytes())


def _write_test_image(path: Path, color: tuple[int, int, int]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (256, 256), color).save(path)


def _convert_to_mp3(wav_path: Path, mp3_path: Path) -> None:
    mp3_path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-i", str(wav_path), str(mp3_path)],
        check=True,
    )


def test_intro_plan_uses_six_step_sequence(tmp_path: Path) -> None:
    assets_root = tmp_path / "intro_assets"
    image_root = assets_root / "images"
    sound_root = assets_root / "sounds"

    _write_test_image(image_root / "bubble.png", (40, 160, 230))
    _write_test_image(image_root / "quick.png", (230, 140, 60))

    _write_test_tone(sound_root / "name.wav", frequency=420.0)
    _write_test_tone(sound_root / "vs.wav", frequency=520.0)
    _write_test_tone(sound_root / "prompt.wav", frequency=620.0)
    _write_test_tone(sound_root / "bubble.wav", frequency=720.0)
    _write_test_tone(sound_root / "quick.wav", frequency=820.0)

    config = RunConfig(
        seed=11,
        title="intro_sequence_test",
        battle=BattleConfig(
            bar_count=12,
            battle_slots=2,
            algorithms=["bubble", "quick"],
            intro=BattleIntroConfig(
                assets_root=assets_root,
                name_vs_step_seconds=0.6,
                algorithm_image_step_seconds=0.9,
            ),
        ),
    )

    plan = build_battle_intro_plan(config)

    assert plan.enabled
    assert len(plan.state_images) == 6
    assert all(image.size == (config.render.width, config.render.height) for image in plan.state_images)

    name_vs_step_frames = max(1, int(round(config.battle.intro.name_vs_step_seconds * config.render.fps)))
    algorithm_image_step_frames = max(1, int(round(config.battle.intro.algorithm_image_step_seconds * config.render.fps)))
    prompt_frames = max(1, int(round(config.battle.intro.prompt_hold_seconds * config.render.fps)))
    expected_hold_frames = [
        name_vs_step_frames,
        algorithm_image_step_frames,
        name_vs_step_frames,
        name_vs_step_frames,
        algorithm_image_step_frames,
        prompt_frames,
    ]
    assert plan.hold_frames == expected_hold_frames

    frame_cursor = 0
    expected_sound_frames: list[int] = []
    for hold in expected_hold_frames:
        expected_sound_frames.append(frame_cursor)
        frame_cursor += hold
    assert [cue.frame_index for cue in plan.sound_cues] == expected_sound_frames


def test_audio_track_supports_overlay_intro_cues(tmp_path: Path) -> None:
    overlay_path = tmp_path / "overlay.wav"
    _write_test_tone(overlay_path, frequency=512.0, seconds=0.06)

    config = RunConfig(
        seed=19,
        title="overlay_audio_test",
        battle=BattleConfig(
            bar_count=10,
            battle_slots=2,
            algorithms=["bubble", "selection"],
        ),
    )
    result = run_battle(config)

    output_audio = tmp_path / "mixed.wav"
    build_audio_track(
        result,
        output_audio,
        frame_offset=24,
        timeline_frames=24 + len(result.frames),
        overlay_cues=[OverlayAudioCue(frame_index=0, sound_path=overlay_path, gain=0.7)],
    )

    assert output_audio.exists()
    assert output_audio.stat().st_size > 44


def test_intro_plan_falls_back_to_mp3_sfx_when_wav_missing(tmp_path: Path) -> None:
    assets_root = tmp_path / "intro_assets"
    image_root = assets_root / "images"
    sound_root = assets_root / "sounds"

    _write_test_image(image_root / "bubble.png", (40, 160, 230))
    _write_test_image(image_root / "quick.png", (230, 140, 60))

    for filename in ("name.mp3", "vs.mp3", "prompt.mp3", "bubble.mp3", "quick.mp3"):
        (sound_root / filename).parent.mkdir(parents=True, exist_ok=True)
        (sound_root / filename).write_bytes(b"mp3-placeholder")

    config = RunConfig(
        seed=17,
        title="intro_mp3_fallback_test",
        battle=BattleConfig(
            bar_count=12,
            battle_slots=2,
            algorithms=["bubble", "quick"],
            intro=BattleIntroConfig(assets_root=assets_root),
        ),
    )

    plan = build_battle_intro_plan(config)
    assert plan.enabled
    assert len(plan.sound_cues) == 6
    assert all(cue.sound_path.suffix == ".mp3" for cue in plan.sound_cues)


def test_intro_plan_resolves_sounds_from_assets_root(tmp_path: Path) -> None:
    assets_root = tmp_path / "intro_assets"
    image_root = assets_root / "images"

    _write_test_image(image_root / "bubble.png", (40, 160, 230))
    _write_test_image(image_root / "quick.png", (230, 140, 60))

    _write_test_tone(assets_root / "name.wav", frequency=420.0)
    _write_test_tone(assets_root / "vs.wav", frequency=520.0)
    _write_test_tone(assets_root / "prompt.wav", frequency=620.0)
    _write_test_tone(assets_root / "bubble.wav", frequency=720.0)
    _write_test_tone(assets_root / "quick.wav", frequency=820.0)

    config = RunConfig(
        seed=41,
        title="intro_root_sound_test",
        battle=BattleConfig(
            bar_count=12,
            battle_slots=2,
            algorithms=["bubble", "quick"],
            intro=BattleIntroConfig(assets_root=assets_root),
        ),
    )

    plan = build_battle_intro_plan(config)
    assert plan.enabled
    assert len(plan.sound_cues) == 6
    assert all(cue.sound_path.parent == assets_root for cue in plan.sound_cues)


def test_intro_plan_resolves_images_from_assets_root(tmp_path: Path) -> None:
    assets_root = tmp_path / "intro_assets"

    _write_test_image(assets_root / "bubble.png", (40, 160, 230))
    _write_test_image(assets_root / "quick.webp", (230, 140, 60))

    _write_test_tone(assets_root / "name.wav", frequency=420.0)
    _write_test_tone(assets_root / "vs.wav", frequency=520.0)
    _write_test_tone(assets_root / "prompt.wav", frequency=620.0)
    _write_test_tone(assets_root / "bubble.wav", frequency=720.0)
    _write_test_tone(assets_root / "quick.wav", frequency=820.0)

    config = RunConfig(
        seed=43,
        title="intro_root_image_test",
        battle=BattleConfig(
            bar_count=12,
            battle_slots=2,
            algorithms=["bubble", "quick"],
            intro=BattleIntroConfig(assets_root=assets_root),
        ),
    )

    plan = build_battle_intro_plan(config)
    assert plan.enabled
    assert len(plan.state_images) == 6

    sample = plan.state_images[1]
    center_pixel = sample.getpixel((int(config.render.width * 0.28), int(config.render.height * 0.53)))
    assert abs(center_pixel[0] - 40) <= 6
    assert abs(center_pixel[1] - 160) <= 6
    assert abs(center_pixel[2] - 230) <= 6


def test_audio_track_supports_overlay_intro_mp3_cues(tmp_path: Path) -> None:
    wav_path = tmp_path / "overlay_source.wav"
    mp3_path = tmp_path / "overlay_source.mp3"
    _write_test_tone(wav_path, frequency=512.0, seconds=0.06)
    _convert_to_mp3(wav_path, mp3_path)

    config = RunConfig(
        seed=19,
        title="overlay_audio_test_mp3",
        battle=BattleConfig(
            bar_count=10,
            battle_slots=2,
            algorithms=["bubble", "selection"],
        ),
    )
    result = run_battle(config)

    output_audio = tmp_path / "mixed_mp3.wav"
    build_audio_track(
        result,
        output_audio,
        frame_offset=24,
        timeline_frames=24 + len(result.frames),
        overlay_cues=[OverlayAudioCue(frame_index=0, sound_path=mp3_path, gain=0.7)],
    )

    assert output_audio.exists()
    assert output_audio.stat().st_size > 44


def test_overlay_audio_is_trimmed_to_hold_frames(tmp_path: Path) -> None:
    long_overlay = tmp_path / "overlay_long.wav"
    _write_test_tone(long_overlay, frequency=400.0, seconds=0.35)

    config = RunConfig(
        seed=31,
        title="overlay_trim_test",
        battle=BattleConfig(
            bar_count=10,
            battle_slots=2,
            algorithms=["bubble", "selection"],
        ),
    )
    result = run_battle(config)

    output_audio = tmp_path / "trimmed_overlay.wav"
    build_audio_track(
        result,
        output_audio,
        frame_offset=240,
        timeline_frames=240 + len(result.frames),
        overlay_cues=[
            OverlayAudioCue(
                frame_index=0,
                sound_path=long_overlay,
                max_duration_frames=3,
                gain=0.8,
            )
        ],
    )

    with wave.open(str(output_audio), "rb") as handle:
        raw = handle.readframes(handle.getnframes())
    pcm = array("h")
    pcm.frombytes(raw)

    sample_rate = 44100
    early_end = int(sample_rate * 0.04)
    tail_start = int(sample_rate * 0.10)
    tail_end = int(sample_rate * 0.16)

    assert max(abs(value) for value in pcm[:early_end]) > 0
    assert max(abs(value) for value in pcm[tail_start:tail_end]) == 0


def test_event_ack_sound_uses_top_level_assets_path(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "assets").mkdir(parents=True, exist_ok=True)
    (tmp_path / "assets" / "ack.mp3").write_bytes(b"ack")

    config = RunConfig(
        seed=23,
        title="ack_sound_resolution_test",
        battle=BattleConfig(
            bar_count=10,
            battle_slots=2,
            algorithms=["stalin", "selection"],
            intro=BattleIntroConfig(assets_root=Path("assets/intro")),
        ),
    )
    result = run_battle(config)

    ack_sound = _resolve_ack_sound(config)
    assert ack_sound == Path("assets/ack.mp3")

    overlays = _build_event_overlay_cues(result, intro_frame_count=0, ack_sound=ack_sound)
    assert any(cue.sound_path == Path("assets/ack.mp3") for cue in overlays)
