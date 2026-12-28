"""Tests never start Chrome by default; set VE_CHROME to a path to run every build with it."""
from __future__ import annotations

import os

from ve_components.render_probe import find_chrome

# The browser of this machine, looked up before the default below hides it.
# Parallel workers inherit the default, so the answer travels in a variable of its own.
REAL_CHROME = os.environ.setdefault("VE_TEST_CHROME", find_chrome() or "") or None
os.environ.setdefault("VE_CHROME", "")
