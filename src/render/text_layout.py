from __future__ import annotations

from PIL import ImageFont


def display_name(value: str) -> str:
    return value.replace("_", " ").title()


def _text_width(font: ImageFont.FreeTypeFont | ImageFont.ImageFont, text: str) -> int:
    bbox = font.getbbox(text)
    return max(0, bbox[2] - bbox[0])


def fit_text(font: ImageFont.FreeTypeFont | ImageFont.ImageFont, text: str, max_width: int) -> str:
    if max_width <= 0:
        return ""
    if _text_width(font, text) <= max_width:
        return text

    ellipsis = "..."
    if _text_width(font, ellipsis) > max_width:
        return ""

    left = 0
    right = len(text)
    best = ""
    while left <= right:
        middle = (left + right) // 2
        candidate = text[:middle].rstrip() + ellipsis
        width = _text_width(font, candidate)
        if width <= max_width:
            best = candidate
            left = middle + 1
        else:
            right = middle - 1
    return best