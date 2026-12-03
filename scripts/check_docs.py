"""Documentation consistency checks (run in CI and locally: ``python scripts/check_docs.py``).

Checks:
1. Every relative Markdown link in docs/, AGENTS.md, CLAUDE.md and READMEs resolves to a file.
2. Every ADR referenced anywhere (``ADR-0NN``) is defined in docs/DECISIONS.md.
3. Course citations (CLAUDE.md rule 10): every source abbreviation declared in
   docs/COURSE_TRACEABILITY.md names a file that exists in references/, and every cited page
   or slide (e.g. ``AG p29``, ``KR p93-98``, ``PP s11``) lies within that file's page count.
4. No credential-looking strings appear in documentation.

Exit status is non-zero on any failure; each failure is printed with its location.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOC_FILES = sorted(
    [*ROOT.glob("docs/**/*.md"), ROOT / "AGENTS.md", ROOT / "CLAUDE.md", *ROOT.glob("*/README.md")]
)
LINK = re.compile(r"\[[^\]]*\]\(([^)\s#]+)(?:#[^)]*)?\)")
ADR_REF = re.compile(r"\bADR-(\d{3})\b")
ADR_DEF = re.compile(r"^#{2,3}\s+ADR-(\d{3})\b", re.MULTILINE)
ABBR_ROW = re.compile(r"^\|\s*([A-Z]+)\s*\|\s*`([^`]+)`\s*\((\d+)\s*(?:pp|slides)", re.MULTILINE)
CITATION = re.compile(
    r"\b(PI|PP|INTRO|AG|KR|CSP) ([ps])(\d+)(?:[\u2013-](\d+))?((?:, ?[ps]?\d+(?:[\u2013-]\d+)?)*)"
)
SECRET = re.compile(
    r"(sk-or-v1-[A-Za-z0-9]{20,}|sk-[A-Za-z0-9]{32,}|AKIA[0-9A-Z]{16}|"
    r"(?i:api[_-]?key|secret|token)\s*[:=]\s*['\"]?[A-Za-z0-9_\-]{24,})"
)


def main() -> int:  # noqa: PLR0912 (one linear pass over all checks)
    failures: list[str] = []
    decisions = (ROOT / "docs" / "DECISIONS.md").read_text(encoding="utf-8")
    defined = set(ADR_DEF.findall(decisions))
    if not defined:
        failures.append("docs/DECISIONS.md: no ADR headings found")

    trace = (ROOT / "docs" / "COURSE_TRACEABILITY.md").read_text(encoding="utf-8")
    sources = {abbr: (name, int(pages)) for abbr, name, pages in ABBR_ROW.findall(trace)}
    if len(sources) < 6:
        failures.append(f"COURSE_TRACEABILITY.md: expected 6 sources, found {len(sources)}")
    for abbr, (name, _pages) in sources.items():
        if not (ROOT / "references" / name).exists():
            failures.append(f"source {abbr}: references/{name} does not exist")
    citations = 0

    for path in DOC_FILES:
        if not path.exists():
            continue
        rel = path.relative_to(ROOT).as_posix()
        text = path.read_text(encoding="utf-8")
        for lineno, line in enumerate(text.splitlines(), 1):
            for target in LINK.findall(line):
                if target.startswith(("http://", "https://", "mailto:")):
                    continue
                if not (path.parent / target).resolve().exists():
                    failures.append(f"{rel}:{lineno}: broken link -> {target}")
            for num in ADR_REF.findall(line):
                if num not in defined:
                    failures.append(f"{rel}:{lineno}: ADR-{num} referenced but not defined")
            for m in CITATION.finditer(line):
                abbr = m.group(1)
                if abbr not in sources:
                    continue
                numbers = [int(m.group(3))]
                if m.group(4):
                    numbers.append(int(m.group(4)))
                numbers += [int(n) for n in re.findall(r"\d+", m.group(5) or "")]
                limit = sources[abbr][1]
                citations += 1
                for n in numbers:
                    if not 1 <= n <= limit:
                        failures.append(f"{rel}:{lineno}: {m.group(0)!r} exceeds {abbr} ({limit})")
            if SECRET.search(line):
                failures.append(f"{rel}:{lineno}: credential-like string")

    for failure in failures:
        print(failure)  # noqa: T201
    print(  # noqa: T201
        f"checked {len(DOC_FILES)} files, {len(defined)} ADRs, {citations} course citations: "
        f"{len(failures)} problem(s)"
    )
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
