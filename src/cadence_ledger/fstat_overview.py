"""Overview page: today vs goal, stats, 14-day chart, recent sessions."""

from __future__ import annotations

from datetime import timedelta

from rich.text import Text

from .fstat_ui import (
    BLUE,
    DIM,
    DIM_ORANGE,
    GREEN,
    HAIR,
    MUTED,
    ORANGE,
    S_BLUE,
    S_FG,
    S_GREEN,
    S_HEAD,
    S_LABEL,
    S_MUTED,
    S_VAL,
    VBLOCKS,
    Page,
    apply_braille_row,
    braille_line_masks,
    cat,
    fit,
    fmt_day_long,
    fmt_day_short,
    fmt_dm,
    fmt_duration,
    fmt_goal_short,
    fmt_range_hm,
    fractional_gauge,
    goal_seconds,
    hero_rows,
    hero_time_str,
    overlay,
    page_frame,
    plural,
    render_cells,
    section_title,
    source_tag,
)


class OverviewPage(Page):
    def required_state(self, st) -> bool:
        return st.snapshot is not None

    def render_body(self, st, snap, W: int, H: int) -> Text:
        today = snap.today
        df = snap.daily_focus
        tfocus = int(df.get(today, 0) or 0)
        goal_s = goal_seconds(snap, today)
        met = goal_s > 0 and tfocus >= goal_s
        tstyle = S_GREEN if met else (S_BLUE if tfocus > 0 else S_MUTED)

        lines: list[Text] = [Text("")]

        # ---- hero: today's time vs goal
        right_w = 38 if W >= 104 else 30
        left_w = W - right_w - 3
        n_today = int(snap.daily_count.get(today, 0) or 0)
        l0 = cat(
            Text("🎯 TODAY", style=S_VAL),
            Text("  ·  " + fmt_day_long(today), style=MUTED),
            Text("  ·  " + plural(n_today, "session"), style=MUTED),
        )
        l0 = fit(l0, left_w, ellipsis=True)
        brows = hero_rows(hero_time_str(tfocus), tstyle, left_w)
        if st.live:
            pomodoro_live = st.live.count(":") == 1
            live_style = self.app.live_style()
            live = cat(
                Text("🍅 " if pomodoro_live else "⏱️ ", style=live_style),
                Text("pomodoro  " if pomodoro_live else "stopwatch running  ", style=MUTED),
                Text(st.live, style=live_style),
                Text("  (unsaved)", style=MUTED),
            )
            live = fit(live, left_w, ellipsis=True)
        else:
            live = Text("")
        left_rows = [l0] + brows + [live, Text("")]

        r0 = fit(Text("🎯 TODAY'S GOAL", style=S_LABEL), right_w, "right")
        if goal_s > 0:
            pct = int(round(tfocus * 100 / goal_s))
            pct_txt = f"{min(999, pct)}%"
            pstyle = S_GREEN if met else (S_BLUE if tfocus > 0 else S_MUTED)
            pblock = hero_rows(pct_txt, pstyle, right_w, "right")
        else:
            pblock = [Text(""), fit(Text("—", style=S_MUTED), right_w, "right"), Text("")]
        goal_line = fit(
            cat(
                Text(fmt_duration(tfocus), style=S_FG),
                Text(" / ", style=MUTED),
                Text(fmt_duration(goal_s), style=S_FG),
                Text(" goal", style=MUTED),
            ),
            right_w,
            "right",
        )
        rail_w = min(right_w, 34)
        rail_ratio = (tfocus / goal_s) if goal_s > 0 else 0.0
        rail = fractional_gauge(
            rail_ratio,
            rail_w,
            S_GREEN if met else S_BLUE,
            track_style=DIM,
        )
        rail = fit(rail, right_w, "right")
        right_rows = [r0] + pblock + [goal_line, rail]
        for r in range(6):
            lines.append(cat(fit(left_rows[r], left_w), Text("   "), fit(right_rows[r], right_w)))

        # ---- empty ledger welcome state
        total_all = sum(int(v or 0) for v in df.values())
        empty = (not snap.work_sessions) and total_all <= 0
        if empty:
            lines.append(Text(""))
            guide = [
                Text("  🌱 No focus sessions yet", style=S_VAL),
                Text("  Finish a focus block and it will land in this ledger.", style=MUTED),
                Text(""),
                cat(
                    Text("  Start with   ", style=MUTED),
                    Text("⏱️ cadence", style=S_VAL),
                    Text("   — stopwatch, labels & pomodoro", style=MUTED),
                ),
            ]
            for g in guide:
                lines.append(fit(g, W, ellipsis=True))
            return page_frame(lines, self.size.width, H)

        # ---- stat strip (4 columns separated by hairlines)
        habits = st.habits
        if habits is not None:
            cur, longest = habits.all_done_streaks(today)
            streak_val = Text(plural(cur, "day"), style=S_GREEN if cur > 0 else S_MUTED)
            streak_sub = Text(f"longest {plural(longest, 'day')}", style=MUTED)
        else:
            streak_val = Text("—", style=S_MUTED)
            streak_sub = Text("habits unavailable", style=MUTED)
        week_start = today - timedelta(days=today.weekday())
        week_total = sum(int(df.get(week_start + timedelta(days=i), 0) or 0) for i in range(7))
        last_week = sum(int(df.get(week_start - timedelta(days=7 - i), 0) or 0) for i in range(7))
        diff = week_total - last_week
        if (week_total == 0 and last_week == 0) or abs(diff) < 60:
            delta_txt, delta_style = "same as last wk", MUTED
        elif diff > 0:
            delta_txt, delta_style = f"+{fmt_duration(diff)} vs last wk", GREEN
        else:
            delta_txt, delta_style = f"-{fmt_duration(-diff)} vs last wk", MUTED
        active_days = [d for d, v in df.items() if v and v > 0]
        n_active = len(active_days)
        avg = (total_all // n_active) if n_active else 0
        if n_active:
            since_txt = f"since {fmt_day_short(min(active_days))}"
        else:
            since_txt = "no focus yet"
        cols = [
            (
                "🔥 CURRENT STREAK",
                streak_val,
                streak_sub,
            ),
            (
                "📅 THIS WEEK",
                Text(fmt_duration(week_total), style=S_VAL),
                Text(delta_txt, style=delta_style),
            ),
            (
                "🏆 ALL-TIME",
                Text(fmt_duration(total_all), style=S_VAL),
                Text(since_txt, style=MUTED),
            ),
            (
                "📈 AVG / ACTIVE DAY",
                Text(fmt_duration(avg) if n_active else "—", style=S_VAL),
                Text(plural(n_active, "active day"), style=MUTED),
            ),
        ]
        col_w = max(4, (W - 9) // 4)
        sep = cat(Text(" "), Text("│", style=HAIR), Text(" "))
        for ri in range(3):
            line = Text()
            for ci, (label, val, sub) in enumerate(cols):
                if ci:
                    line.append(sep)
                cell = Text(label, style=S_LABEL) if ri == 0 else (val if ri == 1 else sub)
                line.append(fit(cell, col_w, ellipsis=True))
            lines.append(fit(line, W))

        # ---- last 14 days chart
        lines.append(Text(""))
        days = [today - timedelta(days=13 - i) for i in range(14)]
        vals = [int(df.get(d, 0) or 0) for d in days]
        goals = [goal_seconds(snap, d) for d in days]
        max_val = max([max(vals), max(goals), 1])
        goal_label = f"goal {fmt_goal_short(goal_s)}" if goal_s > 0 else ""
        gutter = (len(goal_label) + 2) if goal_label else 0
        CW = max(10, W - gutter)
        pitch = max(1, CW // 14)
        if pitch >= 4:
            bar_w = max(1, min(5, pitch - 2))
        elif pitch == 3:
            bar_w = 2
        else:
            bar_w = 1
        gap = max(0, pitch - bar_w)
        grid_w = 14 * pitch - gap
        left_pad = max(0, (CW - grid_w) // 2)
        met_count = sum(1 for v, g in zip(vals, goals) if g > 0 and v >= g)

        body_h = H
        if body_h >= 23:
            min_recent = 3
        elif body_h >= 22:
            min_recent = 2
        elif body_h >= 21:
            min_recent = 1
        else:
            min_recent = 0
        reserve = (min_recent + 2) if min_recent else 0
        chart_h = max(4, min(7, body_h - 13 - reserve))
        available_recent = body_h - 13 - chart_h - 2
        recent_n = max(0, min(len(snap.work_sessions), available_recent))

        ann = f"{fmt_dm(days[0])} – {fmt_dm(today)}"
        if goal_label:
            ann += f"  ·  goal {fmt_goal_short(goal_s)}"
        ann += f"  ·  {met_count} of 14 met"
        lines.append(section_title("📈 LAST 14 DAYS", ann, W))

        goal_y = None
        if goal_s > 0:
            goal_frac = goal_s / max_val * chart_h
            goal_y = min(chart_h - 1, max(0, int(goal_frac)))

        trend_points: list[tuple[float, float]] = []
        if max(vals) > 0:
            for i in range(14):
                window = vals[max(0, i - 2): i + 1]
                avg_v = sum(window) / len(window)
                cx = left_pad + i * pitch + bar_w / 2
                trend_points.append((cx, avg_v / max_val * chart_h))
        trend_masks = (
            braille_line_masks(trend_points, CW, chart_h) if trend_points else []
        )

        for r in range(chart_h - 1, -1, -1):
            cells = [(" ", None)] * W
            for i in range(14):
                v, g = vals[i], goals[i]
                x0 = left_pad + i * pitch
                if v > 0:
                    stl = S_GREEN if (g > 0 and v >= g) else S_BLUE
                    fill = v / max_val * chart_h - r
                    ch = None
                    if fill >= 1.0:
                        ch = "█"
                    elif fill > 0.04:
                        idx = int(round(fill * 8))
                        if idx >= 8:
                            ch = "█"
                        elif idx >= 1:
                            ch = VBLOCKS[idx]
                    if ch:
                        for dx in range(bar_w):
                            pos = x0 + dx
                            if 0 <= pos < CW:
                                cells[pos] = (ch, stl)
                elif r == 0:
                    for dx in range(bar_w):
                        pos = x0 + dx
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

        lc = [(" ", None)] * W
        for i, d in enumerate(days):
            x0 = left_pad + i * pitch
            lab = f"{d.day:02d}"
            lx = x0 + max(0, (bar_w - len(lab)) // 2)
            overlay(lc, lx, lab, f"bold {BLUE} underline" if i == 13 else MUTED)
        lines.append(render_cells(lc))

        # ---- recent completed sessions
        if recent_n > 0 and snap.work_sessions:
            lines.append(Text(""))
            lines.append(fit(Text("🕘 RECENT", style=S_HEAD), W))
            rec = list(reversed(snap.work_sessions[-recent_n:]))
            for s in rec:
                dur_w, tag_w = 7, 7
                lab_w = max(4, W - (10 + 2 + 11 + 2 + dur_w + 2 + 2 + tag_w))
                label = s.label.strip() if s.label else ""
                lab = Text(label, style=S_FG) if label else Text("—", style=S_MUTED)
                row = cat(
                    fit(Text(fmt_day_short(s.end.date()), style=MUTED), 10),
                    Text("  "),
                    Text(fmt_range_hm(s.start, s.end), style=S_FG),
                    Text("  "),
                    fit(Text(fmt_duration(s.duration_seconds), style=S_VAL), dur_w, "right"),
                    Text("  "),
                    fit(lab, lab_w, ellipsis=True),
                    Text("  "),
                    fit(Text(source_tag(s), style=MUTED), tag_w, "right"),
                )
                lines.append(fit(row, W))

        return page_frame(lines, self.size.width, H)
