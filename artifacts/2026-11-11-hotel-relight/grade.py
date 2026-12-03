#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
保结构的光影迁移 demo（非生成式）：
  原图 -> 参考图的光影氛围（色温/光比/渐晕/局部光源）
不使用任何扩散模型，家具、窗格、木饰面像素结构 100% 不变。
"""
import sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

SRC = "orig.jpg"
REF = "ref.jpg"
OUT_W = 2200  # 处理宽度


def srgb2lin(x):
    return np.where(x <= 0.04045, x / 12.92, ((x + 0.055) / 1.055) ** 2.4)


def lin2srgb(x):
    x = np.clip(x, 0, None)
    return np.where(x <= 0.0031308, x * 12.92, 1.055 * np.power(x, 1 / 2.4) - 0.055)


def aces(x):
    return np.clip((x * (2.51 * x + 0.03)) / (x * (2.43 * x + 0.59) + 0.14), 0, 1)


def gauss(mask, sigma, size=None):
    im = Image.fromarray((np.clip(mask, 0, 1) * 255).astype(np.uint8))
    if size:
        im = im.resize(size, Image.BICUBIC)
    im = im.filter(ImageFilter.GaussianBlur(sigma))
    return np.asarray(im, dtype=np.float32) / 255.0


def blob(shape, cx, cy, rx, ry, rot=0.0):
    """归一化坐标下的椭圆高斯光斑"""
    h, w = shape
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    x = xx / w - cx
    y = yy / h - cy
    c, s = np.cos(rot), np.sin(rot)
    xr = x * c - y * s
    yr = x * s + y * c
    d = (xr / rx) ** 2 + (yr / ry) ** 2
    return np.exp(-d * 2.2).astype(np.float32)


def luma(rgb):
    return rgb @ np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)


def sat(rgb, k, protect_mask=None):
    l = luma(rgb)[..., None]
    out = l + (rgb - l) * k
    out = np.clip(out, 0, 1)
    if protect_mask is not None:
        out = rgb * (1 - protect_mask[..., None]) + out * protect_mask[..., None]
    return out


def load(path, width):
    im = Image.open(path).convert("RGB")
    if im.width > width:
        im = im.resize((width, round(im.height * width / im.width)), Image.LANCZOS)
    return np.asarray(im, dtype=np.float32) / 255.0


# ---------------------------------------------------------------- 变体 A：暖夜
def variant_night(rgb):
    h, w, _ = rgb.shape
    lin = srgb2lin(rgb)

    # 1) 窗区软掩膜：窗是唯一保留的"外光"来源
    l = luma(lin)
    bright = np.clip((l - 0.30) / 0.35, 0, 1)
    win = gauss(bright, sigma=w * 0.02)
    # 限定在画面左上-中部（窗的位置），避免把右墙高光也当成窗
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    gate = np.clip((0.72 - xx / w) / 0.25, 0, 1) * np.clip((0.85 - yy / h) / 0.25, 0, 1)
    win = np.clip(win * gate, 0, 1)
    win = gauss(win, sigma=w * 0.012)

    # 2) 曝光图：整体压暗 1.55EV，窗区只压 0.65EV → 明暗比从 ~1:1 拉到 ~3:1
    ev = -1.55 + win * 0.90
    lin = lin * (2.0 ** ev)[..., None]

    # 3) 白平衡 3100K（暖）+ 窗区偏冷，形成冷窗暖室
    wb = np.array([1.16, 0.965, 0.78], dtype=np.float32)
    wb = wb / (wb @ np.array([0.2126, 0.7152, 0.0722])) ** 1.0
    wb = wb / wb.mean()
    lin = lin * wb
    cool = win[..., None] * np.array([-0.16, 0.02, 0.22], dtype=np.float32)
    lin = lin * (1.0 + cool)

    # 3.5) 抹掉窗光在右墙/木饰面上打出的日光硬斑（夜景里这几道光斑是"错的"）
    l = luma(lin) + 1e-6
    loc = gauss(np.clip(l, 0, 1), sigma=w * 0.014)
    excess = np.clip(l / (loc + 1e-6) - 1.0, 0, None)
    right = np.clip((xx / w - 0.44) / 0.16, 0, 1) * np.clip((0.78 - yy / h) / 0.14, 0, 1)
    right = gauss(right, sigma=w * 0.012)
    onlybright = np.clip((l - 0.20) / 0.14, 0, 1)
    k = np.clip(excess * 1.6, 0, 0.85) * right * onlybright
    lin = lin / (1.0 + k)[..., None]

    # 4) 点亮室内光源（吊灯 / 弧形灯槽 / 顶面圆形灯槽 / 壁灯）
    glow = np.zeros((h, w), dtype=np.float32)
    glow += 0.55 * blob((h, w), 0.437, 0.300, 0.020, 0.045)   # 吊灯
    glow += 0.40 * blob((h, w), 0.610, 0.405, 0.060, 0.045)   # 弧形灯槽
    glow += 0.30 * blob((h, w), 0.855, 0.240, 0.055, 0.045)   # 顶部圆槽
    glow += 0.22 * blob((h, w), 0.860, 0.470, 0.022, 0.030)   # 壁灯
    glow += 0.30 * blob((h, w), 0.300, 0.230, 0.150, 0.030)   # 顶部灯带
    glow *= (1 - win * 0.6)
    warm = np.array([1.00, 0.62, 0.26], dtype=np.float32)
    lin = lin + glow[..., None] * warm * 0.55

    # 5) 影调：ACES 高光滚降 + 黑位下压（暗部要黑得住，只留一点棕）
    x = aces(lin * 0.95)
    x = np.clip((x - 0.010) / 0.990, 0, 1) ** 1.18
    x = x + np.array([0.010, 0.006, 0.003], dtype=np.float32) * (1 - x) ** 3
    rgb = lin2srgb(x)

    # 6) 分级：暗部偏暖棕 / 高光偏奶油
    l2 = luma(rgb)[..., None]
    shadow = np.clip(1 - l2 / 0.35, 0, 1) ** 1.5
    rgb = rgb + shadow * np.array([0.035, 0.016, -0.012], dtype=np.float32)
    rgb = rgb + (l2 ** 2) * np.array([0.020, 0.010, -0.020], dtype=np.float32)

    # 7) 饱和度：整体略降；极暗处去彩，避免木饰面发"猪肝红"
    rgb = sat(rgb, 0.92)
    l3 = luma(rgb)[..., None]
    deep = np.clip((0.10 - l3) / 0.10, 0, 1) ** 1.5
    g = luma(rgb)[..., None]
    rgb = rgb * (1 - deep * 0.45) + g * (deep * 0.45)
    rgb = np.clip(rgb, 0, 1)

    # 8) 渐晕（参考图四周压得很重）
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    r = np.sqrt(((xx / w - 0.5) * 1.0) ** 2 + ((yy / h - 0.5) * 0.85) ** 2) / 0.72
    vig = 1 - 0.38 * np.clip(r, 0, 1) ** 2.0
    rgb = rgb * vig[..., None]

    return np.clip(rgb, 0, 1)


# ------------------------------------------------------------ 变体 B：日光通透
def variant_day(rgb):
    h, w, _ = rgb.shape
    lin = srgb2lin(rgb)

    # 轻微提亮 + 4000K 中性偏暖
    lin = lin * 2.0 ** 0.16
    wb = np.array([1.045, 1.00, 0.955], dtype=np.float32)
    lin = lin * wb

    x = aces(lin * 1.05)
    rgb = lin2srgb(x)

    # 提阴影、压高光（更"通透"），保留窗纱细节
    l = luma(rgb)[..., None]
    rgb = rgb + (1 - l) ** 4 * 0.030          # 提暗部
    rgb = rgb - (l ** 6) * 0.030              # 收高光

    # 干净中性 + 微暖，橙色稍提
    rgb = sat(rgb, 1.04)
    rgb = np.clip(rgb, 0, 1)

    # 极轻渐晕，避免边缘发灰
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    r = np.sqrt(((xx / w - 0.5)) ** 2 + ((yy / h - 0.5) * 0.85) ** 2) / 0.72
    rgb = rgb * (1 - 0.10 * np.clip(r, 0, 1) ** 2)[..., None]

    return np.clip(rgb, 0, 1)


def sharpen(rgb, amount=0.35, radius=1.2):
    im = Image.fromarray((rgb * 255).astype(np.uint8))
    blur = im.filter(ImageFilter.GaussianBlur(radius))
    a = np.asarray(im, dtype=np.float32)
    b = np.asarray(blur, dtype=np.float32)
    return np.clip(a + (a - b) * amount, 0, 255) / 255.0


def to_img(rgb):
    return Image.fromarray((np.clip(rgb, 0, 1) * 255 + 0.5).astype(np.uint8))


def main():
    src = load(SRC, OUT_W)
    a = variant_night(src)
    b = variant_day(src)
    a = sharpen(a, 0.30)
    b = sharpen(b, 0.30)
    ia, ib = to_img(a), to_img(b)
    ia.save("out_night.jpg", quality=94, subsampling=1)
    ib.save("out_day.jpg", quality=94, subsampling=1)
    print("night", ia.size, "day", ib.size)


if __name__ == "__main__":
    main()
