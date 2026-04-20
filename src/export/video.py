from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

from config.schema import RunConfig
from render.battle_intro import build_battle_intro_plan
from render.renderer import Renderer
from sim.battle import BattleResult

from .audio import OverlayAudioCue, build_audio_track


def _resolve_ack_sound(config: RunConfig) -> Path | None:
    intro_root = Path(config.battle.intro.assets_root)
    sounds_root = intro_root / config.battle.intro.sounds_dir
    candidates = [
        Path("assets") / "ack.mp3",
        Path("assets") / "ack.wav",
        intro_root / "ack.mp3",
        intro_root / "ack.wav",
        sounds_root / "ack.mp3",
        sounds_root / "ack.wav",
    ]
    for candidate in candidates:
        if candidate.exists() and candidate.is_file():
            return candidate
    return None


def _build_event_overlay_cues(result: BattleResult, intro_frame_count: int, ack_sound: Path | None) -> list[OverlayAudioCue]:
    if ack_sound is None:
        return []

    overlays: list[OverlayAudioCue] = []
    previous_events = [None for _ in result.frames[0].lanes] if result.frames else []
    for frame in result.frames:
        for lane_index, lane in enumerate(frame.lanes):
            event = lane.last_event
            if event is None:
                continue
            if lane_index < len(previous_events) and previous_events[lane_index] == event:
                continue
            if event.kind == "purge":
                overlays.append(
                    OverlayAudioCue(
                        frame_index=intro_frame_count + frame.frame_index,
                        sound_path=ack_sound,
                        gain=0.6,
                    )
                )
            elif event.kind == "gave_up":
                overlays.append(
                    OverlayAudioCue(
                        frame_index=intro_frame_count + frame.frame_index,
                        sound_path=ack_sound,
                        gain=0.9,
                    )
                )
            if lane_index < len(previous_events):
                previous_events[lane_index] = event
    return overlays


def export_video(result: BattleResult) -> Path:
    config = result.config
    output_root = config.export.output_root
    video_dir = output_root / "videos"
    manifest_dir = output_root / "manifests"
    video_dir.mkdir(parents=True, exist_ok=True)
    manifest_dir.mkdir(parents=True, exist_ok=True)

    output_path = video_dir / f"{config.title}_{config.seed}.mp4"
    audio_path = output_root / "audio" / f"{config.title}_{config.seed}.wav"

    renderer = Renderer(config)
    intro_plan = build_battle_intro_plan(config)
    frame_dir = Path(tempfile.mkdtemp(prefix="sorting_frames_"))
    try:
        frame_index = 0

        if intro_plan.enabled:
            for state_image, hold_count in zip(intro_plan.state_images, intro_plan.hold_frames, strict=True):
                for _ in range(hold_count):
                    state_image.save(frame_dir / f"frame_{frame_index:06d}.png")
                    frame_index += 1

        hold_frames = max(0, int(round(config.render.end_hold_seconds * config.render.fps)))
        last_battle_image = None
        for frame in result.frames:
            image = renderer.render_frame(frame)
            image.save(frame_dir / f"frame_{frame_index:06d}.png")
            frame_index += 1
            last_battle_image = image

        if last_battle_image is None:
            raise ValueError("Battle produced no frames")

        for _ in range(hold_frames):
            last_battle_image.save(frame_dir / f"frame_{frame_index:06d}.png")
            frame_index += 1

        audio_input = None
        if config.battle.audio_enabled:
            overlay_cues = [
                OverlayAudioCue(
                    frame_index=cue.frame_index,
                    sound_path=cue.sound_path,
                    max_duration_frames=cue.max_duration_frames,
                    gain=cue.gain,
                )
                for cue in intro_plan.sound_cues
            ]
            ack_sound = _resolve_ack_sound(config)
            overlay_cues.extend(_build_event_overlay_cues(result, intro_plan.frame_count, ack_sound))
            audio_input = build_audio_track(
                result,
                audio_path,
                frame_offset=intro_plan.frame_count,
                timeline_frames=intro_plan.frame_count + len(result.frames),
                overlay_cues=overlay_cues,
            )

        ffmpeg_command = [
            "ffmpeg",
            "-y",
            "-framerate",
            str(config.render.fps),
            "-i",
            str(frame_dir / "frame_%06d.png"),
        ]
        if audio_input is not None:
            ffmpeg_command.extend(["-i", str(audio_input)])
        ffmpeg_command.extend([
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-b:v",
            config.export.video_bitrate,
        ])
        if audio_input is not None:
            ffmpeg_command.extend(["-c:a", "aac", "-shortest"])
        ffmpeg_command.append(str(output_path))
        subprocess.run(ffmpeg_command, check=True)
    finally:
        if not config.export.keep_frames:
            shutil.rmtree(frame_dir, ignore_errors=True)

    return output_path
