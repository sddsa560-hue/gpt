from pathlib import Path
import cv2
import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "a6451fb3-158c-4089-914c-857a3a529295.png"

def scaled_polygon(points, sx, sy):
    return [(round(x*sx), round(y*sy)) for x,y in points]

def main():
    im = Image.open(SOURCE).convert("RGBA")
    w,h = im.size
    sx,sy = w/1280.0,h/1199.0

    # These masks follow the two original front-leg silhouettes in the source.
    # Pixels inside each mask are copied directly from the supplied artwork;
    # no paw is painted, synthesized, recolored, or re-illustrated.
    left_poly = [(414,817),(429,820),(444,861),(462,916),(484,972),(500,1008),
                 (519,1030),(550,1037),(579,1028),(598,1008),(608,979),
                 (605,926),(596,858),(590,826),(606,824),(617,897),
                 (625,977),(622,1017),(607,1047),(584,1062),(553,1068),
                 (519,1064),(492,1050),(472,1022),(451,969),(431,911)]
    right_poly = [(741,827),(758,823),(750,870),(740,924),(734,978),
                  (745,1011),(769,1031),(803,1038),(840,1032),(866,1010),
                  (882,975),(898,918),(912,865),(924,846),(914,919),
                  (897,981),(879,1024),(854,1051),(824,1065),(786,1064),
                  (757,1049),(738,1024),(726,991),(728,948)]

    masks=[]
    for poly in (left_poly,right_poly):
        m=Image.new("L",(w,h),0)
        ImageDraw.Draw(m).polygon(scaled_polygon(poly,sx,sy),fill=255)
        # A tiny feather keeps antialiased source edges; source pixels remain intact.
        masks.append(m)

    rgba=np.array(im)
    rgb=cv2.cvtColor(rgba[:,:,:3],cv2.COLOR_RGB2BGR)
    alpha=rgba[:,:,3]
    combined=np.maximum(np.array(masks[0]),np.array(masks[1]))
    # Expand ONLY the body-removal mask beyond the ink contour. This prevents
    # dark outline remnants from being left on the stationary torso layer.
    kernel=cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(25,25))
    body_remove=cv2.dilate(combined,kernel,iterations=1)
    # A wider Telea radius blends the charcoal fur texture across the removed limbs.
    repaired=cv2.inpaint(rgb,body_remove,21,cv2.INPAINT_TELEA)
    body=np.dstack((cv2.cvtColor(repaired,cv2.COLOR_BGR2RGB),alpha))
    Image.fromarray(body.astype(np.uint8),"RGBA").save(ROOT/"body_layer.png")

    for name,mask in zip(("left_paw_layer.png","right_paw_layer.png"),masks):
        # Keep original artwork pixels; soften only the alpha edge by 0.7 px
        # to avoid a hard polygon cut while preserving the ink outline.
        layer=rgba.copy()
        soft=cv2.GaussianBlur(np.array(mask,dtype=np.uint8),(3,3),0.55)
        layer[:,:,3]=np.minimum(layer[:,:,3],soft)
        Image.fromarray(layer,"RGBA").save(ROOT/name)

    # Compact mouse overlay is cropped from the bottom pad of the same original paw.
    left=Image.open(ROOT/"left_paw_layer.png").convert("RGBA")
    box=(round(480*sx),round(960*sy),round(628*sx),round(1072*sy))
    left.crop(box).save(ROOT/"mouse_paw_layer.png")

    # QA composite: white background makes mask edges and any cut-through visible.
    preview=Image.new("RGBA",(w,h),(242,238,230,255))
    preview.alpha_composite(Image.open(ROOT/"body_layer.png").convert("RGBA"))
    preview.alpha_composite(Image.open(ROOT/"left_paw_layer.png").convert("RGBA"))
    preview.alpha_composite(Image.open(ROOT/"right_paw_layer.png").convert("RGBA"))
    preview.convert("RGB").save(ROOT/"segmentation_preview.jpg",quality=92)
    print(f"Prepared original-pixel layers at {w}x{h}")

if __name__=="__main__":
    main()
