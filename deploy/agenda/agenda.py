"""One-way WeekBoard snapshot -> standalone NOTE4C image. No network access."""

import argparse
import hashlib
import io
import json
import os
import re
import tempfile
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from PIL import Image, ImageDraw, ImageFont

BLACK, WHITE, YELLOW, RED = range(4)
PALETTE = [0, 0, 0, 255, 255, 255, 255, 214, 0, 220, 30, 30]


def display_title(title):
    # WeekBoard can prefix titles with emoji missing from the monochrome font.
    plain = re.sub(r"^[\s\U0001F300-\U0001FAFF\uFE0F\u200D]+", "", title)
    return " ".join(plain.split()) or "未命名任务"


def load_font(path, size):
    # Face 2 of Zen Hei is Sharp with native 12–16 px bitmap strikes.
    face = 2 if Path(path).name == "wqy-zenhei.ttc" and size <= 16 else 0
    return ImageFont.truetype(
        str(path), size, index=face, layout_engine=ImageFont.Layout.BASIC
    )


def select(tasks, today):
    if not isinstance(tasks, list):
        raise TypeError("expected a task list")
    groups = [[], []]
    for t in tasks:
        if not isinstance(t["done"], bool) or not isinstance(t["title"], str):
            raise TypeError("invalid task")
        if t["done"] or t["date"] not in (today.isoformat(), "backlog"):
            continue
        order = t.get("ord")
        key = (order if order is not None else 10**9, t["id"])
        groups[int(t["date"] == "backlog")].append((key, display_title(t["title"])))
    return [[title for _, title in sorted(rows)] for rows in groups]


def wrap(s, font, width):
    # Keep addresses and short Latin words intact. Split only oversized runs.
    lines = []
    line = ""
    for token in re.findall(r"[A-Za-z0-9_./:@%+~\-]+|.", s):
        if font.getlength(line + token) > width and line:
            carry = ""
            if token in "，。！？；：、）】》”" and len(line) > 1:
                carry, line = line[-1], line[:-1]
            lines.append(line.rstrip())
            line = carry
        if font.getlength(token) > width:
            for ch in token:
                if font.getlength(line + ch) > width:
                    lines.append(line)
                    line = ""
                line += ch
        elif line or token.strip():
            line += token
    if line:
        lines.append(line.rstrip())
    return lines


TEXT_WIDTH = 344
MAX_LINES = 10


def layout(groups, font):
    data = [
        [wrap(t[:200], font, TEXT_WIDTH) for t in rows[:MAX_LINES]] for rows in groups
    ]
    needed = [sum(map(len, rows)) for rows in data]
    first = min(needed[0], MAX_LINES - min(2, needed[1]))
    budgets = (first, min(needed[1], MAX_LINES - first))
    for rows, titles, budget in zip(data, groups, budgets):
        shown = rows[:budget]
        spare = budget - len(shown)
        result = []
        for lines in shown:
            count = min(len(lines), spare + 1)
            spare -= count - 1
            visible = lines[:count]
            if count < len(lines):
                tail = visible[-1]
                while font.getlength(tail + "…") > TEXT_WIDTH:
                    tail = tail[:-1]
                visible[-1] = tail + "…"
            result.append(visible)
        yield result, len(titles) - len(result)


def typography(groups, fonts):
    # Reserve 48 px for the date, 26 px per section and 10 px for margins.
    for size, leading in [(20, 27), (16, 22), (16, 19)]:
        sections = list(layout(groups, fonts[size]))
        count = sum(len(lines) for rows, _ in sections for lines in rows)
        gaps = sum(max(0, len(rows) - 1) for rows, _ in sections)
        slack = 190 - count * leading
        if leading == 19 or (
            slack >= gaps * 4
            and not any(
                hidden or any(lines[-1].endswith("…") for lines in rows)
                for rows, hidden in sections
            )
        ):
            return size, leading, min(12, slack // max(gaps, 1)), sections


def render(tasks, today, font):
    groups = select(tasks, today)
    im = Image.new("P", (400, 300), WHITE)
    im.putpalette(PALETTE)
    d = ImageDraw.Draw(im)
    d.fontmode = "1"
    fonts = {n: load_font(font, n) for n in (16, 20, 21, 32)}

    def text(x, y, s, n=16, color=BLACK, anchor="lm", bold=False):
        d.text((x, y), s, font=fonts[n], fill=color, anchor=anchor)
        if bold:
            d.text((x + 1, y), s, font=fonts[n], fill=color, anchor=anchor)

    # No grey antialiasing: each shape uses a native BWRY ink.
    text(12, 23, today.strftime("%m"), 32, bold=True)
    d.line((55, 36, 65, 10), fill=RED, width=4)
    text(70, 23, today.strftime("%d"), 32, bold=True)
    text(120, 26, "星期" + "一二三四五六日"[today.weekday()], 16)
    d.rectangle((303, 29, 386, 36), fill=YELLOW)
    text(303, 22, "工作日程", 20)
    d.rectangle((14, 46, 385, 47), fill=BLACK)

    if not any(groups):
        d.ellipse((174, 97, 226, 149), fill=YELLOW)
        d.line([(186, 122), (197, 133), (215, 112)], fill=BLACK, width=4)
        text(200, 178, "今天暂无待办", 21, BLACK, "mm")
        text(200, 210, "暂无未排期事项", 16, BLACK, "mm")
        return im

    size, leading, gap, sections = typography(groups, fonts)
    y = 51
    for section, (rows, hidden) in enumerate(sections):
        count = len(groups[section])
        if section:
            y += 3
            d.line((14, y, 385, y), fill=BLACK)
            y += 3
        d.rectangle((14, y + 5, 21, y + 21), fill=YELLOW if section else RED)
        text(30, y + 13, "未排期" if section else "今天", 16)
        status = f"{count} 项" if count else "暂无安排"
        if hidden:
            status = f"共 {count} 项    另有 {hidden} 项未显示"
        text(385, y + 13, status, 16, BLACK, "rm")
        y += 26
        for i, lines in enumerate(rows):
            if i:
                y += gap
            text(14, y + leading // 2, f"{i + 1:02}", 16)
            for line in lines:
                text(41, y + leading // 2, line, size)
                y += leading
    return im


def pack(im):
    p = im.tobytes()
    if len(p) != 120000 or max(p) > 3:
        raise ValueError("invalid palette or dimensions")
    return bytes(a << 6 | b << 4 | c << 2 | d for a, b, c, d in zip(*[iter(p)] * 4))


def atomic(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
        os.fchmod(f.fileno(), 0o640)
    os.replace(f.name, path)


def publish(im, out, now):
    raw = pack(im)
    rev = hashlib.sha256(raw).hexdigest()
    frame = out / "frames" / (rev + ".bin")
    manifest = out / "manifest.json"
    preview = out / "preview.png"
    frame.parent.mkdir(parents=True, exist_ok=True)
    if (
        frame.is_file()
        and frame.read_bytes() == raw
        and preview.exists()
        and manifest.exists()
    ):
        try:
            if json.loads(manifest.read_bytes())["revision"] == rev:
                return False
        except (KeyError, ValueError, TypeError):
            pass
    buf = io.BytesIO()
    im.convert("RGB").save(buf, "PNG")
    doc = {
        "schemaVersion": 1,
        "revision": rev,
        "generatedAt": int(now.timestamp()),
        "frame": {
            "path": "frames/" + frame.name,
            "sha256": rev,
            "size": len(raw),
            "format": "bwry2bpp",
            "width": 400,
            "height": 300,
        },
    }
    atomic(frame, raw)
    atomic(preview, buf.getvalue())
    atomic(manifest, json.dumps(doc).encode())
    print("Published agenda", rev[:12])
    return True


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("tasks", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("font", type=Path)
    args = parser.parse_args()
    now = datetime.now(ZoneInfo("Asia/Shanghai"))
    source = json.loads(args.tasks.read_bytes())
    publish(render(source, now.date(), args.font), args.out, now)
