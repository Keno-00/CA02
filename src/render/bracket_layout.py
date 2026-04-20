from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Literal

from sim.tournament import TournamentBoardMatch, TournamentBoardSection, TournamentBoardState


StageType = Literal["winners", "losers", "grand_final"]


@dataclass(frozen=True)
class Rect:
    x: int
    y: int
    width: int
    height: int

    @property
    def right(self) -> int:
        return self.x + self.width

    @property
    def bottom(self) -> int:
        return self.y + self.height

    @property
    def center_x(self) -> float:
        return self.x + self.width * 0.5

    @property
    def center_y(self) -> float:
        return self.y + self.height * 0.5


@dataclass(frozen=True)
class MatchLayout:
    match: TournamentBoardMatch
    rect: Rect


@dataclass(frozen=True)
class ConnectorLayout:
    points: tuple[tuple[float, float], tuple[float, float], tuple[float, float], tuple[float, float]]


@dataclass(frozen=True)
class SectionLayout:
    stage: StageType
    title: str
    round_index: int
    title_anchor: tuple[int, int]
    matches: list[MatchLayout]


@dataclass(frozen=True)
class GroupLayout:
    stage: StageType
    title: str
    title_anchor: tuple[int, int]
    sections: list[SectionLayout]
    connectors: list[ConnectorLayout]


@dataclass(frozen=True)
class BoardLayout:
    title_anchor: tuple[int, int]
    caption_anchor: tuple[int, int]
    champion_anchor: tuple[int, int]
    groups: list[GroupLayout]


def _slot_centers(top: int, bottom: int, count: int) -> list[float]:
    span = max(1, bottom - top)
    step = span / max(1, count)
    return [top + (index + 0.5) * step for index in range(count)]


def _round_positions(left: int, right: int, count: int, node_width: int) -> list[int]:
    if count <= 1:
        return [left + max(0, (right - left - node_width) // 2)]
    usable = max(1, right - left - node_width)
    return [left + int(index * usable / (count - 1)) for index in range(count)]


def _group_sections(board: TournamentBoardState, stage: StageType) -> list[TournamentBoardSection]:
    return [section for section in board.sections if section.stage == stage]


def _max_first_round_matches(sections: Iterable[TournamentBoardSection]) -> int:
    first = next(iter(sections), None)
    if first is None:
        return 0
    return len(first.matches)


def _build_tree_group(
    *,
    stage: StageType,
    title: str,
    sections: list[TournamentBoardSection],
    left: int,
    right: int,
    top: int,
    bottom: int,
) -> GroupLayout | None:
    if not sections:
        return None

    round_count = len(sections)
    node_width = max(140, min(260, int((right - left) / max(1, round_count) - 22)))
    first_round_matches = max(1, _max_first_round_matches(sections))
    slot_count = max(2, first_round_matches * 2)
    spacing = max(1.0, (bottom - top) / slot_count)
    node_height = max(24, min(70, int(spacing - 2)))

    x_positions = _round_positions(left, right, round_count, node_width)
    connectors: list[ConnectorLayout] = []
    section_layouts: list[SectionLayout] = []
    centers_by_round: list[list[float]] = []

    for round_index, section in enumerate(sections):
        match_count = len(section.matches)
        if match_count == 0:
            centers_by_round.append([])
            section_layouts.append(
                SectionLayout(
                    stage=stage,
                    title=section.title,
                    round_index=round_index,
                    title_anchor=(x_positions[round_index], top - 4),
                    matches=[],
                )
            )
            continue

        if round_index == 0:
            slots = _slot_centers(top, bottom, max(2, match_count * 2))
            centers = [0.5 * (slots[index * 2] + slots[min(index * 2 + 1, len(slots) - 1)]) for index in range(match_count)]
        else:
            previous = centers_by_round[round_index - 1]
            # Losers rounds can expand in ways that do not map cleanly to a strict
            # binary tree; when that happens, use even slot spacing for this round.
            binary_capacity = max(1, (len(previous) + 1) // 2)
            if match_count <= binary_capacity:
                centers = []
                for match_index in range(match_count):
                    left_child = previous[min(match_index * 2, len(previous) - 1)]
                    right_child = previous[min(match_index * 2 + 1, len(previous) - 1)]
                    centers.append(0.5 * (left_child + right_child))
            else:
                slots = _slot_centers(top, bottom, max(2, match_count * 2))
                centers = [
                    0.5 * (slots[index * 2] + slots[min(index * 2 + 1, len(slots) - 1)])
                    for index in range(match_count)
                ]

        centers_by_round.append(centers)

        layouts: list[MatchLayout] = []
        x = x_positions[round_index]
        for match_index, match in enumerate(section.matches):
            center = centers[match_index]
            y = int(round(center - node_height * 0.5))
            rect = Rect(x=x, y=y, width=node_width, height=node_height)
            layouts.append(MatchLayout(match=match, rect=rect))

        section_layouts.append(
            SectionLayout(
                stage=stage,
                title=section.title,
                round_index=round_index,
                title_anchor=(x, top - 4),
                matches=layouts,
            )
        )

    for round_index in range(len(section_layouts) - 1):
        current_round = section_layouts[round_index]
        next_round = section_layouts[round_index + 1]
        for match_index, match_layout in enumerate(current_round.matches):
            if not next_round.matches:
                continue
            parent_index = min(match_index // 2, len(next_round.matches) - 1)
            parent_layout = next_round.matches[parent_index]
            start_x = float(match_layout.rect.right)
            start_y = match_layout.rect.center_y
            end_x = float(parent_layout.rect.x)
            end_y = parent_layout.rect.center_y
            elbow_x = start_x + max(12.0, 0.5 * (end_x - start_x))
            connectors.append(
                ConnectorLayout(
                    points=((start_x, start_y), (elbow_x, start_y), (elbow_x, end_y), (end_x, end_y))
                )
            )

    return GroupLayout(
        stage=stage,
        title=title,
        title_anchor=(left, top - 30),
        sections=section_layouts,
        connectors=connectors,
    )


def _build_grand_finals_group(
    sections: list[TournamentBoardSection],
    *,
    left: int,
    right: int,
    top: int,
    bottom: int,
) -> GroupLayout | None:
    if not sections:
        return None

    width = max(120, right - left)
    node_width = max(90, min(220, width - 30))
    section_count = len(sections)
    spacing = max(42, int((bottom - top) / max(1, section_count)))
    node_height = 40
    x = left + max(0, (width - node_width) // 2)

    section_layouts: list[SectionLayout] = []
    connectors: list[ConnectorLayout] = []

    for index, section in enumerate(sections):
        y_center = top + int((index + 0.5) * spacing)
        rect = Rect(x=x, y=int(y_center - node_height * 0.5), width=node_width, height=node_height)
        layouts = [MatchLayout(match=section.matches[0], rect=rect)] if section.matches else []
        section_layouts.append(
            SectionLayout(
                stage="grand_final",
                title=section.title,
                round_index=index,
                title_anchor=(x, rect.y - 18),
                matches=layouts,
            )
        )

        if index > 0 and section_layouts[index - 1].matches and layouts:
            prev = section_layouts[index - 1].matches[0].rect
            curr = layouts[0].rect
            mid_x = float(prev.center_x)
            connectors.append(
                ConnectorLayout(
                    points=(
                        (mid_x, float(prev.bottom)),
                        (mid_x, float(prev.bottom + 8)),
                        (float(curr.center_x), float(curr.y - 8)),
                        (float(curr.center_x), float(curr.y)),
                    )
                )
            )

    return GroupLayout(
        stage="grand_final",
        title="Grand Finals",
        title_anchor=(left, top - 30),
        sections=section_layouts,
        connectors=connectors,
    )


def build_board_layout(board: TournamentBoardState, width: int, height: int) -> BoardLayout:
    margin = 32
    header_bottom = 118
    footer_top = height - 62

    winners_sections = _group_sections(board, "winners")
    losers_sections = _group_sections(board, "losers")
    grand_sections = _group_sections(board, "grand_final")

    gf_column_width = int(width * 0.2)
    left_area_right = width - margin - gf_column_width - 14

    winners_top = header_bottom
    winners_bottom = int(height * 0.5) - 18
    losers_top = int(height * 0.52)
    losers_bottom = footer_top - 10

    groups: list[GroupLayout] = []
    winners_group = _build_tree_group(
        stage="winners",
        title="Winners Bracket",
        sections=winners_sections,
        left=margin,
        right=left_area_right,
        top=winners_top,
        bottom=winners_bottom,
    )
    if winners_group is not None:
        groups.append(winners_group)

    losers_group = _build_tree_group(
        stage="losers",
        title="Losers Bracket",
        sections=losers_sections,
        left=margin,
        right=left_area_right,
        top=losers_top,
        bottom=losers_bottom,
    )
    if losers_group is not None:
        groups.append(losers_group)

    grand_group = _build_grand_finals_group(
        grand_sections,
        left=left_area_right + 16,
        right=width - margin,
        top=int(height * 0.36),
        bottom=int(height * 0.82),
    )
    if grand_group is not None:
        groups.append(grand_group)

    return BoardLayout(
        title_anchor=(width // 2, 44),
        caption_anchor=(width // 2, 78),
        champion_anchor=(width // 2, height - 28),
        groups=groups,
    )