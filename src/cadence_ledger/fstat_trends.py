"""Trends page: range summary, daily focus bars, weeks/months/labels."""

from __future__ import annotations

from datetime import date, timedelta

from rich.text import Text

from .fstat_theme import HEAT_GLYPH_STYLES
from .fstat_ui import (
    BLUE,
    DIM,
    DIM_ORANGE,
    GREEN,
    HAIR,
    MO,
    MUTED,
    ORANGE,
    S_BLUE,
    S_FG,
    S_GREEN,
    S_HEAD,
    S_LABEL,
    S_VAL,
    VBLOCKS,
    Page,
    apply_braille_row,
    braille_line_masks,
    cat,
    earliest_day,
    fit,
    fmt_day_short,
    fmt_dm,
    fmt_duration,
    fmt_goal_short,
    goal_seconds,
    overlay,
    page_frame,
    plural,
    render_cells,
    section_title,
    spread,
)


def _hbar_row(
    label,
    value_text: str,
    width: int,
    frac: float,
    bar_style: str,
    label_style: str = S_FG,
    value_style: str = S_VAL,
    label_w: int | None = None,
    val_w: int | None = None,
    label_is_text: bool = False,
) -> Text:
    if label_is_text:
        lab = label.copy()
        natural = lab.cell_len
    else:
        lab = Text(str(label), style=label_style)
        natural = len(str(label))
    if val_w is None:
        val_w = len(value_text)
    if label_w is None:
        label_w = natural
    lab_w = max(3, min(label_w, max(3, width - val_w - 4 - 4)))
    bar_w = max(1, width - lab_w - 4 - val_w)
    lab = fit(lab, lab_w, ellipsis=True)
    filled = max(1, min(bar_w, int(round(frac * bar_w)))) if frac > 0 else 0
    bar = cat(Text("█" * filled, style=bar_style), Text("░" * (bar_w - filled), style=DIM))
    val = fit(Text(value_text, style=value_style), val_w, "right")
    return fit(cat(lab, Text("  "), bar, Text("  "), val), width)


_HEAT_GLYPHS = ("·", "░", "▒", "▓", "█")
_HEAT_STYLES = HEAT_GLYPH_STYLES


def _week_heat_level(seconds: int, goal_sec: int) -> int:
    if seconds <= 0:
        return 0
    if goal_sec <= 0:
        return 4
    ratio = seconds / goal_sec
    if ratio < 0.5:
        return 1
    if ratio < 1.0:
        return 2
    if ratio < 1.5:
        return 3
    return 4


class TrendsPage(Page):
    RANGES = (("7d", 7), ("30d", 30), ("90d", 90), ("All", None))
    min_width = 50
    min_height = 12

    def required_state(self, st) -> bool:
        return st.snapshot is not None

    def render_body(self, st, snap, W: int, H: int) -> Text:
        import calendar

        today = snap.today
        df = snap.daily_focus
        idx = st.range_idx % 4
        _, n = self.RANGES[idx]
        earliest = earliest_day(snap, today)
        if n is None:
            start = earliest
            N = (today - start).days + 1
        else:
            N = n
            start = today - timedelta(days=N - 1)
        days = [start + timedelta(days=i) for i in range(N)]
        vals = [int(df.get(d, 0) or 0) for d in days]
        goals = [goal_seconds(snap, d) for d in days]
        total = sum(vals)
        active = [v for v in vals if v > 0]
        n_active = len(active)
        avg = total // n_active if n_active else 0
        cons = int(round(n_active * 100 / N)) if N > 0 else 0
        best_v = 0
        best_day = None
        for d, v in zip(days, vals):
            if v > best_v:
                best_v, best_day = v, d
        goal_today = goal_seconds(snap, today)
        goal_short = fmt_goal_short(goal_today)

        lines: list[Text] = [Text("")]

        # ---- range selector
        sel = Text()
        for i, (lab, _) in enumerate(self.RANGES):
            if i:
                sel.append("   ")
            sel.append(lab, style=f"bold {BLUE} underline" if i == idx else MUTED)
        hint = Text("←/→ range", style=DIM)
        lines.append(spread(sel, hint, W))

        lines.append(Text(""))

        # ---- summary strip (5 columns)
        stat_w = max(6, (W - 12) // 5)
        avg_label = "AVG / ACTIVE DAY" if stat_w >= 16 else "AVG/ACTIVE DAY"
        if goal_short:
            total_sub = f"goal {goal_short} / day"
        else:
            total_sub = "no goal set"
        cols = [
            ("TOTAL", Text(fmt_duration(total), style=S_VAL), Text(total_sub, style=MUTED)),
            (
                avg_label,
                Text(fmt_duration(avg) if n_active else "—", style=S_VAL),
                Text(plural(n_active, "active day") if n_active else "no active days", style=MUTED),
            ),
            (
                "BEST DAY",
                Text(fmt_duration(best_v) if best_day else "—", style=S_VAL),
                Text(fmt_day_short(best_day) if best_day else "no focus yet", style=MUTED),
            ),
            (
                "ACTIVE DAYS",
                Text(f"{n_active} / {N}", style=S_VAL),
                Text("with focus", style=MUTED),
            ),
            (
                "CONSISTENCY",
                Text(f"{cons}%", style=S_VAL),
                Text("active ÷ range", style=MUTED),
            ),
        ]
        col_w = stat_w
        sep = cat(Text(" "), Text("│", style=HAIR), Text(" "))
        for ri in range(3):
            line = Text()
            for ci, (lab, val, sub) in enumerate(cols):
                if ci:
                    line.append(sep)
                cell = Text(lab, style=S_LABEL) if ri == 0 else (val if ri == 1 else sub)
                line.append(fit(cell, col_w, ellipsis=True))
            lines.append(fit(line, W))

        lines.append(Text(""))
        chart_h = max(3, min(8, H - 16))

        # ---- bucketed daily focus bars
        goal_label = f"goal {goal_short}" if goal_short else ""
        gutter = (len(goal_label) + 2) if goal_label else 0
        CW = max(10, W - gutter)
        M = max(1, min(N, CW))
        bvals: list[int] = []
        bgoals: list[int] = []
        bstart: list[date] = []
        for i in range(M):
            a = (i * N) // M
            b = ((i + 1) * N) // M
            if b <= a:
                b = a + 1
            bvals.append(sum(vals[a:b]))
            bgoals.append(sum(goals[a:b]))
            bstart.append(days[min(a, N - 1)])
        max_val = max([max(bvals), max(bgoals), 1])
        pitch = max(1, CW // M)
        if pitch >= 4:
            bar_w = max(1, min(7, pitch - 2))
        elif pitch == 3:
            bar_w = 2
        else:
            bar_w = 1
        gapx = max(0, pitch - bar_w)
        grid_w = M * pitch - gapx
        left_pad = max(0, (CW - grid_w) // 2)

        if N == 1:
            rng = f"{today.day} {MO[today.month - 1]} {today.year}"
        elif start.year == today.year:
            rng = f"{fmt_dm(start)} – {fmt_dm(today)}"
        else:
            rng = f"{fmt_dm(start)} {start.year} – {fmt_dm(today)} {today.year}"
        ann = rng
        if goal_short:
            ann += f"  ·  goal {goal_short}"
        if total == 0:
            ann += "  ·  no focus in range"
        lines.append(section_title("📊 DAILY FOCUS", ann, W))

        goal_y = None
        if goal_today > 0:
            goal_frac = goal_today / max_val * chart_h
            goal_y = min(chart_h - 1, max(0, int(goal_frac)))

        avg_daily: list[float] = []
        for di in range(N):
            if N <= 7:
                avg_daily.append(vals[di])
            else:
                win = vals[max(0, di - 6): di + 1]
                avg_daily.append(sum(win) / len(win))
        trend_points: list[tuple[float, float]] = []
        if max(vals) > 0:
            bucket_span = N / M
            for i in range(M):
                end_idx = min(N - 1, ((i + 1) * N) // M - 1)
                avg_bucket = avg_daily[end_idx] * bucket_span
                cx = left_pad + i * pitch + bar_w / 2
                cy = min(max_val, avg_bucket) / max_val * chart_h
                trend_points.append((cx, cy))
        trend_masks = (
            braille_line_masks(trend_points, CW, chart_h) if trend_points else []
        )

        for r in range(chart_h - 1, -1, -1):
            cells = [(" ", None)] * W
            for i in range(M):
                v, g = bvals[i], bgoals[i]
                x0 = left_pad + i * pitch
                if v > 0:
                    stl = S_GREEN if (g > 0 and v >= g) else S_BLUE
                    fill = v / max_val * chart_h - r
                    ch = None
                    if fill >= 1.0:
                        ch = "█"
                    elif fill > 0.04:
                        bi = int(round(fill * 8))
                        if bi >= 8:
                            ch = "█"
                        elif bi >= 1:
                            ch = VBLOCKS[bi]
                    if ch:
                        for dx_ in range(bar_w):
                            pos = x0 + dx_
                            if 0 <= pos < CW:
                                cells[pos] = (ch, stl)
                elif r == 0:
                    for dx_ in range(bar_w):
                        pos = x0 + dx_
                        if 0 <= pos < CW:
                            cells[pos] = ("▁", DIM)
            if goal_y is not None and r == goal_y:
                for pos in range(CW):
                    if cells[pos][0] == " ":
                        cells[pos] = ("┄", DIM_ORANGE)
                if goal_label:
                    lx = CW + 1
                    if lx + len(goal_label) > W:
                        lx = W - len(goal_label)
                    overlay(cells, lx, goal_label, ORANGE)
            if trend_masks:
                apply_braille_row(cells, trend_masks[r], MUTED)
            lines.append(render_cells(cells))

        # ---- x axis labels
        cand: list[tuple[int, str, bool]] = []
        if N <= 7:
            for i in range(M):
                cand.append((i, fmt_day_short(bstart[i]), bstart[i] == today))
        elif N <= 31:
            idxs = list(range(0, M, 5))
            if idxs[-1] != M - 1:
                idxs.append(M - 1)
            for i in idxs:
                cand.append((i, f"{bstart[i].day:02d} {MO[bstart[i].month - 1]}", bstart[i] == today))
        elif N <= 90:
            idxs = list(range(0, M, 14))
            if M - 1 - idxs[-1] >= 6:
                idxs.append(M - 1)
            for i in idxs:
                cand.append((i, f"{bstart[i].day:02d} {MO[bstart[i].month - 1]}", bstart[i] == today))
        else:
            prev_m = None
            multi_year = bstart[0].year != today.year
            for i in range(M):
                d = bstart[i]
                key = (d.year, d.month)
                if key != prev_m:
                    txt = f"{MO[d.month - 1]} {str(d.year)[2:]}" if multi_year else MO[d.month - 1]
                    cand.append((i, txt, False))
                    prev_m = key
            if N <= 130:
                cand.append((M - 1, f"{today.day:02d} {MO[today.month - 1]}", True))
        ac = [(" ", None)] * W
        last_end = -10
        for i, text, is_today in cand:
            if len(text) > CW:
                continue
            center = left_pad + i * pitch + bar_w // 2
            sx = center - len(text) // 2
            sx = max(0, min(CW - len(text), sx))
            if sx > last_end + 1:
                overlay(ac, sx, text, f"bold {BLUE}" if is_today else MUTED)
                last_end = sx + len(text) - 1
        lines.append(render_cells(ac))

        lines.append(Text(""))

        # ---- bottom three ledger columns
        usable = W - 6
        c1 = max(16, int(round(usable * 0.34)))
        c2 = max(12, int(round(usable * 0.25)))
        c3 = max(10, usable - c1 - c2)
        bottom_rows = 5

        # last 5 weeks (Monday-start, ending with the current week) heat strips
        ws = today - timedelta(days=today.weekday())
        weeks = [ws - timedelta(days=7 * k) for k in range(4, -1, -1)]
        wk_vals = []
        for w0 in weeks:
            tot = sum(int(df.get(w0 + timedelta(days=i), 0) or 0) for i in range(7))
            gs = sum(goal_seconds(snap, w0 + timedelta(days=i)) for i in range(7) if w0 + timedelta(days=i) <= today)
            wk_vals.append((w0, tot, gs))
        wk_lab_w = 7  # "This wk"
        wk_val_w = max([len(fmt_duration(t)) for _, t, _ in wk_vals] + [3])
        col1 = [Text("📅 LAST 5 WEEKS · MTWTFSS", style=S_HEAD)]
        for w0, tot, gs in wk_vals:
            is_cur = w0 == ws
            met_w = gs > 0 and tot >= gs
            if is_cur:
                lab_t = Text("This wk", style=S_BLUE)
            else:
                lab_t = Text(f"{w0.day:02d} {MO[w0.month - 1]}", style=S_FG if tot > 0 else MUTED)
            strip = Text()
            for day_i in range(7):
                d = w0 + timedelta(days=day_i)
                secs = int(df.get(d, 0) or 0)
                gsec = goal_seconds(snap, d) if d <= today else 0
                lvl = _week_heat_level(secs, gsec)
                strip.append(_HEAT_GLYPHS[lvl], style=_HEAT_STYLES[lvl])
            vtxt = fmt_duration(tot)
            vstyle = (f"bold {GREEN}" if met_w else S_VAL) if tot > 0 else MUTED
            val_t = fit(Text(vtxt, style=vstyle), wk_val_w, "right")
            lab_fit = fit(lab_t, wk_lab_w, ellipsis=True)
            col1.append(
                spread(cat(lab_fit, Text(" "), strip), val_t, c1)
            )

        # last 4 months
        month_keys = []
        for k in range(3, -1, -1):
            yy, mm = today.year, today.month - k
            while mm <= 0:
                mm += 12
                yy -= 1
            month_keys.append((yy, mm))
        mo_vals = []
        for yy, mm in month_keys:
            ndays = calendar.monthrange(yy, mm)[1]
            tot = 0
            gs = 0
            for dd in range(1, ndays + 1):
                d = date(yy, mm, dd)
                if d > today:
                    break
                tot += int(df.get(d, 0) or 0)
                gs += goal_seconds(snap, d)
            mo_vals.append((yy, mm, tot, gs))
        mo_max = max([t for _, _, t, _ in mo_vals] + [1])
        mo_labels = [
            MO[mm - 1] if yy == today.year else f"{MO[mm - 1]} {str(yy)[2:]}"
            for yy, mm, _, _ in mo_vals
        ]
        mo_lab_w = max(len(s) for s in mo_labels)
        mo_val_w = max([len(fmt_duration(t)) for _, _, t, _ in mo_vals] + [3])
        col2 = [Text("🗓️ LAST 4 MONTHS", style=S_HEAD)]
        for (yy, mm, tot, gs), lab in zip(mo_vals, mo_labels):
            met_m = gs > 0 and tot >= gs
            vtxt = fmt_duration(tot)
            vstyle = (f"bold {GREEN}" if met_m else S_VAL) if tot > 0 else MUTED
            bstyle = f"bold {GREEN}" if met_m else (f"bold {BLUE}" if tot > 0 else DIM)
            col2.append(
                _hbar_row(
                    lab, vtxt, c2, tot / mo_max, bstyle,
                    label_style=S_FG if tot > 0 else MUTED,
                    value_style=vstyle, label_w=mo_lab_w, val_w=mo_val_w,
                )
            )

        # labels in range/all-time (from snapshot.label_seconds)
        labs = sorted(
            (
                (str(k).strip(), int(v or 0))
                for k, v in (snap.label_seconds or {}).items()
                if str(k).strip() and int(v or 0) > 0
            ),
            key=lambda kv: (-kv[1], kv[0]),
        )
        untagged = int(snap.untagged_seconds or 0)
        lab_rows: list[tuple[str, int, bool]] = [(name, secs, True) for name, secs in labs[:4]]
        lab_rows.append(("Untagged", untagged, False))
        lab_max = max([s for _, s, _ in lab_rows] + [1])
        lab_val_w = max([len(fmt_duration(s)) for _, s, _ in lab_rows] + [3])
        max_name = max(len(name) for name, _, _ in lab_rows)
        lab_lab_w = max(4, min(max_name, 14, max(4, c3 - lab_val_w - 12)))
        col3 = [Text("🏷️ LABELS", style=S_HEAD)]
        for name, secs, is_named in lab_rows:
            vtxt = fmt_duration(secs)
            if secs > 0:
                vstyle = S_VAL
                bstyle = f"bold {BLUE}" if is_named else f"bold {MUTED}"
            else:
                vstyle = MUTED
                bstyle = DIM
            col3.append(
                _hbar_row(
                    name, vtxt, c3, secs / lab_max, bstyle,
                    label_style=S_FG if secs > 0 else MUTED,
                    value_style=vstyle, label_w=lab_lab_w, val_w=lab_val_w,
                )
            )
        if not labs and len(col3) < 1 + bottom_rows:
            while len(col3) < 2:
                col3.append(Text(""))
            if c3 >= 39:
                hint_txt = "Label sessions in cadence to split this"
            elif c3 >= 34:
                hint_txt = "Label sessions in cadence to split"
            else:
                hint_txt = "Label cadence sessions to split"
            col3.append(fit(Text(hint_txt, style=MUTED), c3, ellipsis=True))

        # normalise all three columns to 1 heading + bottom_rows rows
        for col in (col1, col2, col3):
            while len(col) < 1 + bottom_rows:
                col.append(Text(""))
            del col[1 + bottom_rows:]

        rule = Text("│", style=HAIR)
        for i in range(1 + bottom_rows):
            line = cat(
                fit(col1[i], c1), Text(" "), rule, Text(" "),
                fit(col2[i], c2), Text(" "), rule, Text(" "),
                fit(col3[i], c3),
            )
            lines.append(fit(line, W))

        return page_frame(lines, self.size.width, H)
