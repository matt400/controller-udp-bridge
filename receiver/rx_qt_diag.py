"""Receiver: the Diagnostics tab - live network and Bluetooth link numbers with a chart for each.

It replaces the pad drawing and the profile editor while the side menu's Diagnostics icon is on (rx_qt: main_stack). Two kinds of
card: the link to the sender (round trip, jitter, packet loss, packets per second) and one card per connected pad (the pad's
report rate, Bluetooth signal and link quality). Every tile shows the current value in the colour of its level, the minimum /
average / maximum of the last minute and a chart of that minute (rx_diag keeps the history, also while the tab is closed).

While the tab is visible it keeps the sender's Bluetooth reporting alive (the same keep-alive as the Bluetooth panel), because the
pads' RSSI and link quality are read by the sender only for a window that is interested.
"""
from __future__ import annotations

import time

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QImage, QLinearGradient, QPainter, QPainterPath, QPaintEvent, QPen, QPixmap
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QScrollArea, QSizePolicy, QVBoxLayout, QWidget

import rx_bt as BT
import rx_diag
import rx_qt_padart as art
import rx_state as S
from rx_i18n import _
from rx_qt_style import ACCENT_HI, BORDER, DIM, FG, LEVEL, MUTED, TRACK, px, set_prop
from rx_qt_pad import drawing_kind
from rx_qt_widgets import label

CHART_H = 90            # chart height [px at scale 1]
PILL_H = 20             # a statistics pill [px at scale 1]
INFO_W = 320            # the pills in a pad card's header keep to the right [px at scale 1]
LINE_W = 1.8
FILL_ALPHA = 70
AVG_ALPHA = 150
BAND_ALPHA = 20         # the tint past a warning threshold
GRADE_TEXT = {"great": "Doskonałe", "ok": "Dobre", "warn": "Przeciętne", "bad": "Słabe"}
GRADE_LEVEL = {"great": "ok", "ok": "ok", "warn": "warn", "bad": "bad"}
SECONDS_PER_MIN, MINUTES_PER_HOUR, HOURS_PER_DAY = 60, 60, 24
DECIMALS_BELOW = 10     # values under this show one decimal place


def age_text(seconds: float) -> str:
    """How long ago, compactly: "12 s", "5 min", "1 h 12 min", "2 d 3 h" (units are the same in every language)."""
    s = int(seconds)
    if s < SECONDS_PER_MIN:
        return f"{s} s"
    m = s // SECONDS_PER_MIN
    if m < MINUTES_PER_HOUR:
        return f"{m} min"
    h, m = divmod(m, MINUTES_PER_HOUR)
    if h < HOURS_PER_DAY:
        return f"{h} h {m} min" if m else f"{h} h"
    d, h = divmod(h, HOURS_PER_DAY)
    return f"{d} d {h} h" if h else f"{d} d"


def number(v: float | None, unit: str = "", digits: int | None = None) -> str:
    """A value for a tile: "—" when missing, otherwise with 1 decimal below 10 and none above (or `digits` decimals)."""
    if v is None:
        return "—"
    d = digits if digits is not None else (1 if abs(v) < DECIMALS_BELOW else 0)
    return f"{v:.{d}f}".replace("-", "−") + (f" {unit}" if unit else "")


def chart_range(real: list[float], floor_span: float, zero_based: bool, fixed: tuple[float, float] | None) -> tuple[float, float]:
    """The vertical range for the data: `fixed`, or the data's own range widened to at least `floor_span`."""
    if fixed is not None:
        return fixed
    lo, hi = (0.0 if zero_based else min(real)), max(real)
    if hi - lo < floor_span:
        if zero_based:
            hi = lo + floor_span
        else:
            mid = (hi + lo) / 2
            lo, hi = mid - floor_span / 2, mid + floor_span / 2
    return lo, hi


def _runs(values: list[float | None], area: QRectF, lo: float, hi: float) -> list[list[QPointF]]:
    """The points of the line, split into runs at the gaps; the newest sample sits at the right edge."""
    span = (hi - lo) or 1.0
    step = area.width() / (rx_diag.HISTORY - 1)
    first = rx_diag.HISTORY - len(values)
    runs: list[list[QPointF]] = [[]]
    for i, v in enumerate(values):
        if v is None:
            if runs[-1]:
                runs.append([])
            continue
        y = area.bottom() - (min(max(v, lo), hi) - lo) / span * area.height()
        runs[-1].append(QPointF(area.left() + (first + i) * step, y))
    return [r for r in runs if r]


def _draw_runs(p: QPainter, runs: list[list[QPointF]], area: QRectF, color: QColor) -> None:
    """Each run as a line over a fill that fades to the bottom; a single sample is a dot."""
    grad = QLinearGradient(0, area.top(), 0, area.bottom())
    fill = QColor(color)
    fill.setAlpha(FILL_ALPHA)
    grad.setColorAt(0, fill)
    fill.setAlpha(0)
    grad.setColorAt(1, fill)
    for run in runs:
        path = QPainterPath(run[0])
        for pt in run[1:]:
            path.lineTo(pt)
        shape = QPainterPath(path)
        shape.lineTo(QPointF(run[-1].x(), area.bottom()))
        shape.lineTo(QPointF(run[0].x(), area.bottom()))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(grad)
        p.drawPath(shape)
        p.setPen(QPen(color, px(LINE_W), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)


def paint_chart(p: QPainter, rect: QRectF, values: list[float | None], color: QColor, floor_span: float, zero_based: bool = True,
                fixed: tuple[float, float] | None = None, font_px: int = 10, norm: rx_diag.Norm | None = None,
                unit: str = "") -> None:
    """The chart of one series inside `rect`: a rounded background, guide lines, a dashed average, the line with its fill, the newest point.

    With ``norm`` the part of the scale past its warning threshold is tinted and the threshold is a dotted amber line, so a
    glance says whether the line is in the good zone. The top of the scale (with ``unit``) is printed at the top left;
    "−60 s" / "−30 s" / "teraz" under the line mark the time axis. Used by the PC layout's tiles (Chart) and the Console
    layout's chart rows.
    """
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(TRACK))
    p.drawRoundedRect(rect, px(8), px(8))
    real = [v for v in values if v is not None]
    if not real:
        p.setPen(QColor(DIM))
        p.drawText(rect, Qt.AlignmentFlag.AlignCenter, "—")
        return
    f = p.font()
    f.setPixelSize(px(font_px))
    p.setFont(f)
    label_h = px(font_px + 4)
    # a band of its own above and below the plot: the scale's top value and the time axis never sit on the line or the border
    area = rect.adjusted(px(8), px(8) + label_h, -px(8), -px(8) - label_h)
    lo, hi = chart_range(real, floor_span, zero_based, fixed)
    p.setPen(QPen(QColor(MUTED), 1, Qt.PenStyle.DotLine))
    for frac in (1 / 3, 2 / 3):
        y = area.top() + area.height() * frac
        p.drawLine(QPointF(area.left(), y), QPointF(area.right(), y))
    span = (hi - lo) or 1.0
    if norm is not None:
        _norm_band(p, area, norm, lo, hi)
    avg_y = area.bottom() - (sum(real) / len(real) - lo) / span * area.height()
    avg_color = QColor(DIM)
    avg_color.setAlpha(AVG_ALPHA)
    p.setPen(QPen(avg_color, 1, Qt.PenStyle.DashLine))
    p.drawLine(QPointF(area.left(), avg_y), QPointF(area.right(), avg_y))
    runs = _runs(values, area, lo, hi)
    _draw_runs(p, runs, area, color)
    if values[-1] is not None:
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(color)
        p.drawEllipse(runs[-1][-1], px(3), px(3))
    p.setPen(QColor(DIM))
    digits = 0 if hi >= DECIMALS_BELOW else 1
    left = Qt.AlignmentFlag.AlignLeft
    p.drawText(QRectF(area.left(), rect.top() + px(4), area.width(), label_h), left, number(hi, unit, digits=digits))
    base = QRectF(area.left(), area.bottom() + px(4), area.width(), label_h)
    window = rx_diag.HISTORY * rx_diag.SAMPLE_S
    p.drawText(base, left, f"−{window:.0f} s")
    p.drawText(base, Qt.AlignmentFlag.AlignHCenter, f"−{window / 2:.0f} s")
    p.drawText(base, Qt.AlignmentFlag.AlignRight, _("teraz"))


def _norm_band(p: QPainter, area: QRectF, norm: rx_diag.Norm, lo: float, hi: float) -> None:
    """Tint the scale past the warning threshold (above it for delays, below it for signal / quality), dotted line at the threshold."""
    span = (hi - lo) or 1.0
    if not lo < norm.warn < hi:
        if (norm.warn <= lo) == norm.higher_is_worse:      # the whole visible scale is past the threshold
            tint = QColor(LEVEL["warn"])
            tint.setAlpha(BAND_ALPHA)
            p.fillRect(area, tint)
        return
    y = area.bottom() - (norm.warn - lo) / span * area.height()
    bad = QRectF(area.left(), area.top(), area.width(), y - area.top()) if norm.higher_is_worse else \
        QRectF(area.left(), y, area.width(), area.bottom() - y)
    tint = QColor(LEVEL["warn"])
    tint.setAlpha(BAND_ALPHA)
    p.fillRect(bad, tint)
    line = QColor(LEVEL["warn"])
    line.setAlpha(150)
    p.setPen(QPen(line, 1, Qt.PenStyle.DotLine))
    p.drawLine(QPointF(area.left(), y), QPointF(area.right(), y))


def stats_text(series: rx_diag.Series, digits: int | None = None) -> str:
    """"min · avg · p95 · max" of the last minute, "" when the series has no samples."""
    st, p95 = series.stats(), series.p95()
    if st is None:
        return ""
    return _("min {lo} · śr {avg} · p95 {p95} · max {hi}").format(
        lo=number(st[0], digits=digits), avg=number(st[1], digits=digits), p95=number(p95, digits=digits), hi=number(st[2], digits=digits))


def stats_pairs(series: rx_diag.Series, digits: int | None = None) -> list[tuple[str, str]]:
    """The same statistics as (name, value) pairs for the pills; empty without samples."""
    st, p95 = series.stats(), series.p95()
    if st is None:
        return []
    return [(_("min"), number(st[0], digits=digits)), (_("śr"), number(st[1], digits=digits)),
            ("p95", number(p95, digits=digits)), (_("max"), number(st[2], digits=digits))]


class Pills(QWidget):
    """A row of small (name, value) pills - the name dim, the value bright; repaints only when the pairs change."""

    def __init__(self, right: bool = False) -> None:
        """No pills yet; ``right`` lines them up against the right edge (a card header)."""
        super().__init__()
        self.right = right
        self.pairs: list[tuple[str, str]] = []
        self.note = ""                  # an extra tooltip line, e.g. the time window of the counters
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(px(PILL_H))

    def set_pairs(self, pairs: list[tuple[str, str]]) -> None:
        """New content."""
        if pairs != self.pairs:
            self.pairs = pairs
            self.setToolTip("  ·  ".join(f"{k} {v}" for k, v in pairs) + (f"\n{self.note}" if self.note else ""))
            self.update()

    def rescale(self) -> None:
        """The height for the current scale."""
        self.setFixedHeight(px(PILL_H))

    def paintEvent(self, _e: QPaintEvent) -> None:
        """The pills left to right; the ones that do not fit are left out (the tooltip has them all)."""
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.TextAntialiasing)
        f = QFont(self.font())
        f.setPixelSize(px(11))               # a size up and the last pill of a narrow tile would be left out
        bold = QFont(f)
        bold.setBold(True)
        fm, bm = QFontMetricsF(f), QFontMetricsF(bold)
        widths = [fm.horizontalAdvance(k) + px(4) + bm.horizontalAdvance(v) + px(12) for k, v in self.pairs]
        total = sum(widths) + px(4) * max(0, len(widths) - 1)
        x, h = (max(0.0, self.width() - total) if self.right else 0.0), float(self.height())
        for (key, val), w in zip(self.pairs, widths, strict=True):
            if x + w > self.width():
                break
            box = QRectF(x, 0.5, w, h - 1)
            p.setPen(QPen(QColor(BORDER), 1))
            p.setBrush(QColor(TRACK))
            p.drawRoundedRect(box, box.height() / 2, box.height() / 2)
            p.setFont(f)
            p.setPen(QColor(DIM))
            kw = fm.horizontalAdvance(key)
            p.drawText(QRectF(x + px(6), 0, kw + 1, h), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, key)
            p.setFont(bold)
            p.setPen(QColor(FG))
            p.drawText(QRectF(x + px(6) + kw + px(4), 0, w, h), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, val)
            x += w + px(4)
        p.end()


class Chart(QWidget):
    """The last minute of one series as a line with a soft fill; gaps (None) break the line, the newest value is at the right edge.

    The vertical scale follows the data, but never zooms in below `floor_span` (a flat 0.3 ms line must not look like a storm);
    `zero_based` pins the bottom to 0 (rates, delays), otherwise the range hugs the data (RSSI).
    """

    def __init__(self, series: rx_diag.Series, floor_span: float, zero_based: bool = True,
                 fixed: tuple[float, float] | None = None, norm: rx_diag.Norm | None = None, unit: str = "") -> None:
        """`fixed` = a constant (min, max) range, e.g. 0-100 % for a quality; `norm` tints the scale past its warning threshold."""
        super().__init__()
        self.series, self.floor_span, self.zero_based, self.fixed = series, floor_span, zero_based, fixed
        self.norm, self.unit = norm, unit
        self.color = QColor(ACCENT_HI)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(px(CHART_H))

    def set_level(self, level: str) -> None:
        """The line colour: the level's colour, the accent when there is no judgement."""
        c = QColor(LEVEL.get(level, ACCENT_HI))
        if c != self.color:
            self.color = c
            self.update()

    def rescale(self) -> None:
        """The height for the current scale."""
        self.setFixedHeight(px(CHART_H))

    def paintEvent(self, _e: QPaintEvent) -> None:
        """Draw the chart over the whole widget."""
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        paint_chart(p, QRectF(self.rect()), list(self.series.values), self.color, self.floor_span, self.zero_based, self.fixed,
                    norm=self.norm, unit=self.unit)


class Tile(QFrame):
    """One metric: a title, the current value (coloured by its level) with a one-word verdict, statistics pills and the chart."""

    def __init__(self, title: str, series: rx_diag.Series, unit: str, floor_span: float, tip: str, zero_based: bool = True,
                 fixed: tuple[float, float] | None = None, digits: int | None = None, norm: rx_diag.Norm | None = None) -> None:
        """`unit` is appended to the numbers; `tip` explains the metric (tooltip of the whole tile); `norm` grades the value."""
        super().__init__()
        self.setObjectName("tile")
        self.unit, self.digits, self.series, self.norm = unit, digits, series, norm
        lay = QVBoxLayout(self)
        lay.setContentsMargins(px(12), px(10), px(12), px(12))
        lay.setSpacing(px(6))
        self.title = label(title, "h2")
        self.dot = label("●", "dot")                      # the level as a shape too, so the colour of the number is not the only sign
        head = QHBoxLayout()
        head.setSpacing(px(6))
        head.addWidget(self.dot)
        head.addWidget(self.title, 1)
        self.value = label("—", "metric")
        self.grade = label("", "grade")
        self.grade.setVisible(False)
        vrow = QHBoxLayout()
        vrow.setSpacing(px(10))
        vrow.addWidget(self.value)
        vrow.addWidget(self.grade, 0, Qt.AlignmentFlag.AlignVCenter)
        vrow.addStretch(1)
        self.sub = Pills()
        self.chart = Chart(series, floor_span, zero_based, fixed, norm, unit)
        lay.addLayout(head)
        lay.addLayout(vrow)
        lay.addWidget(self.sub)
        lay.addWidget(self.chart)
        self.setToolTip(tip)
        self._sig: tuple[str, str, str, tuple[tuple[str, str], ...]] | None = None    # what is on screen

    def show_value(self, value: float | None, extra: list[tuple[str, str]] | None = None) -> None:
        """The current value, its level and verdict (from the norm), and the statistics pills (`extra` replaces them)."""
        text = _("b/d") if value is None else number(value, self.unit, self.digits)
        self.value.setToolTip(_("Brak bieżącego odczytu.") if value is None else "")
        grade = self.norm.grade(value) if self.norm is not None else ""
        level = GRADE_LEVEL.get(grade, "")
        pairs = tuple(extra if extra is not None else stats_pairs(self.series, self.digits))
        if (text, level, grade, pairs) != self._sig:       # the labels are touched only when something changed
            self._sig = (text, level, grade, pairs)
            self.value.setText(text)
            set_prop(self.value, "level", level)
            set_prop(self.dot, "level", level)
            self.grade.setText(_(GRADE_TEXT[grade]) if grade else "")
            self.grade.setVisible(bool(grade))
            set_prop(self.grade, "level", level)
            self.sub.set_pairs(list(pairs))
        self.chart.set_level(level)
        self.chart.update()

    def rescale(self) -> None:
        """Fixed sizes for the current scale."""
        self.chart.rescale()
        self.sub.rescale()


def _card(title_text: str) -> tuple[QFrame, QVBoxLayout, QHBoxLayout]:
    """A rounded card with a header row (the title on the left; the caller adds a status on the right) and a body layout."""
    box = QFrame()
    box.setObjectName("group")
    lay = QVBoxLayout(box)
    lay.setContentsMargins(px(14), px(12), px(14), px(14))
    lay.setSpacing(px(10))
    head = QHBoxLayout()
    head.setSpacing(px(8))
    if title_text:
        head.addWidget(label(title_text, "h2"))
    head.addStretch(1)
    lay.addLayout(head)
    return box, lay, head


def _row(tiles: list[Tile]) -> QHBoxLayout:
    """The tiles of a card side by side, equally wide."""
    row = QHBoxLayout()
    row.setSpacing(px(10))
    for t in tiles:
        row.addWidget(t, 1)
    return row


class PadCard(QFrame):
    """The Bluetooth link of one pad: report rate, signal (RSSI), link quality; the header shows the pad and its connection."""

    def __init__(self, slot: int) -> None:
        """Build the card of pad `slot`; it is shown only while that pad is connected."""
        super().__init__()
        self.slot = slot
        box, lay, head = _card("")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(box)
        self.picture = QLabel()
        self.name = label("", "name")
        self.mac = label("", "small")
        names = QVBoxLayout()
        names.setSpacing(0)
        names.addWidget(self.name)
        names.addWidget(self.mac)
        head.insertWidget(0, self.picture)
        head.insertLayout(1, names)
        self.info = Pills(right=True)
        self.info.setFixedWidth(px(INFO_W))
        head.addWidget(self.info)
        self._kind = ""
        d = rx_diag.pads[slot]
        self.hz = Tile(_("Raport pada (Bluetooth)"), d.hz, "Hz", 50.0,
                       _("Ile raportów na sekundę nadajnik dostaje od pada przez Bluetooth. "
                         "Spadki oznaczają, że radio gubi albo opóźnia pakiety."), digits=0)
        self.rssi = Tile(_("Sygnał Bluetooth (RSSI)"), d.rssi, "dBm", 6.0,
                         _("Moc sygnału pada odczytana przez kontroler Bluetooth nadajnika, w dBm: im bliżej zera, tym lepiej "
                           "(powyżej -65 dobrze, poniżej -80 słabo). Brak danych: starszy nadajnik albo kontroler nie podaje odczytu."),
                         zero_based=False, digits=0, norm=rx_diag.RSSI)
        self.quality = Tile(_("Jakość łącza Bluetooth"), d.quality, "%", 100.0,
                            _("Jakość łącza według kontrolera Bluetooth nadajnika (0-100 %). "
                              "Wiele kontrolerów jej nie liczy - wtedy widać kreskę."),
                            fixed=(0.0, 100.0), digits=0, norm=rx_diag.QUALITY)
        lay.addLayout(_row([self.hz, self.rssi, self.quality]))
        self.tiles = (self.hz, self.rssi, self.quality)

    def _header(self) -> None:
        """The pad's picture, "Pad 1 · DualSense" and its MAC (the picture is rendered again only when the kind changes)."""
        kind = drawing_kind(self.slot)
        if kind != self._kind:
            self._kind = kind
            w, h = px(46), px(32)
            img: QImage = art.static_layer(kind, w * 2, h * 2)
            pm = QPixmap.fromImage(img)
            pm.setDevicePixelRatio(2)
            self.picture.setPixmap(pm)
            self.name.setText(_("Pad {n}").format(n=self.slot + 1) + "  ·  " + art.MODELS[kind].title)
        pid = S.pad_id[self.slot] if S.pad_id and self.slot < len(S.pad_id) else ""
        self.mac.setText(pid.upper() if pid else "")
        self.mac.setVisible(bool(pid))

    def refresh(self, now: float) -> None:
        """Update the header and the numbers from rx_diag."""
        i = self.slot
        d = rx_diag.pads[i]
        self._header()
        since = S.connected_at[i]
        pairs = [(_("połączony"), age_text(now - since))] if since is not None else []
        if d.connects > 1:
            pairs.append((_("ponownie"), str(d.connects - 1)))
        self.info.set_pairs(pairs)
        self.hz.show_value(d.hz.last())
        self.rssi.show_value(d.rssi.last())
        self.quality.show_value(d.quality.last())

    def rescale(self) -> None:
        """Sizes for the current scale."""
        self.info.rescale()
        self.info.setFixedWidth(px(INFO_W))
        self._kind = ""                         # the picture again at the new size
        for t in self.tiles:
            t.rescale()


class DiagPage(QScrollArea):
    """The whole tab: the link card on top, a card per connected pad below, scrolling when the window is low."""

    def __init__(self) -> None:
        """Build the cards; they are filled by refresh()."""
        super().__init__()
        self.setObjectName("diag")
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        body = QWidget()
        self.setWidget(body)
        lay = QVBoxLayout(body)
        lay.setContentsMargins(0, 0, px(4), 0)
        lay.setSpacing(px(14))
        self.lay = lay
        n = rx_diag.net
        net_box, net_lay, head = _card(_("SIEĆ  ·  NADAJNIK ↔ RECEIVER"))
        self.status = label("", "dim")
        head.addWidget(self.status)
        self.rtt = Tile(_("Opóźnienie sieci (RTT)"), n.rtt, "ms", 4.0,
                        _("Czas obiegu pinga: receiver → nadajnik → receiver (mediana z ostatnich pomiarów nadajnika). "
                          "Na kablu zwykle poniżej 2 ms."), norm=rx_diag.RTT)
        self.jitter = Tile(_("Jitter"), n.jitter, "ms", 2.0,
                           _("Jak bardzo odstępy między pingami nadajnika różnią się po drodze (RFC 3550). "
                             "Skoki jittera to opóźnienia, które czujesz jako szarpnięcia."), norm=rx_diag.JITTER)
        self.loss = Tile(_("Utrata pakietów"), n.loss, "%", 1.0,
                         _("Odsetek pakietów nadajnika, których zabrakło w ostatniej sekundzie (luki w numeracji); wykres "
                           "pokazuje ostatnie 60 s. Liczniki utracone / spóźnione / zdublowane to sumy od uruchomienia receivera. "
                           "Spóźnione i zdublowane pakiety nie wliczają się do strat."), digits=1,
                         norm=rx_diag.LOSS)
        self.loss.sub.note = _("Liczniki od uruchomienia receivera.")
        self.pps = Tile(_("Pakiety stanu na sekundę"), n.pps, "/s", 100.0,
                        _("Ile pakietów stanu padów dociera na sekundę (wszystkie pady razem)."), digits=0)
        net_lay.addLayout(_row([self.rtt, self.jitter, self.loss, self.pps]))
        lay.addWidget(net_box)
        self.pad_cards = [PadCard(i) for i in range(len(rx_diag.pads))]
        for c in self.pad_cards:
            lay.addWidget(c)
        self.empty = label(_("Brak podłączonych padów"), "dim")
        lay.addWidget(self.empty)
        lay.addStretch(1)
        self._keepalive = 0.0

    def set_details(self, details: QWidget) -> None:
        """Put the selected pad's details (the window's stack of pad cards) at the top of the tab, under a heading of its own."""
        self.lay.insertWidget(0, label(_("WYBRANY PAD  ·  SZCZEGÓŁY"), "h2"))
        self.lay.insertWidget(1, details)

    def refresh(self, now: float | None = None) -> None:
        """Update every card from rx_diag; keep the sender's Bluetooth reporting alive while the tab is on screen."""
        now = time.monotonic() if now is None else now
        if self.isVisible() and BT.supported(now) and now - self._keepalive >= BT.KEEPALIVE_S:
            self._keepalive = now
            BT.keepalive()
        online = S.sender_online(now)
        n = rx_diag.net
        src = S.peer[0] if S.peer else ""
        online_text = _("●  Nadajnik online") + (f"  ·  {src}" if src else "")
        self.status.setText(online_text if online else _("●  Nadajnik offline"))
        set_prop(self.status, "level", "ok" if online else "bad")
        self.rtt.show_value(n.rtt.last())
        self.jitter.show_value(n.jitter.last())
        self.loss.show_value(n.loss.last(), [(_("utracone"), str(n.lost)), (_("spóźnione"), str(n.late)), (_("zdublowane"), str(n.dup))])
        self.pps.show_value(n.pps.last())
        shown = 0
        for c in self.pad_cards:
            on = bool(S.alive[c.slot])
            c.setVisible(on)
            if on:
                shown += 1
                c.refresh(now)
        self.empty.setVisible(not shown)

    def rescale(self) -> None:
        """Sizes for the current scale (TV mode)."""
        for c in self.pad_cards:
            c.rescale()
        for t in (self.rtt, self.jitter, self.loss, self.pps):
            t.rescale()

