from config.schema import BattleConfig, RunConfig
from render.renderer import Renderer
from sim.battle import BattleFrame, LaneSnapshot
from sim.events import SortEvent


def _build_config() -> RunConfig:
    return RunConfig(
        seed=101,
        title="renderer_purge_test",
        battle=BattleConfig(
            bar_count=8,
            battle_slots=2,
            algorithms=["stalin", "selection"],
            sequence_mode="simultaneous",  # type: ignore[arg-type]
        ),
    )


def _active_bar_bounds(config: RunConfig, values: list[int], lane_index: int, bar_index: int) -> tuple[int, int, int, int]:
    top_margin = 88
    bottom_margin = 88
    separator_height = max(240, int(config.render.height * 0.16))
    lane_width = config.render.width - 80
    lane_height = max(1, (config.render.height - top_margin - bottom_margin - separator_height) // 2)

    lane_top = top_margin + lane_index * (lane_height + separator_height)
    bars_top = lane_top + 28
    bars_bottom = lane_top + lane_height - 24
    bars_height = max(1, bars_bottom - bars_top)

    bar_width = max(2, lane_width // len(values))
    max_value = max(values)
    min_value = min(values)
    value = values[bar_index]
    normalized = (value - min_value) / max(1, max_value - min_value)
    bar_height = int(bars_height * (0.08 + 0.92 * normalized))

    x0 = 40 + bar_index * bar_width + 1
    x1 = x0 + max(1, bar_width - 3)
    y1 = bars_bottom
    y0 = y1 - bar_height
    return x0, y0, x1, y1


def _count_background_pixels(image, x0: int, y0: int, x1: int, y1: int) -> int:
    pixels = image.load()
    count = 0
    for x in range(x0, x1 + 1):
        for y in range(y0, y1 + 1):
            if pixels[x, y] == (0, 0, 0):
                count += 1
    return count


def test_purge_event_renders_dusty_crumble_bar() -> None:
    config = _build_config()
    renderer = Renderer(config)

    values = [8, 1, 7, 2, 6, 3, 5, 4]
    purge_lane = LaneSnapshot(
        algorithm="stalin",
        values=list(values),
        active_indices=(1,),
        done=False,
        last_event=SortEvent(algorithm="stalin", kind="purge", indices=(1,), values=(1,)),
    )
    compare_lane = LaneSnapshot(
        algorithm="stalin",
        values=list(values),
        active_indices=(1,),
        done=False,
        last_event=SortEvent(algorithm="stalin", kind="compare", indices=(0, 1)),
    )
    other_lane = LaneSnapshot(
        algorithm="selection",
        values=list(values),
        active_indices=(),
        done=False,
        last_event=SortEvent(algorithm="selection", kind="compare", indices=(0, 1)),
    )

    purge_frame = BattleFrame(frame_index=12, lanes=[purge_lane, other_lane])
    compare_frame = BattleFrame(frame_index=12, lanes=[compare_lane, other_lane])

    purge_image = renderer.render_frame(purge_frame)
    compare_image = renderer.render_frame(compare_frame)

    x0, y0, x1, y1 = _active_bar_bounds(config, values, lane_index=0, bar_index=1)
    purge_background = _count_background_pixels(purge_image, x0, y0, x1, y1)
    compare_background = _count_background_pixels(compare_image, x0, y0, x1, y1)

    assert purge_background > compare_background + 40
