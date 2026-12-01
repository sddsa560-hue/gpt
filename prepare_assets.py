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
        (382, 902), (408, 901), (438, 905), (462, 914),
        (480, 929), (491, 949), (499, 974), (507, 1000),
        (512, 1023), (507, 1041), (494, 1057), (474, 1068),
        (450, 1075), (425, 1075), (403, 1068), (385, 1057),
        (372, 1041), (364, 1023), (360, 1002), (360, 978),
        (364, 955), (370, 935), (376, 917)
    ]
    # Mirror the left-paw contour across the artwork's vertical centerline.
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

    # Mouse paw sprite: tightly crop the extracted original-pixel paw so the
    # desktop mouse renderer does not shrink the entire 1312x1199 canvas.
    left_img = Image.open(ROOT / "left_paw_layer.png").convert("RGBA")
    bbox = left_img.getchannel("A").getbbox()
    if bbox is None:
        raise RuntimeError("Left paw mask is empty; refusing to build invalid assets.")
    left_img.crop(bbox).save(ROOT / "mouse_paw_layer.png")

    # Coordinate reference for manual contour QA. This is deliberately a
    # diagnostic image, not an automatically accepted segmentation.
    crop_box = (round(250 * sx), round(700 * sy), round(1030 * sx), round(1140 * sy))
    crop = source.crop(crop_box).convert("RGB")
    scale = 2
    crop = crop.resize((crop.width * scale, crop.height * scale), Image.Resampling.NEAREST)
    grid = ImageDraw.Draw(crop)
    step = 20 * scale
    for gx in range(0, crop.width, step):
        grid.line((gx, 0, gx, crop.height), fill=(90, 120, 160), width=1)
        grid.text((gx + 2, 2), str(360 + gx // scale), fill=(255, 255, 0))
    for gy in range(0, crop.height, step):
        grid.line((0, gy, crop.width, gy), fill=(90, 120, 160), width=1)
        grid.text((2, gy + 2), str(700 + gy // scale), fill=(255, 255, 0))
    crop.save(ROOT / "source_contour_grid.png")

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
        if name.startswith("left_"):
            box = (round(340 * sx), round(885 * sy), round(550 * sx), round(1100 * sy))
        else:
            box = (round(730 * sx), round(885 * sy), round(940 * sx), round(1100 * sy))
        crop = alpha_bg.crop(box)
        crop.resize((crop.width * 3, crop.height * 3), Image.Resampling.NEAREST).save(
            ROOT / name.replace(".png", "_zoom.png")
        )

    print(f"Prepared two front-paw layers from original pixels at {w}x{h}. No redraw or inpainting.")
    
if __name__ == "__main__":
    main()
