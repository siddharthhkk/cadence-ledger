"""ANSI rendering for the cadence stopwatch, pomodoro, settings, and resize views."""

from __future__ import annotations

from rich.cells import cell_len

from .fstat_config import PomodoroPreset, PomodoroSettings
from .fstat_theme import BG, BLUE, DIM, FG, GREEN, HAIR, KEY, MUTED, ORANGE, PULSE_TO

RESET = "\x1b[m"
HOME = "\x1b[1;1H"

DIGIT_ROWS = {
    "0": ("████████", "██    ██", "██    ██", "██    ██", "██    ██", "██    ██", "████████"),
    "1": ("   ██   ", "  ████  ", "   ██   ", "   ██   ", "   ██   ", "   ██   ", " ██████ "),
    "2": ("████████", "      ██", "      ██", "████████", "██      ", "██      ", "████████"),
    "3": ("████████", "      ██", "      ██", "████████", "      ██", "      ██", "████████"),
    "4": ("██    ██", "██    ██", "██    ██", "████████", "      ██", "      ██", "      ██"),
    "5": ("████████", "██      ", "██      ", "████████", "      ██", "      ██", "████████"),
    "6": ("████████", "██      ", "██      ", "████████", "██    ██", "██    ██", "████████"),
    "7": ("████████", "      ██", "     ██ ", "    ██  ", "   ██   ", "   ██   ", "   ██   "),
    "8": ("████████", "██    ██", "██    ██", "████████", "██    ██", "██    ██", "████████"),
    "9": ("████████", "██    ██", "██    ██", "████████", "      ██", "      ██", "████████"),
    ":": ("  ", "██", "██", "  ", "██", "██", "  "),
}

SETTINGS_FIELDS = (
    ("preset", "PRESET"),
    ("work", "WORK"),
    ("short_break", "SHORT BREAK"),
    ("long_break", "LONG BREAK"),
    ("sessions", "SESSIONS BEFORE LONG BREAK"),
    ("notifications", "NOTIFICATIONS"),
)

EDIT_PROMPTS = {
    "work": "Work minutes: ",
    "short_break": "Short break minutes: ",
    "long_break": "Long break minutes: ",
    "sessions": "Sessions before long break: ",
}


def rgb(hex_color: str) -> str:
    c = hex_color.lstrip("#")
    return f"{int(c[0:2], 16)};{int(c[2:4], 16)};{int(c[4:6], 16)}"


def _truncate_cells(text: str, max_cells: int) -> str:
    if max_cells <= 0:
        return ""
    if cell_len(text) <= max_cells:
        return text
    kept: list[str] = []
    used = 0
    for ch in text:
        width = cell_len(ch)
        if used + width > max_cells:
            break
        kept.append(ch)
        used += width
    return "".join(kept)


def _spaces(count: int) -> str:
    return " " * max(0, count)


def _center(text: str, width: int) -> str:
    length = cell_len(text)
    if length > width:
        return _truncate_cells(text, width)
    left = (width - length) // 2
    return _spaces(left) + text + _spaces(width - length - left)


def _fmt_dur(total_sec: int) -> str:
    total_sec = max(0, int(total_sec))
    h = total_sec // 3600
    m = (total_sec % 3600) // 60
    s = total_sec % 60
    if h > 0:
        return f"{h}h {m:02d}m {s:02d}s"
    return f"{m:02d}m {s:02d}s"


def _fmt_hm(total_sec: int) -> str:
    total_sec = max(0, int(total_sec))
    h = total_sec // 3600
    m = (total_sec % 3600) // 60
    if h > 0:
        return f"{h}h {m:02d}m"
    return f"{m}m"


class Line:
    def __init__(self, cols: int) -> None:
        self.cols = cols
        self.parts: list[tuple[str, str | None, bool]] = []
        self.used = 0

    def add(self, text: str, fg: str | None = None, bold: bool = False) -> "Line":
        if not text:
            return self
        remaining = self.cols - self.used
        if remaining <= 0:
            return self
        text = _truncate_cells(text, remaining)
        self.parts.append((text, fg, bold))
        self.used += cell_len(text)
        return self

    def space(self, count: int) -> "Line":
        count = max(0, min(count, self.cols - self.used))
        if count:
            self.parts.append((" " * count, None, False))
            self.used += count
        return self

    def pad(self) -> "Line":
        return self.space(self.cols - self.used)

    def render(self) -> str:
        self.pad()
        chunks: list[str] = []
        for text, fg, bold in self.parts:
            if fg is None:
                chunks.append(f"\x1b[0;48;2;{rgb(BG)}m{text}")
            else:
                bold_code = ";1" if bold else ""
                chunks.append(
                    f"\x1b[48;2;{rgb(BG)}m"
                    f"\x1b[38;2;{rgb(fg)}{bold_code}m{text}"
                )
        chunks.append(RESET)
        return "".join(chunks)


_FRACTION_BLOCKS = (" ", "▏", "▎", "▍", "▌", "▋", "▊", "▉")


def _mix(hex_a: str, hex_b: str, amount: float) -> str:
    t = max(0.0, min(1.0, amount))
    hex_a = hex_a.lstrip("#")
    hex_b = hex_b.lstrip("#")
    a = [int(hex_a[i:i + 2], 16) for i in (0, 2, 4)]
    b = [int(hex_b[i:i + 2], 16) for i in (0, 2, 4)]
    return "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(a, b))


def _clock_row_parts(
    text: str, row: int, inner_w: int, colon_color: str
) -> list[tuple[str, str | None, bool]]:
    full = "  ".join(DIGIT_ROWS[ch][row] for ch in text if ch in DIGIT_ROWS)
    left = max(0, (inner_w - cell_len(full)) // 2)
    right = max(0, inner_w - cell_len(full) - left)
    parts: list[tuple[str, str | None, bool]] = []
    if left:
        parts.append((" " * left, None, False))
    first = True
    for ch in text:
        if ch not in DIGIT_ROWS:
            continue
        if not first:
            parts.append(("  ", None, False))
        if ch == ":":
            parts.append((DIGIT_ROWS[ch][row], colon_color, True))
        else:
            parts.append((DIGIT_ROWS[ch][row], FG, True))
        first = False
    if right:
        parts.append((" " * right, None, False))
    return parts


def _gauge_spans(
    ratio: float, width: int, fill_color: str
) -> list[tuple[str, str, bool]]:
    clamped = max(0.0, min(1.0, float(ratio)))
    eighths = int(round(clamped * width * 8))
    if clamped > 0 and eighths == 0:
        eighths = 1
    full, rem = divmod(eighths, 8)
    full = min(full, width)
    chars: list[str] = ["█"] * full
    colors: list[str] = [fill_color] * full
    if full < width and rem:
        chars.append(_FRACTION_BLOCKS[rem])
        colors.append(fill_color)
    while len(chars) < width:
        chars.append("╌")
        colors.append(DIM)
    if width >= 24:
        for pos in (round(width * 0.25), round(width * 0.5), round(width * 0.75)):
            if 0 < pos < width:
                chars[pos] = "┊"
                colors[pos] = DIM
    spans: list[tuple[str, str, bool]] = []
    start = 0
    while start < width:
        color = colors[start]
        bold = color == fill_color
        end = start + 1
        while end < width and colors[end] == color:
            end += 1
        spans.append(("".join(chars[start:end]), color, bold))
        start = end
    return spans


def _goal_section(
    *,
    live_today_secs: int,
    daily_goal_minutes: int,
    goal_fraction: float | None = None,
) -> tuple[str, str, float, bool]:
    goal_secs = max(0, int(daily_goal_minutes) * 60)
    goal_pct = (live_today_secs * 100) // goal_secs if goal_secs > 0 else 0
    goal_met = goal_secs > 0 and live_today_secs >= goal_secs
    goal_hm = _fmt_hm(goal_secs)
    today_hm = _fmt_hm(live_today_secs)
    goal_right = f"{goal_pct}% · {today_hm} / {goal_hm} goal"
    if goal_fraction is None:
        goal_fraction = (live_today_secs / goal_secs) if goal_secs > 0 else 0.0
    ratio = max(0.0, min(1.0, float(goal_fraction)))
    bar_color = GREEN if goal_met else BLUE
    return goal_right, bar_color, ratio, goal_met


def _stats_values(
    *,
    inner_w: int,
    live_today_secs: int,
    today_sessions: int,
    alltime_secs: int,
    streak: int,
) -> tuple[list[str], list[str]]:
    avail = max(0, inner_w - 3)
    base = avail // 4
    rem = avail % 4
    widths = [base + (1 if rem > i else 0) for i in range(4)]
    headings = [
        _center("⏱️ FOCUSED TODAY", widths[0]),
        _center("✅ SESSIONS TODAY", widths[1]),
        _center("🔥 CURRENT STREAK", widths[2]),
        _center("🏆 ALL-TIME FOCUS", widths[3]),
    ]
    values = [
        _center(_fmt_dur(live_today_secs), widths[0]),
        _center(f"{today_sessions} completed", widths[1]),
        _center(f"{streak} days", widths[2]),
        _center(_fmt_dur(alltime_secs), widths[3]),
    ]
    return headings, values


def _add_stats_row(
    line: Line,
    heading: bool,
    headings: list[str],
    values: list[str],
    *,
    goal_met: bool,
    streak: int,
) -> None:
    for i in range(4):
        if i:
            line.add("│", HAIR)
        if heading:
            line.add(headings[i], MUTED, True)
        elif i == 0:
            line.add(values[i], GREEN if goal_met else FG, True)
        elif i == 1:
            line.add(values[i], FG, True)
        elif i == 2:
            line.add(values[i], GREEN if streak > 0 else MUTED, True)
        else:
            line.add(values[i], FG, True)


def _hints_line(hints: list[tuple[str, str]], inner_w: int) -> list[tuple[str, str | None, bool]]:
    entries = sum(cell_len(k) + 1 + cell_len(v) for k, v in hints)
    gap = 2
    total = entries + gap * (len(hints) - 1)
    if total > inner_w:
        gap = 1
        total = entries + gap * (len(hints) - 1)
    parts: list[tuple[str, str | None, bool]] = []
    for i, (key, label) in enumerate(hints):
        if i:
            parts.append((" " * gap, None, False))
        parts.append((key, KEY, True))
        parts.append((f" {label}", MUTED, False))
    fill = max(0, inner_w - total)
    if fill:
        parts.append((" " * fill, None, False))
    return parts


def _frame(
    *,
    cols: int,
    lines: int,
    date_text: str,
    status_text: str,
    status_color: str,
    page_lines: list[Line],
    footer_parts: list[tuple[str, str | None, bool]] | None = None,
    status_dot_color: str | None = None,
) -> str:
    inner_w = cols - 4
    margin = "  "
    out: list[Line] = []

    # Header row 0: wordmark + tagline.
    row0 = Line(cols)
    row0.add(margin)
    row0.add("✦ ", ORANGE, True)
    row0.add("CADENCE", FG, True)
    row0.add("   focus timer", MUTED)
    row0.pad()
    out.append(row0)

    # Header row 1: date left, status chip right.
    row1 = Line(cols)
    row1.add(margin)
    date_left = f"🗓️ {date_text}"
    date_w = cell_len(date_left)
    status_w = cell_len(status_text)
    gap = max(1, inner_w - date_w - status_w)
    tail = max(0, inner_w - date_w - gap - status_w)
    row1.add(date_left, MUTED)
    row1.space(gap)
    if status_dot_color is not None and status_text.startswith("●"):
        row1.add("●", status_dot_color, True)
        row1.add(status_text[1:], status_color, True)
    else:
        row1.add(status_text, status_color, True)
    row1.space(tail)
    row1.add(margin)
    out.append(row1)

    # Hairline under header.
    rule = Line(cols)
    rule.add("─" * cols, HAIR)
    out.append(rule)

    for page_line in page_lines:
        out.append(page_line)

    rule2 = Line(cols)
    rule2.add("─" * cols, HAIR)
    out.append(rule2)

    footer = Line(cols)
    if footer_parts is None:
        footer.add(margin)
        for text, fg, bold in _hints_line(
            [("Space", "start/pause"), ("+/-", "±1m"), ("r", "reset"), ("s", "save & quit"), ("m", "pomodoro"), ("q", "cancel")],
            inner_w,
        ):
            footer.add(text, fg, bold)
        footer.add(margin)
    else:
        for text, fg, bold in footer_parts:
            footer.add(text, fg, bold)
    out.append(footer)
    assert len(out) == lines, (len(out), lines)
    return HOME + "\n".join(line.render() for line in out)


def _page_layout(page_h: int, fixed_rows: int, gaps: int) -> list[int]:
    free = page_h - fixed_rows
    extra = max(0, free - gaps)
    base = 1 + extra // gaps
    rem = extra % gaps
    return [base + (1 if rem > i else 0) for i in range(gaps)]


def render_stopwatch(
    *,
    cols: int,
    lines: int,
    date_text: str,
    elapsed_seconds: int,
    running: bool,
    prompt_mode: bool,
    label: str,
    today_saved_secs: int,
    today_sessions: int,
    alltime_saved_secs: int,
    streak: int,
    daily_goal_minutes: int,
    goal_fraction: float | None = None,
    pulse: float = 0.0,
    colon_on: bool = True,
) -> str:
    inner_w = cols - 4
    page_h = lines - 5
    margin = "  "
    hours = elapsed_seconds // 3600
    mins = (elapsed_seconds % 3600) // 60
    secs = elapsed_seconds % 60
    time_str = f"{hours:02d}:{mins:02d}:{secs:02d}"

    live_today = max(0, today_saved_secs + elapsed_seconds)
    live_alltime = max(0, alltime_saved_secs + elapsed_seconds)
    goal_right, bar_color, goal_ratio, goal_met = _goal_section(
        live_today_secs=live_today,
        daily_goal_minutes=daily_goal_minutes,
        goal_fraction=goal_fraction,
    )
    headings, values = _stats_values(
        inner_w=inner_w,
        live_today_secs=live_today,
        today_sessions=today_sessions,
        alltime_secs=live_alltime,
        streak=streak,
    )

    if prompt_mode:
        status_text = "✎ SAVING — ENTER LABEL OR ESC"
        status_color = BLUE
    elif running:
        status_text = "● RUNNING"
        status_color = BLUE
    elif elapsed_seconds == 0:
        status_text = "▶ READY"
        status_color = MUTED
    else:
        status_text = "⏸ PAUSED"
        status_color = ORANGE
    colon_color = FG if (not running or colon_on) else MUTED
    status_dot_color = (
        _mix(status_color, PULSE_TO, 0.15 + 0.35 * max(0.0, min(1.0, pulse)))
        if running
        else None
    )

    gaps = _page_layout(page_h, 11, 4)
    g0, g1, g2, _ = gaps
    clock_start = g0
    goal_head_row = clock_start + 7 + g1
    goal_bar_row = goal_head_row + 1
    stats_head_row = goal_bar_row + g2 + 1
    stats_val_row = stats_head_row + 1

    page_lines: list[Line] = []
    for pr in range(page_h):
        row = Line(cols)
        if clock_start <= pr < clock_start + 7:
            row.add(margin)
            for seg_text, seg_color, seg_bold in _clock_row_parts(
                time_str, pr - clock_start, inner_w, colon_color
            ):
                row.add(seg_text, seg_color, seg_bold)
            row.add(margin)
        elif pr == goal_head_row:
            row.add(margin)
            heading = "🎯 DAILY GOAL"
            hw = cell_len(heading)
            rw = cell_len(goal_right)
            gap = max(1, inner_w - hw - rw)
            tail = max(0, inner_w - hw - gap - rw)
            row.add(heading, MUTED, True)
            row.space(gap)
            row.add(goal_right, GREEN if goal_met else FG)
            row.space(tail)
            row.add(margin)
        elif pr == goal_bar_row:
            row.add(margin)
            for seg_text, seg_color, seg_bold in _gauge_spans(
                goal_ratio, inner_w, bar_color
            ):
                row.add(seg_text, seg_color, seg_bold)
            row.add(margin)
        elif pr == stats_head_row:
            row.add(margin)
            _add_stats_row(row, True, headings, values, goal_met=goal_met, streak=streak)
            row.add(margin)
        elif pr == stats_val_row:
            row.add(margin)
            _add_stats_row(row, False, headings, values, goal_met=goal_met, streak=streak)
            row.add(margin)
        else:
            row.space(cols)
        page_lines.append(row)

    footer_parts = None
    if prompt_mode:
        footer_parts = _prompt_footer(
            prefix="✎ Save session — Label (optional): ",
            value=label,
            hint="Enter save · Esc cancel",
            inner_w=inner_w,
            margin=margin,
        )
    return _frame(
        cols=cols,
        lines=lines,
        date_text=date_text,
        status_text=status_text,
        status_color=status_color,
        status_dot_color=status_dot_color,
        page_lines=page_lines,
        footer_parts=footer_parts,
    )


def _prompt_footer(
    *,
    prefix: str,
    value: str,
    hint: str,
    inner_w: int,
    margin: str,
) -> list[tuple[str, str | None, bool]]:
    prefix_w = cell_len(prefix)
    hint_w = cell_len(hint)
    slot = max(0, inner_w - prefix_w - 1 - hint_w - 2)
    if cell_len(value) > slot:
        if slot > 0:
            # Tail-crop to the last characters that fit.
            kept: list[str] = []
            used = 0
            for ch in reversed(value):
                w = cell_len(ch)
                if used + w > slot:
                    break
                kept.append(ch)
                used += w
            visible = "".join(reversed(kept))
        else:
            visible = ""
    else:
        visible = value
    visible_w = cell_len(visible)
    fixed_w = prefix_w + visible_w + 1 + hint_w
    gap = max(2, inner_w - fixed_w)
    fill = max(0, inner_w - fixed_w - gap)
    return [
        (margin, None, False),
        (prefix, MUTED, False),
        (visible, FG, True),
        ("█", BLUE, True),
        (" " * gap, None, False),
        (hint, MUTED, False),
        (" " * fill, None, False),
        (margin, None, False),
    ]


def _preset_line_text(preset: PomodoroPreset) -> str:
    return (
        f"🍅 {preset.name} · {preset.work_minutes}m work / "
        f"{preset.short_break_minutes}m short / {preset.long_break_minutes}m long"
    )


def render_pomodoro(
    *,
    cols: int,
    lines: int,
    date_text: str,
    remaining_seconds: int,
    phase_total: int,
    phase: str,
    running: bool,
    preset: PomodoroPreset,
    cycle_current: int,
    cycle_total: int,
    today_saved_secs: int,
    today_sessions: int,
    alltime_saved_secs: int,
    streak: int,
    daily_goal_minutes: int,
    notice: str | None = None,
    cycle_done: int | None = None,
    goal_fraction: float | None = None,
    pulse: float = 0.0,
    colon_on: bool = True,
) -> str:
    inner_w = cols - 4
    page_h = lines - 5
    margin = "  "
    minutes = max(0, remaining_seconds) // 60
    secs = max(0, remaining_seconds) % 60
    time_str = f"{minutes:02d}:{secs:02d}"

    current_work_elapsed = max(0, phase_total - remaining_seconds) if phase == "work" else 0
    live_today = max(0, today_saved_secs + current_work_elapsed)
    live_alltime = max(0, alltime_saved_secs + current_work_elapsed)
    goal_right, bar_color, goal_ratio, goal_met = _goal_section(
        live_today_secs=live_today,
        daily_goal_minutes=daily_goal_minutes,
        goal_fraction=goal_fraction,
    )
    headings, values = _stats_values(
        inner_w=inner_w,
        live_today_secs=live_today,
        today_sessions=today_sessions,
        alltime_secs=live_alltime,
        streak=streak,
    )

    phase_names = {
        "work": "FOCUS",
        "short_break": "☕ SHORT BREAK",
        "long_break": "🌙 LONG BREAK",
    }
    phase_label = phase_names.get(phase, "FOCUS")
    prefix = "●" if running else ("⏸" if remaining_seconds < phase_total else "▶")
    status_text = f"{prefix} {phase_label}"
    if running:
        status_color = GREEN if phase != "work" else BLUE
    elif remaining_seconds < phase_total:
        status_color = ORANGE
    else:
        status_color = MUTED
    if cycle_done is None:
        cycle_done = cycle_current - 1 if phase == "work" else cycle_current
    cycle_done = max(0, min(cycle_total, int(cycle_done)))
    colon_color = FG if (not running or colon_on) else MUTED
    status_dot_color = (
        _mix(status_color, PULSE_TO, 0.15 + 0.35 * max(0.0, min(1.0, pulse)))
        if running
        else None
    )

    gaps = _page_layout(page_h, 12, 5)
    g0, g1, g2, g3, _ = gaps
    clock_start = g0
    preset_row = clock_start + 7 + g1
    goal_head_row = preset_row + 1 + g2
    goal_bar_row = goal_head_row + 1
    stats_head_row = goal_bar_row + g3 + 1
    stats_val_row = stats_head_row + 1

    page_lines: list[Line] = []
    for pr in range(page_h):
        row = Line(cols)
        if clock_start <= pr < clock_start + 7:
            row.add(margin)
            for seg_text, seg_color, seg_bold in _clock_row_parts(
                time_str, pr - clock_start, inner_w, colon_color
            ):
                row.add(seg_text, seg_color, seg_bold)
            row.add(margin)
        elif pr == preset_row:
            row.add(margin)
            if notice:
                row.add(_truncate_cells(f"● {notice}", inner_w), ORANGE)
            else:
                dots_w = max(0, 2 * cycle_total - 1)
                avail_text = max(0, inner_w - (dots_w + 2 if dots_w else 0))
                text = _truncate_cells(_preset_line_text(preset), avail_text)
                gap = max(1, inner_w - cell_len(text) - dots_w) if dots_w else 0
                row.add(text, MUTED)
                if dots_w:
                    row.space(gap)
                    for i in range(cycle_total):
                        if i:
                            row.space(1)
                        if (
                            phase == "work"
                            and i == cycle_done
                            and cycle_done < cycle_total
                        ):
                            dot_color = (
                                _mix(
                                    BLUE,
                                    PULSE_TO,
                                    0.10 + 0.35 * max(0.0, min(1.0, pulse)),
                                )
                                if running
                                else BLUE
                            )
                            row.add("◉", dot_color, True)
                        elif i < cycle_done:
                            row.add("●", GREEN, True)
                        else:
                            row.add("○", DIM)
            row.add(margin)
        elif pr == goal_head_row:
            row.add(margin)
            heading = "🎯 DAILY GOAL"
            hw = cell_len(heading)
            rw = cell_len(goal_right)
            gap = max(1, inner_w - hw - rw)
            tail = max(0, inner_w - hw - gap - rw)
            row.add(heading, MUTED, True)
            row.space(gap)
            row.add(goal_right, GREEN if goal_met else FG)
            row.space(tail)
            row.add(margin)
        elif pr == goal_bar_row:
            row.add(margin)
            for seg_text, seg_color, seg_bold in _gauge_spans(
                goal_ratio, inner_w, bar_color
            ):
                row.add(seg_text, seg_color, seg_bold)
            row.add(margin)
        elif pr == stats_head_row:
            row.add(margin)
            _add_stats_row(row, True, headings, values, goal_met=goal_met, streak=streak)
            row.add(margin)
        elif pr == stats_val_row:
            row.add(margin)
            _add_stats_row(row, False, headings, values, goal_met=goal_met, streak=streak)
            row.add(margin)
        else:
            row.space(cols)
        page_lines.append(row)

    hints = [
        ("Space", "start/pause"),
        ("+/-", "±1m"),
        ("n", "skip"),
        ("p", "preset"),
        ("r", "reset"),
        ("c", "settings"),
        ("m", "stopwatch"),
        ("q", "quit"),
    ]
    footer = [
        (margin, None, False),
        *_hints_line(hints, inner_w),
        (margin, None, False),
    ]
    return _frame(
        cols=cols,
        lines=lines,
        date_text=date_text,
        status_text=status_text,
        status_color=status_color,
        status_dot_color=status_dot_color,
        page_lines=page_lines,
        footer_parts=footer,
    )


def _settings_value(draft: PomodoroSettings, field: str) -> str:
    preset = draft.presets.get(draft.active_preset)
    if preset is None:
        return "—"
    if field == "preset":
        return f"‹  {draft.active_preset}  ›"
    if field == "work":
        return f"{preset.work_minutes} minutes"
    if field == "short_break":
        return f"{preset.short_break_minutes} minutes"
    if field == "long_break":
        return f"{preset.long_break_minutes} minutes"
    if field == "sessions":
        return f"{preset.sessions_before_long_break}"
    if field == "notifications":
        return "On" if draft.show_notifications else "Off"
    return ""


def render_settings(
    *,
    cols: int,
    lines: int,
    date_text: str,
    draft: PomodoroSettings,
    selected_index: int,
    editing_field: str | None,
    edit_text: str,
    error: str | None,
) -> str:
    inner_w = cols - 4
    page_h = lines - 5
    margin = "  "
    status_text = "⚙ POMODORO SETTINGS"
    status_color = BLUE
    status_dot_color = None

    fields_start = max(3, (page_h - (len(SETTINGS_FIELDS) + 4)) // 2 + 1)
    heading_row = fields_start - 2
    page_lines: list[Line] = []
    for pr in range(page_h):
        row = Line(cols)
        if pr == heading_row:
            row.add(margin)
            row.add("🍅 POMODORO SETTINGS", MUTED, True)
            row.space(inner_w - cell_len("🍅 POMODORO SETTINGS"))
            row.add(margin)
        elif fields_start <= pr < fields_start + len(SETTINGS_FIELDS):
            idx = pr - fields_start
            field, label = SETTINGS_FIELDS[idx]
            selected = idx == selected_index and editing_field is None
            value = _settings_value(draft, field)
            row.add(margin)
            if selected:
                row.add("▸ ", BLUE, True)
            else:
                row.add("  ")
            row.add(label, BLUE if selected else MUTED, True)
            gap = max(1, inner_w - 2 - cell_len(label) - cell_len(value))
            row.space(gap)
            row.add(value, FG, True)
            row.add(margin)
        elif pr == fields_start + len(SETTINGS_FIELDS) + 1 and error:
            row.add(margin)
            row.add(_truncate_cells(f"● {error}", inner_w), ORANGE)
            row.add(margin)
        else:
            row.space(cols)
        page_lines.append(row)

    footer_parts = None
    if editing_field is not None:
        footer_parts = _prompt_footer(
            prefix="✎ " + EDIT_PROMPTS.get(editing_field, "Value: "),
            value=edit_text,
            hint="Enter apply · Esc cancel",
            inner_w=inner_w,
            margin=margin,
        )
    else:
        hints = [
            ("↑/↓", "field"),
            ("←/→", "adjust"),
            ("Enter", "edit"),
            ("s", "save"),
            ("Esc", "cancel"),
        ]
        footer_parts = [
            (margin, None, False),
            *_hints_line(hints, inner_w),
            (margin, None, False),
        ]
    return _frame(
        cols=cols,
        lines=lines,
        date_text=date_text,
        status_text=status_text,
        status_color=status_color,
        status_dot_color=status_dot_color,
        page_lines=page_lines,
        footer_parts=footer_parts,
    )


def render_resize(cols: int, lines: int) -> str:
    message = "📐 Resize terminal to at least 90×26"
    if cell_len(message) > cols:
        message = "Resize terminal to at least 90×26"
    if cell_len(message) > cols:
        message = _truncate_cells(message, cols)
    current = f"current {cols}×{lines}"
    if cell_len(current) > cols:
        current = _truncate_cells(current, cols)
    line1 = _center(message, cols)
    line2 = _center(current, cols)
    foot_h = 2 if lines >= 5 else 0
    body_h = lines - foot_h
    top = (body_h - 3) // 2 if body_h >= 3 else 0
    out: list[Line] = []
    for r in range(body_h):
        row = Line(cols)
        if r == top:
            row.add(line1, FG, True)
        elif r == top + 2 or (body_h < 3 and r == 1):
            row.add(line2, MUTED)
        else:
            row.space(cols)
        out.append(row)
    if foot_h == 2:
        rule = Line(cols)
        rule.add("─" * cols, HAIR)
        out.append(rule)
        foot = Line(cols)
        foot.add(_truncate_cells("  q quit", cols), MUTED)
        foot.pad()
        out.append(foot)
    assert len(out) == lines
    return HOME + "\n".join(line.render() for line in out)
