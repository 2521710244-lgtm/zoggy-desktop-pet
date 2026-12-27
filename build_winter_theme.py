"""Build the local blue-scarf theme from three original winter illustrations."""

from functools import lru_cache
import json
import math
from pathlib import Path

from PIL import Image, ImageChops, ImageFilter, ImageDraw, ImageOps
import numpy as np
from scipy import ndimage
from build_winter_cutouts import contour_matte, PAD

from build_animations import RIG_SIZE, placement, render, save_clip, warp
from build_winter_cutouts import OUTPUT as CUTOUTS, COLD_AIR, effect_layer, source_pixels

ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / "assets" / "local" / "zhegou" / "themes" / "winter"
POST = "https://www.xiaohongshu.com/explore/6aed9597000000002b01e681"
LEFT_PAW = [(47,154),(47,146),(51,139),(58,135),(67,136),(77,142),(81,153),
            (84,160),(74,167),(60,170),(52,166)]
RIGHT_PAW = [(239,141),(239,130),(245,121),(255,114),(266,114),(275,119),
             (278,128),(275,138),(269,147),(261,151),(250,150)]


def pose(name):
    """保留检阅图的留白，按同一比例缩放所有图层。"""
    body = Image.open(CUTOUTS / f"{name}.png").convert("RGBA")
    bubbles = [Image.open(CUTOUTS / f"{name}-bubble-{i}.png").convert("RGBA")
               for i in range(1, len(COLD_AIR[name]) + 1)]
    reference = Image.open(CUTOUTS / f"{name}-with-bubbles.png").convert("RGBA")
    size = (RIG_SIZE, RIG_SIZE)
    return body.resize(size), [layer.resize(size) for layer in bubbles], placement(reference.resize(size))


def float_bubbles(body, bubbles, phase, amplitude=1):
    result = Image.new("RGBA", body.size)
    for index, layer in enumerate(bubbles):
        angle = phase + index * 1.6
        result.alpha_composite(layer, (round(2 * amplitude * math.cos(angle)),
                                       round(3 * amplitude * math.sin(angle))))
    result.alpha_composite(body)
    return result


def paw_layer(image, outline):
    paw = effect_layer(image, outline)
    paw = paw.crop(paw.getbbox())
    paw.thumbnail((33, 30), Image.Resampling.LANCZOS)
    return paw


def standing_frames(walking):
    body, bubbles, position = pose("standing")
    source = Image.fromarray(source_pixels("standing")).convert("RGBA")
    left, right = [paw_layer(source, points) for points in (LEFT_PAW, RIGHT_PAW)]
    if not walking:
        # 沿脸颊和围巾的接缝移除原来的举手姿势。
        for outline in [
            [(39,122),(58,133),(70,133),(79,138),(80,150),(83,160),(92,169),(39,180)],
            [(232,141),(239,130),(245,119),(252,108),(290,107),(290,155),(250,155),(239,149)],
        ]:
            mask = effect_layer(source, outline).getchannel("A").resize(body.size)
            body.putalpha(ImageChops.subtract(body.getchannel("A"), mask))
    frames = []
    for index in range(16):
        phase = math.tau * index / 16
        stroke = math.sin(phase * 2)
        sway = math.sin(phase)
        # 连同围巾尾巴和相邻轮廓一起变形，避免原位置留下重影。
        motions = [(241, 179, 47, 36, 3 * sway, 6 * sway)]
        if walking:
            motions.extend([(123, 211, 32, 22, 5 * stroke, -6 * stroke),
                            (218, 210, 31, 22, -4 * stroke, 4 * stroke)])
        posed = warp(body, motions)
        if not walking:
            posed.alpha_composite(left, (round(127 + 5 * stroke), round(185 + 3 * stroke)))
            posed.alpha_composite(right, (round(149 - 5 * stroke), round(184 - 3 * stroke)))
        frames.append(render(float_bubbles(posed, bubbles, phase), position,
                             offset_y=-4 * abs(stroke) if walking else 0))
    return frames


def pulse_anger_mark(body, phase):
    """从原画提取生气符号，围绕中心缩放，羽化白毛接缝。"""
    box = (221, 119, 249, 151)
    mark = body.crop(box)
    factor = 1 + 0.22 * math.sin(phase * 2)
    size = tuple(round(length * factor) for length in mark.size)
    mark = mark.resize(size, Image.Resampling.LANCZOS)
    patch = Image.new("RGBA", (38, 42), body.getpixel((239, 151)))
    patch.paste(mark, ((38 - size[0]) // 2, (42 - size[1]) // 2))
    mask = Image.new("L", patch.size)
    mask.paste(255, (2, 2, 36, 40))
    body.paste(patch, (216, 114),
               mask.filter(ImageFilter.GaussianBlur(1)))


def reaction_frames(name):
    body, bubbles, position = pose(name)
    if name == "heart":
        # 只压短围巾下方的躯干，脸和爱心上半部分保持原比例。
        chest = body.crop((0, 211, RIG_SIZE, RIG_SIZE))
        body = body.crop((0, 0, RIG_SIZE, 211))
        shortened = Image.new("RGBA", (RIG_SIZE, RIG_SIZE))
        shortened.paste(body)
        shortened.paste(chest.resize((RIG_SIZE, 69), Image.Resampling.LANCZOS), (0, 211))
        body = shortened
        scale, x, y = position
        position = scale, x, y + 20 * scale
    frames = []
    for index in range(16):
        phase = math.tau * index / 16
        sway = math.sin(phase)
        # 鼻涕根部固定，末端随局部位移场摆动，周围线条自然衔接。
        if name == "heart":
            motions = [(84, 179, 26, 24, 6 * sway, 3 * sway),
                       (202, 181, 62, 58, 0, -6 * sway)]
        else:
            motions = [(114, 171, 23, 19, 6 * sway, 7 * sway)]
        posed = warp(body, motions)
        if name == "breath":
            pulse_anger_mark(posed, phase)
        amplitude = 1.5 if name == "heart" else 1
        frames.append(render(float_bubbles(posed, bubbles, phase, amplitude), position))
    return frames


# 原图坐标按 300 像素画布标记，避开文字、背景和旁边的角色。
OUTLINES = {
    1: [(18,143),(19,133),(26,122),(36,113),(48,107),(59,99),(69,95),
        (80,95),(89,103),(98,100),(108,100),(117,103),(122,114),(140,116),
        (159,120),(180,124),(196,127),(203,123),(213,120),(222,121),(227,123),
        (234,118),(245,115),(254,116),(264,120),(271,128),(278,142),(284,162),
        (286,179),(281,194),(274,202),(264,206),(253,205),(242,199),(239,209),
        (235,217),(231,221),(233,227),(230,234),(221,240),(214,242),(210,247),
        (213,252),(209,258),(201,262),(190,264),(190,271),(184,274),(169,266),
        (156,264),(143,264),(137,268),(130,273),(121,271),(111,263),(104,253),
        (100,243),(91,239),(80,232),(70,225),(60,218),(55,210),(55,205),
        (50,200),(48,193),(50,187),(57,179),(66,169),(65,161),(59,163),
        (46,164),(35,162),(24,157),(19,151)],
    2: [(38,158),(39,112),(47,89),(61,74),(73,71),(81,77),(83,104),(105,100),(111,91),(116,79),(126,71),(134,72),(133,83),(148,80),(159,83),(176,72),(197,66),(211,69),(217,79),(213,91),(201,95),(190,109),(195,137),(209,126),(220,122),(230,128),(236,122),(246,123),(265,138),(278,151),(277,159),(266,165),(246,166),(249,181),(266,172),(275,175),(276,187),(262,200),(260,219),(271,224),(296,222),(298,245),(285,258),(264,261),(238,258),(217,254),(198,245),(188,235),(168,237),(158,233),(145,239),(151,246),(141,253),(120,249),(93,240),(69,223),(51,201)],
    3: [(20,242),(21,237),(30,234),(43,233),(47,229),(47,215),(49,208),
        (47,201),(42,193),(37,179),(33,169),(35,166),(42,168),(52,176),(60,182),
        (67,177),(75,173),(79,176),(79,186),(87,189),(91,183),(96,177),(104,172),
        (114,168),(122,167),(129,170),(137,168),(144,171),(148,177),(160,173),
        (179,166),(199,161),(214,155),(219,150),(224,145),(231,143),(237,146),
        (245,139),(252,137),(260,139),(266,145),(268,153),(265,162),(258,169),
        (249,174),(251,184),(253,193),(266,188),(276,186),(282,190),(283,196),
        (278,204),(271,210),(263,214),(265,219),(259,225),(246,231),(233,236),
        (223,241),(221,248),(224,254),(223,260),(217,265),(202,268),(181,269),
        (159,269),(139,267),(114,265),(97,262),(74,259),(51,255),(31,251),(23,247)],
    5: [(43,109),(48,94),(64,80),(83,72),(94,72),(101,80),(109,78),(115,89),(140,93),(167,96),(209,101),(220,94),(232,94),(239,99),(248,91),(258,93),(267,102),(274,124),(273,141),(266,153),(254,159),(246,157),(243,182),(250,196),(246,205),(237,210),(246,226),(245,241),(235,245),(225,239),(225,267),(220,274),(212,272),(205,267),(180,265),(106,267),(100,273),(90,274),(82,263),(81,230),(77,224),(66,236),(55,238),(50,233),(54,220),(65,201),(53,197),(47,187),(49,174),(59,169),(52,162),(49,153),(52,144),(64,133),(64,125),(49,122)],
    6: [(5,94),(7,79),(15,68),(28,61),(44,60),(59,66),(72,79),(82,93),(91,105),(111,105),(121,108),(129,119),(159,117),(207,115),(218,113),(224,102),(234,98),(242,102),(253,94),(266,94),(283,107),(287,119),(286,135),(279,143),(266,148),(250,145),(250,163),(258,173),(258,186),(250,195),(238,198),(235,218),(242,226),(250,214),(258,207),(272,211),(278,195),(283,199),(279,215),(282,221),(271,241),(256,262),(245,260),(233,251),(226,241),(219,255),(206,271),(197,271),(191,261),(161,259),(157,274),(142,271),(125,265),(121,256),(120,240),(111,239),(87,225),(62,210),(32,189),(15,170),(4,147),(0,124),(1,104)],
    7: [(23,195),(28,172),(39,157),(43,134),(52,112),(67,98),(85,88),(111,88),(131,96),(146,112),(157,121),(180,126),(201,132),(216,137),(224,132),(235,136),(242,132),(253,136),(266,148),(269,161),(262,171),(264,180),(273,193),(281,212),(289,242),(292,259),(286,273),(273,279),(209,280),(177,278),(150,281),(115,279),(100,278),(92,287),(74,292),(61,290),(52,282),(25,281),(16,275),(13,265),(16,226)],
    4: [(27,174),(29,156),(40,131),(55,113),(68,106),(82,104),(96,108),(105,118),(138,115),(174,112),(199,110),(207,99),(222,93),(234,96),(245,90),(260,94),(275,107),(286,122),(289,135),(281,146),(271,152),(258,152),(258,168),(252,188),(248,193),(254,207),(253,218),(245,224),(247,241),(259,241),(269,231),(273,239),(277,234),(284,242),(280,256),(269,265),(249,266),(241,276),(224,283),(194,285),(168,288),(149,285),(143,280),(129,284),(103,285),(87,282),(79,278),(63,280),(59,276),(66,261),(65,234),(57,223),(58,211),(66,204),(63,193),(62,181),(48,187),(33,185)]
}


def repair_outline(source, mask):
    """沿原图笔迹校正边缘，只有断开的短段才用相邻线条补齐。"""
    rgb = np.asarray(source.convert("RGB"), dtype=float)
    inside = np.asarray(mask) > 127
    distance = ndimage.distance_transform_edt(inside) - ndimage.distance_transform_edt(~inside)
    brightness = rgb.mean(axis=2)
    ink = (brightness < 170) & (np.abs(distance) < 5)
    # 在手绘轮廓附近保留深色笔迹，避免浅色雪地和青底卷入。
    alpha = np.asarray(mask).copy()
    alpha[(np.abs(distance) <= 3) & ink] = 255
    alpha[(distance < 0) & ~ink] = 0
    edge = (distance > -3) & (distance < 4)
    cyan = (rgb[:,:,1] - rgb[:,:,0] > 22) & (brightness > 180)
    alpha[edge & cyan & ~ink] = 0
    alpha = Image.fromarray(alpha).filter(ImageFilter.GaussianBlur(0.65))
    # 轻度补线，保留原画的铅笔颗粒和已有勾线。
    rim = (np.asarray(alpha) > 80) & (np.asarray(alpha) < 210)
    missing = rim & (ndimage.minimum_filter(brightness, size=5) > 175)
    adjusted = np.asarray(source).copy()
    adjusted[missing,:3] = (rgb[missing] * 0.57 + 78 * 0.43).astype('uint8')
    # 轮廓外的抗锯齿像素混有原底色，恢复为原画的灰色笔迹。
    fringe = (distance < 2) & (distance > -4) & (rgb[:,:,1] - rgb[:,:,0] > 12)
    adjusted[fringe,:3] = np.mean(rgb[fringe], axis=1, keepdims=True).astype("uint8")
    return Image.fromarray(adjusted), alpha


def clear_steam(source):
    """去掉脸上的半透明粉色叠层，保留眼睛、腮红及嘴部线条。"""
    pixels = np.asarray(source).copy()
    rgb = pixels[:,:,:3].astype(float)
    y,x = np.indices(rgb.shape[:2])
    region = (y >= 90) & (y < 203) & (x > 40) & (x < 258)
    pink = np.clip((rgb[:,:,0] - rgb[:,:,1] - 5) / 20, 0, 1)
    highlight = np.clip((rgb.mean(axis=2) - 120) / 75, 0, 1)
    strength = pink * highlight * region
    for channel in (1,2):
        rgb[:,:,channel] += strength * np.clip(rgb[:,:,0] - rgb[:,:,channel], 0, 32) * 0.91
    # 原图热气的边界穿过额头和右侧脸颊，将这几段浅色弧线柔化。
    region_mask = Image.new("L", source.size)
    pen = ImageDraw.Draw(region_mask)
    pen.line([(237,99),(251,104),(252,115),(246,126),(242,136),(244,149),
              (232,163),(217,176),(207,183),(188,188)], fill=235, width=6)
    pen.line([(54,114),(53,128),(55,146),(56,157),(61,169)], fill=200, width=5)
    seam = np.asarray(region_mask.filter(ImageFilter.GaussianBlur(1.2))) / 255
    clean = ndimage.gaussian_filter(rgb,(3,3,0))
    blend = seam * (rgb.mean(axis=2) > 180)
    rgb = rgb * (1 - blend[:,:,None]) + clean * blend[:,:,None]
    pixels[:,:,:3] = np.clip(rgb,0,255).astype('uint8')
    return Image.fromarray(pixels)


# 沿原图描出整团热气的外缘，底部收拢到杯沿。
STEAM_OUTLINE = [
    (132, 219), (109, 209), (83, 199), (66, 185), (55, 163), (53, 137),
    (53, 113), (56, 100), (54, 86), (61, 72), (76, 60), (89, 58),
    (98, 42), (112, 38), (126, 44), (140, 36), (151, 37), (158, 47),
    (171, 40), (184, 42), (190, 51), (210, 49), (226, 55), (234, 65),
    (234, 78), (245, 89), (251, 107), (247, 125), (242, 138), (243, 152),
    (234, 165), (212, 183), (183, 198), (155, 210),
]


@lru_cache(maxsize=1)
def steam_matte():
    return np.asarray(contour_matte(STEAM_OUTLINE, 300 + 2 * PAD), dtype=float) / 255


def rising_steam(frame, position, phase):
    """围绕杯沿变形，上部逐渐变宽，气团内的浅色波纹持续向上流动。"""
    scale, x, y = position
    yy, xx = np.indices((frame.height, frame.width), dtype=float)
    local_y = (yy - y) / scale
    local_x = (xx - x) / scale
    height = np.clip((219 - local_y) / 180, 0, 1)
    wave = phase - height * math.tau
    spread = 1 + height * (0.09 + 0.08 * np.sin(wave + 1.2))
    drift = height * (10 * np.sin(wave) + 4 * np.cos(phase + height * 4))
    sample_x = 132 + (local_x - 132 - drift) / spread
    sample_y = local_y + height * (9 * np.sin(phase) + 5 * np.sin(wave))
    field = ndimage.map_coordinates(steam_matte(),
                                     [sample_y + PAD, sample_x + PAD], order=1)
    soft = ndimage.gaussian_filter(field, 2.5)
    edge = np.exp(-((soft - 0.5) / 0.22) ** 2)
    fade = np.clip((local_y - 21) / 52, 0, 1) * np.clip((220 - local_y) / 15, 0, 1)
    opacity = (soft * (34 + 12 * np.sin(wave)) + 48 * edge) * fade
    # 头顶最薄的一层气团向上漂移，扩散后渐隐。
    t = phase / math.tau
    mist_y = sample_y + 32 * t
    mist_x = 132 + (sample_x - 132) / (1 + 0.2 * t)
    mist = ndimage.map_coordinates(steam_matte(), [mist_y + PAD, mist_x + PAD], order=1)
    opacity += ndimage.gaussian_filter(mist, 3 + 5 * t) * 30 * math.sin(math.pi * t) * np.clip((100 - local_y) / 42, 0, 1)
    # 额头上方的薄雾随上升而散开，避免遮住眼睛和嘴。
    opacity *= 1 - 0.33 * np.clip((local_y - 115) / 48, 0, 1)
    cloud = Image.new("RGBA", frame.size, (249, 147, 174))
    cloud.putalpha(Image.fromarray(np.uint8(np.clip(opacity, 0, 255))))
    frame.alpha_composite(cloud)


def winter_art(number):
    path = ROOT / "assets/candidates/raw/winter/extra" / f"{number}.webp"
    source = Image.open(path).convert("RGBA").resize((300, 300), Image.Resampling.LANCZOS)
    mask = contour_matte(OUTLINES[number], 300 + 2 * PAD).crop((PAD, PAD, PAD + 300, PAD + 300))
    if number in (1, 3):
        source, mask = repair_outline(source, mask)
    if number == 4:
        source = clear_steam(source)
    if number == 6:
        # 原图被手掌遮住的爪尖和左耳，按邻近白毛补色，再接上原笔触。
        repair = Image.new("L", source.size)
        ImageDraw.Draw(repair).polygon([(0,52),(94,52),(103,107),(98,134),(88,143),
                                        (85,157),(73,165),(60,162),(55,154),(60,133),
                                        (77,115),(77,104),(63,91),(0,96)],fill=255)
        source.paste((250,249,248,255), mask=repair.filter(ImageFilter.GaussianBlur(1)))
        ink_layer = Image.new("RGBA", source.size)
        ink = ImageDraw.Draw(ink_layer)
        ink.line([(5,94),(7,79),(15,68),(28,61),(44,60),(59,66),(72,79),(82,93),
                  (91,105),(111,105),(121,108),(129,119)],fill=(84,81,80,230),width=3,joint="curve")
        ink.line([(59,75),(64,87),(79,101),(81,113),(72,124),(60,133),(57,143),
                  (62,158),(74,171),(89,193)],fill=(86,83,82,230),width=3,joint="curve")
        source.alpha_composite(ink_layer.filter(ImageFilter.GaussianBlur(0.9)))
    source.putalpha(mask)
    return source


def extra_frames(number):
    art = winter_art(number)
    if number == 3:
        art = ImageOps.mirror(art)
    position = placement(art)
    if number == 6:
        # 缩短左侧伸出的手臂，给头身和杯子留出摆动空间。
        # 保持爪心在 (42, 80)，和 SpritePlayer.drag_pivot 对齐。
        canvas = Image.new("RGBA", (320, 320))
        arm = art.crop((0, 0, 92, 300)).resize((64, 321), Image.Resampling.LANCZOS)
        body = art.crop((92, 0, 300, 300)).resize((223, 321), Image.Resampling.LANCZOS)
        canvas.alpha_composite(arm, (18, -14))
        canvas.alpha_composite(body, (82, -14))
        return [canvas]
    frames = []
    for i in range(16):
        phase = math.tau * i / 16
        wave = math.sin(phase)
        if number == 1:
            posed = warp(art, [(147, 223, 45, 32, 0, 3 * wave), (204, 256, 22, 19, 3 * wave, -3 * wave),
                               (114, 153, 16, 22, 0, 2 * wave), (180, 172, 16, 22, 0, -2 * wave)])
        elif number == 2:
            posed = warp(art, [(244, 238, 44, 27, 2 * wave, 4 * wave)])
        elif number == 3:
            posed = warp(art, [(206, 232, 43, 24, 3 * wave, 4 * wave)])
        elif number == 5:
            tremble = math.sin(phase * 5)
            posed = warp(art, [(111, 224, 35, 39, 1.2 * tremble, 1.6 * tremble),
                               (221, 193, 31, 28, -0.8 * tremble, -1.2 * tremble)])
        elif number == 7:
            posed = warp(art, [(222, 220, 35, 33, 0, -3 * wave)])
        else:
            posed = warp(art, [(134, 241, 37, 34, 0, -4 * wave)])
        frame = render(posed, position, scale_y=1 + 0.012 * wave if number == 2 else 1)
        if number == 4:
            rising_steam(frame, position, phase)
        if number == 5:
            shifted = Image.new("RGBA", frame.size)
            shifted.alpha_composite(frame, (round(1.2 * tremble), round(0.5 * tremble)))
            frame = shifted
        if number == 3:
            frame = frame.crop((0, 105, 320, 320))
            frame.thumbnail((286, 202), Image.Resampling.LANCZOS)
            canvas = Image.new("RGBA", (320, 225))
            canvas.alpha_composite(frame, ((320-frame.width)//2, 213-frame.height))
            frame = canvas
        frames.append(frame)
    return frames


def build():
    rub = standing_frames(False)
    hug = reaction_frames("heart")
    exhale = reaction_frames("breath")
    walk = standing_frames(True)
    # Keep the existing animation timing and behavior contract with the app.
    manifest = {}
    for name, frames, duration, source in [
        ("idle", extra_frames(1), 110, "extra/1.webp"),
        ("flowers", rub, 100, "standing.webp"),
        ("sleep", extra_frames(2), 150, "extra/2.webp"),
        ("mini", extra_frames(3), 120, "extra/3.webp"),
        ("dragging", extra_frames(6), 100, "extra/6.webp"),
        ("working_first", extra_frames(5), 80, "extra/5.webp"),
        ("rest", extra_frames(7), 130, "extra/7.webp"),
        ("drink", extra_frames(4), 130, "extra/4.webp"),
        ("approach", exhale, 100, "breath.webp"),
        ("happy", hug, 95, "heart.webp"),
        ("moving", walk, 115, "standing.webp"),
    ]:
        save_clip(name, frames, [duration] * len(frames), manifest, [source], output=OUTPUT)
    manifest["working_second"] = manifest["working_first"]
    (OUTPUT / "animations.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    (OUTPUT / "theme.json").write_text(json.dumps({
        "name": "冬日蓝围巾狗",
        "description": "星星眼待机，靠近呼白气，三次靠近搓手，点击抱雪球。© 这狗ZOGGY",
        "source": POST,
    }, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    build()
