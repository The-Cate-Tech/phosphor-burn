# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
"""The fill meter: how much of the disc this burn will use. Same thresholds as Phosphor's gauges."""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

from ..core.util import fmt_bytes
from .theme import tokens

AMBER_AT = 0.75
RED_AT = 0.92


def level(frac: float) -> str:
    if frac > 1.0:
        return "over"
    if frac >= RED_AT:
        return "red"
    if frac >= AMBER_AT:
        return "amber"
    return "green"


class CapacityMeter(QWidget):
    def __init__(self, look: str = "modern") -> None:
        super().__init__()
        self.look = look
        self.used = 0
        self.capacity = 0
        self.setMinimumHeight(54)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set_look(self, look: str) -> None:
        self.look = look
        self.update()

    def set_values(self, used: int, capacity: int) -> None:
        self.used, self.capacity = used, capacity
        self.update()

    @property
    def fraction(self) -> float:
        return self.used / self.capacity if self.capacity else 0.0

    def text(self) -> str:
        if not self.capacity:
            return f"{fmt_bytes(self.used)} used, no disc size yet"
        pct = self.fraction * 100
        left = self.capacity - self.used
        tail = f"{fmt_bytes(left)} free" if left >= 0 else f"{fmt_bytes(-left)} OVER"
        return f"{fmt_bytes(self.used)} of {fmt_bytes(self.capacity)}  ·  {pct:.1f}%  ·  {tail}"

    def paintEvent(self, _event) -> None:
        t = tokens(self.look)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        bar = QRectF(0.5, 24.5, w - 1, h - 26)
        p.setPen(QPen(QColor(t["PANEL_EDGE"]), 1))
        p.setBrush(QColor(t["INPUT_BG"]))
        p.drawRoundedRect(bar, 6, 6)
        lv = level(self.fraction)
        color = QColor({"green": t["GREEN"], "amber": t["AMBER"]}.get(lv, t["RED"]))
        fill = min(self.fraction, 1.0)
        if fill > 0:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(color)
            inner = bar.adjusted(2, 2, -2, -2)
            p.drawRoundedRect(QRectF(inner.x(), inner.y(), max(inner.width() * fill, 6), inner.height()), 4, 4)
        p.setPen(QPen(QColor(t["PANEL_BG"]), 1))
        for mark in (AMBER_AT, RED_AT):
            x = bar.x() + bar.width() * mark
            p.drawLine(int(x), int(bar.y() + 3), int(x), int(bar.bottom() - 3))
        f = QFont(self.font())
        f.setPointSizeF(max(f.pointSizeF(), 9))
        p.setFont(f)
        p.setPen(QColor(t["RED"] if lv == "over" else t["LABEL"]))
        p.drawText(QRectF(0, 0, w, 22), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, self.text())
