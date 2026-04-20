from config.schema import build_render_config, build_tournament_render_config


def test_render_config_defaults_to_portrait() -> None:
    render = build_render_config()
    assert render.width == 1080
    assert render.height == 1920


def test_render_config_supports_landscape_orientation() -> None:
    render = build_render_config(end_hold_seconds=1.5, orientation="landscape")
    assert render.width == 1920
    assert render.height == 1080
    assert render.end_hold_seconds == 1.5
    assert build_tournament_render_config(1.5).model_dump() == render.model_dump()