from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from config.schema import BattleIntroConfig, RunConfig
from render.text_layout import display_name


@dataclass(frozen=True)
class IntroSoundCue:
    frame_index: int
    sound_path: Path
    max_duration_frames: int
    gain: float = 0.8


@dataclass
class BattleIntroPlan:
    enabled: bool
    state_images: list[Image.Image]
    hold_frames: list[int]
    sound_cues: list[IntroSoundCue]

    @property
    def frame_count(self) -> int:
        return sum(self.hold_frames)


@dataclass(frozen=True)
class _IntroState:
    show_name_left: bool = False
    show_image_left: bool = False
    show_vs: bool = False
    show_name_right: bool = False
    show_image_right: bool = False
    show_prompt: bool = False


class _BattleIntroRenderer:
    _supported_sound_extensions = (".wav", ".mp3")

    def __init__(self, config: RunConfig) -> None:
        self.config = config
        self.intro = config.battle.intro
        self.width = config.render.width
        self.height = config.render.height
        self.background = self._build_background()

        font_path = Path("/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf")
        if font_path.exists():
            self.name_font = ImageFont.truetype(str(font_path), max(38, min(94, int(min(self.width, self.height) * 0.07))))
            self.vs_font = ImageFont.truetype(str(font_path), max(54, min(128, int(min(self.width, self.height) * 0.11))))
            self.prompt_font = ImageFont.truetype(str(font_path), max(30, min(72, int(min(self.width, self.height) * 0.05))))
            self.small_font = ImageFont.truetype(str(font_path), max(20, min(42, int(min(self.width, self.height) * 0.028))))
        else:
            self.name_font = ImageFont.load_default()
            self.vs_font = ImageFont.load_default()
            self.prompt_font = ImageFont.load_default()
            self.small_font = ImageFont.load_default()

    def build_plan(self) -> BattleIntroPlan:
        if not self.intro.enabled or len(self.config.battle.algorithms) < 2:
            return BattleIntroPlan(enabled=False, state_images=[], hold_frames=[], sound_cues=[])

        left_algorithm = self.config.battle.algorithms[0]
        right_algorithm = self.config.battle.algorithms[1]

        left_name = display_name(left_algorithm)
        right_name = display_name(right_algorithm)
        left_image = self._load_algorithm_image(left_algorithm)
        right_image = self._load_algorithm_image(right_algorithm)

        name_vs_step_frames = max(1, int(round(self.intro.name_vs_step_seconds * self.config.render.fps)))
        algorithm_image_step_frames = max(1, int(round(self.intro.algorithm_image_step_seconds * self.config.render.fps)))
        prompt_frames = max(1, int(round(self.intro.prompt_hold_seconds * self.config.render.fps)))

        states = [
            _IntroState(show_name_left=True),
            _IntroState(show_name_left=True, show_image_left=True),
            _IntroState(show_name_left=True, show_image_left=True, show_vs=True),
            _IntroState(show_name_left=True, show_image_left=True, show_vs=True, show_name_right=True),
            _IntroState(show_name_left=True, show_image_left=True, show_vs=True, show_name_right=True, show_image_right=True),
            _IntroState(
                show_name_left=True,
                show_image_left=True,
                show_vs=True,
                show_name_right=True,
                show_image_right=True,
                show_prompt=True,
            ),
        ]
        hold_frames = [
            name_vs_step_frames,
            algorithm_image_step_frames,
            name_vs_step_frames,
            name_vs_step_frames,
            algorithm_image_step_frames,
            prompt_frames,
        ]
        sounds = [
            self._resolve_named_sound(self.intro.name_sound_file),
            self._resolve_algorithm_sound(left_algorithm),
            self._resolve_named_sound(self.intro.vs_sound_file),
            self._resolve_named_sound(self.intro.name_sound_file),
            self._resolve_algorithm_sound(right_algorithm),
            self._resolve_named_sound(self.intro.prompt_sound_file),
        ]

        state_images: list[Image.Image] = []
        sound_cues: list[IntroSoundCue] = []
        frame_cursor = 0

        for state, hold, sound_path in zip(states, hold_frames, sounds, strict=True):
            state_images.append(self._render_state(state, left_name, right_name, left_image, right_image))
            if sound_path is not None:
                sound_cues.append(
                    IntroSoundCue(
                        frame_index=frame_cursor,
                        sound_path=sound_path,
                        max_duration_frames=hold,
                    )
                )
            frame_cursor += hold

        return BattleIntroPlan(enabled=True, state_images=state_images, hold_frames=hold_frames, sound_cues=sound_cues)

    def _build_background(self) -> Image.Image:
        return Image.new("RGBA", (self.width, self.height), (0, 0, 0, 255))

    def _render_state(
        self,
        state: _IntroState,
        left_name: str,
        right_name: str,
        left_image: Image.Image | None,
        right_image: Image.Image | None,
    ) -> Image.Image:
        canvas = self.background.copy()
        draw = ImageDraw.Draw(canvas)

        left_x = int(self.width * 0.28)
        right_x = int(self.width * 0.72)
        name_y = int(self.height * 0.2)
        image_y = int(self.height * 0.53)
        vs_y = int(self.height * 0.5)
        prompt_y = int(self.height * 0.87)

        if state.show_name_left:
            self._draw_stroked_text(draw, left_name, (left_x, name_y), self.name_font, (240, 245, 250, 255), (0, 0, 0, 255))
        if state.show_image_left:
            self._draw_image_card(canvas, (left_x, image_y), left_image)

        if state.show_vs:
            self._draw_stroked_text(draw, "VS", (self.width // 2, vs_y), self.vs_font, (255, 210, 90, 255), (0, 0, 0, 255))

        if state.show_name_right:
            self._draw_stroked_text(draw, right_name, (right_x, name_y), self.name_font, (240, 245, 250, 255), (0, 0, 0, 255))
        if state.show_image_right:
            self._draw_image_card(canvas, (right_x, image_y), right_image)

        if state.show_prompt:
            prompt_lines = self._wrap_text(self.intro.prompt_text, self.prompt_font, int(self.width * 0.82))
            if not prompt_lines:
                prompt_lines = ["Which will finish first?"]
            line_height = max(1, self.prompt_font.getbbox("Ag")[3] - self.prompt_font.getbbox("Ag")[1]) + 12
            start_y = prompt_y - ((len(prompt_lines) - 1) * line_height) // 2
            for index, line in enumerate(prompt_lines):
                self._draw_stroked_text(
                    draw,
                    line,
                    (self.width // 2, int(start_y + index * line_height)),
                    self.prompt_font,
                    (236, 240, 245, 255),
                    (0, 0, 0, 255),
                )

        return canvas.convert("RGB")

    def _draw_image_card(self, canvas: Image.Image, center: tuple[int, int], algorithm_image: Image.Image | None) -> None:
        draw = ImageDraw.Draw(canvas)
        card_w = int(min(self.width * 0.32, self.height * 0.33))
        card_h = card_w

        if algorithm_image is None:
            self._draw_stroked_text(
                draw,
                "No image",
                (center[0], center[1]),
                self.small_font,
                (215, 220, 232, 255),
                (0, 0, 0, 255),
            )
            return

        image_layer = algorithm_image.copy()
        image_layer.thumbnail((card_w, card_h), Image.Resampling.LANCZOS)
        paste_x = center[0] - image_layer.width // 2
        paste_y = center[1] - image_layer.height // 2
        canvas.alpha_composite(image_layer, (paste_x, paste_y))

    def _draw_stroked_text(
        self,
        draw: ImageDraw.ImageDraw,
        text: str,
        center: tuple[int, int],
        font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
        fill: tuple[int, int, int, int],
        stroke: tuple[int, int, int, int],
    ) -> None:
        draw.text(
            center,
            text,
            font=font,
            fill=fill,
            anchor="mm",
            stroke_width=4,
            stroke_fill=stroke,
        )

    def _wrap_text(self, text: str, font: ImageFont.FreeTypeFont | ImageFont.ImageFont, max_width: int) -> list[str]:
        words = text.split()
        if not words:
            return []

        lines: list[str] = []
        current = words[0]
        for word in words[1:]:
            candidate = f"{current} {word}"
            if self._text_width(font, candidate) <= max_width:
                current = candidate
            else:
                lines.append(current)
                current = word
        lines.append(current)
        return lines

    def _text_width(self, font: ImageFont.FreeTypeFont | ImageFont.ImageFont, text: str) -> int:
        bbox = font.getbbox(text)
        return int(max(0, bbox[2] - bbox[0]))

    def _assets_root(self) -> Path:
        return Path(self.intro.assets_root)

    def _images_root(self) -> Path:
        return self._assets_root() / self.intro.images_dir

    def _image_roots(self) -> list[Path]:
        roots = [self._images_root(), self._assets_root()]
        unique_roots: list[Path] = []
        for root in roots:
            if root not in unique_roots:
                unique_roots.append(root)
        return unique_roots

    def _sounds_root(self) -> Path:
        return self._assets_root() / self.intro.sounds_dir

    def _sound_roots(self) -> list[Path]:
        roots = [self._sounds_root(), self._assets_root()]
        unique_roots: list[Path] = []
        for root in roots:
            if root not in unique_roots:
                unique_roots.append(root)
        return unique_roots

    def _resolve_named_sound(self, filename: str) -> Path | None:
        if not filename.strip():
            return None
        for sound_root in self._sound_roots():
            configured_path = sound_root / filename
            if configured_path.exists() and configured_path.is_file():
                return configured_path

        stem = Path(filename).stem
        if not stem:
            return None
        return self._resolve_sound_by_stem(stem)

    def _resolve_algorithm_sound(self, algorithm_name: str) -> Path | None:
        return self._resolve_sound_by_stem(algorithm_name)

    def _resolve_sound_by_stem(self, stem: str) -> Path | None:
        if not stem.strip():
            return None
        for sound_root in self._sound_roots():
            for extension in self._supported_sound_extensions:
                candidate = sound_root / f"{stem}{extension}"
                if candidate.exists() and candidate.is_file():
                    return candidate
        return None

    def _load_algorithm_image(self, algorithm_name: str) -> Image.Image | None:
        for image_root in self._image_roots():
            for extension in (".png", ".jpg", ".jpeg", ".webp"):
                candidate = image_root / f"{algorithm_name}{extension}"
                if candidate.exists() and candidate.is_file():
                    with Image.open(candidate) as image:
                        return image.convert("RGBA")
        return None


def build_battle_intro_plan(config: RunConfig) -> BattleIntroPlan:
    intro = config.battle.intro
    if not intro.enabled or len(config.battle.algorithms) < 2:
        return BattleIntroPlan(enabled=False, state_images=[], hold_frames=[], sound_cues=[])
    return _BattleIntroRenderer(config).build_plan()
