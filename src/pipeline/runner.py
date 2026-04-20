from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

from config.schema import RunConfig
from export.video import export_video
from sim.battle import BattleResult, run_battle


def _write_manifest(result: BattleResult, output_path: Path) -> None:
    manifest_path = result.config.export.output_root / "manifests" / f"{result.config.title}_{result.config.seed}.json"
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "seed": result.config.seed,
        "title": result.config.title,
        "battle": result.config.battle.model_dump(mode="json"),
        "render": result.config.render.model_dump(mode="json"),
        "video": str(output_path),
        "dataset": result.dataset,
        "frames": len(result.frames),
        "finish_order": result.finish_order,
        "lane_stats": [asdict(stat) for stat in result.lane_stats],
        "audio_cues": [asdict(cue) for cue in result.audio_cues],
    }
    manifest_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def run_simulation(config: RunConfig) -> Path:
    result = run_battle(config)
    video_path = export_video(result)
    _write_manifest(result, video_path)
    return video_path
