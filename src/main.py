from __future__ import annotations

import argparse
import json
from dataclasses import asdict, dataclass
from pathlib import Path

from config.schema import (
    BattleConfig,
    BattleIntroConfig,
    DEFAULT_ALGORITHMS,
    ExportConfig,
    RenderConfig,
    RunConfig,
    SUPPORTED_ALGORITHMS,
    TournamentConfig,
    build_tournament_render_config,
)
from pipeline.batch import build_full_run_jobs


@dataclass
class RunResult:
    title: str
    seed: int
    video: str


def _build_single_config(args: argparse.Namespace) -> RunConfig:
    intro = BattleIntroConfig(
        enabled=args.intro_enabled,
        prompt_text=args.intro_prompt_text,
        name_vs_step_seconds=args.intro_name_vs_step_seconds,
        algorithm_image_step_seconds=args.intro_algo_image_step_seconds,
        prompt_hold_seconds=args.intro_prompt_hold_seconds,
        assets_root=args.intro_assets_root,
    )
    battle = BattleConfig(
        bar_count=args.bar_count,
        battle_slots=args.battle_slots,
        algorithms=args.algorithms,
        layout=args.layout,
        sequence_mode=args.sequence_mode,
        title=args.title,
        intro=intro,
        bogo_grace_seconds=args.bogo_grace_seconds,
    )
    render = RenderConfig(end_hold_seconds=args.hold_seconds)
    export = ExportConfig(keep_frames=args.keep_frames, encoder_backend=args.encoder_backend, ffmpeg_threads=args.ffmpeg_threads)
    return RunConfig(seed=args.seed, title=args.title, battle=battle, render=render, export=export)


def _build_tournament_config(args: argparse.Namespace) -> TournamentConfig:
    battle = BattleConfig(
        bar_count=args.bar_count,
        battle_slots=2,
        algorithms=args.entrants[:2],
        layout=args.layout,
        sequence_mode="simultaneous",
        title=args.title,
        bogo_grace_seconds=args.bogo_grace_seconds,
    )
    render = build_tournament_render_config(args.hold_seconds)
    export = ExportConfig(keep_frames=args.keep_frames, encoder_backend=args.encoder_backend, ffmpeg_threads=args.ffmpeg_threads)
    return TournamentConfig(
        seed=args.seed,
        title=args.title,
        entrants=args.entrants,
        battle=battle,
        render=render,
        export=export,
        intro_hold_seconds=args.intro_hold_seconds,
        matchup_hold_seconds=args.matchup_hold_seconds,
        outro_hold_seconds=args.outro_hold_seconds,
        reset_grand_final=args.reset_grand_final,
        win_condition=args.win_condition,
    )


def _write_run_report(results: list[RunResult], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps([asdict(item) for item in results], indent=2), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Sorting battle content generator")
    sub = parser.add_subparsers(dest="command", required=True)

    single = sub.add_parser("single", help="Run one battle and export an MP4")
    single.add_argument("--seed", type=int, required=True)
    single.add_argument("--title", type=str, default="sorting_battle")
    single.add_argument("--hold-seconds", type=float, default=2.0)
    single.add_argument("--bar-count", type=int, default=48)
    single.add_argument("--battle-slots", type=int, default=2)
    single.add_argument("--algorithms", nargs="+", default=list(DEFAULT_ALGORITHMS))
    single.add_argument("--layout", choices=["stacked", "side_by_side"], default="stacked")
    single.add_argument("--sequence-mode", choices=["sequential", "simultaneous"], default="sequential")
    single.add_argument("--intro-enabled", action=argparse.BooleanOptionalAction, default=True)
    single.add_argument("--intro-prompt-text", type=str, default="Which will finish first?")
    single.add_argument(
        "--intro-name-vs-step-seconds",
        "--intro-step-seconds",
        dest="intro_name_vs_step_seconds",
        type=float,
        default=0.7,
    )
    single.add_argument("--intro-algo-image-step-seconds", type=float, default=0.7)
    single.add_argument("--intro-prompt-hold-seconds", type=float, default=1.2)
    single.add_argument("--intro-assets-root", type=Path, default=Path("assets/intro"))
    single.add_argument("--bogo-grace-seconds", type=float, default=6.0)
    single.add_argument("--keep-frames", action="store_true")
    single.add_argument("--encoder-backend", choices=["auto", "cpu"], default="auto")
    single.add_argument("--ffmpeg-threads", type=int, default=0)

    tournament = sub.add_parser("tournament", help="Run a bracket tournament and export an MP4")
    tournament.add_argument("--seed", type=int, required=True)
    tournament.add_argument("--title", type=str, default="sorting_tournament")
    tournament.add_argument("--hold-seconds", type=float, default=2.0)
    tournament.add_argument("--intro-hold-seconds", type=float, default=2.0)
    tournament.add_argument("--matchup-hold-seconds", type=float, default=1.0)
    tournament.add_argument("--outro-hold-seconds", type=float, default=2.0)
    tournament.add_argument("--bar-count", type=int, default=48)
    tournament.add_argument("--entrants", nargs="+", default=list(DEFAULT_ALGORITHMS))
    tournament.add_argument("--layout", choices=["stacked", "side_by_side"], default="side_by_side")
    tournament.add_argument("--bogo-grace-seconds", type=float, default=6.0)
    tournament.add_argument("--reset-grand-final", action=argparse.BooleanOptionalAction, default=True)
    tournament.add_argument("--win-condition", choices=["faster", "longer"], default="faster")
    tournament.add_argument("--keep-frames", action="store_true")
    tournament.add_argument("--encoder-backend", choices=["auto", "cpu"], default="auto")
    tournament.add_argument("--ffmpeg-threads", type=int, default=0)

    full = sub.add_parser("full-run", help="Run a batch of battles")
    full.add_argument("--base-seed", type=int, required=True)
    full.add_argument("--per-run", type=int, default=10)

    sub.add_parser("gui", help="Open the desktop GUI")

    args = parser.parse_args()

    if args.command == "single":
        from pipeline.runner import run_simulation

        config = _build_single_config(args)
        video = run_simulation(config)
        print(f"Generated {video}")
        return

    if args.command == "gui":
        try:
            from gui import launch_gui
        except ModuleNotFoundError as exc:
            if exc.name in {"PySide6", "PySide6.QtCore", "PySide6.QtWidgets"}:
                print("Qt GUI dependency missing. Install PySide6, then run this command again.")
                return
            raise

        launch_gui()
        return

    if args.command == "tournament":
        from pipeline.tournament import run_tournament_simulation

        config = _build_tournament_config(args)
        video = run_tournament_simulation(config)
        print(f"Generated {video}")
        return

    from pipeline.runner import run_simulation

    jobs = build_full_run_jobs(base_seed=args.base_seed, per_run=args.per_run)
    results: list[RunResult] = []
    for index, job in enumerate(jobs, start=1):
        print(f"[{index}/{len(jobs)}] seed={job.config.seed} title={job.config.title}")
        video = run_simulation(job.config)
        results.append(RunResult(title=job.config.title, seed=job.config.seed, video=str(video)))

    _write_run_report(results, Path("outputs/manifests/full_run_report.json"))
    print("Full run complete.")


if __name__ == "__main__":
    main()
