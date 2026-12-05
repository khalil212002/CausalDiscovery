"""Settings shared by the code that writes to the Activity Log and the panel
that shows it.

Background work (Domain Search, ...) reports its progress with the standard
logging module, so it never touches the UI. The Activity Log panel listens to
the loggers named here.
"""

# Loggers shown in the Activity Log (their child loggers are included)
ACTIVITY_LOGGERS: tuple[str, ...] = ("decision_process", "immersion")

# Pass as logger.info(..., extra=SUCCESS) to show a line as a finished step
SUCCESS: dict = {"success": True}
