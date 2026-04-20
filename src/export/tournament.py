from __future__ import annotations

import shutil
import subprocess
import tempfile
import json
from dataclasses import asdict
from pathlib import Path

from export.audio import OverlayAudioCue, build_tournament_audio_track
from config.schema import TournamentConfig
from render.bracket_layout import build_board_layout
from render.bracket_validator import validate_board_layout
from render.renderer import Renderer as BattleRenderer
from render.tournament_renderer import TournamentRenderer
from sim.tournament import TournamentResult


def _resolve_ack_sound(config: TournamentConfig) -> Path | None:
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


def _build_tournament_event_overlay_cues(result: TournamentResult, ack_sound: Path | None) -> list[OverlayAudioCue]:
    if ack_sound is None:
        return []

    overlays: list[OverlayAudioCue] = []
    frame_cursor = 0
    for entry in result.timeline:
        if entry.kind == "pause":
            frame_cursor += entry.hold_frames
            continue

        if entry.battle_result is None:
            continue

        previous_events = [None for _ in entry.battle_result.frames[0].lanes] if entry.battle_result.frames else []
        for battle_frame in entry.battle_result.frames:
            for lane_index, lane in enumerate(battle_frame.lanes):
                event = lane.last_event
                if event is None:
                    continue
                if lane_index < len(previous_events) and previous_events[lane_index] == event:
                    continue
                if event.kind == "purge":
                    overlays.append(
                        OverlayAudioCue(
                            frame_index=frame_cursor + battle_frame.frame_index,
                            sound_path=ack_sound,
                            gain=0.6,
                        )
                    )
                elif event.kind == "gave_up":
                    overlays.append(
                        OverlayAudioCue(
                            frame_index=frame_cursor + battle_frame.frame_index,
                            sound_path=ack_sound,
                            gain=0.9,
                        )
                    )
                if lane_index < len(previous_events):
                    previous_events[lane_index] = event

        frame_cursor += len(entry.battle_result.frames)

    return overlays


def _write_manifest(result: TournamentResult, output_path: Path) -> None:
    manifest_path = result.config.export.output_root / "manifests" / f"{result.config.title}_{result.config.seed}.json"
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "seed": result.config.seed,
        "title": result.config.title,
        "tournament": {
            "entrants": list(result.config.entrants),
            "intro_hold_seconds": result.config.intro_hold_seconds,
            "matchup_hold_seconds": result.config.matchup_hold_seconds,
            "outro_hold_seconds": result.config.outro_hold_seconds,
            "reset_grand_final": result.config.reset_grand_final,
            "win_condition": result.config.win_condition,
        },
        "battle": result.config.battle.model_dump(mode="json"),
        "render": result.config.render.model_dump(mode="json"),
        "video": str(output_path),
        "dataset": result.dataset,
        "frame_count": result.frame_count,
        "champion": result.champion,
        "audio_cues": [asdict(cue) for cue in result.audio_cues],
        "timeline": [
            {
                "kind": entry.kind,
                "caption": entry.caption,
                "hold_frames": entry.hold_frames,
            }
            for entry in result.timeline
        ],
    }
    manifest_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def export_tournament_video(result: TournamentResult) -> Path:
    config = result.config
    output_root = config.export.output_root
    video_dir = output_root / "videos"
    manifest_dir = output_root / "manifests"
    video_dir.mkdir(parents=True, exist_ok=True)
    manifest_dir.mkdir(parents=True, exist_ok=True)

    output_path = video_dir / f"{config.title}_{config.seed}.mp4"
    audio_path = output_root / "audio" / f"{config.title}_{config.seed}.wav"

    tournament_renderer = TournamentRenderer(config)
    frame_dir = Path(tempfile.mkdtemp(prefix="tournament_frames_"))
    last_image = None
    frame_index = 0

    try:
        for entry in result.timeline:
            if entry.kind == "pause":
                layout = build_board_layout(entry.board, config.render.width, config.render.height)
                errors = validate_board_layout(layout, width=config.render.width, height=config.render.height)
                if errors:
                    joined = "; ".join(errors[:5])
                    raise ValueError(f"Invalid tournament bracket layout: {joined}")
                image = tournament_renderer.render_board(entry.board, entry.caption)
                last_image = image
                for _ in range(entry.hold_frames):
                    image.save(frame_dir / f"frame_{frame_index:06d}.png")
                    frame_index += 1
                continue

            if entry.battle_result is None:
                continue

            battle_renderer = BattleRenderer(entry.battle_result.config)
            for battle_frame in entry.battle_result.frames:
                image = battle_renderer.render_frame(battle_frame)
                image = tournament_renderer.render_battle_frame(image, entry.caption)
                last_image = image
                image.save(frame_dir / f"frame_{frame_index:06d}.png")
                frame_index += 1

        if last_image is None:
            raise ValueError("Tournament produced no frames")

        hold_frames = max(0, int(round(config.render.end_hold_seconds * config.render.fps)))
        for _ in range(hold_frames):
            last_image.save(frame_dir / f"frame_{frame_index:06d}.png")
            frame_index += 1

        if config.battle.audio_enabled:
            ack_sound = _resolve_ack_sound(config)
            overlay_cues = _build_tournament_event_overlay_cues(result, ack_sound)
            build_tournament_audio_track(result, audio_path, overlay_cues=overlay_cues)

        ffmpeg_command = [
            "ffmpeg",
            "-y",
            "-framerate",
            str(config.render.fps),
            "-i",
            str(frame_dir / "frame_%06d.png"),
        ]
        if config.battle.audio_enabled:
            ffmpeg_command.extend(["-i", str(audio_path)])
        ffmpeg_command.extend([
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-b:v",
            config.export.video_bitrate,
        ])
        if config.battle.audio_enabled:
            ffmpeg_command.extend(["-c:a", "aac", "-shortest"])
        ffmpeg_command.append(str(output_path))
        subprocess.run(ffmpeg_command, check=True)
    finally:
        if not config.export.keep_frames:
            shutil.rmtree(frame_dir, ignore_errors=True)

    _write_manifest(result, output_path)
    return output_path