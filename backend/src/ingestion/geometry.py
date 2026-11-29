"""Axis-aligned boxes in PDF points, using pdfplumber's top-left origin
(x grows to the right, `top`/`bottom` grow downwards)."""

from __future__ import annotations

import math
from dataclasses import dataclass

Point = tuple[float, float]


@dataclass(frozen=True, slots=True)
class BBox:
    x0: float
    top: float
    x1: float
    bottom: float

    @classmethod
    def of(cls, obj: dict) -> BBox:
        """Build from any pdfplumber object (char, word, image, rect, line)."""
        return cls(obj["x0"], obj["top"], obj["x1"], obj["bottom"])

    @classmethod
    def around(cls, points: list[Point]) -> BBox:
        xs, ys = zip(*points, strict=True)
        return cls(min(xs), min(ys), max(xs), max(ys))

    @property
    def width(self) -> float:
        return self.x1 - self.x0

    @property
    def height(self) -> float:
        return self.bottom - self.top

    @property
    def area(self) -> float:
        return max(self.width, 0) * max(self.height, 0)

    @property
    def center(self) -> Point:
        return ((self.x0 + self.x1) / 2, (self.top + self.bottom) / 2)

    def pad(self, d: float) -> BBox:
        return BBox(self.x0 - d, self.top - d, self.x1 + d, self.bottom + d)

    def union(self, other: BBox) -> BBox:
        return BBox(
            min(self.x0, other.x0),
            min(self.top, other.top),
            max(self.x1, other.x1),
            max(self.bottom, other.bottom),
        )

    def contains_point(self, p: Point) -> bool:
        x, y = p
        return self.x0 <= x <= self.x1 and self.top <= y <= self.bottom

    def contains(self, other: BBox) -> bool:
        return (
            self.x0 <= other.x0
            and self.top <= other.top
            and other.x1 <= self.x1
            and other.bottom <= self.bottom
        )

    def intersects(self, other: BBox) -> bool:
        return (
            self.x0 < other.x1
            and other.x0 < self.x1
            and self.top < other.bottom
            and other.top < self.bottom
        )

    def x_overlap(self, other: BBox) -> float:
        """Width of the horizontal overlap (negative = horizontal gap)."""
        return min(self.x1, other.x1) - max(self.x0, other.x0)

    def distance_to_point(self, p: Point) -> float:
        """0 if the point is inside, otherwise the Euclidean distance to the box."""
        x, y = p
        dx = max(self.x0 - x, 0, x - self.x1)
        dy = max(self.top - y, 0, y - self.bottom)
        return math.hypot(dx, dy)

    def distance_to_box(self, other: BBox) -> float:
        """0 if the boxes touch or overlap, otherwise the gap between them."""
        dx = max(other.x0 - self.x1, 0, self.x0 - other.x1)
        dy = max(other.top - self.bottom, 0, self.top - other.bottom)
        return math.hypot(dx, dy)

    def to_dict(self) -> dict[str, float]:
        return {k: round(getattr(self, k), 2) for k in ("x0", "top", "x1", "bottom")}


def union_all(boxes: list[BBox]) -> BBox:
    out = boxes[0]
    for b in boxes[1:]:
        out = out.union(b)
    return out
