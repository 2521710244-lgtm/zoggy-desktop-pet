"""从授权使用的原始表情图生成透明 PNG 动画序列。"""

import json
import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageOps
from scipy import ndimage
from scipy.interpolate import RBFInterpolator


ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "assets" / "candidates" / "raw"
OUTPUT = ROOT / "assets" / "local" / "zhegou"
RIG_SIZE = 300
FRAME_SIZE = 320
Y, X = np.mgrid[:RIG_SIZE, :RIG_SIZE]


def read_original(code):
    path = code if isinstance(code, Path) else next(SOURCE.glob(f"{code}.*"))
    with Image.open(path) as image:
        return image.convert("RGB").resize((RIG_SIZE, RIG_SIZE), Image.Resampling.LANCZOS)


def cutout(code, mode="main"):
    """从边缘连通的青色背景开始抠图，保留角色内部的眼罩等相近色。"""
    original = np.asarray(read_original(code), dtype=np.float32)
    border = np.concatenate((original[0], original[-1], original[:, 0], original[:, -1]))
    background = np.median(border, axis=0)
    distance = np.linalg.norm(original - background, axis=2)
    threshold = 70 if code == "I02" else 40
    candidate = distance < threshold
    edges = np.zeros(candidate.shape, dtype=bool)
    edges[0] = edges[-1] = True
    edges[:, 0] = edges[:, -1] = True
    outside = ndimage.binary_propagation(edges & candidate, mask=candidate)
    components, count = ndimage.label(~outside)
    sizes = np.bincount(components.ravel())
    sizes[0] = 0
    main = int(np.argmax(sizes))
    keep = components == main

    if mode != "main":
        centers = ndimage.center_of_mass(np.ones_like(components), components, range(1, count + 1))
        for index, (cy, cx) in enumerate(centers, 1):
            if sizes[index] < 75:
                continue
            if mode == "work" and not (80 < cx < 240 and 0 < cy < 280):
                continue
            if mode == "sleep" and cy > 100:
                continue
            if mode == "mini" and cy > 200:
                continue
            keep |= components == index

    # 捧花图的浅色脸部容易被误认为渐变背景，保护内部原始像素。
    protected = np.zeros(keep.shape, dtype=bool)
    if code == "I02":
        mask = Image.new("L", (RIG_SIZE, RIG_SIZE))
        ImageDraw.Draw(mask).polygon([
            (148, 118), (168, 113), (183, 118), (200, 128),
            (247, 132), (267, 136), (270, 174), (271, 190),
            (261, 204), (239, 207), (194, 207), (165, 210),
            (145, 207),
        ], fill=255)
        protected = np.asarray(mask) == 255
        keep |= protected

    # 补足一像素边缘并还原抗锯齿颜色，避免浅蓝底残留在轮廓周围。
    edge = ndimage.binary_dilation(keep) & ~ndimage.binary_erosion(keep) & ~protected
    alpha = keep.astype(np.float32)
    alpha[edge] = np.clip((distance[edge] - 12) / 65, 0, 1)
    rgba = np.zeros((*keep.shape, 4), dtype=np.uint8)
    rgba[:, :, :3] = original.astype(np.uint8)
    valid = edge & (alpha > 0.01)
    foreground = (original[valid] - background * (1 - alpha[valid, None])) / alpha[valid, None]
    rgba[valid, :3] = np.clip(foreground, 0, 255).astype(np.uint8)
    rgba[:, :, 3] = np.round(alpha * 255).astype(np.uint8)
    return Image.fromarray(rgba, "RGBA")


def warp(image, motions):
    """局部软变形：每个部位采用椭圆形渐变权重，保持原画笔触连续。"""
    dx = np.zeros(X.shape, dtype=np.float32)
    dy = np.zeros(X.shape, dtype=np.float32)
    for cx, cy, rx, ry, shift_x, shift_y in motions:
        radius = ((X - cx) / rx) ** 2 + ((Y - cy) / ry) ** 2
        weight = np.clip(1 - radius, 0, 1) ** 1.5
        dx += shift_x * weight
        dy += shift_y * weight
    return deform(image, dx, dy)


def deform(image, dx, dy):
    # 在预乘 alpha 空间插值，透明轮廓不会出现黑边。
    data = np.array(image, dtype=np.float32) / 255
    data[:, :, :3] *= data[:, :, 3, None]
    coordinates = [Y - dy, X - dx]
    transformed = np.stack([
        ndimage.map_coordinates(data[:, :, channel], coordinates, order=1, mode="constant")
        for channel in range(4)
    ], axis=2)
    alpha = transformed[:, :, 3]
    transformed[:, :, :3] /= np.maximum(alpha[:, :, None], 0.00001)
    return Image.fromarray(np.clip(transformed * 255, 0, 255).astype(np.uint8), "RGBA")


def walking_displacement():
    """计算交替摆臂和抬脚的平滑位移场，头部及躯干由固定点约束。"""
    fixed = [
        (0, 0), (299, 0), (0, 299), (299, 299), (0, 100),
        (0, 180), (0, 260), (299, 100), (299, 175), (299, 250),
        (60, 299), (150, 299), (235, 299), (30, 100), (70, 90),
        (120, 70), (175, 70), (225, 80), (240, 125), (225, 146),
        (207, 154), (199, 170), (179, 190), (155, 195), (120, 190),
        (98, 184), (80, 177), (57, 163), (34, 143), (112, 199),
        (140, 210), (168, 210), (188, 203), (203, 191), (145, 240),
        (170, 238), (225, 225), (238, 211), (258, 236), (240, 253),
    ]
    # 各控制点依次为原坐标和水平、垂直位移，左右手脚反向运动。
    limbs = [
        (58, 215, -4, -19), (66, 225, -4, -20), (85, 213, -3, -14),
        (83, 199, -2, -8), (98, 207, 0, -5),
        (248, 148, 2, 20), (260, 161, 2, 22), (251, 178, 2, 20),
        (233, 181, 1, 12), (218, 180, 0, 4),
        (92, 243, 0, 10), (110, 245, 0, 12), (127, 250, 0, 9),
        (108, 264, 0, 9), (120, 224, 0, 4),
        (185, 252, 7, -13), (199, 263, 7, -14), (208, 269, 6, -12),
        (211, 250, 5, -10), (188, 239, 2, -5),
    ]
    original = np.array(fixed + [(x, y) for x, y, dx, dy in limbs])
    target = np.array(fixed + [(x + dx, y + dy) for x, y, dx, dy in limbs])
    interpolate = RBFInterpolator(target, target - original, kernel="thin_plate_spline")
    displacement = interpolate(np.column_stack([X.ravel(), Y.ravel()])).reshape(RIG_SIZE, RIG_SIZE, 2)

    # 锁定头部内部像素，边缘使用渐变衔接，避免脸部或耳朵随手臂变形。
    mask = Image.new("L", (RIG_SIZE, RIG_SIZE))
    ImageDraw.Draw(mask).polygon([
        (25, 70), (230, 65), (239, 127), (217, 145), (210, 164),
        (184, 180), (145, 188), (102, 184), (76, 180), (56, 165), (25, 142),
    ], fill=255)
    weight = 1 - np.asarray(mask.filter(ImageFilter.GaussianBlur(3)), dtype=float) / 255
    displacement *= weight[:, :, None]
    return displacement[:, :, 0], displacement[:, :, 1]


def placement(image, anchor_y=None):
    box = image.getbbox()
    left, top, right, bottom = box
    scale = min(286 / (right - left), 286 / (bottom - top))
    anchor = bottom if anchor_y is None else anchor_y
    # 在同一动作中固定缩放和定位，避免每一帧随轮廓变化产生抖动。
    x = FRAME_SIZE / 2 - (left + right) / 2 * scale
    y = min(302 - anchor * scale, 307 - bottom * scale)
    y = max(y, 14 - top * scale)
    return scale, x, y


def render(image, position, scale_x=1.0, scale_y=1.0, offset_y=0):
    scale, x, y = position
    width = round(RIG_SIZE * scale * scale_x)
    height = round(RIG_SIZE * scale * scale_y)
    sprite = image.resize((width, height), Image.Resampling.LANCZOS)
    canvas = Image.new("RGBA", (FRAME_SIZE, FRAME_SIZE))
    canvas.alpha_composite(sprite, (round(x + (RIG_SIZE * scale - width) / 2),
                                    round(y + RIG_SIZE * scale - height + offset_y)))
    return canvas


def save_clip(name, frames, durations, manifest, source_codes, *, output=OUTPUT):
    directory = output / name
    directory.mkdir(parents=True, exist_ok=True)
    filenames = []
    for i, frame in enumerate(frames):
        path = directory / f"{i:03d}.png"
        frame.save(path)
        filenames.append(path.relative_to(output).as_posix())
    manifest[name] = {
        "frames": filenames,
        "durations_ms": durations,
        "sources": source_codes,
    }


def build():
    OUTPUT.mkdir(parents=True, exist_ok=True)
    manifest = {}

    idle = cutout("E04")
    pos = placement(idle)
    frames = []
    for i in range(12):
        phase = 2 * math.pi * i / 12
        hands = math.sin(phase) * 8
        frame = warp(idle, [
            (124, 210, 25, 28, 0, hands),
            (166, 211, 25, 28, 0, -hands),
            (250, 222, 26, 24, 1.5 * math.sin(phase), 6 * math.sin(phase)),
        ])
        frames.append(render(frame, pos))
    save_clip("idle", frames, [100] * 12, manifest, ["E04"])

    approach = ImageOps.mirror(cutout("E02"))
    flowers = cutout("I02", "all")
    for name, source, base in (("approach", "E02", approach), ("flowers", "I02", flowers)):
        # 图片在接近反应期间轻轻浮动，保持原来的坐姿和捧花画面。
        pos = placement(base)
        frames = [render(base, pos, offset_y=-2 * math.sin(2 * math.pi * i / 8)) for i in range(8)]
        save_clip(name, frames, [200] * 8, manifest, [source])

    first, second = cutout("G01", "all"), cutout("I01", "all")
    frames = []
    for base in (first, second):
        pos = placement(base)
        for i in range(10):
            phase = math.sin(math.pi * i / 9)
            frames.append(render(base, pos, 1 + 0.025 * phase, 1 + 0.025 * phase, -3 * phase))
    save_clip("happy", frames, [50] * 10 + [100] * 10, manifest, ["G01", "I01"])

    walking = cutout("I03")
    dx, dy = walking_displacement()
    pos = placement(walking)
    frames = []
    for i in range(20):
        # 每四帧交替一次姿态，使用余弦插值让摆动连续。
        amount = (1 - math.cos(math.pi * i / 4)) / 2
        frame = deform(walking, dx * amount, dy * amount)
        swing = math.sin(2 * math.pi * i / 5) * 4
        frame = warp(frame, [(241, 231, 29, 26, 1.5 * math.sin(i), swing)])
        frames.append(render(frame, pos))
    save_clip("moving", frames, [90] * 20, manifest, ["I03"])

    sleep = cutout("I04", "sleep")
    pos = placement(sleep)
    frames = []
    for i in range(16):
        phase = math.sin(2 * math.pi * i / 16)
        frame = warp(sleep, [
            (142, 224, 70, 40, 0, 2 * phase),
            (160, 52, 68, 32, 0, -2 * phase),
        ])
        frames.append(render(frame, pos))
    save_clip("sleep", frames, [125] * 16, manifest, ["I04"])

    # 将四颗爱心独立成图层，平移而不是拉伸，保留原有心形。
    mini = cutout("D01", "mini")
    pos = placement(mini)
    heart_boxes = [(8, 10, 54, 48), (63, 21, 103, 57),
                   (104, 47, 142, 77), (4, 59, 35, 86)]
    hearts = [mini.crop(box) for box in heart_boxes]
    body = mini.copy()
    for box in heart_boxes:
        body.paste((0, 0, 0, 0), box)
    frames = []
    for i in range(12):
        angle = 2 * math.pi * i / 12
        phase = math.sin(angle)
        frame = warp(body, [
            (200, 145, 60, 36, 0, 1.5 * phase),
            (280, 103, 31, 31, 2 * phase, 10 * phase),
        ])
        for j, (box, heart) in enumerate(zip(heart_boxes, hearts)):
            amplitude = 5 if j == 3 else 9
            dy = round(amplitude * math.sin(angle + j * 0.6))
            frame.alpha_composite(heart, (box[0], box[1] + dy))
        frames.append(render(frame, pos).crop((0, 95, FRAME_SIZE, FRAME_SIZE)))
    save_clip("mini", frames, [150] * 12, manifest, ["D01"])

    # 被拖拽时使用 E03 的举手姿态，保留星星和原图上半身。
    dragging = cutout("E03", "all")
    pos = placement(dragging)
    frames = []
    for i in range(12):
        phase = math.sin(2 * math.pi * i / 12)
        frame = warp(dragging, [
            (72, 211, 28, 30, 2 * phase, -5 * phase),
            (235, 213, 28, 32, -2 * phase, 5 * phase),
            (41, 43, 22, 29, 0, 3 * phase),
            (75, 70, 17, 18, 0, -2 * phase),
        ])
        frames.append(render(frame, pos))
    save_clip("dragging", frames, [100] * 12, manifest, ["E03"])

    for name, code in (("working_first", "F01"), ("working_second", "F02")):
        base = cutout(code, "work")
        pos = placement(base)
        frames = []
        for i in range(12):
            phase = math.sin(2 * math.pi * i / 12)
            frame = warp(base, [
                (155, 242, 22, 20, 3 * phase, 1.5 * phase),
                (237, 247, 21, 24, 1.5 * phase, 3 * phase),
            ])
            frames.append(render(frame, pos))
        save_clip(name, frames, [120] * 12, manifest, [code])

    for name, code in (("drink", "E07"), ("rest", "E06")):
        base = cutout(code, "all")
        pos = placement(base)
        save_clip(name, [render(base, pos)], [1000], manifest, [code])

    (OUTPUT / "animations.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"Generated {sum(len(clip['frames']) for clip in manifest.values())} frames in {OUTPUT}")


if __name__ == "__main__":
    build()
