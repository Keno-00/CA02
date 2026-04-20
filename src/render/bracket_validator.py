from __future__ import annotations

from render.bracket_layout import BoardLayout


def validate_board_layout(layout: BoardLayout, *, width: int, height: int) -> list[str]:
    errors: list[str] = []

    for group in layout.groups:
        for section in group.sections:
            if section.matches:
                first_x = section.matches[0].rect.x
                for match_layout in section.matches:
                    rect = match_layout.rect
                    if rect.x < 0 or rect.y < 0 or rect.right > width or rect.bottom > height:
                        errors.append(
                            f"{group.stage}:{section.title}:match{match_layout.match.match_index} out of bounds"
                        )
                    if rect.x != first_x:
                        errors.append(f"{group.stage}:{section.title} has inconsistent round x positions")

                ordered = sorted(section.matches, key=lambda item: item.rect.y)
                for index in range(len(ordered) - 1):
                    current = ordered[index].rect
                    nxt = ordered[index + 1].rect
                    if current.bottom >= nxt.y:
                        errors.append(
                            f"{group.stage}:{section.title}:match{ordered[index].match.match_index} overlaps match{ordered[index + 1].match.match_index}"
                        )

        for connector in group.connectors:
            for point in connector.points:
                x, y = point
                if x < 0 or y < 0 or x > width or y > height:
                    errors.append(f"{group.stage}:connector point out of bounds ({x:.1f},{y:.1f})")

    return errors