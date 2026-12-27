"""用本地已有的作者厨房系列动画构建厨师服装。"""

import json
import math
from pathlib import Path
import shutil

from PIL import Image, ImageFilter, ImageDraw, ImageOps, ImageChops
from build_animations import cutout, placement, render, warp


ROOT = Path(__file__).resolve().parent / "assets" / "local" / "zhegou"
EXTRA = ROOT.parents[1] / "candidates" / "raw" / "chef-extra"


def pan_pose():
    """去掉放射线，保留原图里的锅、煎蛋和举锅姿势。"""
    art = cutout(EXTRA / "2.webp", "all")
    mask = Image.new("L", art.size)
    draw = ImageDraw.Draw(mask)
    draw.polygon([(0,64),(25,37),(51,27),(89,27),(111,42),(112,63),(90,86),
                  (104,111),(138,90),(170,78),(190,47),(218,17),(246,10),
                  (274,18),(300,35),(300,168),(256,179),(223,166),(208,194),
                  (201,209),(235,210),(242,221),(221,236),(220,258),(207,277),
                  (182,293),(147,297),(128,300),(107,300),(104,280),(79,264),
                  (44,258),(13,226),(0,225)], fill=255)
    art.putalpha(ImageChops.multiply(art.getchannel("A"), mask))
    # 取边缘原有颜色延伸截断处，避免一整块纯色补丁。
    canvas = Image.new("RGBA", (344, 326))
    canvas.alpha_composite(art, (19, 9))
    for left, start, end, extent in [(True, 141, 223, 14), (False, 44, 174, 19)]:
        edge = 19 if left else 318
        sign = -1 if left else 1
        for y in range(start, end):
            phase = (y - start) / (end - start)
            length = round(extent * math.sin(math.pi * phase) ** 0.65)
            for dx in range(1, length + 1):
                color = canvas.getpixel((edge - sign * min(5, dx // 3), y))
                if not left and 60 <= y <= 110:
                    # 锅沿处延续煎蛋的浅色边缘，避免复制出第二道蛋黄。
                    color = canvas.getpixel((edge - 6, y + 12)) if y > 85 else (218, 209, 195, 255)
                canvas.putpixel((edge + sign * dx, y), color)
    ink = Image.new("RGBA", canvas.size)
    pen = ImageDraw.Draw(ink)
    pen.line([(19,141),(10,152),(5,174),(6,198),(11,214),(19,223)],
             fill=(73,70,73,190), width=3, joint="curve")
    pen.line([(318,44),(330,56),(336,77),(337,112),(333,147),(325,166),(318,174)],
             fill=(74,72,77,185), width=4, joint="curve")
    canvas.alpha_composite(ink.filter(ImageFilter.GaussianBlur(1.6)))
    for box in [(15, 144, 24, 219), (312, 49, 332, 167)]:
        canvas.paste(canvas.crop(box).filter(ImageFilter.GaussianBlur(2.2)), box)
    # 帽檐及脚尖也有原图截边，沿已有线条闭合。
    cap = Image.new("RGBA", canvas.size)
    pen = ImageDraw.Draw(cap)
    pen.polygon([(20,77),(13,87),(11,108),(16,123),(20,126)], fill="#f9f9f8")
    pen.line([(19,77),(13,87),(11,108),(16,123),(20,126)], fill="#646366", width=2)
    pen.line([(122,308),(130,313),(141,313),(150,308)], fill="#646366", width=2)
    canvas.alpha_composite(cap.filter(ImageFilter.GaussianBlur(1.3)))
    return ImageOps.pad(canvas, (300, 300), method=Image.Resampling.LANCZOS)


def save_animation(output, manifest, name, source, frames, duration):
    directory = output / name
    directory.mkdir(parents=True, exist_ok=True)
    filenames = []
    for index, frame in enumerate(frames):
        target = directory / f"{index:03d}.png"
        frame.save(target)
        filenames.append(target.relative_to(output).as_posix())
    manifest[name] = {"frames": filenames, "durations_ms": [duration] * len(frames), "sources": [source]}


def motion_frames(base, motions, count=12, bounce=0):
    position = placement(base)
    frames = []
    for index in range(count):
        phase = 2 * math.pi * index / count
        wave = math.sin(phase)
        posed = warp(base, [(x, y, rx, ry, dx * wave, dy * wave)
                            for x, y, rx, ry, dx, dy in motions])
        frame = render(posed, position, offset_y=-bounce * abs(wave))
        frames.append(frame)
    return frames


def idle_frames(base):
    """铲头和手柄共用一个图层，绕握柄处转动，保持铲柄长度。"""
    pivot = (239, 193)
    mask = Image.new("L", base.size)
    ImageDraw.Draw(mask).polygon([
        (241, 131), (243, 116), (249, 100), (255, 96), (265, 97),
        (285, 105), (289, 111), (288, 123), (283, 135), (279, 139),
        (264, 136), (260, 142), (256, 155), (257, 159), (245, 196),
        (242, 199), (231, 195), (229, 191), (242, 156), (245, 154),
        (251, 135),
    ], fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(0.7))
    spatula = base.copy()
    spatula.putalpha(ImageChops.multiply(base.getchannel("A"), mask))
    # 补回铲子移动时露出的耳朵、脸颊和握柄处的白毛。
    background = base.copy()
    erase = mask.filter(ImageFilter.MaxFilter(9))
    background.putalpha(ImageChops.subtract(background.getchannel("A"), erase))
    pen = ImageDraw.Draw(background)
    pen.polygon([(238, 92), (257, 88), (271, 98), (282, 112), (283, 132),
                 (280, 144), (269, 148), (257, 146), (252, 149), (251, 175),
                 (249, 201), (220, 201), (236, 153)], fill="#fcfaf9")
    pen.line([(254, 88), (267, 94), (277, 108), (283, 121), (283, 135),
              (279, 144), (270, 148), (258, 145), (253, 142)], fill="#656263", width=2)
    pen.line([(253, 144), (254, 159), (254, 179), (249, 194)], fill="#746f70", width=2)
    body = Image.composite(background.filter(ImageFilter.GaussianBlur(1)), base, erase)
    # 把握柄藏在爪子后面的末端收进白毛，防止摆动时露出旧边线。
    cover = Image.new("L", base.size)
    ImageDraw.Draw(cover).polygon([(230, 184), (244, 189), (244, 198), (234, 202), (222, 198)], fill=255)
    body.paste((250, 248, 247, 255), mask=cover.filter(ImageFilter.GaussianBlur(1.2)))
    position = placement(base)
    frames = []
    for i in range(12):
        wave = math.sin(math.tau * i / 12)
        posed = warp(body, [(247, 231, 29, 26, 3 * wave, 7 * wave),
                            (42, 43, 23, 29, 0, 4 * wave),
                            (255, 51, 23, 29, 0, -4 * wave)])
        posed.alpha_composite(spatula.rotate(5 * wave, Image.Resampling.BICUBIC, center=pivot))
        frames.append(render(posed, position))
    return frames


def classic_with_hat(clip, name, chef):
    """沿用经典版的完整帧和时间轴，只在头顶叠加原画厨师帽。"""
    mask = Image.new("L", chef.size)
    ImageDraw.Draw(mask).polygon([(90,0),(215,0),(215,72),(182,72),(179,93),
                                  (174,101),(155,103),(138,101),(125,97),
                                  (118,77),(90,72)], fill=255)
    hat = chef.copy()
    hat.putalpha(ImageChops.multiply(chef.getchannel("A"), mask.filter(ImageFilter.GaussianBlur(0.8))))
    hat = hat.crop(hat.getbbox())
    width, center, angle = (65, (182, 83), 13) if name == "sleep" else (48, (94, 108), 0)
    hat = ImageOps.contain(hat, (width, width), Image.Resampling.LANCZOS)
    hat = hat.rotate(angle, Image.Resampling.BICUBIC, expand=True)
    frames = []
    for filename in clip["frames"]:
        frame = Image.open(ROOT / filename).convert("RGBA")
        frame.alpha_composite(hat, (center[0] - hat.width // 2, center[1] - hat.height // 2))
        frames.append(frame)
    return frames


def build():
    manifest = json.loads((ROOT / "animations.json").read_text(encoding="utf-8"))
    output = ROOT / "themes" / "chef"
    output.mkdir(parents=True, exist_ok=True)
    chef_clips = {}
    # 旧版工作姿势已经用 Pillow 和局部位移处理过，复用这些成品帧。
    for source in ("working_first", "working_second"):
        clip = manifest[source]
        for filename in clip["frames"]:
            target = output / filename
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / filename, target)
        chef_clips[source] = clip
    clean = cutout("F01", "main")
    sparkling = cutout("F01", "all")
    smoky = cutout("F02", "main")
    tired = cutout("F03", "main")
    eager = cutout(EXTRA / "3.webp", "all")
    pan = pan_pose()
    tail = (233, 247, 27, 26, 3, 8)
    spatula = (60, 217, 42, 55, -7, -12)
    raised_paw = (222, 223, 30, 38, 3, -10)
    stars = [(42, 43, 23, 29, 0, 5), (255, 51, 23, 29, 0, -5)]
    save_animation(output, chef_clips, "idle", "chef-extra/3.webp",
                   idle_frames(eager), 120)
    save_animation(output, chef_clips, "approach", "F01",
                   motion_frames(sparkling, [raised_paw, tail, *stars], bounce=0), 130)
    save_animation(output, chef_clips, "happy", "chef-extra/2.webp",
                   motion_frames(pan, [(230, 93, 54, 59, 3, -6),
                                       (174, 228, 32, 31, 4, -4)],
                                 count=16), 95)
    chef_clips["flowers"] = chef_clips["approach"]
    save_animation(output, chef_clips, "moving", "F01",
                   motion_frames(clean, [(114, 271, 27, 23, -5, 14),
                                         (202, 271, 29, 24, 5, -14), spatula, tail],
                                 count=20, bounce=5), 90)
    save_animation(output, chef_clips, "dragging", "F02",
                   motion_frames(smoky, [spatula, raised_paw, tail], bounce=2), 100)
    for name in ("sleep", "mini"):
        frames = classic_with_hat(manifest[name], name, eager)
        save_animation(output, chef_clips, name, "chef-extra/3.webp", frames, 150)
        chef_clips[name]["durations_ms"] = manifest[name]["durations_ms"]
        chef_clips[name]["sources"].append(name)
    save_animation(output, chef_clips, "rest", "F03",
                   motion_frames(tired, [(128, 229, 27, 29, -3, 4),
                                         (175, 234, 27, 29, 3, -4)]), 120)
    save_animation(output, chef_clips, "drink", "F01",
                   motion_frames(clean, [tail]), 150)
    (output / "animations.json").write_text(json.dumps(chef_clips, ensure_ascii=False, indent=2), encoding="utf-8")
    (output / "theme.json").write_text(json.dumps({
        "name": "小小厨师",
        "description": "大眼举铲待机，点击端锅，专注烹饪。©️这狗ZOGGY",
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"厨师主题已生成：{output}")


if __name__ == "__main__":
    build()
