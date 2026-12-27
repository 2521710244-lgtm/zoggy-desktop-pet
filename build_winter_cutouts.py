"""Render static winter cutouts for approval from the locally saved artwork."""

from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy import ndimage


ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "assets" / "candidates" / "raw" / "winter"
OUTPUT = ROOT / "assets" / "candidates" / "winter-cutout-review"
SIZE = 300
PAD = 12
SUPERSAMPLE = 3

# Bounds follow the outer edge of the drawn ink, in a 300 × 300 source grid.
# Negative coordinates are used only for the small ear repair at the source edge.
STANDING = [
    (47,154),(47,146),(51,139),(58,135),(55,130),(54,123),(55,115),(60,106),
    (67,98),(75,92),(84,89),(93,94),(100,90),(107,92),(111,97),(127,96),
    (144,93),(159,91),(172,90),(179,85),(184,79),(191,77),(200,80),(207,75),
    (216,73),(225,76),(237,83),(249,90),(253,96),(254,103),(252,110),(246,117),
    (251,115),(258,112),(267,113),(275,118),(279,124),(279,131),(276,140),
    (270,148),(262,152),(254,152),(246,149),(239,144),(236,141),(233,147),
    (231,156),(239,158),(249,162),(261,163),(267,161),(274,164),(277,170),
    (277,179),(274,189),(269,197),(263,201),(254,203),(243,204),(246,207),
    (251,213),(251,219),(247,222),(235,225),(221,226),(207,224),(197,228),
    (182,231),(163,235),(147,238),(132,239),(120,237),(110,231),(103,224),
    (100,217),(101,209),(106,202),(116,199),(115,194),(112,187),(104,183),
    (98,183),(94,179),(93,173),(96,166),(91,164),(84,162),(79,164),
    (69,169),(60,171),(53,167),(49,162),
]
HEART = [
    (-5,97),(0,86),(9,79),(21,73),(31,73),(40,77),(48,72),(55,70),(62,74),
    (69,71),(77,69),(83,70),(87,74),(91,81),(98,82),(110,80),(132,78),
    (154,77),(178,74),(191,73),(201,67),(211,61),(222,59),(232,61),
    (240,64),(250,68),(258,70),(267,64),(275,64),(281,69),(285,80),
    (290,89),(293,99),(296,110),(297,122),(295,132),(290,139),(280,146),
    (272,148),(269,156),(269,161),(271,169),(268,181),(265,190),(262,201),
    (259,210),(256,215),(264,219),(269,225),(272,231),(270,239),(264,245),
    (269,251),(271,258),(266,266),(259,272),(250,275),(240,276),(233,274),
    (228,279),(221,283),(221,289),(217,294),(208,299),(186,302),(161,303),
    (136,302),(113,301),(94,299),(79,296),(70,292),(65,286),(67,275),
    (72,257),(77,242),(81,225),(87,215),(87,210),(81,205),(80,199),
    (74,197),(68,193),(65,189),(52,188),(42,184),(34,178),(29,170),(28,161),
    (31,151),(37,143),(43,137),(39,136),(29,139),(15,142),(4,140),
    (-3,136),(-7,130),(-8,117),(-7,106),
]
BREATH = [
    (11,124),(13,115),(18,105),(26,96),(37,89),(51,82),(63,76),(73,72),
    (79,75),(83,82),(90,81),(100,80),(108,83),(113,88),(114,95),(129,96),
    (143,98),(159,99),(179,101),(198,104),(212,105),(216,101),(224,98),
    (232,97),(239,99),(244,105),(249,107),(254,101),(260,100),(266,101),
    (272,107),(278,118),(284,130),(289,142),(292,155),(294,169),(292,178),
    (289,185),(283,189),
    (275,191),(264,187),(254,182),(250,193),(253,201),(256,212),(260,220),
    (270,232),(279,244),(290,258),(299,270),(299,281),(286,283),(272,280),
    (263,276),(257,270),(254,279),(249,287),(241,290),(229,288),(219,284),
    (207,276),(196,267),(184,261),(177,254),(164,253),(150,249),(136,248),
    (127,245),(121,252),(110,264),(98,273),(85,280),(72,283),(62,283),
    (54,279),(56,270),(63,258),(72,247),(77,238),(78,232),(73,229),
    (72,223),(75,212),(79,204),(69,203),(57,202),(48,197),(41,191),
    (37,182),(36,175),(38,167),(44,161),(52,157),(63,155),(66,153),
    (66,145),(67,136),(59,139),(49,142),
    (34,142),(22,139),(14,133),
]

COLD_AIR = {
    "standing": [
        [(47,202),(52,196),(58,193),(63,194),(67,196),(73,197),(78,202),
         (74,207),(67,209),(60,208),(52,209),(48,206)],
        [(248,226),(251,219),(257,215),(264,213),(271,211),(278,214),
         (280,218),(286,223),(281,228),(274,229),(270,233),(263,233),
         (259,230),(251,231)],
    ],
    "heart": [
        [(11,60),(8,54),(10,47),(16,43),(20,41),(24,33),(31,29),(38,28),
         (45,31),(50,36),(51,43),(58,45),(63,50),(64,58),(61,66),
         (56,72),(49,73),(43,77),(35,79),(26,76),(18,73),(13,68)],
        [(234,52),(232,45),(228,39),(229,32),(234,27),(240,25),(248,28),
         (252,22),(259,17),(269,16),(278,19),(283,24),(286,31),(284,39),
         (290,46),(291,54),(287,61),(281,65),(273,65),(268,70),
         (262,73),(255,72),(249,68),(243,70),(237,66),(233,60)],
    ],
    "breath": [
        [(153,75),(152,70),(155,65),(161,63),(167,63),(172,62),(177,64),
         (181,70),(180,75),(186,80),(186,85),(182,90),(177,92),(173,96),
         (168,95),(164,91),(159,92),(155,88),(154,83),(151,80)],
        [(29,218),(29,213),(34,209),(39,208),(45,211),(48,215),
         (45,220),(40,221),(34,223),(30,221)],
        [(51,230),(53,225),(59,222),(64,223),(67,227),(66,232),
         (62,236),(55,237),(52,234)],
        [(206,38),(208,32),(212,26),(217,22),(223,21),(229,23),
         (234,21),(239,17),(246,17),(252,19),(257,23),(257,29),
         (255,35),(259,40),(260,46),(258,52),(252,57),(244,61),
         (236,65),(228,66),(222,64),(216,60),(212,54),(211,50),
         (213,48),(208,44)],
    ],
}

DETAILS = {
    "standing": {"scarf-tail": [(193,167),(203,163),(219,157),(227,151),(232,154),
                                (240,158),(252,161),(263,162),(269,161),(275,164),
                                (277,170),(277,179),(273,190),(268,198),(262,202),
                                (253,204),(240,204),(228,201),(218,197),(208,192),
                                (200,187),(194,182),(190,178)]},
    "heart": {"drool": [(123,127),(124,132),(119,145),(113,161),(106,178),
                        (99,188),(91,196),(82,198),(74,195),(68,190),(66,185),
                        (69,180),(79,173),(91,163),(104,151),(114,139)]},
    "breath": {"drool": [(139,154),(144,155),(143,160),(136,165),(125,174),
                         (117,181),(110,185),(104,185),(100,181),(103,176),
                         (109,170),(119,165),(128,160)]},
}


def smooth_path(points):
    """Interpolate short curves through the hand-traced contour."""
    points = np.asarray(points, dtype=float)
    result = []
    for index, start in enumerate(points):
        previous = points[(index - 1) % len(points)]
        end = points[(index + 1) % len(points)]
        after = points[(index + 2) % len(points)]
        for step in np.linspace(0, 1, 5, endpoint=False):
            point = start + 0.5 * step * ((end - previous) + step * (
                2 * previous - 5 * start + 4 * end - after
                + step * (3 * start - previous - 3 * end + after)))
            result.append(tuple(point))
    return result


def add_missing_ink(image, segments, color):
    """Close short cut-off sections with ink sampled to match the source."""
    ink = Image.new("RGBA", image.size)
    draw = ImageDraw.Draw(ink)
    for segment in segments:
        draw.line([(round((x + PAD) * SUPERSAMPLE), round((y + PAD) * SUPERSAMPLE))
                   for x, y in segment], fill=color, width=round(1.7 * SUPERSAMPLE), joint="curve")
    return Image.alpha_composite(image, ink.filter(ImageFilter.GaussianBlur(1.35)))


def source_pixels(name):
    with Image.open(SOURCE / f"{name}.webp") as original:
        pixels = np.asarray(original.convert("RGB").resize((SIZE, SIZE), Image.Resampling.LANCZOS))
    return np.pad(pixels, ((PAD, PAD), (PAD, PAD), (0, 0)), mode="edge")


def contour_matte(points, extent):
    matte = Image.new("L", (extent * SUPERSAMPLE,) * 2)
    contour = [((x + PAD) * SUPERSAMPLE, (y + PAD) * SUPERSAMPLE) for x, y in smooth_path(points)]
    ImageDraw.Draw(matte).polygon(contour, fill=255)
    return matte.filter(ImageFilter.GaussianBlur(0.65 * SUPERSAMPLE)).resize((extent, extent), Image.Resampling.LANCZOS)


def make_cutout(name, points):
    extent = SIZE + 2 * PAD
    padded = source_pixels(name)
    source = Image.fromarray(padded).resize((extent * SUPERSAMPLE,) * 2, Image.Resampling.BICUBIC).convert("RGBA")
    matte = contour_matte(points, extent)

    if name == "heart":
        # The published square crops the left ear and the bottom of the chest.
        # Use the original edge pixels for the narrow fill, then close the broken lines.
        source = add_missing_ink(source, [
            [(2,86),(-1,91),(-4,98),(-6,107),(-7,118),(-6,129),(-3,135),(3,139)],
            [(66,285),(69,291),(79,295),(94,298),(113,300),(136,301),
             (161,302),(185,301),(207,298),(216,294),(220,288),(220,282)],
        ], (67, 66, 67, 190))
    if name == "breath":
        source = add_missing_ink(source, [[(297,270),(299,274),(298,279),(292,281),(286,282)]],
                                 (66, 68, 70, 170))
    pixels = np.asarray(source.resize((extent, extent), Image.Resampling.LANCZOS), dtype=np.float32)[..., :3]
    alpha = np.asarray(matte, dtype=np.float32) / 255

    # Trim blue-green spill only along the white fur. Keep the scarf band
    # and the icy heart intact, since their color is close to the background.
    row = np.arange(extent)[:, None] - PAD
    white_fur = {
        "standing": (row < 153) | (row > 205),
        "heart": (row < 143) | (row > 218),
        "breath": (row < 198) | (row > 242),
    }[name]
    near_edge = ndimage.distance_transform_edt(alpha > 0.4) <= 5
    red, green, blue = pixels.transpose(2, 0, 1)
    tint = (np.clip((np.minimum(green, blue) - red - 9) / 29, 0, 1)
            * np.clip((green - 123) / 42, 0, 1)
            * np.clip((30 - np.abs(green - blue)) / 17, 0, 1))
    alpha *= 1 - 0.98 * tint * near_edge * white_fur

    # Unmix the edge pixels from the nearest local background. Interior pixels
    # retain their original color, including the blue folds of the scarf.
    outside = alpha <= 0.03
    _, nearest = ndimage.distance_transform_edt(~outside, return_indices=True)
    background = ndimage.gaussian_filter(padded.astype(np.float32), (1, 1, 0))[tuple(nearest)]
    cleaned = pixels.copy()
    fringe = (alpha > 0.05) & (alpha < 0.95)
    coverage = alpha[fringe, None]
    unmixed = np.clip((pixels[fringe] - (1 - coverage) * background[fringe]) / coverage, 0, 255)
    # Limit the correction on nearly transparent pixels to avoid new color noise.
    strength = np.clip(coverage * 1.8, 0.1, 0.85)
    cleaned[fringe] = pixels[fringe] + (unmixed - pixels[fringe]) * strength
    cleaned[alpha <= 0.05] = 0
    alpha[alpha <= 0.05] = 0
    return Image.fromarray(np.dstack((np.rint(cleaned), np.rint(alpha * 255))).astype(np.uint8), "RGBA")


def effect_layer(source, points):
    matte = contour_matte(points, source.width)
    layer = Image.new("RGBA", source.size)
    layer.paste(source, (0, 0), matte.point(lambda value: 255 if value else 0))
    layer.putalpha(matte)
    return layer


def clean_upper_puff(layer):
    """用气团内部的浅色修补斜线和被遮住的两小段轮廓。"""
    pixels = np.array(layer)
    y, x = np.indices(pixels.shape[:2]) - PAD
    distance = x + y - 292
    inside = (x > 215) & (x < 261) & (y > 26) & (y < 68)
    shadow = inside & (distance > -9) & (distance < 18)
    pixels[shadow, :3] = pixels[PAD + 38, PAD + 232, :3]
    result = Image.fromarray(pixels)
    result = add_missing_ink(result.resize((layer.width * SUPERSAMPLE,) * 2), [
        [(252,24),(256,28),(255,34),(258,40),(259,44)],
        [(217,58),(223,63),(230,65),(237,64)],
    ], (91, 143, 148, 135)).resize(layer.size, Image.Resampling.LANCZOS)
    result.putalpha(layer.getchannel("A"))
    return result


def build():
    OUTPUT.mkdir(parents=True, exist_ok=True)
    for name, points in [("standing", STANDING), ("heart", HEART), ("breath", BREATH)]:
        body = make_cutout(name, points)
        body.save(OUTPUT / f"{name}.png")
        original = Image.fromarray(source_pixels(name)).convert("RGBA")
        composite = Image.new("RGBA", body.size)
        for index, bubble in enumerate(COLD_AIR[name], 1):
            layer = effect_layer(original, bubble)
            if name == "breath" and index == 4:
                layer = clean_upper_puff(layer)
            layer.save(OUTPUT / f"{name}-bubble-{index}.png")
            composite.alpha_composite(layer)
        composite.alpha_composite(body)
        composite.save(OUTPUT / f"{name}-with-bubbles.png")
        for detail, outline in DETAILS[name].items():
            effect_layer(original, outline).save(OUTPUT / f"{name}-{detail}.png")


if __name__ == "__main__":
    build()
