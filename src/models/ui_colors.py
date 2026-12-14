"""Colors used by the app's UI, other than the per-variable-type colors.

Kept as plain hex strings (like models/var_colors.py) so they can be shared
without importing Qt. Wrap them in QColor where they're drawn.
"""

# Graph editor nodes: neutral body, readable on dark and bright canvases
NODE_BODY_FILL: str = "#c1c6cd"
NODE_TEXT: str = "#161b22"  # name and badge text (dark on every type color)

# Selection ring drawn around a selected node
SELECTION_RING: str = "#ffffff"
SELECTION_HALO: str = "#28ffffff"  # white at 40/255 opacity (#AARRGGBB)

# Splash screen
SPLASH_BACKGROUND: str = "#1e1f22"
SPLASH_TITLE: str = "#e6e6e6"
SPLASH_TEXT: str = "#9aa0a6"
SPLASH_BAR_BACKGROUND: str = "#3a3c40"

# Activity Log lines; mid tones that read on light and dark backgrounds.
# Plain information uses the normal text color.
LOG_TIMESTAMP: str = "#8b949e"
LOG_SUCCESS: str = "#2da44e"
LOG_WARNING: str = "#d4a72c"
LOG_ERROR: str = "#e5534b"

# Node color in the matplotlib CPDAG preview (press G in the editor)
CPDAG_PLOT_NODE: str = "lightblue"

# Error messages shown in dialogs (e.g. the dataset import)
ERROR_TEXT: str = "#e5534b"  # red, readable on light and dark

# CI panel results: the data agrees with the independence, rejects it, or
# the test couldn't run
CI_PASS: str = "#3fb950"
CI_FAIL: str = "#e5534b"
CI_ERROR: str = "#d29922"
