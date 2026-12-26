from __future__ import annotations

import tkinter as tk

from .models import SurveyPoint

MIN_MARGIN, MAX_MARGIN = 28, 48
GRID_STEP = 40
MIN_ZOOM = 0.2
MAX_ZOOM = 500.0
WHEEL_FACTOR = 1.2
HINT = "اسحب بالماوس للتحريك، والعجلة للتكبير، ودبل كليك لإظهار الكل"


class PreviewCanvas(tk.Canvas):
    """Plan view of the points: always fits its own size, drag to move, wheel to zoom, double-click to fit."""

    def __init__(self, master: tk.Misc, colors: dict[str, str]):
        super().__init__(master, bg="#ffffff", highlightthickness=0, cursor="fleur")
        self.colors = colors
        self.points: list[SurveyPoint] = []
        self.zoom = 1.0
        self.center = (0.0, 0.0)
        self._drag_from: tuple[int, int] | None = None
        self.bind("<Configure>", lambda *_: self.redraw())
        self.bind("<ButtonPress-1>", self._start_drag)
        self.bind("<B1-Motion>", self._drag)
        self.bind("<ButtonRelease-1>", self._end_drag)
        self.bind("<Double-Button-1>", lambda *_: self.fit())
        self.bind("<Enter>", lambda *_: self.focus_set())
        self.bind("<MouseWheel>", lambda e: self._zoom_at(e.x, e.y, e.delta > 0))
        self.bind("<Button-4>", lambda e: self._zoom_at(e.x, e.y, True))
        self.bind("<Button-5>", lambda e: self._zoom_at(e.x, e.y, False))

    def show(self, points: list[SurveyPoint]) -> None:
        """Keeps the current view when the points have not changed."""
        if points == self.points:
            self.redraw()
            return
        self.points = list(points)
        self.fit()

    def fit(self) -> None:
        self.zoom = 1.0
        if self.points:
            min_e, max_e, min_n, max_n = self._extent()
            self.center = ((min_e + max_e) / 2, (min_n + max_n) / 2)
        self.redraw()

    def _extent(self) -> tuple[float, float, float, float]:
        eastings = [p.easting for p in self.points]
        northings = [p.northing for p in self.points]
        return min(eastings), max(eastings), min(northings), max(northings)

    def _scale(self) -> float:
        """Pixels per metre."""
        min_e, max_e, min_n, max_n = self._extent()
        margin = min(max(self.winfo_height() / 6, MIN_MARGIN), MAX_MARGIN)
        width = max(self.winfo_width() - 2 * margin, 20)
        height = max(self.winfo_height() - 2 * margin, 20)
        return min(width / max(max_e - min_e, 0.001), height / max(max_n - min_n, 0.001)) * self.zoom

    def to_screen(self, easting: float, northing: float) -> tuple[float, float]:
        scale = self._scale()
        return (
            self.winfo_width() / 2 + (easting - self.center[0]) * scale,
            self.winfo_height() / 2 - (northing - self.center[1]) * scale,
        )

    def _start_drag(self, event: tk.Event) -> None:
        self._drag_from = (event.x, event.y)

    def _drag(self, event: tk.Event) -> None:
        if not self.points or self._drag_from is None:
            return
        scale = self._scale()
        dx, dy = event.x - self._drag_from[0], event.y - self._drag_from[1]
        self.center = (self.center[0] - dx / scale, self.center[1] + dy / scale)
        self._drag_from = (event.x, event.y)
        self.redraw()

    def _end_drag(self, _: tk.Event) -> None:
        self._drag_from = None

    def _zoom_at(self, x: int, y: int, closer: bool) -> None:
        """Zooms while keeping the spot under the pointer in place."""
        if not self.points:
            return
        off_x, off_y = x - self.winfo_width() / 2, self.winfo_height() / 2 - y
        before = self._scale()
        self.zoom = min(max(self.zoom * (WHEEL_FACTOR if closer else 1 / WHEEL_FACTOR), MIN_ZOOM), MAX_ZOOM)
        after = self._scale()
        self.center = (
            self.center[0] + off_x / before - off_x / after,
            self.center[1] + off_y / before - off_y / after,
        )
        self.redraw()

    def redraw(self) -> None:
        self.delete("all")
        width, height = self.winfo_width(), self.winfo_height()
        if not self.points:
            self.create_text(20, 20, anchor="nw", text="No validated points to preview.", fill="#475569", font=("Segoe UI", 11))
            return
        origin_x, origin_y = self.to_screen(self.points[0].easting, self.points[0].northing)
        for x in range(int(origin_x % GRID_STEP), width, GRID_STEP):
            self.create_line(x, 0, x, height, fill=self.colors["grid"])
        for y in range(int(origin_y % GRID_STEP), height, GRID_STEP):
            self.create_line(0, y, width, y, fill=self.colors["grid"])

        screen = [self.to_screen(p.easting, p.northing) for p in self.points]
        if len(screen) >= 3:
            self.create_polygon(screen, fill=self.colors["polygon_fill"], outline=self.colors["polyline"], width=2)
        elif len(screen) == 2:
            self.create_line(screen, fill=self.colors["polyline"], width=2)

        middle_x = sum(x for x, _ in screen) / len(screen)
        middle_y = sum(y for _, y in screen) / len(screen)
        for point, (x, y) in zip(self.points, screen):
            self.create_oval(x - 4, y - 4, x + 4, y + 4, fill=self.colors["point"], outline="#ffffff")
            right, below = x >= middle_x, y >= middle_y
            self.create_text(
                x + (8 if right else -8),
                y + (4 if below else -4),
                anchor=("n" if below else "s") + ("w" if right else "e"),
                text=point.point_name,
                fill=self.colors["label"],
                font=("Segoe UI", 10, "bold"),
            )

        self.create_line(width - 20, 44, width - 20, 22, fill="#222222", width=2, arrow="last")
        self.create_text(width - 20, 12, text="N", fill="#222222", font=("Segoe UI", 9, "bold"))
        if height >= 200:
            self.create_text(width - 8, height - 4, anchor="se", text=HINT, fill="#94a3b8", font=("Segoe UI", 8))
