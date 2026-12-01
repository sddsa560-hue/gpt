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
        (414, 790), (433, 803), (450, 829), (463, 861),
        (478, 897), (492, 934), (506, 970), (519, 1002),
        (531, 1027), (546, 1044), (566, 1053), (588, 1051),
        (605, 1039), (617, 1018), (621, 992), (617, 963),
        (610, 930), (601, 894), (591, 858), (580, 822),
        (569, 794), (551, 779), (526, 777), (499, 784),
        (471, 792), (444, 796)
    ]
    right_points = [
        (866, 790), (847, 803), (830, 829), (817, 861),
        (802, 897), (788, 934), (774, 970), (761, 1002),
        (749, 1027), (734, 1044), (714, 1053), (692, 1051),
        (675, 1039), (663, 1018), (659, 992), (663, 963),
        (670, 930), (679, 894), (689, 858), (700, 822),
        (711, 794), (729, 779), (754, 777), (781, 784),
        (809, 792), (836, 796)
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
