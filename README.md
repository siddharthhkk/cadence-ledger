# cadence-ledger

A calm, local-first focus tracker for the terminal. **cadence-ledger** combines a
stopwatch, a complete Pomodoro cycle, focus history, daily habits, a water
logger, one-off daily tasks, and monthly goals in two terminal apps—without an
account, cloud service, or background daemon.

- **`cadence`**: stopwatch and Pomodoro timer with desktop notifications.
- **`ledger`**: six-page dashboard for focus trends, calendar history, habits,
  daily tasks, water, and monthly goals.
- **Local by default**: two SQLite databases and plain TOML settings under your
  home directory.
- **Terminal-friendly**: keyboard-driven, mouse support in the dashboard, and a
  clear resize screen when the terminal is too small.

## Requirements

- Linux
- Python **3.11+**
- A terminal at least **90×26**; **118×32** is recommended
- Optional: `notify-send` and a running notification daemon for Pomodoro alerts
- Optional: kitty for the KDE panel example below

The interface is developed in kitty. Other Linux terminals may work, but kitty
provides the most predictable layout.

## Install

### One command from PyPI

With `uv` (recommended):

```bash
uv tool install cadence-ledger
```

Or with `pipx`:

```bash
pipx install cadence-ledger
```

### From a local clone

From the repository root, choose one option:

```bash
# uv
uv tool install .

# pipx
pipx install .

# Or plain pip inside a virtual environment
python -m venv .venv
. .venv/bin/activate
python -m pip install .
```

Installation provides both commands:

```bash
cadence   # stopwatch + Pomodoro timer
ledger    # focus history, habits, daily tasks, water, and goals dashboard
```

If your shell cannot find them, make sure your user executable directory
(commonly `$HOME/.local/bin`) is on `PATH`, then restart your shell.

## Quick start

1. Run `cadence` and press **Space** to start the stopwatch.
2. Press **s** after at least 20 seconds, add an optional label, and press
   **Enter** to save the session and quit.
3. Run `ledger` to see the saved session in Overview, Trends, and Calendar.
4. In `ledger`, press **c** to set your daily focus goal. Use **]** to explore
   the pages, and **q** to quit.

No database setup is required. `cadence` creates its history database on first
use; habits, water, daily-task, and monthly-goal storage is initialized lazily
when needed.

## Pages

`ledger` has six pages in a fixed order: **Overview → Trends → Calendar →
Habits → Daily → Monthly**. `[` and `]` step between pages; header page names
are clickable.

- **Overview**: today vs goal, focus streak, week, all-time total, 14-day chart,
  and recent sessions.
- **Trends**: 7d / 30d / 90d / All focus history, weekly heat strips, and
  monthly totals.
- **Calendar**: intensity grid, month summary, day detail, habits, water, and
  monthly-goal progress.
- **Habits**: regular habit checklist, tick-only main habits, optional link to
  the daily focus goal, a per-day water logger with goal snapshots, and a
  rolling 7-day strip.
- **Daily**: per-day one-off tasks with automatic carry-over of unfinished
  items (`↪`), inline editing, and read-only history for past days.
- **Monthly**: monthly goals auto-sorted by trailing `!` marks, with inline
  editing and reordering.

Past days and past months can be browsed; future days and future months cannot.
Today is editable, while earlier days are read-only. Habits and Daily keep their
own selected day, and Calendar and Monthly keep their own selected month and
day/detail state.

## Data, privacy, and backups

Everything stays on your machine:

| Path | Contents |
| --- | --- |
| `~/.config/cadence-ledger/config.toml` | Daily focus goal (default: 180 minutes) |
| `~/.config/cadence-ledger/pomodoro.toml` | Active preset, notification preference, and presets |
| `~/.local/share/cadence-ledger/history.db` | Focus sessions, labels/start times, and daily-goal snapshots |
| `~/.local/share/cadence-ledger/habits.db` | Habits, main habits, monthly goals, daily tasks, and water log/settings |
| `/tmp/cadence-ledger.txt` | Live timer text while `cadence` is open |
| `/tmp/cadence-ledger.running` | Active-timer marker while `cadence` is running |

Example TOML files are provided in [`examples/`](examples/).

- `ledger` opens focus history read-only. It writes habits, main habits,
  monthly goals, daily tasks, and water only after explicit actions in their
  pages, and writes the daily goal only when you save it.
- `cadence` writes completed sessions to `history.db`, updates the live
  sidecars while open, and writes Pomodoro settings when you change them.
- Closing `cadence` stops the timer and removes both `/tmp` sidecar files. There
  is no background service and no automatic sync.
- Both apps use a single-instance lock at
  `$XDG_RUNTIME_DIR/cadence-ledger.lock` (falling back to
  `/tmp/cadence-ledger.lock`).
- The databases are the only copy of your history. **Close both apps and back
  up both databases regularly.** Uninstalling the Python package does not back
  up or export your data.

## Optional KDE panel integration

A KDE Plasma **Command Output** widget can show the timer state and launch
`cadence` on click. Adjust paths if `kitty` or the installed command lives
somewhere else.

```sh
# clickCommand / mousewheelUpCommand
/usr/bin/kitty --detach --title cadence "$HOME/.local/bin/cadence"

# command
if [ -f /tmp/cadence-ledger.txt ]; then
  if [ -f /tmp/cadence-ledger.running ]; then
    echo '<font color="#9db4e8">◷</font>'
  else
    echo '<font color="#ffc799">◷</font>'
  fi
else
  echo '<font color="#a0a0a0">✦</font>'
fi

# tooltipCommand
if [ -f /tmp/cadence-ledger.txt ]; then
  printf "cadence focus timer · %s" "$(cat /tmp/cadence-ledger.txt)"
else
  printf "cadence focus timer — click to open"
fi
```

The widget is icon-only: muted `✦` when idle, orange `◷` while open but
paused/stopped, and blue `◷` while the active timer is running. Add the tooltip
above if you want the live time on hover.

## Troubleshooting

- **The app asks me to resize:** use at least 90 columns × 26 rows. Your current
  timer state is preserved while resizing.
- **Notifications do not appear:** install `notify-send`, make sure a desktop
  notification daemon is running, and enable notifications in Pomodoro settings.
  The timer still works and saves sessions without notifications.
- **The dashboard looks wrong:** check that your terminal supports UTF-8 and
  true color, then press `r` to reload. Back up the databases before attempting
  to repair a suspected corrupt data file.
- **You want to start fresh without touching your data:** do not delete your
  real databases. Run the app with a temporary `HOME` instead.

See [`docs/PRODUCT.md`](docs/PRODUCT.md) for the behavior and data contract,
[`docs/DESIGN.md`](docs/DESIGN.md) for the visual system, and
[`docs/ARCHITECTURE.html`](docs/ARCHITECTURE.html) for the system map.
