"""Shared presentation helpers for the focus ledger.

Palette and styles, formatting, Rich text utilities, hero numerals, data
adapters used by pages, shared error/frame helpers, and the Page base widget.
No page layout lives here; all data comes from fstat_data via App state.
"""

from __future__ import annotations

from datetime import date

from rich.text import Text
from textual import events
from textual.widget import Widget

# ---------------------------------------------------------------- palette ---
from .fstat_theme import (
    BG as BG,
    BLUE as BLUE,
    DIM as DIM,
    DIM_ORANGE as DIM_ORANGE,
    FG as FG,
    GREEN as GREEN,
    HAIR as HAIR,
    KEY as KEY,
    MUTED as MUTED,
    ORANGE as ORANGE,
)

S_FG = FG
S_MUTED = MUTED
S_DIM = DIM
S_LABEL = MUTED
S_VAL = f"bold {FG}"
S_GREEN = f"bold {GREEN}"
S_BLUE = f"bold {BLUE}"
S_ORANGE = f"bold {ORANGE}"
S_KEY = f"bold {KEY}"
S_LIVE = f"bold {BLUE}"
S_HEAD = f"bold {MUTED}"

WD = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
MO = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
VBLOCKS = " ▁▂▃▄▅▆▇█"

# ---------------------------------------------------------------- format ---
def fmt_duration(seconds: int) -> str:
    """3h 00m / 45m / 0m / <1m (only when a positive sub-minute value)."""
    sec = max(0, int(seconds or 0))
    if sec <= 0:
        return "0m"
    mins = sec // 60
    if mins <= 0:
        return "<1m"
    h, m = divmod(mins, 60)
    if h > 0:
        return f"{h}h {m:02d}m"
    return f"{m}m"


hero_time_str = fmt_duration


def fmt_goal_short(seconds: int) -> str:
    sec = max(0, int(seconds or 0))
    if sec <= 0:
        return ""
    mins = sec // 60
    h, m = divmod(mins, 60)
    if h and m:
        return f"{h}h {m:02d}m"
    if h:
        return f"{h}h"
    if m:
        return f"{m}m"
    return "<1m"


def plural(n: int, word: str) -> str:
    return f"{n} {word}" + ("" if n == 1 else "s")


def fmt_day_short(d: date) -> str:
    return f"{WD[d.weekday()]} {d.day:02d} {MO[d.month - 1]}"


def fmt_dm(d: date) -> str:
    return f"{d.day} {MO[d.month - 1]}"


def fmt_day_long(d: date) -> str:
    return f"{WD[d.weekday()]} {d.day} {MO[d.month - 1]} {d.year}"


def fmt_range_hm(start, end) -> str:
    return f"{start.hour:02d}:{start.minute:02d}–{end.hour:02d}:{end.minute:02d}"


# ----------------------------------------------------------- inline prompt ---
PROMPT_HINT = "Enter save · Esc cancel"


def fit_tail_cells(text: str, max_cells: int) -> str:
    """Tail-crop text to display cells, prefixing an ellipsis when cropped."""
    if max_cells <= 0:
        return ""
    if Text(text).cell_len <= max_cells:
        return text
    ellipsis = "…"
    if Text(ellipsis).cell_len > max_cells:
        return ""
    kept: list[str] = []
    for ch in reversed(text):
        candidate = ellipsis + ch + "".join(reversed(kept))
        if Text(candidate).cell_len > max_cells:
            break
        kept.append(ch)
    while kept and Text(kept[-1]).cell_len == 0:
        kept.pop()
    return ellipsis + "".join(reversed(kept))


def prompt_lines(prefix: str, draft: str, error: str | None, width: int) -> list[Text]:
    """Inline editor prompt row(s) with cursor, right-aligned hint, and error."""
    hint = PROMPT_HINT
    cursor = "█"
    prefix_cells = Text(prefix).cell_len
    hint_cells = Text(hint).cell_len
    same_line = width >= prefix_cells + 1 + 6 + 2 + hint_cells
    if same_line:
        avail = width - prefix_cells - 1 - hint_cells - 2
    else:
        avail = width - prefix_cells - 1
    shown = fit_tail_cells(draft, max(0, avail))
    prompt = cat(
        Text(prefix, style=S_VAL),
        Text(shown, style=S_FG),
        Text(cursor, style=S_BLUE),
    )
    lines: list[Text] = []
    if same_line:
        lines.append(spread(prompt, Text(hint, style=MUTED), width))
    else:
        lines.append(fit(prompt, width, ellipsis=True))
        lines.append(fit(Text(hint, style=MUTED), width))
    if error:
        lines.append(
            fit(
                cat(Text("● ", style=S_ORANGE), Text(error, style=S_ORANGE)),
                width,
                ellipsis=True,
            )
        )
    return lines


def mix_hex(hex_a: str, hex_b: str, amount: float) -> str:
    t = max(0.0, min(1.0, amount))
    hex_a = hex_a.lstrip("#")
    hex_b = hex_b.lstrip("#")
    a = [int(hex_a[i:i + 2], 16) for i in (0, 2, 4)]
    b = [int(hex_b[i:i + 2], 16) for i in (0, 2, 4)]
    return "#" + "".join(
        f"{round(x + (y - x) * t):02x}" for x, y in zip(a, b)
    )


# ------------------------------------------------------------ braille viz ---
_BRAILLE_DOT_BIT = (
    (0x01, 0x08),
    (0x02, 0x10),
    (0x04, 0x20),
    (0x40, 0x80),
)
_FRACTION_BLOCKS = (" ", "▏", "▎", "▍", "▌", "▋", "▊", "▉")


def braille_line_masks(
    points: list[tuple[float, float]], width: int, height: int
) -> list[list[int]]:
    """Rasterize a polyline into braille masks; rows are bottom-up."""
    masks = [[0] * max(0, width) for _ in range(max(0, height))]
    if width <= 0 or height <= 0 or len(points) < 2:
        return masks
    dot_w = width * 2
    dot_h = height * 4

    def snap(x: float, y: float) -> tuple[int, int]:
        dx = max(0, min(dot_w - 1, int(round(x * 2))))
        dy = max(0, min(dot_h - 1, int(round(y * 4))))
        return dx, dy

    def plot(dx: int, dy: int) -> None:
        col, local_x = divmod(dx, 2)
        row, local_y = divmod(dy, 4)
        masks[row][col] |= _BRAILLE_DOT_BIT[local_y][local_x]

    x0, y0 = snap(*points[0])
    for px, py in points[1:]:
        x1, y1 = snap(px, py)
        dx = abs(x1 - x0)
        sx = 1 if x0 < x1 else -1
        dy = -abs(y1 - y0)
        sy = 1 if y0 < y1 else -1
        err = dx + dy
        while True:
            plot(x0, y0)
            if x0 == x1 and y0 == y1:
                break
            e2 = 2 * err
            if e2 >= dy:
                err += dy
                x0 += sx
            if e2 <= dx:
                err += dx
                y0 += sy
    return masks


def apply_braille_row(cells, mask_row, style) -> None:
    """Overlay a braille mask row on empty/baseline cells only."""
    for pos, mask in enumerate(mask_row):
        if (
            mask
            and 0 <= pos < len(cells)
            and cells[pos][0] in (" ", "▁")
        ):
            cells[pos] = (chr(0x2800 | mask), style)


def fractional_gauge(
    ratio: float,
    width: int,
    fill_style: str,
    track_style: str = DIM,
    tick_style: str = DIM,
    ticks: bool = True,
) -> Text:
    """Solid bar with eighth-block cap, dashed track and quarter ticks."""
    if width <= 0:
        return Text("")
    clamped = max(0.0, min(1.0, float(ratio)))
    eighths = int(round(clamped * width * 8))
    if clamped > 0 and eighths == 0:
        eighths = 1
    full, rem = divmod(eighths, 8)
    full = min(full, width)
    cells: list[tuple[str, str | None]] = [("█", fill_style)] * full
    if full < width and rem:
        cells.append((_FRACTION_BLOCKS[rem], fill_style))
    while len(cells) < width:
        cells.append(("╌", track_style))
    if ticks and width >= 24:
        for pos in (round(width * 0.25), round(width * 0.5), round(width * 0.75)):
            if 0 < pos < width:
                cells[pos] = ("┊", tick_style)
    return render_cells(cells)


# ------------------------------------------------------------ text utils ---
def fit(x, width: int, align: str = "left", ellipsis: bool = False) -> Text:
    """Return a copy of x padded/cropped to an exact cell width."""
    if width <= 0:
        return Text("")
    t = x.copy() if isinstance(x, Text) else Text(str(x))
    if t.cell_len > width:
        t.truncate(width, overflow="ellipsis" if ellipsis else "crop", pad=False)
    gap = width - t.cell_len
    if gap > 0:
        if align == "right":
            t.pad_left(gap)
        elif align == "center":
            left = gap // 2
            t.pad_left(left)
            t.pad_right(gap - left)
        else:
            t.pad_right(gap)
    return t


def cat(*parts) -> Text:
    out = Text()
    for p in parts:
        if isinstance(p, Text):
            out.append(p)
        else:
            out.append(str(p))
    return out


def render_cells(cells) -> Text:
    """[(char, style), ...] -> Text, merging runs of the same style."""
    out = Text()
    buf: list[str] = []
    cur = None
    first = True
    for ch, st in cells:
        if first:
            cur = st
            first = False
        elif st != cur:
            out.append("".join(buf), style=cur)
            buf = []
            cur = st
        buf.append(ch)
    if buf:
        out.append("".join(buf), style=cur)
    return out


def overlay(cells, x: int, text: str, style) -> None:
    for i, ch in enumerate(text):
        pos = x + i
        if 0 <= pos < len(cells):
            cells[pos] = (ch, style)


def chrono_key(dt) -> tuple:
    return (dt.year, dt.month, dt.day, dt.hour, dt.minute, dt.second)


# ---------------------------------------------------------- hero numerals ---
# Large digits: uniform 4-column, 3-row grid built from block glyphs.
HERO_DIGITS = {
    "0": ("▄▀▀▄", "█  █", "▀▄▄▀"),
    "1": (" ▄█ ", "  █ ", " ▄█▄"),
    "2": ("▄▀▀▄", "  ▄▀", "▄█▄▄"),
    "3": ("▄▀▀▄", "  ▄█", " ▄▄▀"),
    "4": ("█  █", "█▄▄█", "   █"),
    "5": ("█▀▀▀", "▀▀▀▄", " ▄▄▀"),
    "6": ("▄▀▀▀", "█▄▄▄", "▀▄▄▀"),
    "7": ("█▀▀█", "  ▄▀", " ▄▀ "),
    "8": ("▄▀▀▄", "▀▄▄▀", "▄▄▄▄"),
    "9": ("▄▀▀▄", "▀▄▄█", " ▄▄▀"),
}
HERO_UNITS = ("h", "m", "%", "<")


def _hero_raw_rows(text: str) -> list[str] | None:
    if not text:
        return None
    rows = ["", "", ""]
    prev_digit = False
    for ch in text:
        if ch in HERO_DIGITS:
            if prev_digit:
                rows[0] += " "
                rows[1] += " "
                rows[2] += " "
            glyph = HERO_DIGITS[ch]
            for r in range(3):
                rows[r] += glyph[r]
            prev_digit = True
        elif ch in HERO_UNITS:
            # 2-cell footprint: normal-size unit on the baseline only.
            rows[0] += "  "
            rows[1] += "  "
            rows[2] += ch + " "
            prev_digit = False
        elif ch == " ":
            for r in range(3):
                rows[r] += "  "
            prev_digit = False
        else:
            return None
    return rows


def render_hero(text: str, style: str, width: int, align: str = "left") -> list[Text] | None:
    """3 hero rows fitted to width, or None if text is unsupported or too wide."""
    raw = _hero_raw_rows(text)
    if raw is None or width <= 0 or len(raw[0]) > width:
        return None
    return [fit(Text(row, style=style), width, align) for row in raw]


def hero_rows(text: str, style: str, width: int, align: str = "left") -> list[Text]:
    """Stable 3-row hero slot; falls back to plain text in the middle row."""
    rows = render_hero(text, style, width, align)
    if rows is not None:
        return rows
    return [
        fit(Text(""), width),
        fit(Text(text, style=style), width, align),
        fit(Text(""), width),
    ]


# ------------------------------------------------------------- data utils ---
def earliest_day(snapshot, today: date) -> date:
    candidates: list[date] = [today, *snapshot.daily_focus.keys(), *snapshot.goal_snapshots.keys()]
    for s in snapshot.sessions:
        candidates.append(s.end.date())
        candidates.append(s.start.date())
    earlier = [d for d in candidates if d <= today]
    return min(earlier) if earlier else today


def goal_seconds(snapshot, day: date) -> int:
    return max(0, int(snapshot.goal_minutes_for(day) or 0)) * 60


def is_work(session) -> bool:
    return session.session_type == "Work"


def source_tag(session) -> str:
    return "cadence" if session.source == "stopwatch" else "pomodoro"


def day_window_minutes(session, day: date):
    """Minutes-from-midnight [start, end] of session clipped to local day, or None.

    Uses only date/time attributes so aware and naive datetimes both work.
    """
    sd, ed = session.start.date(), session.end.date()
    if ed < day or sd > day:
        return None
    if sd < day:
        start_m = 0.0
    else:
        start_m = session.start.hour * 60 + session.start.minute + session.start.second / 60.0
    if ed > day:
        end_m = 1440.0
    else:
        end_m = session.end.hour * 60 + session.end.minute + session.end.second / 60.0
    if end_m <= start_m:
        return None
    return start_m, end_m


# ------------------------------------------------------------ page chrome ---
class Page(Widget):
    can_focus = False
    min_width = 40
    min_height = 8

    def on_resize(self, event: events.Resize) -> None:
        self.refresh()

    def prepare_render(self) -> None:
        pass

    def extra_error(self, st) -> tuple[str, str] | None:
        return None

    def required_state(self, st) -> bool:
        return True

    def min_size(self) -> tuple[int, int]:
        return (self.min_width, self.min_height)

    def render_body(self, st, snap, inner_width: int, height: int) -> Text:
        raise NotImplementedError

    def render(self) -> Text:
        self.prepare_render()
        st = self.app.state
        width, height = self.size.width, self.size.height
        if width <= 0 or height <= 0:
            return Text("")
        if st.error:
            return render_error(width, height, st.error)
        extra = self.extra_error(st)
        if extra is not None:
            message, title = extra
            return render_error(width, height, message, title)
        inner_width = width - 4
        min_width, min_height = self.min_size()
        if inner_width < min_width or height < min_height or not self.required_state(st):
            return Text("")
        return self.render_body(st, st.snapshot, inner_width, height)


def spread(left: Text, right: Text, width: int) -> Text:
    """Left/right text with a minimum one-cell gap, fitted to exact width."""
    if width <= 0:
        return Text("")
    left_t = left.copy()
    right_t = right.copy()
    gap = max(1, width - left_t.cell_len - right_t.cell_len)
    right_fit = fit(
        right_t,
        max(0, width - left_t.cell_len - gap),
        "right",
        ellipsis=True,
    )
    return fit(cat(left_t, Text(" " * gap), right_fit), width)


def section_title(left: str, right_text: str, width: int) -> Text:
    left_t = Text(left, style=S_HEAD)
    right_t = Text(right_text, style=MUTED) if right_text else Text("")
    return spread(left_t, right_t, width)


def render_error(
    width: int,
    height: int,
    message: str,
    title: str = "Couldn't load the focus ledger",
) -> Text:
    """Calm full-page error panel with a retry hint."""
    w = max(10, width)
    h = max(1, height)
    msg = " ".join(str(message).split())
    inner = max(20, min(w - 8, 74))
    lines = [
        cat(Text("● ", style=S_ORANGE), Text(title, style=S_VAL)),
        Text(""),
        fit(Text(msg, style=MUTED), inner, "center", ellipsis=True),
        Text(""),
        cat(Text("press ", style=MUTED), Text("r", style=S_KEY), Text(" to retry", style=MUTED)),
    ]
    top = max(1, (h - len(lines)) // 2)
    out: list[Text] = [fit(Text(""), w) for _ in range(top)]
    for ln in lines:
        out.append(fit(ln, w, "center"))
    while len(out) < h:
        out.append(fit(Text(""), w))
    return Text("\n").join(out[:h])


def page_frame(inner_lines: list[Text], width: int, height: int, pad: int = 2) -> Text:
    """Pad inner lines (already inner width) with margins and clip/pad to exact height."""
    inner_w = max(0, width - 2 * pad)
    out: list[Text] = []
    for i in range(max(0, height)):
        ln = inner_lines[i] if i < len(inner_lines) else Text("")
        out.append(cat(Text(" " * pad), fit(ln, inner_w), Text(" " * pad)))
    return Text("\n").join(out)
