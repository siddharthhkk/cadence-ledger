# cadence-ledger

A calm terminal check-in for your focus ledger: `ledger` reads the local focus
history and turns it into a personal ledger with daily habits, a per-day water
logger, one-off daily tasks, and monthly goals. Session history is read-only to
`ledger`; the `cadence` timer (stopwatch + pomodoro) writes it, and only the
Habits, Daily, and Monthly pages write the separate `habits.db` database.

## The one question

"Am I on track today, and how is the week going?" Overview answers it at a
glance: today's focused time and goal progress, current streak, this week vs
last week, all-time total, a 14-day chart, and as many latest completed
sessions as fit in the remaining height (newest first). A live
timer chip appears while `cadence` is open (via `/tmp/cadence-ledger.txt`) and
gently pulses. Press `c` on any page to edit the daily focus goal; the overlay
writes `~/.config/cadence-ledger/config.toml` and every goal bar refreshes
immediately. Refinements stay inside existing rows/columns: the Overview goal
rail and Trends daily-focus chart carry a muted braille rolling-average
overlay (Overview 3-day, Trends 7-day trailing or raw on 7d), and the Trends
`LAST 5 WEEKS` column renders one 5×7 Mon–Sun heat strip per week with the
same weekly totals.

## Pages

| Page | Answers | Keys |
| --- | --- | --- |
| Overview | Today vs goal, week, streak, 14-day shape | `c` daily goal, `[` `]` pages, `r` refresh |
| Trends | Shape over 7d / 30d / 90d / All, weeks, months, labels | `←/→` range |
| Calendar | Month intensity + habit progress + water goal-met monthly progress + monthly-goal progress; side panel shows month summary or selected-day timeline, sessions, habits | `←/→` month, click/`Enter` day, click monthly-goal block to open Monthly, `↑/↓` scroll, `Esc` overview |
| Habits | Regular daily checklist + multiple separate main habits (tick/untick only), optional daily-goal link, per-day water logger with goal snapshots, rolling 7-day strip, reorder, add / edit / remove | `←/→` day, `↑/↓` pick, `Space` check, `Enter` reorder, `a` add habit, `e` edit, `x` remove habit, `g` link goal, `m` add main habit, `+`/`-` water, `w` edit water goal |
| Daily | Per-day one-off checklist with automatic carry-over of unfinished tasks (`↪`), today editable / earlier days read-only, progress bar, reorder, add / edit / remove | `←/→` day, `↑/↓` pick, `Space` check, `Enter` reorder, `a` add task, `e` edit, `x` remove task |
| Monthly | Independent monthly goal checklist auto-sorted by trailing `!` marks (`!!!` → `!!` → `!` → none) with progress bar, month browsing through past months, reorder, add / edit / done / remove | `←/→` month, `↑/↓` pick, `Space` check, `Enter` reorder, `a` add goal, `e` edit, `x` remove goal |

`[` / `]` step between pages and stop at the first/last page (no wrapping;
the bounds come from the page list, so adding a page extends navigation
automatically); `r` reloads; `q` or `Ctrl+C` quits. Header
page names, Calendar month arrows, and Calendar day tiles are clickable. The
Calendar month grid stays visible; clicking a day (or pressing `Enter`) shows
that day's detail in the side panel, and pressing `Esc` or changing months
returns the side panel to the month overview. In day detail, `↑/↓` or the mouse
wheel scrolls sessions.

On Daily, opening the page always starts on **today**; `←/→` browses past
per-day task lists up to today, never future dates. Today is editable; past days are read-only (plain rows with no
selection cursor, compact footer `←/→ day · [ / ] pages · q quit`, and blocked
edit keys show a calm `Past days are read-only` notice). `↑/↓` picks a task,
`Space` checks or unchecks it, `Enter` starts reordering (`↑/↓` moves the
selected task, `Enter` saves, `Esc` cancels), `a` adds a task, `e` renames the
selected task, and `x` removes it, using the same inline prompt behavior as
Habits (`Add task:` / `Rename task:`, `Enter` saves, `Esc` cancels,
`Backspace` deletes). Duplicate task names on the same day are allowed. The
header shows the selected day (`today` or `read-only`) and right-aligned
`done / total done` above a full-width fractional progress bar; rows show
`▸ [x]/[ ] name`, with a muted `↪` suffix after tasks carried from an earlier
day. Unfinished tasks never stay behind: whenever `ledger` loads, refreshes
every 3 seconds, or crosses midnight, every task from an earlier day that is
not done is moved to today, appended after today's existing tasks in
deterministic `(day, position, id)` order and marked carried (`↪`). Completed
tasks stay on the day they were completed, skipped days collapse directly into
today with no intermediate copies, and yesterday keeps no trace of a moved
task. The Daily page has no 7-day strip or extra stats — `←/→` provides its
history — and daily tasks are independent of focus totals, goals, habits,
Calendar, and Monthly goals.

On Monthly, opening the page always starts on the **current month**; `←/→`
browses past months and stops at the current month (no future navigation),
`↑/↓` picks a goal, `Space` toggles done, and `Enter` starts reordering
(`↑/↓` moves, `Enter` saves, `Esc` restores). `a` adds a goal, `e` renames the
selected goal, and `x` removes it, with the same inline prompt behavior as
Habits. Any past month through the current month is editable. Goals are classified
by trailing `!` marks and sorted `!!!` (3+ clamped to 3) → `!!` → `!` → none,
keeping stored order within each group; new or renamed goals reclassify
immediately, and manual reorder moves within the same `!` group. A muted
four-line key in the bottom-right corner explains manually typed goal marks
(`no !` small task, `!` slightly longer, `!!` takes time, `!!!` bigger task);
the marks are ordinary goal text and do not change progress counting. The
Calendar left column shows the displayed month's `🎯 MONTHLY GOALS` count,
percent, and progress bar; clicking
that block opens the Monthly page for the same month. On Habits, opening the
page always starts on **today**; `←/→` then browses past days for that page
up to today while Calendar keeps its own selected day. `↑/↓` moves the
selection across main habits and active regular habits. `Space` checks or
unchecks the selected item for the selected day (on a goal-linked habit it
only shows an auto-managed notice). `Enter` on a regular habit picks it up for
reordering (`↑/↓` moves it, `Enter` saves, `Esc` restores). `a` adds a regular
habit, `e` renames the selected regular or main habit, `x` removes a regular
habit, `g` links or unlinks the selected regular habit to the daily focus
goal, and `m` adds a **new main habit**. A linked habit (marked `🎯` after its
name on Habits and Calendar day rows) is checked automatically on any day it
is active and that day's completed focus meets its goal — today uses the live
daily goal (so raising the goal removes the check until it is reached again;
lowering checks immediately), past days use their `day_meta` snapshots. The
link is stored per habit id, survives renames, follows the goal rather than
the name, and unlinks cleanly back to manual checks. Only one active habit may link at a time: `g`
on another habit while one is linked shows a notice naming the linked habit
and changes nothing (unlink it with `g` first); the data layer enforces the
same one-link rule. Regular and main edits use inline prompts: `Enter` saves,
`Esc` cancels, and `Backspace` deletes.

Below the regular checklist and above `📅 LAST 7 DAYS` sits the `💧 WATER`
logger: a heading with `💧 WATER` left and a readout like
`1.25 / 2.00 L · 63%` plus `· w edit` (or `· read-only` on past days), and a
control row with `−` left, the fractional gauge in the middle, and `+` right.
`+`/`-` keys and clicking the left/right buttons add or subtract 250 ml
(clamped at 0); exceeding the goal keeps counting with the bar capped full
green and the percentage over 100%. A hairline rule (`─`) sits directly under
the controls and `📅 LAST 7 DAYS` starts on the next row; notices and edit
prompts sit above the water block so the controls, rule, and strip stay
together. Today is editable; past days show their logged amount read-only and
blocked water actions show `Past days are read-only — ←/→ to today.` Pressing
`w` on Habits (or clicking the goal readout) opens the `💧 WATER GOAL` overlay:
`+`/`-` or `←/→` step the goal by 250 ml, `Enter` saves, `Esc` cancels. The
live goal defaults to **2.00 L** and ranges 0.25–10.00 L in 250 ml steps. Each
logged day stores a goal snapshot: today always follows the live goal (changing
it updates today's snapshot if present), while past days keep the goal they were
logged with; unlogged days fall back to the live goal for display and never
count as met. Water's monthly tracker lives in Calendar's month overview as a
`💧 Water` row under the main-habit rows showing goal-met days / days in the
month (no streak/best text). Water keys live inside the water block, leaving
the existing Habits footer hints unchanged; water is independent of focus
totals, linked habits, regular habit counts, Calendar all-done marks, Monthly
goals, and Daily tasks. If water data is unavailable, the Habits block shows a
compact retry line and Calendar's Water row shows `—`. Main-habit rows on
Habits show only cursor, tick/untick mark, and name; their monthly checked-day
counts live only in Calendar's month overview.

All six page names stay visible in the header at 90×26 (the muted `focus
ledger` tagline returns at 104 columns and wider); `[` / `]` order is Overview
→ Trends → Calendar → Habits → Daily → Monthly.

Calendar and Monthly never navigate into future months. Every past month uses
the same live month summary, including the `💧 Water` row; months without data
simply show zeroed stats and empty states.

## cadence timer

`cadence` is the single focus timer (stopwatch + pomodoro):

- **Stopwatch:** starts paused at `00:00:00`; `Space` start/pause, `+/-` ±1m,
  `r` reset, `s` save + optional label prompt (`Enter` save, `Esc` cancel,
  `Backspace` delete), `q`/`c` cancel and quit, `m` switches to Pomodoro.
  Sessions under 20s are not saved.
- **Pomodoro:** full work/short-break/long-break cycle with auto-start next
  phase, long break after the preset's session count, `Space` start/pause,
  `n` skip, `p` cycle preset, `r` reset phase, `+/-` ±1m, `c` settings,
  `m` stopwatch, `q` quit. Completed Work and break phases auto-save; Work
  updates `day_meta` and is auto-labelled with the active preset name
  (`pomodoro`, `deep_work`, …). Notifications via `notify-send` can be toggled
  in Pomodoro settings. The preset line shows right-aligned cycle dots
  (`●` completed, `◉` current work, `○` upcoming; long break = all `●`) and
  the status chip shows only the phase (`● FOCUS`, `☕ SHORT BREAK`,
  `🌙 LONG BREAK`).
- **Gauge and motion:** both modes show the daily goal as an eased fractional
  gauge (`█` fill, eighth-block cap, dashed `╌` track, `┊` quarter ticks; blue
  in progress, green when met). While running, the clock colon blinks at 1 Hz
  and the status dot gently pulses; paused/ready/saving screens stay still.
  The four-stat strip below the clock (`FOCUSED TODAY`, `SESSIONS TODAY`,
  `CURRENT STREAK`, `ALL-TIME FOCUS`) is unchanged in placement and wording.
- **Pomodoro settings (`c` on the Pomodoro page):** edits the active preset
  and each preset's work/short/long minutes and sessions-before-long, plus
  notifications; saved atomically to `~/.config/cadence-ledger/pomodoro.toml`.
- The timer runs only while `cadence` is open (no background daemon). The KDE
  panel widget shows a muted `✦` spark when idle, a Carbon-orange `◷` ring
  while `cadence` is open but stopped or paused, and a Carbon-blue `◷` ring
  while the active timer is running (`/tmp/cadence-ledger.running` exists; live
  timer digits stay in its hover tooltip via `/tmp/cadence-ledger.txt`);
  clicking launches `cadence`.
- Only one `cadence` runs at a time: it holds an `flock` on
  `$XDG_RUNTIME_DIR/cadence-ledger.lock` (falling back to
  `/tmp/cadence-ledger.lock`). A second launch prints
  `cadence is already running — close it first.`, sends the same message as a
  notification, and exits without touching the terminal or sidecar.

## Data contract

- **History source of truth:** `~/.local/share/cadence-ledger/history.db` (strictly
  read-only to `ledger`). All completed `Work` rows count, whether saved by the
  stopwatch or pomodoro; breaks are shown in Calendar day detail but never
  counted in totals, streaks, labels, or intensity. Legacy rows without a
  `session_meta` row are tagged `pomodoro`.
- **Session labels and source:** `cadence` writes a `session_meta` row for every
  saved session with `label`, `started_at`, and explicit `source` (`stopwatch`
  or `pomodoro`). Stopwatch saves carry an optional user label; completed
  Pomodoro Work phases are auto-labelled with the active preset name
  (`pomodoro`, `deep_work`, …); break phases carry an empty label. Databases
  from older versions gain the `source` column through an additive migration
  on the next `cadence` start (existing `session_meta` rows become
  `stopwatch`; rows with no metadata stay `pomodoro`). Empty labels are
  reported as `Untagged`; `ledger` never edits or backfills labels.
- **Daily goal snapshots:** the live goal is stored in
  `~/.config/cadence-ledger/config.toml` (`daily_goal_minutes`, default 180) and edited
  from `ledger`'s `c` overlay. Today and future days use the live value; on
  each `cadence` save today's goal is upserted into `day_meta`. Past days use their
  snapshot or the nearest earlier snapshot (if the day predates every
  snapshot, the earliest snapshot is used).
- **Habits:** binary (done / not done) per day, stored separately in
  `~/.local/share/cadence-ledger/habits.db`. A habit is active from its creation date
  inclusive until its removal date exclusive. Removing a habit takes effect
  today, hides it today and afterward, and keeps all earlier appearances and
  checkmarks. Re-adding the same name starts a new active period. Renaming
  updates its display name everywhere. Adding and removing always use the
  actual today even when a past day is selected; checkmarks may be toggled for
  any day the habit is active and not in the future. Habit order is persisted
  per habit; reordering on a selected day commits a full order while preserving
  removed/historical slots. A `goal_linked` flag on a regular habit makes its
  check derived: linked habits are done on active days whose completed focus
  reaches that day's goal (live config today, `day_meta` snapshot for past
  days), without writing `habit_checks` rows from `cadence`; `ledger` refuses
  manual checks on linked habits until unlinked, and stored manual checks stay
  as they were for unlinked days. At most one active (non-removed) habit may
  have `goal_linked` set; linking a second active habit is refused, and any
  legacy multiple links are normalized to the first active linked habit on the
  next write. Removed linked habits keep the flag for historical derived
  checks but do not block linking a new active habit. Calendar shows regular
  habits read-only; only the Habits page changes them. The Calendar month summary shows `done / total` for
  today and `X / days-in-month all done` for days when every active regular
  habit was checked (days with no active regular habit never count). On the
  Habits page, day navigation can browse any past day up to today; the
  `LAST 7 DAYS` strip is a rolling seven-day window ending on the selected day.
- **Main habits:** any number of separate optional trackers stored in the same
  `habits.db` but excluded from regular habit
  lists, totals, Calendar tile marks, and all-done counts. Each has a name, a
  creation date, and one check per day from creation onward; there is no
  target. Progress is checked days / total days in the displayed month, shown
  in Calendar's month overview (not on the Habits page). The Habits page shows
  a `• MAIN HABITS` section with one selectable tick/untick row per tracker
  (cursor, `[x]`/`[ ]` or `[·]`, name; no monthly or streak text); `m` adds
  another and `e` renames the selected one. Calendar also shows plain
  non-bulleted `<name>` rows in the month overview (the bulleted rows are the
  habit summaries `• TODAY` and `• MONTH`) and separate `• [x]/[ ]` items in
  the side day panel. Editing keeps the original creation date; adding starts today.
  Main habits are not deleted from this interface. A legacy single `main_habit`
  row is migrated automatically on the first write and loads read-only before
  that.
- **Monthly goals:** independent per-month todo lists stored in `habits.db`
  (`monthly_todos`: `month`, `name`, `done`, `position`). Each month has its
  own ordering and unique names (case-insensitive within the month, same name
  allowed in other months). Names are trimmed, non-empty, up to 40 characters.
  Any past month through the current month is browsable and accepts add / check
  / rename / remove / reorder. Progress is completed / total plus a percentage
  and bar; the Calendar block shows the displayed Calendar month's progress and
  all-done turns green. The table is created on the first monthly
  write without touching existing habit or main-habit tables.
- **Water log:** per-day water amount stored in `habits.db` (`water_log`:
  `day`, `amount_ml`, `goal_ml`; `water_settings`: single live `goal_ml`,
  default 2000 ml). Steps are 250 ml; the goal is 0.25–10.00 L in 250 ml steps.
  Only today accepts `+`/`-` edits; past days are read-only, sharing the Habits
  page day range (any past day up to today). Each logged day keeps a goal snapshot:
  first logging seeds it from the live goal; changing the goal updates today's
  snapshot if present but never earlier days; unlogged days fall back to the
  live goal for display and never count as met. A day counts toward the
  monthly `💧 Water` row in Calendar's month overview when its amount is at
  least its goal snapshot (today uses the live goal); Calendar shows
  `X / days-in-month this month` (or month label) beneath the main-habit rows
  with no streak/best text, and the row stays visible when main rows are
  windowed. The Water row appears in Calendar's month overview for every
  month, including months with no logged water (showing `0 / days`). Amount can exceed the
  goal without limit (bar caps at 100% green; the readout shows actual amount
  and percentage). Both tables are created lazily on the first water write
  without touching existing habit, main-habit, or monthly-goal tables. Water
  is excluded from regular habit totals, Calendar all-done counts, focus
  metrics, linked habits, and Daily tasks.
- **Daily tasks:** independent one-off per-day checklists stored in `habits.db`
  (`daily_todos`: `day`, `name`, `done`, `position`, `carried`). Names are
  trimmed, non-empty, up to 40 characters; duplicate names on the same day are
  allowed. Each day owns its own ordered list. Any past day through today
  is browsable; today accepts add / check / rename / remove / reorder, while
  earlier days are read-only history. Whenever `ledger` loads or refreshes
  (including the 3-second tick and midnight rollover), every unfinished task
  from a day before today moves to today, appends after today's existing tasks
  in `(day, position, id)` order, and gets `carried = 1` (shown as a muted `↪`
  suffix); completed tasks keep their completion day and are never moved, and
  skipped days collapse directly into today with no copies left behind. Daily
  tasks never affect focus totals, streaks, daily-goal snapshots, linked
  habits, Calendar marks/all-done counts, Monthly goals, or the 7-day Habits
  strip. The table is created lazily on the first daily write without touching
  existing habit, main-habit, or monthly-goal tables.
- **Streaks (Overview & Calendar):** a day qualifies when at least one regular
  habit is active and every active regular habit is checked that day; main
  habits never count. Goal-linked habits use their derived all-done check
  (reaching that day's daily focus goal), so time is included whenever a linked
  habit is active. Days with no active regular habits and future days never
  count. `CURRENT STREAK` counts today if it qualifies, otherwise grants
  yesterday as grace; `LONGEST STREAK` is the best consecutive qualifying run.
  If habits data is unavailable, Overview shows `—` (`habits unavailable`) and
  Calendar shows `--` for both streak values. Cadence's own `CURRENT STREAK`
  stat remains focus-only.

## Scope and constraints

- Runs in kitty; designed for 118×32, clean at 100×28 and 90×26. Below 90×26 it
  shows a centered resize message (the window is preserved while resizing back).
- No editing or deleting history sessions, labels, notes, or label
  management. Habits can be added, renamed, removed, and checked only from the
  Habits page. Water amounts can be changed only for today from the Habits
  page (`+`/`-` or clicking the left/right buttons); past days are read-only.
  The water goal can be edited only from the Habits page with `w` or by
  clicking the water readout (`w edit` hint). Daily tasks can be changed only from today's list
  on the Daily page; past days are read-only, and future dates are not
  browsable. Monthly goals can be changed only from the Monthly page for any
  past month through the current month. The daily goal
  can be changed from any `ledger` page with `c`; pomodoro settings only from
  `cadence`'s Pomodoro page with `c`.
- Page, trend range, calendar month/detail/scroll, Habit page selection,
  reorder draft, and editing draft, plus Daily page day/selection, reorder
  draft, and editing draft, plus Monthly page month/selection, reorder draft,
  and editing draft, survive the 3-second auto-refresh and midnight rollover.
  Calendar and Monthly follow a new month automatically when
  they are showing the current month; if the user browsed to an earlier month,
  they stay there. Entering Habits resets its day to today; entering Daily
  resets its day to today (at midnight a viewed today rolls to the new day
  while a browsed past day stays put); entering Monthly resets its month to the
  current month; Calendar retains its own selected day/month/detail across page
  switches.
- `ledger` never writes to `history.db` or `pomodoro.toml`; it only writes the
  daily goal to `~/.config/cadence-ledger/config.toml`. `cadence` writes each
  saved session to `history`, its label/start/source to `session_meta`, and
  today's goal (Work) to `day_meta`; on start it also applies additive
  `history.db` schema migrations (such as `session_meta.source`). The only
  writes `ledger` performs on `habits.db` are habit definitions/checkmarks,
  goal-link flags, monthly goals, daily-task edits/reorders/removals plus
  automatic carry-over moves, and water adjustments/goal changes, triggered by
  explicit Habits, Monthly, and Daily page actions and the automatic Daily
  rollover. Water data is persisted in `habits.db`; no water setting is written
  to `~/.config/cadence-ledger/config.toml`.
