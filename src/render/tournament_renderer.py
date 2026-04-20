from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from config.schema import TournamentConfig
from render.bracket_layout import BoardLayout, GroupLayout, MatchLayout, build_board_layout
from render.text_layout import display_name, fit_text
from sim.tournament import TournamentBoardState


class TournamentRenderer:
    def __init__(self, config: TournamentConfig) -> None:
        self.config = config
        self.width = config.render.width
        self.height = config.render.height
        self.background = (0, 0, 0, 255)
        self.line = (255, 255, 255, 255)
        self.soft_line = (210, 210, 210, 255)
        self.text = (255, 255, 255, 255)
        self.muted = (220, 220, 220, 255)
        self.dim = (170, 170, 170, 255)
        self.active_fill = (20, 20, 20, 255)
        self.neutral_fill = (10, 10, 10, 255)
        self.winner_fill = (18, 78, 28, 255)
        self.loser_fill = (86, 18, 18, 255)
        self.winner_box_fill = (16, 36, 16, 255)
        self.text_cache: dict[tuple[str, int, tuple[int, int, int, int], tuple[int, int, int, int]], Image.Image] = {}

        font_path = Path("/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf")
        if font_path.exists():
            self.title_font = ImageFont.truetype(str(font_path), 44)
            self.section_font = ImageFont.truetype(str(font_path), 24)
            self.card_font = ImageFont.truetype(str(font_path), 18)
            self.small_font = ImageFont.truetype(str(font_path), 16)
        else:
            self.title_font = ImageFont.load_default()
            self.section_font = ImageFont.load_default()
            self.card_font = ImageFont.load_default()
            self.small_font = ImageFont.load_default()

    def render_board(self, board: TournamentBoardState, caption: str) -> Image.Image:
        image = Image.new("RGBA", (self.width, self.height), self.background)
        layout = build_board_layout(board, self.width, self.height)
        self._blit_stroked(image, display_name(board.title), layout.title_anchor, self.title_font, self.text, self.background)
        self._blit_stroked(image, caption, layout.caption_anchor, self.small_font, self.muted, self.background)

        for group in layout.groups:
            self._draw_group(image, group)

        if board.champion is not None:
            self._blit_stroked(
                image,
                f"Champion: {display_name(board.champion)}",
                layout.champion_anchor,
                self.section_font,
                self.text,
                self.background,
            )

        return image.convert("RGB")

    def render_battle_frame(self, image: Image.Image, caption: str) -> Image.Image:
        canvas = image.convert("RGBA")
        overlay_height = 116
        overlay = Image.new("RGBA", (self.width, overlay_height), (0, 0, 0, 230))
        draw = ImageDraw.Draw(overlay)
        draw.line((24, overlay_height - 10, self.width - 24, overlay_height - 10), fill=self.line, width=2)
        self._blit_stroked(overlay, caption, (self.width * 0.5, 38), self.section_font, self.text, self.background)
        self._blit_stroked(overlay, "Tournament Match", (self.width * 0.5, 74), self.small_font, self.muted, self.background)
        canvas.alpha_composite(overlay, (0, 0))
        return canvas.convert("RGB")

    def _draw_group(self, image: Image.Image, group: GroupLayout) -> None:
        draw = ImageDraw.Draw(image)
        draw.text(group.title_anchor, group.title, fill=self.text, font=self.section_font)

        for section in group.sections:
            draw.text(section.title_anchor, section.title, fill=self.muted, font=self.small_font)
            for match_layout in section.matches:
                self._draw_match_node(image, match_layout)

        for connector in group.connectors:
            p0, p1, p2, p3 = connector.points
            draw.line((p0[0], p0[1], p1[0], p1[1]), fill=self.line, width=2)
            draw.line((p1[0], p1[1], p2[0], p2[1]), fill=self.line, width=2)
            draw.line((p2[0], p2[1], p3[0], p3[1]), fill=self.line, width=2)

    def _draw_match_node(self, image: Image.Image, match_layout: MatchLayout) -> None:
        draw = ImageDraw.Draw(image)
        rect = match_layout.rect
        match = match_layout.match

        # Two entrant boxes feed one winner box to make advancement visually explicit.
        entrant_width = max(42, int(rect.width * 0.48))
        winner_width = max(34, rect.width - entrant_width - 8)
        row_height = max(10, (rect.height - 3) // 2)

        top_box = (rect.x, rect.y, rect.x + entrant_width, rect.y + row_height)
        bottom_box = (rect.x, rect.y + row_height + 3, rect.x + entrant_width, rect.y + row_height + 3 + row_height)
        winner_box = (
            rect.x + entrant_width + 8,
            rect.y + max(0, (rect.height - row_height) // 2),
            rect.x + entrant_width + 8 + winner_width,
            rect.y + max(0, (rect.height - row_height) // 2) + row_height,
        )

        draw.rectangle((rect.x, rect.y, rect.right, rect.bottom), fill=self.background, outline=self.line, width=1)

        left_text = display_name(match.left) if match.left else ""
        if match.right is None:
            right_text = "" if (not match.left and not match.active and match.winner is None) else "Bye"
        else:
            right_text = display_name(match.right) if match.right else ""

        left_fill = self.active_fill if match.active else self.neutral_fill
        right_fill = self.active_fill if match.active else self.neutral_fill
        winner_fill = self.neutral_fill

        if match.winner is not None:
            if match.winner == match.left:
                left_fill = self.winner_fill
                right_fill = self.loser_fill
            else:
                left_fill = self.loser_fill
                right_fill = self.winner_fill
            winner_fill = self.winner_box_fill
        elif match.bye and match.left:
            left_fill = self.winner_fill
            winner_fill = self.winner_box_fill

        draw.rectangle(top_box, fill=left_fill, outline=self.line, width=2)
        draw.rectangle(bottom_box, fill=right_fill, outline=self.line, width=2)
        draw.rectangle(winner_box, fill=winner_fill, outline=self.line, width=2)

        elbow_x = top_box[2] + 4
        draw.line((top_box[2], (top_box[1] + top_box[3]) / 2, elbow_x, (top_box[1] + top_box[3]) / 2), fill=self.line, width=2)
        draw.line((bottom_box[2], (bottom_box[1] + bottom_box[3]) / 2, elbow_x, (bottom_box[1] + bottom_box[3]) / 2), fill=self.line, width=2)
        draw.line(
            (elbow_x, (top_box[1] + top_box[3]) / 2, elbow_x, (bottom_box[1] + bottom_box[3]) / 2),
            fill=self.line,
            width=2,
        )
        draw.line(
            (elbow_x, rect.y + rect.height / 2, winner_box[0], rect.y + rect.height / 2),
            fill=self.line,
            width=2,
        )

        text_margin = 6
        entrant_text_width = max(1, entrant_width - text_margin * 2)
        winner_text_width = max(1, winner_width - text_margin * 2)
        left_fit = fit_text(self.small_font, left_text, entrant_text_width)
        right_fit = fit_text(self.small_font, right_text, entrant_text_width)
        winner_label = display_name(match.winner) if match.winner else ""
        winner_fit = fit_text(self.small_font, winner_label, winner_text_width)

        self._blit_stroked(
            image,
            left_fit,
            ((top_box[0] + top_box[2]) * 0.5, (top_box[1] + top_box[3]) * 0.5),
            self.small_font,
            self.text,
            self.background,
        )
        self._blit_stroked(
            image,
            right_fit,
            ((bottom_box[0] + bottom_box[2]) * 0.5, (bottom_box[1] + bottom_box[3]) * 0.5),
            self.small_font,
            self.muted if match.right is None else self.text,
            self.background,
        )
        if winner_fit:
            self._blit_stroked(
                image,
                winner_fit,
                ((winner_box[0] + winner_box[2]) * 0.5, (winner_box[1] + winner_box[3]) * 0.5),
                self.small_font,
                self.text,
                self.background,
            )

        if match.active:
            draw.rectangle((rect.x - 2, rect.y - 2, rect.right + 2, rect.bottom + 2), outline=self.line, width=1)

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
        pad = 10
        surface = Image.new("RGBA", (text_width + pad * 2, text_height + pad * 2), (0, 0, 0, 0))
        draw = ImageDraw.Draw(surface)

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