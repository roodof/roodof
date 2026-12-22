"""pytest reads this before any test module: see test_isolation.py."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_isolation  # noqa: E402,F401
