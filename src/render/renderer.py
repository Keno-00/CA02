from __future__ import annotations

import colorsys
import random
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from config.schema import RunConfig
from sim.battle import BattleFrame


@dataclass
class Renderer:
    config: RunConfig

    def __post_init__(self) -> None:
        self.width = self.config.render.width
        self.height = self.config.render.height
        self.background = (0, 0, 0, 255)
        self.text_color = (240, 240, 245, 255)
        self.muted_text = (185, 185, 195, 255)
        self.accent = self._seed_accent(self.config.seed)
        self.warn = (255, 90, 90, 255)
        self.done = (130, 255, 172, 255)
        self.bar_palette = [
            self._mix((245, 245, 245, 255), self.accent, 0.04),
            self._mix((236, 236, 240, 255), self.accent, 0.08),
            self._mix((226, 226, 232, 255), self.accent, 0.12),
            self._mix((248, 248, 248, 255), self.accent, 0.16),
        ]
        self.text_cache: dict[tuple[str, int, tuple[int, int, int, int], tuple[int, int, int, int]], Image.Image] = {}

        font_path = Path("/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf")
        if font_path.exists():
            self.title_font = ImageFont.truetype(str(font_path), 64)
            self.meta_font = ImageFont.truetype(str(font_path), 34)
            self.small_font = ImageFont.truetype(str(font_path), 28)
        else:
            self.title_font = ImageFont.load_default()
            self.meta_font = ImageFont.load_default()
            self.small_font = ImageFont.load_default()

    def render_frame(self, frame: BattleFrame) -> Image.Image:
        image = Image.new("RGBA", (self.width, self.height), self.background)
        self._draw_lanes(image, frame)
        # Only show VS panel for exactly 2 lanes
        if len(frame.lanes) == 2:
            self._draw_center_vs_panel(image, frame)
        self._draw_status_banner(image, frame)
        self._draw_footer(image, frame)
        return image.convert("RGB")

    def _draw_status_banner(self, image: Image.Image, frame: BattleFrame) -> None:
        gave_up = [lane.algorithm for lane in frame.lanes if lane.last_event is not None and lane.last_event.kind == "gave_up"]
        if not gave_up:
            return

        names = ", ".join(name.replace("_", " ").title() for name in gave_up)
        label = f"{names} didn't finish"
        self._blit_stroked(
            image,
            label,
            (self.width * 0.5, 48),
            self.meta_font,
            self.warn,
            self.background,
        )

    def _seed_accent(self, seed: int) -> tuple[int, int, int, int]:
        hue = (seed * 0.61803398875) % 1.0
        saturation = 0.72
        value = 0.98
        red, green, blue = colorsys.hsv_to_rgb(hue, saturation, value)
        return (int(red * 255), int(green * 255), int(blue * 255), 255)

    def _mix(self, base: tuple[int, int, int, int], accent: tuple[int, int, int, int], ratio: float) -> tuple[int, int, int, int]:
        inverse = 1.0 - ratio
        return (
            int(base[0] * inverse + accent[0] * ratio),
            int(base[1] * inverse + accent[1] * ratio),
            int(base[2] * inverse + accent[2] * ratio),
            255,
        )

    def _draw_footer(self, image: Image.Image, frame: BattleFrame) -> None:
        draw = ImageDraw.Draw(image)
        footer_text = f"seed {self.config.seed}   frame {frame.frame_index}   {self.config.battle.sequence_mode}"
        draw.text((48, self.height - 18 - 20), footer_text, fill=self.muted_text, font=self.small_font)

    def _draw_lanes(self, image: Image.Image, frame: BattleFrame) -> None:
        draw = ImageDraw.Draw(image)
        lane_count = max(1, len(frame.lanes))
        if lane_count == 2 and self.config.battle.layout == "side_by_side":
            separator_width = max(220, int(self.width * 0.18))
            lane_width = (self.width - 96 - separator_width) // 2
            lane_height = self.height - 260
            top = 120
            self._draw_lane(draw, frame.lanes[0], 48, top, lane_width, lane_height, 0, frame.frame_index)
            self._draw_lane(
                draw,
                frame.lanes[1],
                48 + lane_width + separator_width,
                top,
                lane_width,
                lane_height,
                1,
                frame.frame_index,
            )
        elif lane_count == 2:
            top_margin = 88
            bottom_margin = 88
            separator_height = max(240, int(self.height * 0.16))
            lane_width = self.width - 80
            lane_height = max(1, (self.height - top_margin - bottom_margin - separator_height) // 2)
            self._draw_lane(draw, frame.lanes[0], 40, top_margin, lane_width, lane_height, 0, frame.frame_index)
            self._draw_lane(
                draw,
                frame.lanes[1],
                40,
                top_margin + lane_height + separator_height,
                lane_width,
                lane_height,
                1,
                frame.frame_index,
            )
        else:
            # For 3+ lanes, draw algo name and time above bars for each lane
            lane_height = (self.height - 300) // lane_count
            for index, lane in enumerate(frame.lanes):
                top = 100 + index * lane_height
                bar_area_height = lane_height - 18
                center_x = self.width // 2
                algo_name = lane.algorithm.replace("_", " ").title()
                font = self.title_font if lane_count <= 4 else self.meta_font
                text_width, text_height = self._measure_text(font, algo_name)
                # Draw algorithm name above bars
                name_y = top
                self._blit_stroked(
                    image,
                    algo_name,
                    (center_x, name_y + text_height // 2),
                    font,
                    self.text_color,
                    self.background,
                )
                # Draw time below name, above bars
                time_str = self._format_time(frame, lane)
                time_font = self.meta_font
                time_width, time_height = self._measure_text(time_font, time_str)
                time_y = name_y + text_height + 2
                self._blit_stroked(
                    image,
                    time_str,
                    (center_x, time_y + time_height // 2),
                    time_font,
                    self.muted_text,
                    self.background,
                )
                # Bars start below time
                bars_top = time_y + time_height + 6
                self._draw_lane(
                    draw,
                    lane,
                    40,
                    bars_top,
                    self.width - 80,
                    bar_area_height - (bars_top - top),
                    index,
                    frame.frame_index,
                )

    def _draw_lane(
        self,
        draw: ImageDraw.ImageDraw,
        lane,
        left: int,
        top: int,
        width: int,
        height: int,
        lane_index: int,
        frame_index: int,
    ) -> None:
        bars_top = top + 28
        bars_bottom = top + height - 24
        bars_height = max(1, bars_bottom - bars_top)
        values = lane.values
        if not values:
            return

        bar_width = max(2, width // len(values))
        max_value = max(values)
        min_value = min(values)

        for i, value in enumerate(values):
            normalized = (value - min_value) / max(1, max_value - min_value)
            bar_height = int(bars_height * (0.08 + 0.92 * normalized))
            x0 = left + i * bar_width + 1
            x1 = x0 + max(1, bar_width - 3)
            y1 = bars_bottom
            y0 = y1 - bar_height
            if lane.last_event is not None and lane.last_event.kind == "purge" and i in lane.active_indices:
                self._draw_purge_bar(draw, x0, y0, x1, y1, lane_index, i, frame_index)
                continue
            if i in lane.active_indices:
                fill = self.warn if not lane.done else self.done
            else:
                fill = self.bar_palette[i % len(self.bar_palette)]
            draw.rectangle((x0, y0, x1, y1), fill=fill)

    def _draw_purge_bar(
        self,
        draw: ImageDraw.ImageDraw,
        x0: int,
        y0: int,
        x1: int,
        y1: int,
        lane_index: int,
        bar_index: int,
        frame_index: int,
    ) -> None:
        width = max(1, x1 - x0 + 1)
        height = max(1, y1 - y0 + 1)
        base_fill = self._mix(self.warn, self.bar_palette[(lane_index + bar_index) % len(self.bar_palette)], 0.42)
        draw.rectangle((x0, y0, x1, y1), fill=base_fill)

        seed = (
            (self.config.seed * 1_000_003)
            ^ (frame_index * 97_409)
            ^ (lane_index * 7_919)
            ^ (bar_index * 12_347)
        )
        rng = random.Random(seed)

        # Carve missing chunks out of the bar so it visibly crumbles.
        chip_count = max(6, min(26, (width * height) // 850))
        for _ in range(chip_count):
            chip_w = rng.randint(1, max(1, width // 4))
            chip_h = rng.randint(1, max(1, height // 8))
            chip_x = rng.randint(x0, max(x0, x1 - chip_w + 1))
            chip_y = rng.randint(y0, max(y0, y1 - chip_h + 1))
            draw.rectangle((chip_x, chip_y, chip_x + chip_w - 1, chip_y + chip_h - 1), fill=self.background)

        particle_count = max(12, min(48, (width + height) // 3))
        for _ in range(particle_count):
            origin_x = rng.randint(x0, x1)
            origin_y = rng.randint(y0, y1)
            drift_x = int(rng.uniform(0.15, 1.0) * max(8, width))
            drift_y = int(rng.uniform(0.0, 0.8) * max(10, height * 0.55))
            particle_x = min(self.width - 2, origin_x + drift_x)
            particle_y = max(2, origin_y - drift_y)
            radius = 1 if rng.random() < 0.75 else 2
            alpha = 120 + int(rng.random() * 110)
            particle_color = (235, 205 + rng.randint(0, 25), 160 + rng.randint(0, 35), alpha)
            draw.ellipse(
                (
                    particle_x - radius,
                    particle_y - radius,
                    particle_x + radius,
                    particle_y + radius,
                ),
                fill=particle_color,
            )

    def _draw_center_vs_panel(self, image: Image.Image, frame: BattleFrame) -> None:
        if len(frame.lanes) < 2:
            return

        draw = ImageDraw.Draw(image)
        if self.config.battle.layout == "side_by_side":
            panel_width = max(220, int(self.width * 0.18))
            panel_height = self.height - 260
            left = (self.width - panel_width) // 2
            top = 120
        else:
            panel_width = int(self.width * 0.62)
            panel_height = max(240, int(self.height * 0.16))
            left = (self.width - panel_width) // 2
            top = (self.height - panel_height) // 2

        first = frame.lanes[0]
        second = frame.lanes[1]
        first_time = self._format_time(frame, first)
        second_time = self._format_time(frame, second)

        center_x = self.width * 0.5
        title_y = top + panel_height * 0.20
        time_y = top + panel_height * 0.38
        vs_y = top + panel_height * 0.55
        second_title_y = top + panel_height * 0.72
        second_time_y = top + panel_height * 0.88

        self._blit_stroked(image, first.algorithm.replace("_", " ").title(), (center_x, title_y), self.title_font, self.text_color, self.background)
        self._blit_stroked(image, first_time, (center_x, time_y), self.meta_font, self.muted_text, self.background)
        self._blit_stroked(image, "VS.", (center_x, vs_y), self.title_font, self.accent, self.background)
        self._blit_stroked(image, second.algorithm.replace("_", " ").title(), (center_x, second_title_y), self.title_font, self.text_color, self.background)
        self._blit_stroked(image, second_time, (center_x, second_time_y), self.meta_font, self.muted_text, self.background)

    def _format_time(self, frame: BattleFrame, lane) -> str:
        if lane.started_frame is None:
            elapsed_frames = 0
        elif lane.finished_frame is not None:
            elapsed_frames = max(0, lane.finished_frame - lane.started_frame)
        else:
            elapsed_frames = max(0, frame.frame_index - lane.started_frame)
        elapsed_seconds = elapsed_frames / max(1, self.config.render.fps)
        return f"{elapsed_seconds:05.2f} s"

    def _measure_text(self, font: ImageFont.FreeTypeFont | ImageFont.ImageFont, text: str) -> tuple[int, int]:
        bbox = font.getbbox(text)
        return bbox[2] - bbox[0], bbox[3] - bbox[1]

    def _render_text_surface(
        self,
        text: str,
        font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
        fill_color: tuple[int, int, int, int],
        stroke_color: tuple[int, int, int, int],
    ) -> Image.Image:
        cache_key = (text, id(font), fill_color, stroke_color)
        cached = self.text_cache.get(cache_key)
        if cached is not None:
            return cached

        text_width, text_height = self._measure_text(font, text)
        pad = 18
        surface = Image.new("RGBA", (text_width + pad * 2, text_height + pad * 2), (0, 0, 0, 0))
        draw = ImageDraw.Draw(surface)

        shadow_color = (0, 0, 0, 170)
        for radius in range(1, 7):
            alpha = max(20, 95 - radius * 12)
            shadow = (shadow_color[0], shadow_color[1], shadow_color[2], alpha)
            for ox, oy in ((radius * 2, radius * 2), (radius * 2 + 1, radius * 2), (radius * 2, radius * 2 + 1)):
                draw.text((pad + ox, pad + oy), text, font=font, fill=shadow)

        for ox in (-2, -1, 0, 1, 2):
            for oy in (-2, -1, 0, 1, 2):
                if ox == 0 and oy == 0:
                    continue
                draw.text((pad + ox, pad + oy), text, font=font, fill=stroke_color)

        draw.text((pad, pad), text, font=font, fill=fill_color)
        self.text_cache[cache_key] = surface
        return surface

    def _blit_stroked(
        self,
        image: Image.Image,
        text: str,
        center_pos: tuple[float, float],
        font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
        fill_color: tuple[int, int, int, int],
        stroke_color: tuple[int, int, int, int],
    ) -> None:
        surface = self._render_text_surface(text, font, fill_color, stroke_color)
        x = int(center_pos[0] - surface.width * 0.5)
        y = int(center_pos[1] - surface.height * 0.5)
        image.alpha_composite(surface, (x, y))
