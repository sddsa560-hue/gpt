from pathlib import Path
import base64
import io
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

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
    # Decode the generated, charcoal-fur foreleg sprite used for natural reach
    # motion. The original tan paw pixels are composited at the wrist at runtime.
    arm_b64 = "".join(
        (ROOT / f"front_arm_{part}.b64").read_text(encoding="ascii").strip()
        for part in (1, 2)
    )
    arm_bytes = base64.b64decode(arm_b64)
    Image.open(io.BytesIO(arm_bytes)).convert("RGBA").save(ROOT / "front_arm.png")

    # Restore the two exact raster sprites cropped from the supplied one-frame reference.
    for asset in ("keyboard_ref", "mouse_ref"):
        encoded = (ROOT / f"{asset}.b64").read_text(encoding="ascii")
        sprite_path = ROOT / f"{asset}.png"
        sprite_path.write_bytes(base64.b64decode(encoded))
        # Decontaminate semi-transparent edge RGB from the old matte before
        # smoothing alpha. Copy the nearest fully opaque sprite color outward,
        # so pale/dark halos are not baked into the antialiased boundary.
        sprite = Image.open(sprite_path).convert("RGBA")
        if asset == "keyboard_ref":
            # Keep only the reference keyboard silhouette, excluding its pale
            # video-canvas matte.
            mask = make_mask(sprite.size, [(24, 0), (288, 0), (312, 60), (0, 60)])
            arr = np.asarray(sprite, dtype=np.uint8).copy()
            mask_arr = np.asarray(mask, dtype=np.uint16)
            arr[:, :, 3] = ((arr[:, :, 3].astype(np.uint16) * mask_arr + 127) // 255).astype(np.uint8)
            sprite = Image.fromarray(arr, "RGBA")
        elif asset == "mouse_ref":
            # The extracted mouse frame has a white square around the mouse.
            # Retain the oval mouse silhouette and antialias its contour.
            mask = make_mask(sprite.size, [
                (27, 1), (38, 5), (47, 13), (53, 25), (51, 36),
                (44, 46), (33, 52), (21, 53), (10, 47), (3, 37),
                (1, 25), (6, 13), (16, 5)
            ])
            arr = np.asarray(sprite, dtype=np.uint8).copy()
            mask_arr = np.asarray(mask, dtype=np.uint16)
            arr[:, :, 3] = ((arr[:, :, 3].astype(np.uint16) * mask_arr + 127) // 255).astype(np.uint8)
            sprite = Image.fromarray(arr, "RGBA")
        arr = np.asarray(sprite, dtype=np.uint8).copy()
        alpha = arr[:, :, 3]
        rgb = arr[:, :, :3].copy()
        known = alpha >= 250
        edge = alpha > 0
        h, w = alpha.shape
        # Multi-source 8-neighbour propagation; these sprites are small, and
        # this preserves the original contour while replacing fringe RGB only.
        for _ in range(max(w, h)):
            changed = False
            for dy, dx in ((-1,-1),(-1,0),(-1,1),(0,-1),(0,1),(1,-1),(1,0),(1,1)):
                ty0, ty1 = max(0, -dy), min(h, h-dy)
                tx0, tx1 = max(0, -dx), min(w, w-dx)
                sy0, sy1 = ty0+dy, ty1+dy
                sx0, sx1 = tx0+dx, tx1+dx
                target_known = known[ty0:ty1, tx0:tx1]
                source_known = known[sy0:sy1, sx0:sx1]
                take = (~target_known) & edge[ty0:ty1, tx0:tx1] & source_known
                if take.any():
                    target_rgb = rgb[ty0:ty1, tx0:tx1]
                    source_rgb = rgb[sy0:sy1, sx0:sx1]
                    target_rgb[take] = source_rgb[take]
                    target_known[take] = True
                    changed = True
            if not changed:
                break
        arr[:, :, :3] = rgb
        sprite = Image.fromarray(arr, "RGBA")
        alpha_img = sprite.getchannel("A")
        softened = alpha_img.filter(ImageFilter.GaussianBlur(radius=0.45))
        sprite.putalpha(Image.blend(alpha_img, softened, 0.55))
        sprite.save(sprite_path)
    source = Image.open(SOURCE).convert("RGBA")
    w, h = source.size
    sx, sy = w / 1280.0, h / 1199.0

    # Trace the two small front paws visible below the chest. The top edge
    # follows the tan/black fur boundary; the lower and side edges include
    # the original dark paw outline and all toe marks.
    # Cut at the ankle/foot transition: retain the rounded paw and toe marks,
    # but exclude the dark upper leg/chest fur above this boundary.
    left_points = [
        (492, 1007), (500, 998), (514, 991), (532, 988),
        (552, 989), (574, 990), (594, 989), (612, 992),
        (628, 1001), (637, 1017), (635, 1035), (625, 1051),
        (608, 1065), (585, 1074), (560, 1079), (536, 1077),
        (515, 1069), (498, 1056), (486, 1039), (479, 1020)
    ]
    # Mirror the left-paw contour across the artwork's vertical centerline.
    # The artwork's two front paws are centered around x=670, not x=640.
    # Mirroring around 1280 was shifting the right paw roughly 50 px too far left.
    right_points = [(1340 - x, y) for x, y in left_points]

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
    crop_box = (round(430 * sx), round(900 * sy), round(850 * sx), round(1180 * sy))
    crop = source.crop(crop_box).convert("RGB")
    scale = 2
    crop = crop.resize((crop.width * scale, crop.height * scale), Image.Resampling.NEAREST)
    grid = ImageDraw.Draw(crop)
    step = 20 * scale
    for gx in range(0, crop.width, step):
        grid.line((gx, 0, gx, crop.height), fill=(90, 120, 160), width=1)
        grid.text((gx + 2, 2), str(430 + gx // scale), fill=(255, 255, 0))
    for gy in range(0, crop.height, step):
        grid.line((0, gy, crop.width, gy), fill=(90, 120, 160), width=1)
        grid.text((2, gy + 2), str(900 + gy // scale), fill=(255, 255, 0))
    crop.save(ROOT / "source_contour_grid.png")

    # Full desk-layout preview: use the same positions and layer order as Pet.paintEvent.
    desk = Image.new("RGBA", (520, 420), (34, 34, 34, 255))
    dog_box = (112, 85, 264, 265)
    body_sprite = body_img.resize((dog_box[2], dog_box[3]), Image.Resampling.LANCZOS)
    desk.alpha_composite(body_sprite, (dog_box[0], dog_box[1]))
    keyboard = Image.open(ROOT / "keyboard_ref.png").convert("RGBA")
    desk.alpha_composite(keyboard.resize((312, 67), Image.Resampling.LANCZOS), (100, 312))
    for paw_name in ("left_paw_layer.png", "right_paw_layer.png"):
        paw_sprite = Image.open(ROOT / paw_name).convert("RGBA").resize(
            (dog_box[2], dog_box[3]), Image.Resampling.LANCZOS)
        desk.alpha_composite(paw_sprite, (dog_box[0], dog_box[1]))
    mouse = Image.open(ROOT / "mouse_ref.png").convert("RGBA")
    desk.alpha_composite(mouse.resize((55, 55), Image.Resampling.LANCZOS), (53, 302))
    desk.convert("RGB").save(ROOT / "desk_layout_preview.jpg", quality=96)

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
            box = (round(450 * sx), round(885 * sy), round(660 * sx), round(1100 * sy))
        else:
            box = (round(620 * sx), round(885 * sy), round(850 * sx), round(1100 * sy))
        crop = alpha_bg.crop(box)
        crop.resize((crop.width * 3, crop.height * 3), Image.Resampling.NEAREST).save(
            ROOT / name.replace(".png", "_zoom.png")
        )

    print(f"Prepared two front-paw layers from original pixels at {w}x{h}. No redraw or inpainting.")
    
if __name__ == "__main__":
    main()
