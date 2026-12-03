#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""拼 2x2 对比图：参考 / 原图 / A 暖夜 / B 日光"""
from PIL import Image, ImageDraw, ImageFont

W = 1100
GAP = 18
PAD = 18
LABEL_H = 54

def font(sz):
    for p in ["/System/Library/Fonts/PingFang.ttc",
              "/System/Library/Fonts/STHeiti Medium.ttc",
              "/System/Library/Fonts/Supplemental/Arial Unicode.ttf"]:
        try:
            return ImageFont.truetype(p, sz)
        except Exception:
            pass
    return ImageFont.load_default()

def load(p):
    im = Image.open(p).convert("RGB")
    h = round(im.height * W / im.width)
    return im.resize((W, h), Image.LANCZOS)

ref, orig, night, day = load("ref.jpg"), load("orig.jpg"), load("out_night.jpg"), load("out_day.jpg")
H = max(i.height for i in [orig, night, day])
ref = ref.resize((W, round(ref.height * 1)), Image.LANCZOS)

tiles = [
    (ref,   "① 光影参考（大理古城安东）", (255, 236, 210)),
    (orig,  "② 原图（DSC00460 · 自然光 5000K）", (210, 225, 240)),
    (night, "③ A 暖夜迁移 · 保结构调色", (255, 226, 190)),
    (day,   "④ B 日光通透 · 保结构调色", (215, 240, 225)),
]

cw, ch = W, max(t.height for t, _, _ in tiles)
sheet = Image.new("RGB", (PAD * 2 + cw * 2 + GAP, PAD * 2 + (ch + LABEL_H) * 2 + GAP), (17, 17, 17))
d = ImageDraw.Draw(sheet)
f = font(30)

for i, (im, label, color) in enumerate(tiles):
    cx = PAD + (i % 2) * (cw + GAP)
    cy = PAD + (i // 2) * (ch + LABEL_H + GAP)
    # 居中放置（高度不一时垂直居中）
    oy = cy + LABEL_H + (ch - im.height) // 2
    sheet.paste(im, (cx, oy))
    d.rectangle([cx, cy, cx + cw, cy + LABEL_H], fill=(26, 26, 26))
    d.text((cx + 16, cy + 10), label, font=f, fill=color)

sheet.save("compare.jpg", quality=92, subsampling=1)
print(sheet.size)
