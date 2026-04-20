from config.schema import BattleConfig, RunConfig
from sim.battle import build_dataset, run_battle


def _build_config(sequence_mode: str) -> RunConfig:
    return RunConfig(
        seed=7,
        title="battle_test",
        battle=BattleConfig(
            bar_count=8,
            battle_slots=2,
            algorithms=["bubble", "selection"],
            sequence_mode=sequence_mode,  # type: ignore[arg-type]
        ),
    )


def test_run_battle_records_metrics_and_finish_order() -> None:
    result = run_battle(_build_config("sequential"))

    assert result.finish_order == ["bubble", "selection"]
    assert len(result.lane_stats) == 2
    assert result.lane_stats[0].swaps >= 0
    assert result.lane_stats[0].finish_frame is not None
    assert result.frames[-1].lanes[0].values == sorted(result.dataset)


def test_sequential_mode_keeps_second_lane_static_until_first_completes() -> None:
    result = run_battle(_build_config("sequential"))
    initial = build_dataset(7, 8)

    lane_one_finished = False
    lane_two_changed_before_lane_one_finished = False

    for frame in result.frames:
        if not lane_one_finished and frame.lanes[0].done:
            lane_one_finished = True
        if not lane_one_finished and frame.lanes[1].values != initial:
            lane_two_changed_before_lane_one_finished = True
            break

    assert not lane_two_changed_before_lane_one_finished


def test_simultaneous_mode_interleaves_both_lanes() -> None:
    result = run_battle(_build_config("simultaneous"))
    initial = build_dataset(7, 8)

    second_lane_changed_early = any(
        frame.lanes[1].values != initial and not frame.lanes[0].done
        for frame in result.frames
    )

    assert second_lane_changed_early


def test_bogo_can_give_up_when_grace_period_is_short() -> None:
    config = RunConfig(
        seed=19,
        title="battle_bogo_grace_test",
        battle=BattleConfig(
            bar_count=12,
            battle_slots=2,
            algorithms=["bogo", "selection"],
            sequence_mode="simultaneous",  # type: ignore[arg-type]
            bogo_grace_seconds=0.2,
        ),
    )

    result = run_battle(config)
    final_bogo_lane = next(lane for lane in result.frames[-1].lanes if lane.algorithm == "bogo")

    assert final_bogo_lane.last_event is not None
    assert final_bogo_lane.last_event.kind == "gave_up"
    assert final_bogo_lane.gave_up
    assert "bogo" not in result.finish_order


def test_stalin_lane_keeps_only_survivors_in_final_frame() -> None:
    config = RunConfig(
        seed=23,
        title="battle_stalin_purge_test",
        battle=BattleConfig(
            bar_count=10,
            battle_slots=2,
            algorithms=["stalin", "selection"],
            sequence_mode="simultaneous",  # type: ignore[arg-type]
        ),
    )

    result = run_battle(config)
    initial = build_dataset(config.seed, config.battle.bar_count)
    expected_survivors = [initial[0]]
    for value in initial[1:]:
        if value >= expected_survivors[-1]:
            expected_survivors.append(value)

    final_stalin_lane = next(lane for lane in result.frames[-1].lanes if lane.algorithm == "stalin")

    assert final_stalin_lane.values == expected_survivors
    assert len(final_stalin_lane.values) < len(initial)
