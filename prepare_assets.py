from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "a6451fb3-158c-4089-914c-857a3a529295.png"
SCALE = 4

def make_mask(size, points):
    """Rasterize a hand-traced paw silhouette at 4x, then downsample once."""
    w, h = size
    hi = Image.new("L", (w * SCALE, h * SCALE), 0)
    draw = ImageDraw.Draw(hi)
    draw.polygon([(round(x * SCALE), round(y * SCALE)) for x, y in points], fill=255)
    return hi.resize((w, h), Image.Resampling.LANCZOS)

def main():
    source = Image.open(SOURCE).convert("RGBA")
    w, h = source.size
    sx, sy = w / 1280.0, h / 1199.0

    # The two front legs/paws are traced against the actual 1280x1199 source.
    # Each polygon starts above the leg attachment and follows the outer ink
    # contour, around every toe, then returns along the inner leg contour.
    # The masks are deliberately tight: no broad dilation, blur, or inpainting.
    left_points = [
        (420, 817), (432, 830), (442, 870), (456, 912), (472, 954),
        (489, 991), (496, 1018), (504, 1037), (520, 1050), (544, 1058),
        (570, 1058), (592, 1049), (607, 1032), (614, 1008),
        (612, 976), (607, 938), (600, 897), (592, 858), (586, 826),
        (602, 824), (614, 884), (623, 948), (627, 1001), (622, 1032),
        (604, 1055), (581, 1068), (550, 1073), (519, 1069),
        (493, 1057), (475, 1035), (459, 1002), (444, 960),
        (430, 915), (419, 868)
    ]
    right_points = [
        (860, 817), (848, 830), (838, 870), (824, 912), (808, 954),
        (791, 991), (784, 1018), (776, 1037), (760, 1050), (736, 1058),
        (710, 1058), (688, 1049), (673, 1032), (666, 1008),
        (668, 976), (673, 938), (680, 897), (688, 858), (694, 826),
        (678, 824), (666, 884), (657, 948), (653, 1001), (658, 1032),
        (676, 1055), (699, 1068), (730, 1073), (761, 1069),
        (787, 1057), (805, 1035), (821, 1002), (836, 960),
        (850, 915), (861, 868)
    ]

    left_mask = make_mask((w, h), [(x*sx, y*sy) for x, y in left_points])
    right_mask = make_mask((w, h), [(x*sx, y*sy) for x, y in right_points])
    lm = np.asarray(left_mask, dtype=np.uint16)
    rm = np.asarray(right_mask, dtype=np.uint16)
    src = np.asarray(source, dtype=np.uint8)

    # Paw layers are literal source pixels with only their alpha clipped by
    # the traced silhouette. Fur, black outlines, and toe marks are untouched.
    for filename, mask in (("left_paw_layer.png", lm), ("right_paw_layer.png", rm)):
        layer = src.copy()
        layer[:, :, 3] = ((layer[:, :, 3].astype(np.uint16) * mask + 127) // 255).astype(np.uint8)
        Image.fromarray(layer, "RGBA").save(ROOT / filename)

    # The body is the original source with those exact same paw pixels removed.
    # Transparent cutouts are intentional: the original paw layers sit over
    # these openings during animation. No inpainting or invented texture.
    combined = np.maximum(lm, rm)
    body = src.copy()
    body[:, :, 3] = ((body[:, :, 3].astype(np.uint16) * (255 - combined) + 127) // 255).astype(np.uint8)
    Image.fromarray(body, "RGBA").save(ROOT / "body_layer.png")

    # QA 1: full-resolution composite should reconstruct the original exactly
    # except for antialiased mask boundary pixels.
    preview = Image.new("RGBA", (w, h), (242, 238, 230, 255))
    preview.alpha_composite(Image.fromarray(body, "RGBA"))
    preview.alpha_composite(Image.open(ROOT / "left_paw_layer.png").convert("RGBA"))
    preview.alpha_composite(Image.open(ROOT / "right_paw_layer.png").convert("RGBA"))
    preview.convert("RGB").save(ROOT / "segmentation_preview.jpg", quality=96)

    # QA 2: body-only on a checkerboard makes transparent paw cutouts visible.
    checker = Image.new("RGBA", (w, h), (238, 238, 238, 255))
    d = ImageDraw.Draw(checker)
    tile = 32
    for yy in range(0, h, tile):
        for xx in range(0, w, tile):
            if (xx // tile + yy // tile) % 2:
                d.rectangle((xx, yy, xx + tile - 1, yy + tile - 1), fill=(205, 205, 205, 255))
    checker.alpha_composite(Image.fromarray(body, "RGBA"))
    checker.convert("RGB").save(ROOT / "body_layer_preview.jpg", quality=96)

    # Keep the mouse contact image as an original-pixel crop of the left paw.
    left = Image.open(ROOT / "left_paw_layer.png").convert("RGBA")
    box = (round(500*sx), round(970*sy), round(628*sx), round(1076*sy))
    left.crop(box).save(ROOT / "mouse_paw_layer.png")
    print(f"Prepared precise original-pixel layers at {w}x{h}; no inpainting used.")

if __name__ == "__main__":
    main()
