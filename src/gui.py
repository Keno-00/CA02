from __future__ import annotations

import json
import os
import traceback
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import cast

from PySide6.QtCore import QObject, QThread, QTimer, Signal, Slot
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from config.schema import (
    AlgorithmName,
    BattleConfig,
    BattleIntroConfig,
    DEFAULT_ALGORITHMS,
    ExportConfig,
    LayoutName,
    RenderOrientation,
    RunConfig,
    SequenceMode,
    SUPPORTED_ALGORITHMS,
    TournamentConfig,
    TournamentWinCondition,
    build_render_config,
    build_tournament_render_config,
)
from pipeline.batch import build_full_run_jobs


@dataclass
class RunResult:
    title: str
    seed: int
    video: str


def _write_run_report(results: list[RunResult], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps([asdict(item) for item in results], indent=2), encoding="utf-8")


def _as_int(value: object, default: int) -> int:
    try:
        return int(str(value))
    except Exception:
        return default


def _as_float(value: object, default: float) -> float:
    try:
        return float(str(value))
    except Exception:
        return default


def _as_string_list(value: object, default: list[str]) -> list[str]:
    if isinstance(value, list):
        return [str(item) for item in value]
    return list(default)


def _as_csv_list(value: object, default: list[str]) -> list[str]:
    if isinstance(value, str):
        entries = [item.strip() for item in value.split(",") if item.strip()]
        return entries or list(default)
    return _as_string_list(value, default)


def _normalize_layout(value: object) -> LayoutName:
    text = str(value)
    if text in {"stacked", "side_by_side"}:
        return cast(LayoutName, text)
    return cast(LayoutName, "stacked")


def _normalize_sequence_mode(value: object) -> SequenceMode:
    text = str(value)
    if text in {"sequential", "simultaneous"}:
        return cast(SequenceMode, text)
    return cast(SequenceMode, "sequential")


def _normalize_orientation(value: object) -> RenderOrientation:
    text = str(value)
    if text in {"portrait", "landscape"}:
        return cast(RenderOrientation, text)
    return cast(RenderOrientation, "portrait")


def _normalize_algorithms(value: object) -> list[AlgorithmName]:
    entries = _as_string_list(value, list(DEFAULT_ALGORITHMS))
    algorithms: list[AlgorithmName] = []
    for entry in entries:
        if entry in SUPPORTED_ALGORITHMS:
            algorithms.append(cast(AlgorithmName, entry))
    return algorithms or list(DEFAULT_ALGORITHMS)


def _normalize_entrant_list(value: object) -> list[AlgorithmName]:
    entries = _as_csv_list(value, list(DEFAULT_ALGORITHMS))
    entrants: list[AlgorithmName] = []
    for entry in entries:
        if entry in SUPPORTED_ALGORITHMS:
            entrants.append(cast(AlgorithmName, entry))
    return entrants or list(DEFAULT_ALGORITHMS)


def _normalize_tournament_win_condition(value: object) -> TournamentWinCondition:
    text = str(value)
    if text in {"faster", "longer"}:
        return cast(TournamentWinCondition, text)
    return cast(TournamentWinCondition, "faster")


class _RunWorker(QObject):
    log = Signal(str)
    finished = Signal()

    def __init__(self, target: str, values: dict[str, object]) -> None:
        super().__init__()
        self.target = target
        self.values = values

    @Slot()
    def run(self) -> None:
        try:
            if self.target == "single":
                self._run_single()
            elif self.target == "tournament":
                self._run_tournament()
            else:
                self._run_full()
        except Exception as exc:
            self.log.emit(f"ERROR: {exc}")
            self.log.emit(traceback.format_exc())
        finally:
            self.finished.emit()

    def _run_single(self) -> None:
        from pipeline.runner import run_simulation

        algorithms = _normalize_algorithms(self.values.get("algorithms", DEFAULT_ALGORITHMS))
        intro = BattleIntroConfig(
            enabled=bool(self.values.get("intro_enabled", True)),
            prompt_text=str(self.values.get("intro_prompt_text", "Which will finish first?")),
            name_vs_step_seconds=_as_float(
                self.values.get("intro_name_vs_step_seconds", self.values.get("intro_step_seconds", 0.7)),
                0.7,
            ),
            algorithm_image_step_seconds=_as_float(
                self.values.get("intro_algo_image_step_seconds", self.values.get("intro_step_seconds", 0.7)),
                0.7,
            ),
            prompt_hold_seconds=_as_float(self.values.get("intro_prompt_hold_seconds", 1.2), 1.2),
            assets_root=Path(str(self.values.get("intro_assets_root", "assets/intro"))),
        )
        battle = BattleConfig(
            bar_count=_as_int(self.values.get("bar_count", 48), 48),
            battle_slots=_as_int(self.values.get("battle_slots", 2), 2),
            algorithms=algorithms,
            layout=_normalize_layout(self.values.get("layout", "stacked")),
            sequence_mode=_normalize_sequence_mode(self.values.get("sequence_mode", "sequential")),
            title=str(self.values.get("title", "sorting_battle")),
            intro=intro,
            bogo_grace_seconds=_as_float(self.values.get("bogo_grace_seconds", 6.0), 6.0),
        )
        render = build_render_config(
            end_hold_seconds=_as_float(self.values.get("hold_seconds", 2.0), 2.0),
            orientation=_normalize_orientation(self.values.get("orientation", "portrait")),
        )
        export = ExportConfig(keep_frames=bool(self.values.get("keep_frames", False)))
        config = RunConfig(seed=_as_int(self.values.get("seed", 42), 42), title=battle.title, battle=battle, render=render, export=export)

        self.log.emit(f"Running seed={config.seed} title={config.title} bars={config.battle.bar_count} algorithms={', '.join(config.battle.algorithms)}")
        video = run_simulation(config)
        self.log.emit(f"Generated {video}")
        self.log.emit("Single run complete.")

    def _run_full(self) -> None:
        from pipeline.runner import run_simulation

        base_seed = _as_int(self.values.get("base_seed", 20260321), 20260321)
        per_run = _as_int(self.values.get("per_run", 10), 10)
        jobs = build_full_run_jobs(base_seed=base_seed, per_run=per_run)
        results: list[RunResult] = []
        for index, job in enumerate(jobs, start=1):
            self.log.emit(f"[{index}/{len(jobs)}] seed={job.config.seed} title={job.config.title}")
            video = run_simulation(job.config)
            results.append(RunResult(title=job.config.title, seed=job.config.seed, video=str(video)))

        report_path = Path("outputs/manifests/full_run_report.json")
        _write_run_report(results, report_path)
        self.log.emit(f"Wrote report: {report_path}")
        self.log.emit("Full run complete.")

    def _run_tournament(self) -> None:
        from pipeline.tournament import run_tournament_simulation

        entrants = _normalize_entrant_list(self.values.get("entrants", DEFAULT_ALGORITHMS))
        battle = BattleConfig(
            bar_count=_as_int(self.values.get("bar_count", 48), 48),
            battle_slots=2,
            algorithms=entrants[:2],
            layout=_normalize_layout(self.values.get("layout", "side_by_side")),
            sequence_mode="simultaneous",
            title=str(self.values.get("title", "sorting_tournament")),
            bogo_grace_seconds=_as_float(self.values.get("bogo_grace_seconds", 6.0), 6.0),
        )
        config = TournamentConfig(
            seed=_as_int(self.values.get("seed", 42), 42),
            title=str(self.values.get("title", "sorting_tournament")),
            entrants=entrants,
            battle=battle,
            render=build_tournament_render_config(_as_float(self.values.get("hold_seconds", 2.0), 2.0)),
            export=ExportConfig(keep_frames=bool(self.values.get("keep_frames", False))),
            intro_hold_seconds=_as_float(self.values.get("intro_hold_seconds", 2.0), 2.0),
            matchup_hold_seconds=_as_float(self.values.get("matchup_hold_seconds", 1.0), 1.0),
            outro_hold_seconds=_as_float(self.values.get("outro_hold_seconds", 2.0), 2.0),
            win_condition=_normalize_tournament_win_condition(self.values.get("win_condition", "faster")),
        )

        self.log.emit(
            f"Running tournament seed={config.seed} title={config.title} entrants={', '.join(config.entrants)}"
        )
        video = run_tournament_simulation(config)
        self.log.emit(f"Generated {video}")
        self.log.emit("Tournament run complete.")


class RunnerGui(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.default_config_path = Path("outputs/manifests/gui_config.json")
        self.running = False
        self.worker_thread: QThread | None = None
        self.worker: _RunWorker | None = None
        self._is_loading_config = False
        self._algorithm_fields: list[QComboBox] = []
        self._tournament_entrants_fields: list[QCheckBox] = []
        self._autosave_timer = QTimer(self)
        self._autosave_timer.setSingleShot(True)
        self._autosave_timer.setInterval(300)
        self._autosave_timer.timeout.connect(self._save_default_config)

        self.setWindowTitle("Sorting Battle Runner")
        self.resize(1040, 760)
        self._build_ui()
        self._configure_autosave()
        self._load_default_config()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)

        title = QLabel("Run Sorting Battles")
        title.setStyleSheet("font-size: 22px; font-weight: 600;")
        layout.addWidget(title)

        self.status_label = QLabel("Status: Idle")
        layout.addWidget(self.status_label)

        tabs = QTabWidget()
        layout.addWidget(tabs)

        single_tab = QWidget()
        tournament_tab = QWidget()
        full_tab = QWidget()
        tabs.addTab(single_tab, "Single")
        tabs.addTab(tournament_tab, "Tournament")
        tabs.addTab(full_tab, "Full Run")

        self._build_single_tab(single_tab)
        self._build_tournament_tab(tournament_tab)
        self._build_full_tab(full_tab)

        buttons = QHBoxLayout()
        self.run_single_btn = QPushButton("Run Single")
        self.run_single_btn.clicked.connect(self._start_single)
        buttons.addWidget(self.run_single_btn)

        self.run_tournament_btn = QPushButton("Run Tournament")
        self.run_tournament_btn.clicked.connect(self._start_tournament)
        buttons.addWidget(self.run_tournament_btn)

        self.run_full_btn = QPushButton("Run Full Run")
        self.run_full_btn.clicked.connect(self._start_full)
        buttons.addWidget(self.run_full_btn)

        buttons.addStretch(1)

        clear_btn = QPushButton("Clear Log")
        clear_btn.clicked.connect(self._clear_log)
        buttons.addWidget(clear_btn)

        layout.addLayout(buttons)

        layout.addWidget(QLabel("Log"))
        self.log_text = QTextEdit()
        self.log_text.setReadOnly(True)
        layout.addWidget(self.log_text)

    def _build_single_tab(self, tab: QWidget) -> None:
        form = QFormLayout(tab)

        self.seed_field = QLineEdit("42")
        self.title_field = QLineEdit("sorting_battle")
        self.hold_field = QLineEdit("2.0")
        self.orientation_field = QComboBox()
        self.orientation_field.addItems(["portrait", "landscape"])
        self.bar_count_field = QLineEdit("48")
        self.battle_slots_field = QSpinBox()
        self.battle_slots_field.setRange(2, 8)
        self.battle_slots_field.setValue(2)
        self.layout_field = QComboBox()
        self.layout_field.addItems(["stacked", "side_by_side"])
        self.sequence_mode_field = QComboBox()
        self.sequence_mode_field.addItems(["sequential", "simultaneous"])
        self.bogo_grace_seconds_field = QLineEdit("6.0")
        self.intro_enabled_field = QCheckBox("Enable cinematic intro")
        self.intro_enabled_field.setChecked(True)
        self.intro_prompt_field = QLineEdit("Which will finish first?")
        self.intro_name_vs_step_seconds_field = QLineEdit("0.7")
        self.intro_algo_image_step_seconds_field = QLineEdit("0.7")
        self.intro_prompt_hold_seconds_field = QLineEdit("1.2")
        self.intro_assets_root_field = QLineEdit("assets/intro")

        self.algorithm_fields_container = QWidget()
        self.algorithm_fields_layout = QFormLayout(self.algorithm_fields_container)

        form.addRow("Seed", self.seed_field)
        form.addRow("Title", self.title_field)
        form.addRow("End Hold (seconds)", self.hold_field)
        form.addRow("Orientation", self.orientation_field)
        form.addRow("Bar Count", self.bar_count_field)
        form.addRow("Battle Slots", self.battle_slots_field)
        form.addRow("Layout", self.layout_field)
        form.addRow("Sequence Mode", self.sequence_mode_field)
        form.addRow("Bogo Grace (seconds)", self.bogo_grace_seconds_field)
        form.addRow("Intro", self.intro_enabled_field)
        form.addRow("Intro Prompt", self.intro_prompt_field)
        form.addRow("Intro Name/VS Step (seconds)", self.intro_name_vs_step_seconds_field)
        form.addRow("Intro Algo Image Step (seconds)", self.intro_algo_image_step_seconds_field)
        form.addRow("Intro Prompt Hold (seconds)", self.intro_prompt_hold_seconds_field)
        form.addRow("Intro Assets Root", self.intro_assets_root_field)
        form.addRow(QLabel("Algorithms"))
        form.addRow(self.algorithm_fields_container)

        self.battle_slots_field.valueChanged.connect(self._rebuild_algorithm_fields)
        self._rebuild_algorithm_fields(self.battle_slots_field.value())

    def _build_tournament_tab(self, tab: QWidget) -> None:
        form = QFormLayout(tab)

        self.tournament_seed_field = QLineEdit("42")
        self.tournament_title_field = QLineEdit("sorting_tournament")
        self.tournament_hold_field = QLineEdit("2.0")
        self.tournament_intro_hold_field = QLineEdit("2.0")
        self.tournament_matchup_hold_field = QLineEdit("1.0")
        self.tournament_outro_hold_field = QLineEdit("2.0")
        self.tournament_bar_count_field = QLineEdit("48")
        self.tournament_bogo_grace_seconds_field = QLineEdit("6.0")
        self.tournament_layout_field = QComboBox()
        self.tournament_layout_field.addItems(["side_by_side", "stacked"])
        self.tournament_win_condition_field = QComboBox()
        self.tournament_win_condition_field.addItems(["faster", "longer"])

        self.tournament_entrants_container = QWidget()
        self.tournament_entrants_layout = QFormLayout(self.tournament_entrants_container)
        self._rebuild_tournament_entrants_fields(list(DEFAULT_ALGORITHMS))

        form.addRow("Seed", self.tournament_seed_field)
        form.addRow("Title", self.tournament_title_field)
        form.addRow("End Hold (seconds)", self.tournament_hold_field)
        form.addRow("Intro Hold (seconds)", self.tournament_intro_hold_field)
        form.addRow("Matchup Hold (seconds)", self.tournament_matchup_hold_field)
        form.addRow("Outro Hold (seconds)", self.tournament_outro_hold_field)
        form.addRow("Bar Count", self.tournament_bar_count_field)
        form.addRow("Bogo Grace (seconds)", self.tournament_bogo_grace_seconds_field)
        form.addRow("Layout", self.tournament_layout_field)
        form.addRow("Win Condition", self.tournament_win_condition_field)
        form.addRow("Entrants", self.tournament_entrants_container)
        form.addRow(QLabel("Select at least two algorithms for the bracket."))

    def _build_full_tab(self, tab: QWidget) -> None:
        self.base_seed_field = QLineEdit("20260321")
        self.per_run_field = QLineEdit("10")

        form = QFormLayout(tab)
        form.addRow("Base Seed", self.base_seed_field)
        form.addRow("Per Run", self.per_run_field)
        form.addRow(QLabel("Runs a batch of seeded sorting battles and writes outputs/manifests/full_run_report.json"))

    def _rebuild_algorithm_fields(self, count: int) -> None:
        current_values = [field.currentText() for field in self._algorithm_fields]
        self._algorithm_fields = []

        while self.algorithm_fields_layout.rowCount():
            self.algorithm_fields_layout.removeRow(0)

        for index in range(count):
            selector = QComboBox()
            selector.addItems(list(SUPPORTED_ALGORITHMS))
            if index < len(current_values):
                selector.setCurrentText(current_values[index])
            elif index < len(DEFAULT_ALGORITHMS):
                selector.setCurrentText(DEFAULT_ALGORITHMS[index])
            self._algorithm_fields.append(selector)
            self.algorithm_fields_layout.addRow(f"Lane {index + 1}", selector)
            selector.currentTextChanged.connect(self._schedule_autosave)

    def _rebuild_tournament_entrants_fields(self, checked_values: list[str] | None = None) -> None:
        if checked_values is None:
            checked_values = [field.text() for field in self._tournament_entrants_fields if field.isChecked()]

        self._tournament_entrants_fields = []
        while self.tournament_entrants_layout.rowCount():
            self.tournament_entrants_layout.removeRow(0)

        for algorithm in SUPPORTED_ALGORITHMS:
            checkbox = QCheckBox(algorithm)
            checkbox.setChecked(algorithm in checked_values)
            checkbox.toggled.connect(self._schedule_autosave)
            self._tournament_entrants_fields.append(checkbox)
            self.tournament_entrants_layout.addRow(checkbox)

    def _append_log(self, message: str) -> None:
        self.log_text.append(message)

    def _set_running(self, running: bool) -> None:
        self.running = running
        self.run_single_btn.setEnabled(not running)
        self.run_tournament_btn.setEnabled(not running)
        self.run_full_btn.setEnabled(not running)
        self.status_label.setText("Status: Running" if running else "Status: Idle")

    def _collect_single_values(self) -> dict[str, object]:
        return {
            "seed": self.seed_field.text(),
            "title": self.title_field.text(),
            "hold_seconds": self.hold_field.text(),
            "orientation": self.orientation_field.currentText(),
            "bar_count": self.bar_count_field.text(),
            "battle_slots": self.battle_slots_field.value(),
            "layout": self.layout_field.currentText(),
            "sequence_mode": self.sequence_mode_field.currentText(),
            "bogo_grace_seconds": self.bogo_grace_seconds_field.text(),
            "intro_enabled": self.intro_enabled_field.isChecked(),
            "intro_prompt_text": self.intro_prompt_field.text(),
            "intro_name_vs_step_seconds": self.intro_name_vs_step_seconds_field.text(),
            "intro_algo_image_step_seconds": self.intro_algo_image_step_seconds_field.text(),
            "intro_prompt_hold_seconds": self.intro_prompt_hold_seconds_field.text(),
            "intro_assets_root": self.intro_assets_root_field.text(),
            "algorithms": [field.currentText() for field in self._algorithm_fields],
        }

    def _collect_tournament_values(self) -> dict[str, object]:
        return {
            "seed": self.tournament_seed_field.text(),
            "title": self.tournament_title_field.text(),
            "hold_seconds": self.tournament_hold_field.text(),
            "intro_hold_seconds": self.tournament_intro_hold_field.text(),
            "matchup_hold_seconds": self.tournament_matchup_hold_field.text(),
            "outro_hold_seconds": self.tournament_outro_hold_field.text(),
            "bar_count": self.tournament_bar_count_field.text(),
            "bogo_grace_seconds": self.tournament_bogo_grace_seconds_field.text(),
            "layout": self.tournament_layout_field.currentText(),
            "win_condition": self.tournament_win_condition_field.currentText(),
            "entrants": [field.text() for field in self._tournament_entrants_fields if field.isChecked()],
        }

    def _collect_full_values(self) -> dict[str, object]:
        return {
            "base_seed": self.base_seed_field.text(),
            "per_run": self.per_run_field.text(),
        }

    def _set_single_values(self, values: dict[str, object]) -> None:
        self.seed_field.setText(str(values.get("seed", self.seed_field.text())))
        self.title_field.setText(str(values.get("title", self.title_field.text())))
        self.hold_field.setText(str(values.get("hold_seconds", self.hold_field.text())))
        self.orientation_field.setCurrentText(str(values.get("orientation", self.orientation_field.currentText())))
        self.bar_count_field.setText(str(values.get("bar_count", self.bar_count_field.text())))
        self.battle_slots_field.setValue(_as_int(values.get("battle_slots", self.battle_slots_field.value()), self.battle_slots_field.value()))
        self.layout_field.setCurrentText(str(values.get("layout", self.layout_field.currentText())))
        self.sequence_mode_field.setCurrentText(str(values.get("sequence_mode", self.sequence_mode_field.currentText())))
        self.bogo_grace_seconds_field.setText(str(values.get("bogo_grace_seconds", self.bogo_grace_seconds_field.text())))
        self.intro_enabled_field.setChecked(bool(values.get("intro_enabled", self.intro_enabled_field.isChecked())))
        self.intro_prompt_field.setText(str(values.get("intro_prompt_text", self.intro_prompt_field.text())))
        self.intro_name_vs_step_seconds_field.setText(
            str(
                values.get(
                    "intro_name_vs_step_seconds",
                    values.get("intro_step_seconds", self.intro_name_vs_step_seconds_field.text()),
                )
            )
        )
        self.intro_algo_image_step_seconds_field.setText(
            str(
                values.get(
                    "intro_algo_image_step_seconds",
                    values.get("intro_step_seconds", self.intro_algo_image_step_seconds_field.text()),
                )
            )
        )
        self.intro_prompt_hold_seconds_field.setText(
            str(values.get("intro_prompt_hold_seconds", self.intro_prompt_hold_seconds_field.text()))
        )
        self.intro_assets_root_field.setText(str(values.get("intro_assets_root", self.intro_assets_root_field.text())))
        algorithms = _normalize_algorithms(values.get("algorithms", []))
        self._rebuild_algorithm_fields(self.battle_slots_field.value())
        for index, field in enumerate(self._algorithm_fields):
            if index < len(algorithms):
                field.setCurrentText(str(algorithms[index]))

    def _set_full_values(self, values: dict[str, object]) -> None:
        self.base_seed_field.setText(str(values.get("base_seed", self.base_seed_field.text())))
        self.per_run_field.setText(str(values.get("per_run", self.per_run_field.text())))

    def _set_tournament_values(self, values: dict[str, object]) -> None:
        self.tournament_seed_field.setText(str(values.get("seed", self.tournament_seed_field.text())))
        self.tournament_title_field.setText(str(values.get("title", self.tournament_title_field.text())))
        self.tournament_hold_field.setText(str(values.get("hold_seconds", self.tournament_hold_field.text())))
        self.tournament_intro_hold_field.setText(str(values.get("intro_hold_seconds", self.tournament_intro_hold_field.text())))
        self.tournament_matchup_hold_field.setText(str(values.get("matchup_hold_seconds", self.tournament_matchup_hold_field.text())))
        self.tournament_outro_hold_field.setText(str(values.get("outro_hold_seconds", self.tournament_outro_hold_field.text())))
        self.tournament_bar_count_field.setText(str(values.get("bar_count", self.tournament_bar_count_field.text())))
        self.tournament_bogo_grace_seconds_field.setText(
            str(values.get("bogo_grace_seconds", self.tournament_bogo_grace_seconds_field.text()))
        )
        self.tournament_layout_field.setCurrentText(str(values.get("layout", self.tournament_layout_field.currentText())))
        self.tournament_win_condition_field.setCurrentText(
            str(values.get("win_condition", self.tournament_win_condition_field.currentText()))
        )
        entrants_value = values.get("entrants", [])
        if isinstance(entrants_value, list):
            self._rebuild_tournament_entrants_fields([str(item) for item in entrants_value])
        else:
            self._rebuild_tournament_entrants_fields(list(DEFAULT_ALGORITHMS))

    def _collect_config(self) -> dict[str, object]:
        return {
            "version": 1,
            "single": self._collect_single_values(),
            "tournament": self._collect_tournament_values(),
            "full": self._collect_full_values(),
        }

    def _save_default_config(self, quiet: bool = True) -> None:
        path = self.default_config_path
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(self._collect_config(), indent=2), encoding="utf-8")
            if not quiet:
                self._append_log(f"Saved config: {path}")
        except Exception as exc:
            self._append_log(f"ERROR: failed to auto-save config: {exc}")

    def _load_default_config(self) -> None:
        path = self.default_config_path
        if not path.exists():
            return
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(payload, dict):
                raise ValueError("Config root must be a JSON object")

            single = payload.get("single", {})
            tournament = payload.get("tournament", {})
            full = payload.get("full", {})
            if not isinstance(single, dict) or not isinstance(tournament, dict) or not isinstance(full, dict):
                raise ValueError("Config sections must be JSON objects")

            self._is_loading_config = True
            self._set_single_values(single)
            self._set_tournament_values(tournament)
            self._set_full_values(full)
            self._is_loading_config = False
            self._append_log(f"Loaded config: {path}")
        except Exception as exc:
            self._is_loading_config = False
            QMessageBox.critical(self, "Load Failed", str(exc))
            self._append_log(f"ERROR: failed to auto-load config: {exc}")

    def _configure_autosave(self) -> None:
        self.seed_field.textChanged.connect(self._schedule_autosave)
        self.title_field.textChanged.connect(self._schedule_autosave)
        self.hold_field.textChanged.connect(self._schedule_autosave)
        self.orientation_field.currentTextChanged.connect(self._schedule_autosave)
        self.bar_count_field.textChanged.connect(self._schedule_autosave)
        self.battle_slots_field.valueChanged.connect(self._schedule_autosave)
        self.layout_field.currentTextChanged.connect(self._schedule_autosave)
        self.sequence_mode_field.currentTextChanged.connect(self._schedule_autosave)
        self.bogo_grace_seconds_field.textChanged.connect(self._schedule_autosave)
        self.intro_enabled_field.toggled.connect(self._schedule_autosave)
        self.intro_prompt_field.textChanged.connect(self._schedule_autosave)
        self.intro_name_vs_step_seconds_field.textChanged.connect(self._schedule_autosave)
        self.intro_algo_image_step_seconds_field.textChanged.connect(self._schedule_autosave)
        self.intro_prompt_hold_seconds_field.textChanged.connect(self._schedule_autosave)
        self.intro_assets_root_field.textChanged.connect(self._schedule_autosave)
        self.base_seed_field.textChanged.connect(self._schedule_autosave)
        self.per_run_field.textChanged.connect(self._schedule_autosave)
        self.tournament_seed_field.textChanged.connect(self._schedule_autosave)
        self.tournament_title_field.textChanged.connect(self._schedule_autosave)
        self.tournament_hold_field.textChanged.connect(self._schedule_autosave)
        self.tournament_intro_hold_field.textChanged.connect(self._schedule_autosave)
        self.tournament_matchup_hold_field.textChanged.connect(self._schedule_autosave)
        self.tournament_outro_hold_field.textChanged.connect(self._schedule_autosave)
        self.tournament_bar_count_field.textChanged.connect(self._schedule_autosave)
        self.tournament_bogo_grace_seconds_field.textChanged.connect(self._schedule_autosave)
        self.tournament_layout_field.currentTextChanged.connect(self._schedule_autosave)
        self.tournament_win_condition_field.currentTextChanged.connect(self._schedule_autosave)

    def _schedule_autosave(self, *_: object) -> None:
        if self._is_loading_config:
            return
        self._autosave_timer.start()

    def _start_single(self) -> None:
        if self.running:
            return
        self._save_default_config()
        self._append_log("Starting single run...")
        self._start_worker("single", self._collect_single_values())

    def _start_full(self) -> None:
        if self.running:
            return
        self._save_default_config()
        self._append_log("Starting full run...")
        self._start_worker("full", self._collect_full_values())

    def _start_tournament(self) -> None:
        if self.running:
            return
        self._save_default_config()
        self._append_log("Starting tournament run...")
        self._start_worker("tournament", self._collect_tournament_values())

    def _start_worker(self, target: str, values: dict[str, object]) -> None:
        self._set_running(True)
        self.worker_thread = QThread()
        self.worker = _RunWorker(target=target, values=values)
        self.worker.moveToThread(self.worker_thread)

        self.worker_thread.started.connect(self.worker.run)
        self.worker.log.connect(self._append_log)
        self.worker.finished.connect(self._on_worker_finished)
        self.worker.finished.connect(self.worker_thread.quit)
        self.worker.finished.connect(self.worker.deleteLater)
        self.worker_thread.finished.connect(self._on_thread_finished)
        self.worker_thread.finished.connect(self.worker_thread.deleteLater)

        self.worker_thread.start()

    def _on_worker_finished(self) -> None:
        self.worker = None
        self._set_running(False)

    def _on_thread_finished(self) -> None:
        self.worker_thread = None

    def closeEvent(self, event: QCloseEvent) -> None:
        thread = self.worker_thread
        if thread is not None and thread.isRunning():
            self._append_log("A run is still in progress. Please wait for completion before closing.")
            event.ignore()
            return
        self._save_default_config()
        super().closeEvent(event)

    def _clear_log(self) -> None:
        self.log_text.clear()


def launch_gui() -> None:
    if os.name == "posix":
        os.environ["QT_IM_MODULE"] = "compose"

    app = QApplication.instance() or QApplication([])
    gui = RunnerGui()
    gui.show()
    app.exec()


if __name__ == "__main__":
    launch_gui()
