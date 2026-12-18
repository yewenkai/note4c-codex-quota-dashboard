import hashlib
import json
import os
import unittest
from datetime import date, datetime
from pathlib import Path
from tempfile import TemporaryDirectory

from agenda import pack, publish, render, select

TODAY = date(2026, 12, 16)
FONT = Path(
    os.environ.get("AGENDA_FONT", "font/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc")
)
TASKS = [
    {"id": i, "title": title, "date": day, "done": False}
    for i, (day, title) in enumerate(
        [
            ("2026-12-18", "确认机房勘察时间"),
            ("backlog", "更新培训材料"),
            ("2026-12-16", "核对网络改造清单"),
            ("2026-12-15", "收集设备联调反馈"),
            ("2027-01-01", "整理工作计划"),
            ("2026-12-17", "演示看板切换功能"),
            ("2027-02-01", "其他任务"),
        ]
    )
]


class TestAgenda(unittest.TestCase):
    def test_selection(self):
        self.assertEqual(
            select(TASKS, TODAY), [[TASKS[2]["title"]], [TASKS[1]["title"]]]
        )
        self.assertEqual(
            select([dict(TASKS[2], done=True), dict(TASKS[1], done=True)], TODAY),
            [[], []],
        )
        self.assertEqual(
            select([TASKS[2], dict(TASKS[2], ord=1, id=99, title="置顶")], TODAY)[0][0],
            "置顶",
        )
        self.assertEqual(
            pack(render(TASKS, TODAY, FONT)),
            pack(render([TASKS[2], TASKS[1]], TODAY, FONT)),
        )
        from agenda import layout, load_font

        font = load_font(FONT, 16)
        a, b = layout([[], ["测" * 97, "第二项"]], font)
        self.assertEqual("".join(b[0][0]), "测" * 97)
        self.assertEqual(b[1], 0)
        a, b = layout([["任务"] * 14, ["未定"] * 4], font)
        self.assertEqual((len(a[0]), a[1], len(b[0]), b[1]), (8, 6, 2, 2))
        with self.assertRaises(TypeError):
            select([dict(TASKS[0], done=1)], TODAY)

    def test_typography(self):
        from agenda import TEXT_WIDTH, load_font, typography, wrap

        fonts = {n: load_font(FONT, n) for n in (16, 18, 19, 20)}
        lines = wrap("测" * 17 + "。 地址 192.0.2.100:8080", fonts[20], TEXT_WIDTH)
        self.assertTrue(any("192.0.2.100:8080" in line for line in lines))
        self.assertFalse(any(line.startswith("。") for line in lines))
        for groups in [
            [[], []],
            [["短标题"], []],
            [[], ["测试标题" * 24, "第二项"]],
            [["长标题" * 40] * 12, ["未排期"] * 4],
            [["X" * 200], ["第二项"]],
        ]:
            size, leading, gap, sections = typography(groups, fonts)
            height = 51 + 26 * 2 + 6
            for rows, _ in sections:
                height += max(0, len(rows) - 1) * gap
                for lines in rows:
                    height += leading * len(lines)
                    self.assertTrue(
                        all(fonts[size].getlength(t) <= TEXT_WIDTH for t in lines)
                    )
            self.assertLessEqual(height, 299)
        self.assertEqual(typography([["短标题"], []], fonts)[0], 20)

    def test_native_bitmap(self):
        from agenda import TEXT_WIDTH, display_title, load_font, wrap

        self.assertEqual(display_title("📡 测试任务"), "测试任务")
        font = load_font(FONT, 16)
        self.assertEqual(font.getlength("工作日程"), 64)
        if FONT.name == "wqy-zenhei.ttc":
            self.assertIn("Sharp", font.getname()[0])
            self.assertEqual(font.getlength("01"), 16)
        addr = "192.0.2.100~120:16000"
        self.assertIn(addr, wrap("测" * 16 + addr, font, TEXT_WIDTH))

    def test_publish(self):
        with TemporaryDirectory() as tmp:
            dest = Path(tmp)
            now = datetime(2026, 12, 16, 10)
            im = render(TASKS, TODAY, FONT)
            self.assertTrue(publish(im, dest, now))
            m = json.loads((dest / "manifest.json").read_text())
            blob = (dest / m["frame"]["path"]).read_bytes()
            self.assertEqual(hashlib.sha256(blob).hexdigest(), m["revision"])
            self.assertEqual(len(blob), 30000)
            self.assertEqual(
                bytes((b >> shift) & 3 for b in blob for shift in (6, 4, 2, 0)),
                im.tobytes(),
            )
            self.assertFalse(
                publish(
                    render([dict(t, note="private") for t in TASKS], TODAY, FONT),
                    dest,
                    now,
                )
            )
            self.assertNotEqual(pack(render(TASKS, date(2026, 12, 17), FONT)), blob)
            self.assertEqual(len(pack(render([], TODAY, FONT))), 30000)


if __name__ == "__main__":
    unittest.main()
