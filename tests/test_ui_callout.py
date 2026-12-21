"""Offline tests for the ui-callout skill and its Pillow annotation engine."""

from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from runpy import run_path

from PIL import Image, ImageDraw

REPO_ROOT = Path(__file__).resolve().parent.parent
SKILL_DIR = REPO_ROOT / "skills" / "ui-callout"
SKILL_MD = SKILL_DIR / "SKILL.md"
ANNOTATE_PY = SKILL_DIR / "scripts" / "annotate.py"


def _make_sample_screenshot(path: Path, size: tuple[int, int] = (1200, 800)) -> Path:
    img = Image.new("RGBA", size, (245, 247, 250, 255))
    draw = ImageDraw.Draw(img)
    # Sidebar
    draw.rectangle([0, 0, 260, size[1]], fill=(235, 238, 244, 255))
    # Fake button
    draw.rounded_rectangle([920, 48, 1140, 108], radius=12, fill=(36, 99, 235, 255))
    # Fake card
    draw.rounded_rectangle([320, 220, 860, 420], radius=16, fill=(255, 255, 255, 255), outline=(210, 215, 224, 255))
    img.save(path)
    return path


class TestSkillMetadata(unittest.TestCase):
    def test_frontmatter_and_hygiene(self) -> None:
        text = SKILL_MD.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("---\n"), "SKILL.md must start with YAML frontmatter")
        m = re.search(r"\n---\s*\n", text[4:])
        self.assertIsNotNone(m, "SKILL.md must close YAML frontmatter")
        fm_block = text[4 : 4 + m.start()]
        self.assertIn("name: ui-callout", fm_block)
        desc_match = re.search(r"^description:\s*(.+)$", fm_block, re.MULTILINE)
        self.assertIsNotNone(desc_match)
        desc = desc_match.group(1).strip().strip('"').strip("'")
        self.assertLessEqual(len(desc), 60, f"Description too long ({len(desc)} > 60): {desc}")
        self.assertTrue(desc.endswith("."), "Description must end with a period")
        # Ensure no machine-local paths leaked into public skill files
        for md_file in SKILL_DIR.rglob("*.md"):
            content = md_file.read_text(encoding="utf-8")
            self.assertNotIn("/Users/", content, f"Local macOS user path leaked in {md_file}")
            self.assertNotIn("/home/", content, f"Local Linux user path leaked in {md_file}")


class TestAnnotateEngine(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.helpers = run_path(str(ANNOTATE_PY))
        cls.annotate = staticmethod(cls.helpers["annotate"])
        cls.render_grid = staticmethod(cls.helpers["render_grid"])

    def test_annotate_all_shapes_and_coord_spaces(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            raw = _make_sample_screenshot(tmp_dir / "raw.png", (1200, 800))

            # 1. norm1000 with spotlight, title, box, circle, arrow, text
            out1 = tmp_dir / "out_norm1000.png"
            res1 = self.annotate(
                raw,
                out1,
                {
                    "coord_space": "norm1000",
                    "title": "设置向导",
                    "spotlight": True,
                    "items": [
                        {
                            "type": "box",
                            "bbox": [760, 60, 950, 135],
                            "step": 1,
                            "label": "点击保存",
                            "color": "red",
                        },
                        {
                            "type": "circle",
                            "center": [130, 300],
                            "radius": 45,
                            "step": 2,
                            "label": "侧栏菜单",
                            "color": "blue",
                            "label_pos": "right",
                        },
                        {
                            "type": "arrow",
                            "from": [400, 600],
                            "to": [600, 500],
                            "color": "orange",
                            "label": "拖拽到这里",
                        },
                        {
                            "type": "text",
                            "pos": [500, 720],
                            "color": "#22c55e",
                            "label": "状态正常",
                        },
                    ],
                },
            )
            self.assertTrue(res1["ok"])
            self.assertEqual(res1["size"], [1200, 800])
            self.assertEqual(res1["items_drawn"], 4)
            self.assertTrue(out1.exists() and out1.stat().st_size > 1000)

            # 2. css coord_space with auto crop
            out2 = tmp_dir / "out_css_crop.png"
            res2 = self.annotate(
                raw,
                out2,
                {
                    "coord_space": "css",
                    "viewport": [600, 400],
                    "crop": "auto",
                    "items": [
                        {
                            "type": "box",
                            "rect": [460, 24, 110, 30],
                            "step": 1,
                            "label": "Retina 2x 按钮",
                            "color": "red",
                        }
                    ],
                },
            )
            self.assertTrue(res2["ok"])
            self.assertLess(res2["size"][0], 1200)
            self.assertLess(res2["size"][1], 800)

            # 3. window coord_space + explicit crop + JPEG output
            out3 = tmp_dir / "out_window.jpg"
            res3 = self.annotate(
                raw,
                out3,
                {
                    "coord_space": "window",
                    "window_bounds": [100, 50, 600, 400],
                    "crop": [100, 50, 500, 350],
                    "items": [
                        {
                            "type": "box",
                            "rect": [260, 160, 270, 100],
                            "label": "窗口坐标映射",
                            "color": "purple",
                            "arrow": False,
                        }
                    ],
                },
            )
            self.assertTrue(res3["ok"])
            self.assertTrue(out3.exists())
            with Image.open(out3) as im:
                self.assertEqual(im.format, "JPEG")

    def test_grid_and_cli(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            raw = _make_sample_screenshot(tmp_dir / "raw.png", (800, 600))
            grid_out = tmp_dir / "grid.png"
            cli_out = tmp_dir / "cli_out.png"

            p_grid = subprocess.run(
                [sys.executable, str(ANNOTATE_PY), str(raw), str(grid_out), "--grid", "--grid-step", "100"],
                capture_output=True,
                text=True,
                check=True,
            )
            grid_res = json.loads(p_grid.stdout)
            self.assertTrue(grid_res["ok"])
            self.assertEqual(grid_res["size"], [800, 600])
            self.assertTrue(grid_out.exists())

            spec_json = json.dumps(
                {
                    "coord_space": "norm1",
                    "items": [{"type": "box", "bbox": [0.75, 0.05, 0.96, 0.14], "step": 1, "label": "Save"}],
                }
            )
            p_ann = subprocess.run(
                [sys.executable, str(ANNOTATE_PY), str(raw), str(cli_out), "--spec-json", spec_json],
                capture_output=True,
                text=True,
                check=True,
            )
            ann_res = json.loads(p_ann.stdout)
            self.assertTrue(ann_res["ok"])
            self.assertEqual(ann_res["items_drawn"], 1)
            self.assertTrue(cli_out.exists())


if __name__ == "__main__":
    unittest.main()
