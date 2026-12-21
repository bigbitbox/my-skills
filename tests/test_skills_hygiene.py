"""Repository-wide hygiene and metadata validation for all skills under skills/."""

from __future__ import annotations

import re
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SKILLS_ROOT = REPO_ROOT / "skills"

FORBIDDEN_PATTERNS = [
    r"/Users/[A-Za-z0-9._-]+",
    r"/home/[A-Za-z0-9._-]+",
    r"\bperopero\b",
    r"rayzor\.site",
    r"192\.168\.8\.100",
    r"\baa_[A-Za-z0-9]{16,}\b",
    r"\bak_[A-Za-z0-9]{16,}\b",
]


def _parse_frontmatter(text: str) -> str:
    if not text.startswith("---\n"):
        raise AssertionError("SKILL.md must start with '---\\n'")
    m = re.search(r"\n---\s*\n", text[4:])
    if not m:
        raise AssertionError("SKILL.md must close frontmatter with '\\n---\\n'")
    return text[4 : 4 + m.start()]


class TestAllSkillsHygiene(unittest.TestCase):
    def test_all_skills_metadata_and_links(self) -> None:
        skill_dirs = sorted(p for p in SKILLS_ROOT.iterdir() if p.is_dir() and not p.name.startswith("."))
        self.assertGreaterEqual(len(skill_dirs), 1, "Expected at least one skill under skills/")
        known_names = {p.name for p in skill_dirs}

        for sdir in skill_dirs:
            skill_md = sdir / "SKILL.md"
            self.assertTrue(skill_md.exists(), f"Missing SKILL.md in {sdir}")
            text = skill_md.read_text(encoding="utf-8")
            fm = _parse_frontmatter(text)

            # Required metadata checks
            self.assertIn(f"name: {sdir.name}", fm, f"name mismatch in {skill_md}")
            for req in ("description:", "version:", "author:", "license:", "platforms:"):
                self.assertIn(req, fm, f"Missing '{req}' in {skill_md}")

            desc_m = re.search(r"^description:\s*(.+)$", fm, re.MULTILINE)
            assert desc_m is not None, f"Missing description value in {skill_md}"
            desc = desc_m.group(1).strip().strip('"').strip("'")
            self.assertLessEqual(len(desc), 60, f"Description > 60 chars in {sdir.name}: {desc} ({len(desc)})")
            self.assertTrue(desc.endswith("."), f"Description must end with '.' in {sdir.name}: {desc}")

            # Every related_skills entry must resolve in-repo
            rel_m = re.search(r"^\s*related_skills:\s*\[([^\]]*)\]", fm, re.MULTILINE)
            if rel_m:
                entries = [e.strip().strip('"').strip("'") for e in rel_m.group(1).split(",") if e.strip()]
                for entry in entries:
                    self.assertIn(
                        entry,
                        known_names,
                        f"related_skills entry '{entry}' in {sdir.name} does not exist under skills/",
                    )

            # Scan all text files in skill dir for personal leaks / secrets
            for f in sdir.rglob("*"):
                if not f.is_file() or f.suffix.lower() in {".png", ".jpg", ".jpeg", ".gif", ".webp"}:
                    continue
                content = f.read_text(encoding="utf-8")
                for pat in FORBIDDEN_PATTERNS:
                    self.assertIsNone(
                        re.search(pat, content),
                        f"Forbidden pattern {pat!r} matched in {f.relative_to(REPO_ROOT)}",
                    )


if __name__ == "__main__":
    unittest.main()
