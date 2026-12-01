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
    # Extract only the lower, visibly articulated front-paw sections.
    # The cut line is placed across the lower foreleg, below the chest fur,
    # so the body keeps its shoulder/chest silhouette instead of losing a
    # large triangular section. Points follow one continuous outer contour.
    left_points = [
        # Inner/top edge, outer shoulder edge, then the complete toe outline.
        (620, 908), (628, 926), (633, 950), (638, 978),
        (643, 1007), (646, 1032), (640, 1052), (625, 1068),
        (605, 1078), (578, 1082), (550, 1079), (528, 1070),
        (510, 1056), (498, 1037), (489, 1014), (480, 987),
        (471, 960), (462, 936), (450, 919), (438, 916),
        (431, 927), (437, 950), (445, 975), (453, 1000),
        (462, 1024), (475, 1045), (492, 1063), (513, 1077),
        (538, 1087), (568, 1090), (597, 1087), (620, 1077),
        (641, 1060), (654, 1039), (654, 1015), (648, 988),
        (642, 961), (635, 936), (628, 917)
    ]
    right_points = [
        (1280-x, y) for x, y in left_points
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
