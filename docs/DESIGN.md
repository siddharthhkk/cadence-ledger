# cadence-ledger — visual system

**World: personal focus ledger.** A quiet instrument on a dark desk: exact
monospace data, two weights of meaning, hairline rules, one family of numerals,
and color only where it carries information. Small playful emoji accents give
each page a little character without turning the ledger into decoration. Not a
web dashboard in a terminal.

## Palette (Carbon Ember, kitty)

| Token | Hex | Use |
| --- | --- | --- |
| Background | `#111111` | Carbon ground, every surface |
| Foreground | `#ededeb` | Warm off-white values, primary rows, active labels |
| Muted | `#a0a0a0` | Labels, metadata, inactive days, footer hints, braille trend overlay |
| Dim | `#6a6a6a` | Zero bars, empty rails, axis ticks, hairline text |
| Hairline | `#262626` | Section rules, column dividers, panel seam |
| Key | `#d0d0ce` | Footer key names |
| Blue | `#9db4e8` | Active page / range / selection, focus below goal, live chip |
| Green | `#99ffe4` | Goal met, completed work, done habits, positive streak / delta |
| Orange | `#ffc799` | Goal tick / goal line, warnings, incomplete work, error emphasis |
| Red | `#ff8080` | Reserved for destructive/error emphasis |
| Dim orange | `#8a6a4c` | Goal-line dashes (`┄`) |
| Pulse | `#f5f2ec` | Live-chip, status-dot, and current-cycle-dot pulse mix target |

Heat tiles (Calendar) — goal-relative five levels on the carbon ground:
`0` bg `#181818` / fg `#707070`; `1` bg `#1e2b28` / fg `#d8d6d2`; `2` bg
`#2a4a42` / fg `#f0efec`; `3` bg `#4f9184` / fg `#0e1412` (dark flip); `4` bg
`#99ffe4` / fg `#0e1412`; future bg `#151515` / fg `#4a4a4a`. Trends
`LAST 5 WEEKS` heat ink ramp: `·` DIM, `░ #5d8f84`, `▒ #75b3a6`, `▓ GREEN`,
`█ bold #c7fff4`.

Semantic rules: green (peppermint) means goal met or completed work/habit;
blue (slate-periwinkle) means current selection or focus that has not yet met
the goal; orange (peach) marks goals, warnings, and incomplete work; muted
gray is metadata; red (coral) is reserved for errors. Nothing is colored
decoratively.

## Type and numerals

- Single family: terminal monospace. Hierarchy comes from weight, caps labels,
  and space — not font mixing or borders.
- Section headings are small bold muted caps (`📈 LAST 14 DAYS`, `⏱️ TIMELINE`,
  `✅ HABITS`, `🏷️ LABELS`) above their content, with more space above a
  heading than below it.
- Numerals are the hero: a compact 3-row digit grid (`0–9` on a uniform
  4-column by 3-row block-glyph cell). Units (`h`, `m`, `%`, `<`) are crisp
  normal-size monospace characters on the baseline beside the large digits, not
  giant glyphs. For example `3h 20m` renders large `3`, small `h`, large `20`,
  small `m`; `111%` renders large `111`, small `%`. If a value does not fit or
  is unsupported, a plain-text baseline fallback keeps the same 3-row slot.
- Durations: `3h 00m`, `45m`, `0m`; `<1m` only for positive sub-minute values.
  Units stay attached to numbers; separators are spaced en/em dashes or `·`.
- Playful emoji landmarks: header wordmark `✦` and page icons
  (`🎯 Overview`, `📊 Trends`, `🗓️ Calendar`, `✅ Habits`, `📝 Daily`,
  `📋 Monthly`), header date `🗓️`,
  live chip `⏱️`, error `⚠️`; Overview `🎯 TODAY`, `🎯 TODAY'S GOAL`,
  `🔥 CURRENT STREAK`, `📅 THIS WEEK`, `🏆 ALL-TIME`, `📈 AVG / ACTIVE DAY`,
  `📈 LAST 14 DAYS`, `🕘 RECENT`, `🌱` empty state; Trends `📊 DAILY FOCUS`,
  `📅 LAST 5 WEEKS`, `🗓️ LAST 4 MONTHS`, `🏷️ LABELS`; Calendar `🗓️` month
  title/panel, `🎨 INTENSITY`, `✅ HABITS`, `• TODAY`/`• MONTH` summary rows,
  plain `<name>` main rows, `⏱️ TIMELINE`,
  `📋 SESSIONS`, `📅 LAST 7 DAYS`, `🎯 MONTHLY GOALS`,
  `🌙`/`🌱` empty lines; Habits `• MAIN HABITS`, `✅ HABITS`,
  `💧 WATER`, `📅 LAST 7 DAYS`, `🌱` empty states; Daily
  `📝 TASKS`, `↪` carried suffix, `🌱` empty states; Monthly
  `🎯 MONTHLY GOALS`, `🌱` empty states; Calendar Water row `💧 Water`;
  TooSmall `📐`. Emoji are accents, never
  the only carrier of meaning. Use Rich cell widths (with `️` variation
  selectors on text-default emoji such as `🗓️`, `🏷️`, `⏱️`) for all layout,
  truncation, and click hitboxes.

## Layout

```
header (2 rows: row 0 ✦ LEDGER + focus ledger tagline at ≥104 cols + icon nav; row 1 🗓️ date + chip)
hairline
page (full width, 2-cell side margins, fixed composition)
hairline
footer (1 row: contextual key hints; 2-space gaps, 1-space fallback when tight)
```

- One composition per page, built to fit without page scroll at 118×32; it
  degrades by dropping secondary rows at smaller heights, never by clipping or
  shrinking below 90×26. At 90×26 it stays readable and exact-height.
- Footer hints use 2-space separators when they fit, falling back to 1-space
  separators so all keys fit at 90 columns. `[` / `]` step through pages in
  order and stop at the first/last page (no wrapping; the edge is the page
  list length, so new pages extend navigation automatically).
- Header row 0 shows the muted `focus ledger` tagline beside `✦ LEDGER` only
  at 104 columns and wider; narrower widths (including 90×26) drop just the
  tagline so all six emoji page tabs stay visible and clickable. Page order is
  Overview → Trends → Calendar → Habits → Daily → Monthly.
- Only the session list in the Calendar side day panel scrolls; all other
  content is fixed composition.
- Charts are terminal-native: solid block bars (`█`), fractional columns
  (`▁▂▃▄▅▆▇`), baseline ticks (`▁` dim), goal thresholds (`┄` in dim orange with
  an orange `goal 3h` annotation), and sparse axis labels. Today's bar label is
  bold blue underlined. A muted (`#a0a0a0`) braille rolling-average line is
  overlaid on the Overview and Trends charts using 2×4-dot braille cells; it
  only paints empty/baseline cells so solid bars, partial bar caps, and the
  orange goal line always stay on top (Trends: raw line on 7d, 7-day trailing
  average otherwise; Overview: 3-day trailing average).
- Overview stat strip and Trends summary strip keep their exact rows and
  columns with plain value rows (no decorative glyphs). Overview's
  `🔥 CURRENT STREAK` and Calendar's `CURRENT / LONGEST STREAK` count
  all-regular-habits-done days (at least one active regular habit, all active
  regular habits checked; main habits excluded; linked habits bring in the
  focus-goal condition; zero-active days never count; yesterday grace for
  current; `—` / `--` when habits data is unavailable); Cadence's own streak
  stat stays focus-only. Below the Overview
  charts, the `🕘 RECENT` list fills the remaining page height with the newest
  completed work sessions first, capped by the number of available sessions
  (so 90×26 keeps its 1 row, 118×32 shows 5, and taller windows show more).
  Goal rails (Overview
  under the hero, Calendar day rail, Calendar monthly block, Daily page bar,
  Habits water gauge, Monthly page bar)
  share the fractional gauge idiom:
  `█` fill, eighth-block cap (`▏▎▍▌▋▊▉`), dashed `╌` track, and `┊` quarter
  ticks when width ≥ 24; blue in progress, green when met/all done.
- Trends' bottom three-column ledger keeps `LAST 5 WEEKS`, `LAST 4 MONTHS`,
  `LABELS`. `LAST 5 WEEKS` rows are 5×7 week heat strips (Mon→Sun, contiguous
  glyphs `· ░ ▒ ▓ █` over a green ink ramp keyed to Calendar's five
  goal-relative levels; zero/future days are dim `·`) with the same week label
  and right-aligned weekly total; the heading appends a muted `· MTWTFSS`
  order cue. `LAST 4 MONTHS` and `LABELS` keep their horizontal bars.
- Calendar month view: five filled-cell levels computed against each day's
  goal (`0` no focus, `1` <50%, `2` <100%, `3` <150%, `4` ≥150%). Today is
  bracketed `[23]`; future days are dim; the selected day carries a `▸` cursor
  and bold underline in addition to tile color. Non-future tiles with active
  habits show a compact `done/total` mark beneath the day number (row-aware
  for 2-row and 3-row tiles); all-done marks are bold underlined. Days with no
  active habits and future days show no mark. Swatches in the legend use the
  exact tile colors.
- Calendar layout keeps the month grid on the left and switches the right side
  panel between two modes. Below the month grid, a pinned monthly-goal block
  shows `🎯 MONTHLY GOALS` with `done / total done · percent` and a full
  grid-width fractional gauge (blue in progress, green when all done, dim
  track when empty).
  Three rows are reserved for this block before sizing the grid, so five- and
  six-week months still fit at 90×26 without clipping. Clicking the block opens
  the Monthly page on that same month; the block stays visible in day detail.
  In month overview it shows the month total hero, active days, average, goals
  met, all-regular-habits streaks, intensity legend, and a compact
  `✅ HABITS` summary: bulleted habit summary rows `• TODAY` (regular done/total)
  and `• MONTH` (days where every active regular habit was done / total days in
  the month; days with no active regular habit and future days never count),
  then plain non-bulleted `<name>` rows for main habits showing checked days /
  total days in that month (`this month` or the displayed `Mon YYYY`; long names
  truncate while progress and period stay visible), then a `💧 Water` row with
  its droplet icon beneath them showing goal-met days / total days in that
  month with the same period wording and muted/val/green styling. Tight heights
  drop interior blank rows first, then cap extra main rows with an explicit
  `+N more main habits` line while keeping the pinned Water row visible.
  Clicking a day or pressing
  `Enter` switches the side panel to that day's detail while the grid stays
  visible; `Esc` or a month change returns to the month overview. Calendar and
  Monthly browse any past month up to the current month. Every month uses the
  normal live summary: month hero, active days, average, goals met, all-regular
  habit streaks, intensity legend, and a `💧 Water` row beneath the main-habit
  rows (`0 / days` until water is logged).
- Calendar side day panel: day header with session count, focused-time hero,
  percent of goal, goal status, a fractional gauge rail, a compact 24-hour timeline
  (1/2/3 rows depending on height) with hour axis, a read-only `✅ HABITS`
  section, and a scrollable session list. Active main habits appear first as
  separate `• [x]/[ ] Name` items, followed by regular `[x]/[ ] names`
  (goal-linked regular rows append a muted `🎯` after the name); both
  are capped with an explicit `+N more` when busy, and optional blank spacing
  compacts to keep at least three session rows visible. Timeline shows
  completed work in green, incomplete work `▒` orange, and breaks `░` drawn on
  top in gray. At narrow widths the inline legend abbreviates incomplete to
  `inc`. Session rows keep time, duration, label, and source tag; incomplete
  work uses an orange `!` suffix on its source tag and stays non-color-only.
- Habits page: selected-day header with `today` marker and regular done/total.
  Above the regular checklist is a `• MAIN HABITS` section (`m add`
  annotation) with one selectable tick/untick row per main habit: `▸` cursor,
  `[x]`/`[ ]` (or muted `[·]` before creation), and name — no monthly or
  streak text on this page (those counts live only in Calendar's month
  overview). Many main rows window around the selection with
  `… +N more main habits`. Regular checklist rows are `[x]` / `[ ]` + name
  (goal-linked rows append a muted `🎯` after the name; their check is derived
  from reaching that day's daily focus goal, `g` toggles the link, and `Space`
  only shows an auto-managed notice while linked; only one active habit can
  be linked — `g` on another shows a notice naming the linked habit and
  changes nothing); selected row carries `▸`, bold blue underline, and a blue
  name; reorder mode
  marks the moving row with `↕` and heading `reordering · Enter save`. Inline
  editors (`Add habit:`, `Rename habit:`, `Add main habit:`, `Rename main:`)
  show a visible cursor and `Enter save · Esc cancel` Hints, with errors
  in-place. The Habits footer reads `g link` for linking/unlinking the selected
  regular habit to the daily goal and `m main` for adding another main habit.
  Day browsing and selection allow any past day up to today. A 3-row
  `📅 LAST 7 DAYS` strip shows a rolling seven-day window ending on the selected
  day (`done/total` per day, dim `—` for days with no active regular habits; the
  range annotation spans the seven-day range). The strip and editor are anchored
  near the bottom; the list windows around the selection.
  Between the regular checklist/feedback and `📅 LAST 7 DAYS` is a 3-row
  `💧 WATER` block (spacer, heading, controls): heading left `💧 WATER`, right
  `1.25 / 2.00 L · 63%` plus `· w edit` (or `· read-only` on past days), green
  when the goal is met; controls ` − ` left, full fractional gauge in the
  middle, ` + ` right. `+`/`-` keys and clicking the left/right buttons adjust
  250 ml; `-` clamps at 0; exceeding the goal caps the bar full green while the
  readout shows the real amount and percentage (e.g. `2.25 / 2.00 L · 113%`).
  Buttons are blue on today and dim on read-only past days. Directly under the
  controls row is a full-content-width hairline rule (`─`, `HAIR` color), and
  `📅 LAST 7 DAYS` starts on the very next row; the old blank gap before the
  strip is replaced by this rule. Feedback/prompt lines sit above the water
  block so controls → rule → strip stay locked together even while editing or
  showing notices. Today only is editable: past days show their logged
  snapshot; blocked water actions show
  `Past days are read-only — ←/→ to today.` Clicking the goal readout or
  pressing `w` opens the `💧 WATER GOAL` stepper modal (`+`/`-` or `←/→` in
  250 ml steps, `Enter save · Esc cancel`, 0.25–10.00 L, default 2.00 L), with
  errors inside the overlay. Water hints stay inside the water block so the
  Habits footer remains exactly unchanged at 90 columns. Water load errors
  show a compact orange `● Couldn't load water log — press r to retry` in the
  block while habits keep working (Calendar's Water row shows `—`). The
  hairline separates the water tracker from the 7-day strip while removing the
  old Main Habits water summary keeps exact 90×26 fit; long regular lists
  continue to window around the selection.
- Daily page: selected-day header `🗓️ <Day D Mon YYYY>  ·  today` (or
  `· read-only` on past days) with right-aligned `done / total done` and a
  full-width fractional gauge (blue in progress, green when all done, dim
  empty track); no 7-day strip or stat block. Under the `📝 TASKS` heading
  (annotation `↑/↓ pick`, `reordering · Enter save`, or `read-only`), rows
  show a `▸` cursor (today only), `[x]`/`[ ]`, the task name, and a muted `↪`
  suffix when the task was carried from an earlier day; selected rows use bold
  blue underline and a blue name, done marks are green. `←/→` browses past
  days up to today (no future dates). Today is editable; past days are plain
  read-only rows with no cursor and compact footer
  `←/→ day · [ / ] pages · q quit` (blocked edit keys show a calm
  `Past days are read-only` notice). `↑/↓` picks, `Space` checks/unchecks,
  `Enter` starts reorder (`↕` marker, `↑/↓` move, `Enter` save, `Esc` cancel),
  `a` adds (duplicate names allowed), `e` renames, and `x` removes; inline
  `Add task:` / `Rename task:` prompts sit at the bottom with a block cursor,
  `Enter save · Esc cancel`, validation errors in place, and tail-cropping.
  Empty today shows `🌱 No tasks for today` with
  `Press a to add your first task.`; empty past days show `🌱 No tasks on
  <D Mon>.` with `Past days are read-only — ←/→ moves day.`. The list windows
  around the selection when it exceeds the available rows. Unfinished tasks
  from earlier days move automatically into today on load/refresh and at
  midnight (carried `↪`), appended after today's existing tasks in
  `(day, position, id)` order; completed tasks stay on their completion day,
  and skipped days collapse directly into today.
- Monthly page: month header `‹ 🗓️ <Month YYYY> › · this month` with
  right-aligned `done / total done · percent` and a full-width fractional
  gauge;
  `←/→` (and clickable arrows) browses past months up to the current month
  (no future navigation); `↑/↓` picks, `Space` checks, and `Enter` starts
  reorder (`↕` marker, `↑/↓` move, `Enter` save, `Esc` cancel). Rows mirror Habits (`▸` selection, `[x]`/`[ ]` marks, bold blue
  underline on the selected name). Under the `🎯 MONTHLY GOALS` section heading,
  empty months show a `🌱` guide; inline add/rename prompts sit at the bottom
  with a block cursor, `Enter save · Esc cancel`, validation errors in place,
  and tail-cropping. Each month owns an independent ordered list, and every
  reachable past month through the current month is editable. The list windows around the selection
  when it exceeds the available rows. Goals are auto-grouped by trailing `!`
  marks: 3+ (clamped to 3) first, then `!!`, `!`, and none; stored order is
  preserved within each group, new/renamed entries reclassify immediately, and
  reorder movement stays within the same group. In normal mode a muted
  four-line key sits bottom-right above the footer: `no !  small task`,
  `!  slightly longer`,
  `!!  takes time`, `!!!  bigger task`, aligned as a block against the right
  content edge. It is hidden while an inline prompt/error or notice occupies
  the bottom rows and returns when they clear. The marks are plain goal text;
  they do not change progress counting.
- The too-small state replaces the body with a centered `📐` resize message
  (plain phrase at tiny widths) and a single `q quit` hint behind a hairline.

## cadence focus timer (full-window)

`cadence` shares the ledger's Carbon Ember ground, two-cell side margins, hairline rules,
and full-window composition. It is one Python app with Stopwatch and Pomodoro
modes (`m` switches, pausing the active timer and preserving both states).

```
✦ CADENCE   focus timer                                       header row 0
🗓️ Wed 15 Jan 2025                                ▶ READY   header row 1
─────────────────────────────────────────────────────────────────────────
                           7-row giant clock
🍅 pomodoro · 25m work / 5m short / 15m long                 ● ◉ ○ ○
🎯 DAILY GOAL                          22% · 40m / 3h 00m goal
██████████████▎╌╌╌╌╌╌╌╌┊╌╌╌╌╌╌╌╌┊╌╌╌╌╌╌╌╌┊╌╌╌╌╌╌╌╌  fractional goal gauge
⏱️ FOCUSED TODAY │ ✅ SESSIONS TODAY │ 🔥 CURRENT STREAK │ 🏆 ALL-TIME FOCUS
  40m 00s        │   2 completed     │     3 days        │   1h 40m 00s
─────────────────────────────────────────────────────────────────────────
Space start/pause  +/- ±1m  n skip  p preset  r reset  c settings  m stopwatch  q quit
```

- Header: row 0 carries `✦` orange, bold `CADENCE`, and muted `focus timer`. Row 1
  pairs the muted `🗓️` date with a bold right-aligned state chip.
- Stopwatch: starts paused at `00:00:00`; status chips `▶ READY` muted,
  `● RUNNING` blue, `⏸ PAUSED` orange, `✎ SAVING — ENTER LABEL OR ESC` blue.
  While running the clock colon blinks (primary/muted, 1 Hz) and the status
  dot gently pulses; paused/ready/saving are static.
  `Space` start/pause, `+/-` ±1m, `r` reset, `s` save + inline optional label
  prompt, `q`/`c` cancel and quit, `m` Pomodoro. Sessions under 20s are not
  saved.
- Pomodoro: countdown uses the 7-row digits (`MM:SS`); the muted preset line
  `🍅 <preset> · <work>m work / <short>m short / <long>m long` is left-aligned
  with right-aligned cycle dots on the same row: `●` completed (green), `◉`
  current work session (blue, softly pulsing while running), `○` upcoming
  (dim); break phases show the completed count (long break = all green).
  Status chip shows just the phase (`▶/●/⏸ FOCUS`, `☕ SHORT BREAK`,
  `🌙 LONG BREAK`) — the old `· x / y` is gone; blue for running focus, green
  for running break, orange paused, muted ready.
  Work → Short Break → … → Long Break after the preset's session count; the
  next phase auto-advances and auto-starts on completion. Completed Work and
  break phases auto-save (source `pomodoro`); Work upserts `day_meta` and is
  auto-labelled with the active preset name; notifications obey the Pomodoro
  notifications toggle. `n` skips without saving, `p` cycles presets
  when paused, `+/-` adjusts the phase by ±1m, `r` resets the phase, `c` opens
  Pomodoro settings.
- Pomodoro settings overlay (`c` on Pomodoro): selected-row cursor `▸`, rows
  `PRESET`, `WORK`, `SHORT BREAK`, `LONG BREAK`, `SESSIONS BEFORE LONG BREAK`,
  `NOTIFICATIONS`; `↑/↓` field, `←/→` adjust, `Enter` edit a whole number,
  `s` atomically save both presets + active preset + notifications to
  `~/.config/cadence-ledger/pomodoro.toml`, `Esc` cancel. Inline edit uses the bottom
  prompt row with `Enter apply · Esc cancel`; validation errors stay in the
  overlay.
- Clock digits always use primary foreground; state is carried by the status
  chip. Goal and stats strips are shared by both modes; focused/all-time add
  current stopwatch elapsed or current work-phase elapsed live. The four-stat
  strip below the clock (`FOCUSED TODAY`, `SESSIONS TODAY`, `CURRENT STREAK`,
  `ALL-TIME FOCUS`) keeps its exact rows, widths, and wording.
- Daily goal gauge (both modes): full-width fractional gauge — `█` fill,
  eighth-block leading cap, dashed `╌` track, `┊` quarter ticks; blue in
  progress, green when met. The fill eases toward its target on the 0.2 s
  loop (0.35 lerp per tick, snapping within 0.05%).
- Footer hints adapt per mode with bold key names and muted labels, using
  2-space gaps with a 1-space fallback. Stopwatch label prompt uses
  `✎ Save session — Label (optional):` + tail-cropped label + blue `█` cursor +
  `Enter save · Esc cancel` (max 40 allowed characters).
- Below 90×26: calm `#111111` resize screen with
  `📐 Resize terminal to at least 90×26`, `current WxH`, hairline and `q quit`.
- Widths for emoji use Rich/wcwidth cells so frames stay exact at 118×32,
  100×28, and 90×26. `cadence` runs only while its TUI is open (no daemon); the KDE
  panel widget shows a muted `✦` spark when idle, a Carbon-orange `◷` ring
  while `cadence` is open but stopped or paused, and a Carbon-blue `◷` ring
  while the active timer is running (`/tmp/cadence-ledger.running` exists; live
  timer digits stay in its hover tooltip via `/tmp/cadence-ledger.txt`),
  launching `cadence` on click.
  Only one instance runs at a time (`flock` on
  `$XDG_RUNTIME_DIR/cadence-ledger.lock`, fallback `/tmp/cadence-ledger.lock`);
  a second launch prints `cadence is already running — close it first.`, sends
  a notification, and exits without entering the TUI.

## States and motion

- Empty focus ledger: Overview keeps the hero at `0m` and adds a `🌱` calm
  guide (`⏱️ cadence — stopwatch, labels & pomodoro`); Calendar side day panel shows
  `🌙 No sessions on this day`; Trends/Calendar show zeroed stats and empty
  rails.
- Empty habits: Habits page (`🌱 No habits yet`, placeholder `— No main habits
  yet · press m to add`) explains how to add; Calendar month shows no marks
  and a muted `— no habits` summary plus plain `MAIN — not set`; side day panel
  says `🌱 No habits active on this day`.
- Empty daily tasks: Daily page shows `🌱 No tasks for today` with
  `Press a to add your first task.`; empty past days show `🌱 No tasks on
  <D Mon>.` with the read-only hint. Unfinished tasks from earlier days carry
  into today with a muted `↪` on refresh and midnight rollover.
- Water states: an empty day shows `0.00 / 2.00 L · 0%` over a dim dashed
  quarter-tick gauge (or `0.00 / <live goal>` fallback if unlogged); meeting the
  goal turns the gauge and readout green; drinking more than the goal keeps the
  gauge full green while showing the actual amount and `>100%`; past days show
  their frozen goal snapshot with dim buttons and `read-only`; water load
  failures show the compact retry line in the Habits block and `—` in
  Calendar's Water row without disturbing habits.
- Month rollover: while Calendar or Monthly is showing the current month, a new
  month rolls them forward to it; browsing an earlier month keeps that month.
- Empty monthly goals: Monthly page shows `🌱 No monthly goals yet` with
  `Press a to add your first goal for <Month Year>.`; every reachable past
  month is editable. Calendar shows
  `0 / 0 done` with an empty dim bar. All-done
  progress switches both the Monthly page bar and Calendar block to green.
- Live cadence timer: `⏱️ stopwatch running HH:MM:SS (unsaved)` / `⏱️ stopwatch
  HH:MM:SS` for stopwatch, or `🍅 pomodoro MM:SS (unsaved)` / `🍅 pomodoro
  MM:SS` for pomodoro in the Overview hero and header right edge.
- Daily goal overlay: `c` on any ledger page opens a centered `🎯 DAILY GOAL`
  modal (`[ 180█ ] minutes`, `Enter save · Esc cancel`); digits edit inline,
  validation errors stay in the overlay, save writes `~/.config/cadence-ledger/config.toml`
  atomically and refreshes goal bars immediately.
- Errors: data/header errors show `⚠️ data error — press r` and replace the
  page with a calm error panel with retry hint; last state is kept. A corrupt
  or unavailable habits database only affects habits-backed views: Habits page
  shows "Couldn't load habits", Daily page shows "Couldn't load daily tasks",
  and Monthly page shows "Couldn't load monthly goals", each with retry
  guidance, while Overview, Trends, and Calendar still work (Calendar without
  habit marks/summary) and all recover on the next refresh when readable.
- Habits feedback: add/rename/remove/main/link notices explain today-based
  lifecycle when viewing an earlier day (`Linked '…' to the daily goal` /
  `Unlinked '…' — manual checks again`); `Space` on a linked habit reports
  that it auto-checks on goal met; validation errors stay inside the
  inline prompt with the draft intact. Reorder shows a `↕` moving marker and
  `reordering · Enter save` heading; `Habit order saved`/`Reorder cancelled`
  notices confirm or discard.
- Daily feedback: add/rename/remove/reorder notices confirm changes
  (`Added task '…' for <D Mon>`, `Task order saved`, `Reorder cancelled`);
  validation errors stay inside the inline prompt with the draft intact;
  blocked edit keys on past days show `Past days are read-only — ←/→ to today.`.
- Water feedback: goal saves show `Water goal set to 2.25 L`; past-day water
  attempts show the calm read-only notice; write errors appear in the Habits
  feedback row with orange emphasis and keep the logged data unchanged.
- Motion is subtle and state-bound: the ledger's live cadence chip softly
  pulses while the sidecar exists (a 0.3 s timer refreshes only the header and
  Overview); cadence blinks its colon and pulses the running status dot while
  a timer is running, and eases its goal gauge. Paused/ready/overlay screens
  stay still. Selection and layout never jump on refresh; data refresh stays
  on the 3-second cadence.

## Accessibility

- Body and metadata text keep AA contrast on `#111111`; calendar tiles with
  light fills flip to dark text (`#0e1412`) for contrast. Habit marks use
  contrast-safe foreground on every tile level.
- Focus, check state, and selection are always communicated by something other
  than color alone (`▸`, `↕`, brackets, `[x]`/`[ ]`/`[·]`, underline, bold,
  `↪` carried marker, `−`/`+` water controls, `read-only` hint, persisted
  text/notices). Emoji are decorative landmarks and never the only carrier of
  state.
- Every width/truncation/hitbox calculation uses Rich display cells, including
  emoji, so 2-cell accents do not shift text or click targets.
- Every mouse affordance has a keyboard equivalent; Habits and Daily pages
  are fully keyboard-operated, including add/rename/remove, main habit editing
  and checking, daily task checking, day navigation, reordering, and water
  logging (`+`/`-`, `w` edit water goal, clickable `−`/`+` and goal readout).

## Source layout

- `fstat_theme.py` — Carbon Ember palette, heat tile ramps, and pulse target
  shared by ledger and cadence.
- `fstat_config.py` — shared paths, typed daily-goal and pomodoro settings,
  validation, atomic TOML writes, legacy config migration.
- `fstat_history.py` — canonical focus history schema (including session
  labels/source), atomic session recording, and read-only stats.
- `fstat_data.py` — read-only history/config access and metrics (`Session`,
  `DataSnapshot`, `load_snapshot`, `streaks`, `read_live_stopwatch`).
- `fstat_store.py` — shared `habits.db` storage seam (`DB_PATH`,
  `resolve_path`, date parsing, read-only/transactional write connections,
  lazy DDL + migration hook, reorder permutation validation).
- `fstat_habits.py` — separate read/write habits DB (`Habit`, `MainHabit`,
  `MonthlyTodo`, `HabitSnapshot`, lifecycle, persisted positions, multiple main
  habits with legacy migration, per-month goals, all-done month/streak
  metrics, validation).
- `fstat_water.py` — per-day water log and goal snapshots in the same
  `habits.db` (`WaterDay`, `WaterSnapshot`, adjustable 250 ml steps, goal
  validation, monthly goal-met counts, lazy additive tables).
- `fstat_water_settings.py` — `WaterGoalSettingsScreen` stepper modal for the
  live water goal.
- `fstat_daily.py` — per-day one-off tasks in the same `habits.db`
  (`DailyTask`, `DailySnapshot`, add/rename/remove/check/reorder, automatic
  carry-over rollover, validation).
- `fstat_editor.py` — shared `EditorState` and inline-edit/reorder mechanics
  (`process_edit_key`, draft reconcile/move) used by Habits, Daily, and Monthly.
- `fstat_pages.py` — single ordered page registry (`PAGE_IDS`,
  `PAGE_SELECTORS`, `PAGE_*` indices, `NAV`) shared by router, header nav, and
  controllers.
- `fstat_ui.py` — styles, formatting, Rich text helpers, hero
  numerals, shared inline-prompt/error/page-frame helpers, label/value
  `spread`, data adapters, and `Page` render chrome (size/error/state hooks).
- `fstat_shell.py` — `Hairline`, responsive `HeaderBar` (six-page nav, tagline
  at ≥104 cols), `FooterBar`, `TooSmall`.
- `fstat_overview.py` — `OverviewPage`.
- `fstat_trends.py` — `TrendsPage`.
- `fstat_calendar_model.py` — pure Calendar facts (`MonthFacts`, `DayFacts`,
  `TrackerFact`, `shift_month`) independent of Rich.
- `fstat_calendar.py` — `CalendarPage`, month grid, side panel layout,
  hitboxes and scroll, rendering facts from `fstat_calendar_model`.
- `fstat_habits_page.py` — `HabitsPage`, main + regular checklist, water
  logger block, hairline separator, 7-day strip, prompt prefixes.
- `fstat_habits_controller.py` — Habit and water action/edit/reorder/selection
  logic mixed into the app, using `fstat_editor` mechanics.
- `fstat_daily_page.py` — `DailyPage`, day header, progress bar, task
  checklist, carried `↪` marker, read-only day state, inline prompts.
- `fstat_daily_controller.py` — Daily task action/edit/reorder/selection/day
  navigation logic mixed into the app, using `fstat_editor` mechanics.
- `fstat_monthly_page.py` — `MonthlyPage`, month header, progress bar, goal
  checklist, inline prompts.
- `fstat_monthly_controller.py` — Monthly goal action/edit/reorder/selection
  logic mixed into the app, using `fstat_editor` mechanics.
- `fstat_goal_settings.py` — `GoalSettingsScreen` modal for the daily goal.
- `fstat_app.py` — Textual app shell, state (with `EditorState` slots),
  navigation, refresh, resize; launched by `ledger`.
- `sw_engine.py` — pure stopwatch/pomodoro timer state machine and cycle logic.
- `sw_render.py` — ANSI stopwatch, pomodoro, settings, prompt and resize views.
- `sw_app.py` — cadence terminal lifecycle, instance lock, key input,
  signals, notifications, live time and running-state sidecars, settings flow
  and DB saves; launched by `cadence`.
