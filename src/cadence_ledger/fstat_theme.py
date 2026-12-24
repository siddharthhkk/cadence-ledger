"""Carbon Ember — the shared dark palette for ledger and cadence."""

from __future__ import annotations

# ---------------------------------------------------------------- palette ---
BG = "#111111"
FG = "#ededeb"
MUTED = "#a0a0a0"
DIM = "#6a6a6a"
HAIR = "#262626"
KEY = "#d0d0ce"
BLUE = "#9db4e8"
GREEN = "#99ffe4"
ORANGE = "#ffc799"
RED = "#ff8080"
DIM_ORANGE = "#8a6a4c"
PULSE_TO = "#f5f2ec"

# Calendar heat tiles: (background, foreground) per goal-relative level.
HEAT_LEVELS = (
    ("#181818", "#707070"),  # 0: no focus
    ("#1e2b28", "#d8d6d2"),  # 1: 1-49% of goal
    ("#2a4a42", "#f0efec"),  # 2: 50-99%
    ("#4f9184", "#0e1412"),  # 3: 100-149%
    ("#99ffe4", "#0e1412"),  # 4: >=150%
)
HEAT_FUTURE = ("#151515", "#4a4a4a")
HEAT_SWATCH = (DIM, "#1e2b28", "#2a4a42", "#4f9184", "#99ffe4")
HEAT_GLYPH_STYLES = (DIM, "#5d8f84", "#75b3a6", GREEN, "bold #c7fff4")
