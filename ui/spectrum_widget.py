"""Custom QPainter widget visualizing 10-band audio spectrum energy and EQ gain curve."""

from __future__ import annotations

from typing import Sequence

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
)
from PySide6.QtWidgets import QWidget

from core.constants import (
    COLOR_ACCENT_BLUE,
    COLOR_ACCENT_CYAN,
    COLOR_ACCENT_TEAL,
    COLOR_BORDER,
    COLOR_CARD_ALT,
    COLOR_TEXT_MUTED,
    COLOR_WARNING,
    FREQ_LABELS,
    GAIN_MAX_DB,
    GAIN_MIN_DB,
    NUM_BANDS,
    SPECTRUM_DISPLAY_MAX_DB,
    SPECTRUM_DISPLAY_MIN_DB,
)


class SpectrumWidget(QWidget):
    """Renders 10 real-time spectrum bars overlaid with the smooth 10-band EQ curve (dB)."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumHeight(210)
        self.setMaximumHeight(320)

        self._bar_levels: list[float] = [0.0] * NUM_BANDS
        self._peak_levels: list[float] = [0.0] * NUM_BANDS
        self._eq_gains: list[float] = [0.0] * NUM_BANDS
        self._rms_dbfs: float = -100.0
        self._is_silent: bool = True

    def update_data(
        self,
        band_dbfs: Sequence[float] | None,
        eq_gains: Sequence[float],
        rms_dbfs: float | None = None,
        is_silent: bool | None = None,
    ) -> None:
        """Update displayed spectrum levels and EQ curve overlay, then repaint."""
        if band_dbfs is not None and len(band_dbfs) == NUM_BANDS:
            span = SPECTRUM_DISPLAY_MAX_DB - SPECTRUM_DISPLAY_MIN_DB
            for idx, db in enumerate(band_dbfs):
                norm = max(0.0, min(1.0, (float(db) - SPECTRUM_DISPLAY_MIN_DB) / span))
                # Gentle rise/decay smoothing for fluid visuals without heavy timers.
                if norm >= self._bar_levels[idx]:
                    self._bar_levels[idx] = 0.58 * norm + 0.42 * self._bar_levels[idx]
                else:
                    self._bar_levels[idx] = max(norm, self._bar_levels[idx] * 0.84)

                if self._bar_levels[idx] >= self._peak_levels[idx]:
                    self._peak_levels[idx] = self._bar_levels[idx]
                else:
                    self._peak_levels[idx] = max(self._bar_levels[idx], self._peak_levels[idx] - 0.018)

        if len(eq_gains) == NUM_BANDS:
            self._eq_gains = [float(g) for g in eq_gains]

        if rms_dbfs is not None:
            self._rms_dbfs = float(rms_dbfs)
        if is_silent is not None:
            self._is_silent = bool(is_silent)

        self.update()

    def set_eq_gains(self, eq_gains: Sequence[float]) -> None:
        """Update only the EQ curve overlay (e.g., during manual slider drag)."""
        if len(eq_gains) == NUM_BANDS:
            self._eq_gains = [float(g) for g in eq_gains]
            self.update()

    @staticmethod
    def _build_smooth_path(points: list[QPointF]) -> QPainterPath:
        """Build a smooth Catmull-Rom-inspired cubic Bezier curve through band centers."""
        path = QPainterPath()
        if not points:
            return path
        path.moveTo(points[0])
        if len(points) == 1:
            return path
        for i in range(len(points) - 1):
            p0 = points[max(0, i - 1)]
            p1 = points[i]
            p2 = points[i + 1]
            p3 = points[min(len(points) - 1, i + 2)]
            c1 = QPointF(p1.x() + (p2.x() - p0.x()) / 6.0, p1.y() + (p2.y() - p0.y()) / 6.0)
            c2 = QPointF(p2.x() - (p3.x() - p1.x()) / 6.0, p2.y() - (p3.y() - p1.y()) / 6.0)
            path.cubicTo(c1, c2, p2)
        return path

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        rect = QRectF(self.rect()).adjusted(1.0, 1.0, -1.0, -1.0)
        bg_path = QPainterPath()
        bg_path.addRoundedRect(rect, 12.0, 12.0)
        painter.fillPath(bg_path, QColor(COLOR_CARD_ALT))
        painter.setPen(QPen(QColor(COLOR_BORDER), 1.0))
        painter.drawPath(bg_path)

        left_pad = 44.0
        right_pad = 18.0
        top_pad = 26.0
        bottom_pad = 28.0
        plot = QRectF(
            rect.left() + left_pad,
            rect.top() + top_pad,
            max(10.0, rect.width() - left_pad - right_pad),
            max(10.0, rect.height() - top_pad - bottom_pad),
        )

        # Horizontal dB grid lines for the EQ curve (+12 .. -12 dB)
        axis_font = QFont("Segoe UI", 8)
        painter.setFont(axis_font)
        for db in (12, 6, 0, -6, -12):
            ratio = (GAIN_MAX_DB - db) / (GAIN_MAX_DB - GAIN_MIN_DB)
            y = plot.top() + ratio * plot.height()
            if db == 0:
                pen = QPen(QColor("#3E4654"), 1.2, Qt.PenStyle.DashLine)
            else:
                pen = QPen(QColor("#232830"), 1.0, Qt.PenStyle.SolidLine)
            painter.setPen(pen)
            painter.drawLine(QPointF(plot.left(), y), QPointF(plot.right(), y))

            painter.setPen(QColor(COLOR_TEXT_MUTED))
            label = f"+{db}" if db > 0 else f"{db}"
            painter.drawText(
                QRectF(rect.left() + 4.0, y - 8.0, left_pad - 10.0, 16.0),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                label,
            )

        slot_w = plot.width() / NUM_BANDS
        bar_w = max(8.0, min(38.0, slot_w * 0.56))
        centers_x: list[float] = []

        # 10 real-time spectrum bars with peak caps
        for idx in range(NUM_BANDS):
            cx = plot.left() + slot_w * (idx + 0.5)
            centers_x.append(cx)

            level = self._bar_levels[idx]
            if level > 0.004:
                bar_h = level * plot.height()
                bar_rect = QRectF(cx - bar_w / 2.0, plot.bottom() - bar_h, bar_w, bar_h)
                bar_grad = QLinearGradient(bar_rect.left(), bar_rect.bottom(), bar_rect.left(), bar_rect.top())
                c_bot = QColor(COLOR_ACCENT_BLUE)
                c_bot.setAlpha(70)
                c_mid = QColor(COLOR_ACCENT_CYAN)
                c_mid.setAlpha(145)
                c_top = QColor(COLOR_ACCENT_TEAL)
                c_top.setAlpha(205)
                bar_grad.setColorAt(0.0, c_bot)
                bar_grad.setColorAt(0.55, c_mid)
                bar_grad.setColorAt(1.0, c_top)

                bar_path = QPainterPath()
                bar_path.addRoundedRect(bar_rect, 4.0, 4.0)
                painter.fillPath(bar_path, bar_grad)

            peak = self._peak_levels[idx]
            if peak > 0.01:
                py = plot.bottom() - peak * plot.height()
                peak_color = QColor("#67E8F9")
                peak_color.setAlpha(190)
                painter.setPen(QPen(peak_color, 2.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                painter.drawLine(QPointF(cx - bar_w * 0.46, py), QPointF(cx + bar_w * 0.46, py))

            # Frequency label below plot
            painter.setPen(QColor(COLOR_TEXT_MUTED))
            painter.drawText(
                QRectF(cx - slot_w / 2.0, plot.bottom() + 6.0, slot_w, 16.0),
                Qt.AlignmentFlag.AlignCenter,
                FREQ_LABELS[idx],
            )

        # EQ gain curve overlay (smooth cubic Bezier + soft fill to 0 dB line)
        zero_y = plot.top() + 0.5 * plot.height()
        curve_points: list[QPointF] = []
        for idx, gain in enumerate(self._eq_gains):
            clamped = max(GAIN_MIN_DB, min(GAIN_MAX_DB, gain))
            ratio = (GAIN_MAX_DB - clamped) / (GAIN_MAX_DB - GAIN_MIN_DB)
            curve_points.append(QPointF(centers_x[idx], plot.top() + ratio * plot.height()))

        curve_path = self._build_smooth_path(curve_points)

        fill_path = QPainterPath(curve_path)
        fill_path.lineTo(QPointF(centers_x[-1], zero_y))
        fill_path.lineTo(QPointF(centers_x[0], zero_y))
        fill_path.closeSubpath()

        fill_grad = QLinearGradient(plot.left(), plot.top(), plot.right(), plot.bottom())
        fill_c1 = QColor(COLOR_ACCENT_BLUE)
        fill_c1.setAlpha(42)
        fill_c2 = QColor(COLOR_ACCENT_TEAL)
        fill_c2.setAlpha(32)
        fill_grad.setColorAt(0.0, fill_c1)
        fill_grad.setColorAt(1.0, fill_c2)
        painter.fillPath(fill_path, fill_grad)

        line_grad = QLinearGradient(plot.left(), plot.top(), plot.right(), plot.top())
        line_grad.setColorAt(0.0, QColor(COLOR_ACCENT_BLUE))
        line_grad.setColorAt(0.5, QColor(COLOR_ACCENT_CYAN))
        line_grad.setColorAt(1.0, QColor(COLOR_ACCENT_TEAL))
        painter.setPen(QPen(line_grad, 2.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(curve_path)

        # Curve control nodes
        for pt in curve_points:
            halo = QColor(COLOR_ACCENT_CYAN)
            halo.setAlpha(90)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(halo)
            painter.drawEllipse(pt, 6.0, 6.0)
            painter.setBrush(QColor("#E2F8FF"))
            painter.drawEllipse(pt, 3.0, 3.0)

        # Header caption + RMS / Silence Gate pill
        caption_font = QFont("Segoe UI", 8)
        caption_font.setBold(True)
        painter.setFont(caption_font)
        painter.setPen(QColor(COLOR_TEXT_MUTED))
        painter.drawText(
            QRectF(plot.left(), rect.top() + 5.0, 260.0, 18.0),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            "SPECTRUM ENERGY vs. EQ CURVE (dB)",
        )

        status_text = (
            f"SILENCE GATE  •  {self._rms_dbfs:.1f} dBFS"
            if self._is_silent
            else f"LIVE  •  RMS {self._rms_dbfs:.1f} dBFS"
        )
        status_color = QColor(COLOR_WARNING) if self._is_silent else QColor(COLOR_ACCENT_TEAL)
        painter.setPen(status_color)
        painter.drawText(
            QRectF(plot.right() - 220.0, rect.top() + 5.0, 220.0, 18.0),
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
            status_text,
        )
