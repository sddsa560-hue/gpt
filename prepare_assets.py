from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "a6451fb3-158c-4089-914c-857a3a529295.png"
SCALE = 4

def make_mask(size, points):
    w, h = size
    hi = Image.new("L", (w * SCALE, h * SCALE), 0)
    ImageDraw.Draw(hi).polygon(
        [(round(x * SCALE), round(y * SCALE)) for x, y in points],
        fill=255
    )
    return hi.resize((w, h), Image.Resampling.LANCZOS)

def main():
    source = Image.open(SOURCE).convert("RGBA")
    w, h = source.size
    sx, sy = w / 1280.0, h / 1199.0

    # Trace the two small front paws visible below the chest. The top edge
    # follows the tan/black fur boundary; the lower and side edges include
    # the original dark paw outline and all toe marks.
    left_points = [
        (525, 905), (514, 913), (503, 926), (493, 942),
        (484, 960), (476, 981), (468, 1005), (460, 1028),
        (462, 1040), (475, 1049), (494, 1059), (518, 1068),
        (543, 1075), (570, 1078), (594, 1074), (614, 1065),
        (628, 1051), (636, 1035), (636, 1018), (630, 997),
        (622, 975), (611, 954), (598, 936), (583, 922),
        (566, 912), (548, 907)
    ]
    # The artwork is approximately mirrored around x=640.
    right_points = [(1280 - x, y) for x, y in left_points]

    left_mask = make_mask((w, h), [(x * sx, y * sy) for x, y in left_points])
    right_mask = make_mask((w, h), [(x * sx, y * sy) for x, y in right_points])
    lm = np.asarray(left_mask, dtype=np.uint16)
    rm = np.asarray(right_mask, dtype=np.uint16)
    src = np.asarray(source, dtype=np.uint8)

    for filename, mask in (("left_paw_layer.png", lm), ("right_paw_layer.png", rm)):
        layer = src.copy()
        layer[:, :, 3] = ((layer[:, :, 3].astype(np.uint16) * mask + 127) // 255).astype(np.uint8)
        Image.fromarray(layer, "RGBA").save(ROOT / filename)

    combined = np.maximum(lm, rm)
    body = src.copy()
    body[:, :, 3] = ((body[:, :, 3].astype(np.uint16) * (255 - combined) + 127) // 255).astype(np.uint8)
    body_img = Image.fromarray(body, "RGBA")
    body_img.save(ROOT / "body_layer.png")

    # Composite QA: body plus the two paw layers must reconstruct the source.
    preview = Image.new("RGBA", (w, h), (242, 238, 230, 255))
    preview.alpha_composite(body_img)
    preview.alpha_composite(Image.open(ROOT / "left_paw_layer.png").convert("RGBA"))
    preview.alpha_composite(Image.open(ROOT / "right_paw_layer.png").convert("RGBA"))
    preview.convert("RGB").save(ROOT / "segmentation_preview.jpg", quality=97)

    # Body-only checkerboard QA.
    checker = Image.new("RGBA", (w, h), (238, 238, 238, 255))
    d = ImageDraw.Draw(checker)
    tile = 32
    for yy in range(0, h, tile):
        for xx in range(0, w, tile):
            if (xx // tile + yy // tile) % 2:
                d.rectangle((xx, yy, xx + tile - 1, yy + tile - 1), fill=(205, 205, 205, 255))
    checker.alpha_composite(body_img)
    checker.convert("RGB").save(ROOT / "body_layer_preview.jpg", quality=97)

    # Enlarged alpha previews make contour errors obvious in CI artifacts.
    for name in ("left_paw_layer.png", "right_paw_layer.png"):
        paw = Image.open(ROOT / name).convert("RGBA")
        alpha_bg = Image.new("RGBA", paw.size, (205, 205, 205, 255))
        alpha_bg.alpha_composite(paw)
        box = (round(420 * sx), round(875 * sy), round(860 * sx), round(1100 * sy))
        crop = alpha_bg.crop(box)
        crop.resize((crop.width * 2, crop.height * 2), Image.Resampling.NEAREST).save(
            ROOT / name.replace(".png", "_zoom.png")
        )

    print(f"Prepared two front-paw layers from original pixels at {w}x{h}. No redraw or inpainting.")
    
if __name__ == "__main__":
    main()
