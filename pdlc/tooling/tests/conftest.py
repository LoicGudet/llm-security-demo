import sys
from pathlib import Path

TOOLING = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLING / "audit"))
sys.path.insert(0, str(TOOLING / "report"))
