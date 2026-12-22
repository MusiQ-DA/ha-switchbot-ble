"""Which panel test families a change needs.

Usage: python3 tests/panel/affected.py [BASE]

Compares the working tree (untracked files included) with BASE, by default the
merge base with origin/main, and prints the families for
``run_panel.py --only``; ``run_panel.py OUT --changed`` does both in one step.
A file of one device family maps to that family; a file several families use
maps to those; anything else in the panel (layout, device list, shared
components, styles, types) means every family. Text and test changes are
mapped by the section or test part they are in. Changes outside the panel
(the backend, docs, the built bundle) need no panel run.
"""

from __future__ import annotations

from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
SRC = "frontend-src/src/"
TEST = "tests/panel/run_panel.py"
ALL = "all"

# path prefix (under frontend-src/src/) -> families; the first match wins
PATHS: list[tuple[str, tuple[str, ...]]] = [
    ("components/lock/", ("locks",)),
    ("components/keypad/", ("keypads",)),
    ("components/cover/", ("covers", "plugs")),
    ("components/light/", ("lights",)),
    ("components/sensor/", ("sensors",)),
    ("components/climate/", ("climate",)),
    ("components/remote/", ("buttons",)),
    ("components/schedules/sb-purifier-schedule.ts", ("air",)),
    ("components/schedules/schedule-time.ts", ("air", "keypads")),
    ("components/calibration-base.ts", ("covers", "locks")),
    ("components/sb-history.ts", ("locks", "keypads")),
    ("demo/demo-locks.ts", ("locks", "keypads")),  # the keypad demo unlocks a demo lock
    ("demo/demo-keypads.ts", ("keypads",)),
    ("demo/demo-covers.ts", ("covers", "plugs")),  # the shade on a Relay Switch 2PM
    ("demo/demo-lights.ts", ("lights",)),
    ("demo/demo-sensors.ts", ("sensors", "hubs")),  # its sensor simulator serves the hubs' correction tab
    ("demo/demo-hubs.ts", ("hubs",)),
    ("demo/demo-climate.ts", ("climate",)),
    ("demo/demo-air.ts", ("air",)),
    ("demo/demo-plugs.ts", ("plugs",)),
    ("demo/demo-buttons.ts", ("buttons",)),
]

# top-level section of localize/*.ts -> families (other sections: every family)
TEXT_SECTIONS: dict[str, tuple[str, ...]] = {
    "purifier_schedule": ("air",),
    "light": ("lights",),
    "sensor": ("sensors",),
    "lock": ("locks",),
    "history": ("locks", "keypads"),
    "keypad": ("keypads",),
    "cover": ("covers", "plugs"),
    "remote": ("buttons",),
}


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, check=True, capture_output=True, text=True).stdout


def default_base() -> str:
    for ref in ("origin/main", "main"):
        try:
            return git("merge-base", "HEAD", ref).strip()
        except subprocess.CalledProcessError:
            continue
    return "HEAD"


def changed_lines(base: str, path: str) -> list[int]:
    """Lines of the working-tree file that a change touches (a deletion counts at its position)."""
    lines: list[int] = []
    for m in re.finditer(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@", git("diff", "-U0", base, "--", path), re.M):
        start, count = int(m[1]), int(m[2] if m[2] is not None else 1)
        lines.extend(range(start, start + count) if count else [max(start, 1)])
    return lines


def enclosing(text: list[str], line: int, pattern: re.Pattern[str]) -> str | None:
    for i in range(min(line, len(text)) - 1, -1, -1):
        if m := pattern.match(text[i]):
            return m[1]
    return None


def text_families(base: str, path: str) -> set[str]:
    text = (ROOT / path).read_text().split("\n")
    section = re.compile(r"^  (\w+): \{")
    out: set[str] = set()
    for line in changed_lines(base, path):
        out.update(TEXT_SECTIONS.get(enclosing(text, line, section) or "", (ALL,)))
    return out


def test_families(base: str) -> set[str]:
    source = (ROOT / TEST).read_text()
    block = re.search(r"^        families = \{\n(.*?)^        \}", source, re.M | re.S)
    owner: dict[str, set[str]] = {}
    for family, stages in re.findall(r'^ +"(\w+)": \{(.*?)\},?$', block[1] if block else "", re.M | re.S):
        for names in re.findall(r"\[([^\]]*)\]", stages):
            for name in re.findall(r"\w+", names):
                owner.setdefault(name, set()).add(family)
    text = source.split("\n")
    part = re.compile(r"^        async def (\w+)\(")

    def part_of(line: int) -> str | None:
        """The test part a line is in; None for helpers at the top level of main() and the runner."""
        for i in range(min(line, len(text)) - 1, -1, -1):
            if m := part.match(text[i]):
                return m[1]
            if text[i].strip() and len(text[i]) - len(text[i].lstrip()) <= 8:
                return None
        return None

    out: set[str] = set()
    for line in changed_lines(base, TEST):
        out |= owner.get(part_of(line) or "", {ALL})
    return out


def families_for(base: str) -> set[str]:
    paths = set(git("diff", "--name-only", base).split()) | set(git("ls-files", "--others", "--exclude-standard").split())
    out: set[str] = set()
    for path in sorted(paths):
        if path == TEST:
            out |= test_families(base)
        elif path == "tests/panel/harness.html":
            out.add(ALL)
        elif path.startswith(SRC):
            rel = path[len(SRC):]
            if rel.startswith("localize/") and rel.endswith(".ts") and rel != "localize/index.ts" and (ROOT / path).exists():
                out |= text_families(base, path)
            else:
                out.update(next((fams for prefix, fams in PATHS if rel.startswith(prefix)), (ALL,)))
    return out


def main() -> int:
    base = sys.argv[1] if len(sys.argv) > 1 else default_base()
    families = families_for(base)
    print(ALL if ALL in families else " ".join(sorted(families)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
