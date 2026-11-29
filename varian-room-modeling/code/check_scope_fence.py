#!/usr/bin/env python3
"""
check_scope_fence.py
Fails closed (exit 1) if any file in the varian-room-modeling analysis or site directories
contains forbidden CHW/Promotor, Santa Clara County Public Health, or Paid Family Leave (PFL/SDI) tokens.
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORK_ROOT = ROOT.parents[1] / "tooearlytosay-work"

FORBIDDEN_PATTERNS = [
    (r"\bCHWs?\b", "CHW token"),
    (r"\bCHW/P\b", "CHW/P token"),
    (r"\bPromotor(?:a|es|as)?\b", "Promotor token"),
    (r"Santa Clara County Public Health", "County PHD token"),
    (r"chw-spatial-financing", "CHW spatial financing slug"),
    (r"\b112,915\b", "CHW loaded cost scalar"),
    (r"\b278,309\b", "CHW avoided cost scalar"),
    (r"\b31\.74\b", "Medi-Cal CHW U2 fee scalar"),
    (r"\b26\.66\b", "Medi-Cal CHW individual fee scalar"),
    (r"Paid Family Leave", "Paid Family Leave token"),
    (r"\bPFL\b", "PFL acronym"),
    (r"State Disability Insurance", "SDI token"),
    (r"\bSDI\b", "SDI acronym"),
    (r"pfl-expansion", "PFL slug"),
    (r"\b623\.9M?\b", "PFL expected outlay scalar"),
    (r"\b1,910\.0M?\b", "PFL ceiling scalar"),
    (r"\b422\.0M?\b", "PFL net worker leave scalar"),
    (r"\b180\.8M?\b", "PFL employer crowd-out scalar"),
]

SCAN_DIRS = [
    ROOT,
    WORK_ROOT / "public" / "research" / "methodology" / "varian-room-modeling",
    WORK_ROOT / "public" / "images" / "methodology" / "varian-room-modeling",
]
EXTRA_FILES = [
    WORK_ROOT / "drafts" / "varian-room-modeling.md",
]

SKIP_NAMES = {
    "check_scope_fence.py",
    "SPEC_VARIAN_ROOM_MODELING.md",
    "STAGE1_HANDOFF_CONTRACT.md",
    "STAGE2_HANDOFF_CONTRACT.md",
    "STAGE2_COMPLETION_CONTRACT.md",
}
TEXT_EXTS = {".md", ".html", ".py", ".json", ".txt", ".csv"}


def main() -> int:
    violations = []
    targets = list(EXTRA_FILES)
    for d in SCAN_DIRS:
        if d.exists():
            for p in d.rglob("*"):
                if p.is_file() and p.suffix in TEXT_EXTS and p.name not in SKIP_NAMES:
                    targets.append(p)

    for path in sorted(set(targets)):
        if not path.exists() or path.name in SKIP_NAMES:
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        for pattern, label in FORBIDDEN_PATTERNS:
            flags = re.IGNORECASE if "CHW" not in pattern and "PFL" not in pattern and "SDI" not in pattern else 0
            for m in re.finditer(pattern, text, flags=flags):
                line_no = text[: m.start()].count("\n") + 1
                violations.append(f"{path}:{line_no}: forbidden {label} ({m.group(0)!r})")

    if violations:
        print("SCOPE FENCE FAIL:")
        for v in violations:
            print("  -", v)
        return 1

    print(f"SCOPE FENCE PASS ({len(set(targets))} files scanned, 0 violations).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
