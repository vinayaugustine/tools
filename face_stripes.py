#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.10,<3.13"
# dependencies = [
#     "mediapipe",
#     "numpy",
#     "opencv-python-headless",
#     "pillow",
#     "pillow-heif",
# ]
# ///
"""Even out coloured light stripes (prism/rainbow bands, coloured shadows) on faces.

Everything runs locally: MediaPipe's multiclass selfie segmenter finds face and
body skin, then each person is corrected on their own.

  1. Reference skin colour: the median of clearly skin-toned face pixels,
     refined by a robust, spatially-smooth estimate from "clean" pixels.
  2. Stripe map: where the local light colour departs from that reference
     (extra redness counts less, so lips and cheeks are left alone).
  3. Correction, weighted by the stripe map: the light colour is moved back to
     the reference (hair goes to neutral, not to skin tone), and stripe-scale
     brightness is pulled toward what the clean neighbours suggest. Fine detail
     is kept, as the correction is a smooth gain.

Usage:
  ./face_stripes.py IN.jpg OUT.jpg [--debug DIR] [--set key=value ...]
  (or: uv run face_stripes.py ...)

Needs uv (https://docs.astral.sh/uv/): it installs the dependencies listed
above into a cached venv on first run.
(on a bare Linux box MediaPipe also needs libegl1 and libgles2).
The segmenter model is downloaded once to ~/.cache/face_stripes/.
"""
import argparse
import os
import urllib.request

import cv2
import numpy as np

MODEL_URL = ("https://storage.googleapis.com/mediapipe-models/image_segmenter/"
             "selfie_multiclass_256x256/float32/latest/selfie_multiclass_256x256.tflite")
# Categories of the multiclass segmenter.
BACKGROUND, HAIR, BODY_SKIN, FACE_SKIN = 0, 1, 2, 3

DEFAULTS = dict(
    cs=2.0,     # blur (px) for the local light colour
    rs=10.0,    # blur (px) for the clean-neighbour reference
    ls=4.0,     # blur (px) for stripe-scale brightness
    t0=6.0,     # Lab chroma deviation where correction starts
    t1=14.0,    # ... and where it is full
    gmin=0.7,   # brightness gain limits
    gmax=1.7,
    lum=1.0,    # brightness correction strength, 0..1
    soften=0.7,  # 0..1: smooth leftover bright/dark edges around stripes
    soft_s=9.0,
    smooth=0.6,    # 0..1: calm fine skin texture in the corrected area
    smooth_c=6.0,  # ... edges stronger than this (Lab L) are kept sharp  # blur (px) of that smoothing
    bgde=7.0,   # Lab distance under which a pixel counts as background spill
    grow=14,
    neck=3.0,
    hair_c=14.0,
    cloth_c=6.0,  # on the body, bright pixels under this Lab chroma are cloth, not skin
    cloth_b=4.0,  # ... as are bright pixels that are not warm (Lab b below this)  # hair with Lab chroma above this (a coloured band) is corrected too   # body skin (neck, chest) is included this many times further out    # px to grow the face mask (forehead under a stripe is often called hair)
    min_area=500,
    min_rel=0.25,   # ... and at least this fraction of the largest face
    ref_face=63.0,  # face size (sqrt of face-skin px) the pixel values above were tuned at
)


def load(path):
    """Read any format Pillow can (HEIC too, with pillow-heif), upright, as 8-bit BGR."""
    from PIL import Image, ImageOps
    try:
        import pillow_heif
        pillow_heif.register_heif_opener()
    except ImportError:
        pass
    with Image.open(path) as im:
        im = ImageOps.exif_transpose(im).convert("RGB")
        return np.ascontiguousarray(np.asarray(im)[..., ::-1])


def segment(bgr, cache):
    import mediapipe as mp
    from mediapipe.tasks.python import BaseOptions, vision
    os.makedirs(cache, exist_ok=True)
    model = os.path.join(cache, "selfie_multiclass_256x256.tflite")
    if not os.path.exists(model):
        urllib.request.urlretrieve(MODEL_URL, model)
    opts = vision.ImageSegmenterOptions(base_options=BaseOptions(model_asset_path=model),
                                        output_category_mask=True)
    with vision.ImageSegmenter.create_from_options(opts) as seg:
        rgb = np.ascontiguousarray(bgr[..., ::-1])
        img = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
        return seg.segment(img).category_mask.numpy_view().squeeze().copy()


def mblur(x, w, s):
    """Gaussian blur of x weighted by w (normalised convolution)."""
    W = cv2.GaussianBlur(w, (0, 0), s) + 1e-6
    if x.ndim == 3:
        return cv2.GaussianBlur(x * w[..., None], (0, 0), s) / W[..., None]
    return cv2.GaussianBlur(x * w, (0, 0), s) / W


def disk(r):
    return cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))


def correct(bgr, cat, P):
    f = bgr.astype(np.float32) / 255
    lab = cv2.cvtColor(f, cv2.COLOR_BGR2Lab)
    L, A, B = cv2.split(lab)
    hue = np.degrees(np.arctan2(B, A))
    chroma = np.hypot(A, B)
    srgb = f[..., ::-1]
    lin = np.where(srgb <= 0.04045, srgb / 12.92, ((srgb + 0.055) / 1.055) ** 2.4)
    Y = lin @ np.array([0.2126, 0.7152, 0.0722], np.float32) + 1e-4

    out = lab.copy()
    S = np.zeros(L.shape, np.float32)
    regions = np.zeros(L.shape, np.uint8)
    n, lbl, stats, _ = cv2.connectedComponentsWithStats((cat == FACE_SKIN).astype(np.uint8))
    biggest = stats[1:, cv2.CC_STAT_AREA].max() if n > 1 else 0
    for i in range(1, n):
        core = (lbl == i).astype(np.uint8)
        # small blobs are usually decorations or hands mistaken for a face
        if core.sum() < max(P["min_area"], P["min_rel"] * biggest):
            continue
        m = core.astype(bool)
        lmed = np.median(L[m])
        # Pixel sizes follow the face size, so the result does not depend on resolution.
        k = float(np.sqrt(core.sum()) / P["ref_face"])
        Q = dict(P)
        for key in ("cs", "rs", "ls", "soft_s"):
            Q[key] = P[key] * k
        Q["grow"] = max(1, round(Q["grow"] * k))
        R = lambda r: disk(max(1, round(r * k)))

        # Region: face, nearby body skin, and bright "hair" (a striped forehead).
        near = cv2.dilate(core, disk(int(Q["grow"])))
        neck = cv2.dilate(core, disk(int(Q["grow"] * Q["neck"])))   # neck reaches further down
        reg = ((near & ((cat == FACE_SKIN) | ((cat == HAIR) & ((L > 0.6 * lmed) | (chroma > Q["hair_c"])))))
               | (neck & (cat == BODY_SKIN))).astype(np.uint8)
        reg = cv2.morphologyEx(reg, cv2.MORPH_CLOSE, R(3))
        ring = (cv2.dilate(core, R(40)) > 0) & (cat == BACKGROUND)
        notbg = np.ones(L.shape, np.float32)
        if ring.any():
            # local wall colour (it is darker in the person's shadow), with the
            # overall median as a fallback far from any background pixel
            ringf = ring.astype(np.float32)
            bg = mblur(lab, ringf, 12 * k)
            far = cv2.GaussianBlur(ringf, (0, 0), 12 * k) < 1e-3
            bg[far] = np.median(lab[ring], 0)
            dbg = np.linalg.norm(cv2.GaussianBlur(lab, (0, 0), 1.5 * k) - bg, axis=2)
            # (the segmenter also calls wall "face" right under a chin, so face pixels are checked too)
            # Face pixels are only dropped where they touch the wall: inside a face,
            # skin can legitimately match a beige wall.
            walllike = (dbg <= Q["bgde"]) | (cat == BACKGROUND)
            nw, wl = cv2.connectedComponents(walllike.astype(np.uint8))
            onwall = np.zeros(nw, bool)
            onwall[np.unique(wl[ring])] = True
            onwall[0] = False
            wall = (dbg <= Q["bgde"]) & (~m | onwall[wl])
            reg = (reg & ~wall).astype(np.uint8)
            notbg = np.clip((dbg - 0.6 * Q["bgde"]) / (0.6 * Q["bgde"]), 0, 1).astype(np.float32)
            reg = cv2.morphologyEx(reg, cv2.MORPH_OPEN, R(2))
        # white or grey cloth (a shirt collar) is never skin
        # (only where the segmenter said body: a bright stripe on a face is also near-white)
        cloth = (L > lmed + 10) & ((chroma < Q["cloth_c"]) | (B < Q["cloth_b"])) & (cat == BODY_SKIN)
        cloth = cv2.dilate(cloth.astype(np.uint8), R(1)).astype(bool)
        reg = (reg & ~cloth).astype(np.uint8)
        rf = reg.astype(np.float32)
        regions |= reg

        # Reference skin colour from clearly skin-toned pixels.
        clean = m & (hue > 35) & (hue < 75) & (chroma > 8)
        if clean.sum() < 50:
            clean = m
        a0, b0 = np.median(A[clean]), np.median(B[clean])

        Al, Bl = mblur(A, rf, Q["cs"]), mblur(B, rf, Q["cs"])
        w = (rf * np.exp(-(np.hypot(Al - a0, Bl - b0) / Q["t0"]) ** 2)).astype(np.float32)
        for _ in range(2):
            Ar = 0.5 * mblur(Al, w + 1e-3 * rf, Q["rs"]) + 0.5 * a0
            Br = 0.5 * mblur(Bl, w + 1e-3 * rf, Q["rs"]) + 0.5 * b0
            da, db = Al - Ar, Bl - Br
            d = np.hypot(np.where(da > 0, da * 0.5, da), db)  # redness (lips) counts less
            w = (rf * np.exp(-(d / Q["t0"]) ** 2)).astype(np.float32)

        s = np.clip((d - Q["t0"]) / (Q["t1"] - Q["t0"]), 0, 1)
        s = cv2.GaussianBlur(cv2.dilate(s, R(2)), (0, 0), 2 * k) * cv2.GaussianBlur(rf, (0, 0), 1.5 * k)
        s = np.clip(s * 1.3, 0, 1)
        S = np.maximum(S, s * rf)

        hair = cv2.GaussianBlur((cat == HAIR).astype(np.float32), (0, 0), 1.5 * k)
        tA = Ar * (1 - hair) + 0.25 * a0 * hair
        tB = Br * (1 - hair) + 0.25 * b0 * hair
        nA = A + s * (tA - Al)
        nB = B + s * (tB - Bl)

        Yl = mblur(Y, rf, Q["ls"])
        Yr = mblur(Y, w + 1e-3 * rf, Q["rs"])
        g = np.clip(Yr / np.maximum(Yl, 1e-4), Q["gmin"], Q["gmax"])
        sl = s * (1 - hair)   # hair: colour only, its brightness is left alone
        nY = Y * g ** (sl * Q["lum"])

        # Soften what is left of the stripe edges: around the stripes, replace
        # the mid-scale brightness with a wider, smoother version of itself.
        if Q["soften"] > 0:
            zone = cv2.GaussianBlur(cv2.dilate(s, R(4)), (0, 0), 4 * k) * rf
            zone = np.clip(zone * 1.5, 0, 1) * Q["soften"] * (1 - hair)
            logY = np.log(np.maximum(nY, 1e-4))
            mid = mblur(logY, rf, Q["ls"] * 0.75)
            wide = mblur(logY, rf, Q["soft_s"])
            nY = np.exp(logY + zone * (wide - mid))
        lstar = lambda y: np.where(y > 0.008856, 116 * np.cbrt(np.clip(y, 0, None)) - 16, 903.3 * y)
        nL = L + lstar(nY) - lstar(Y)

        # Flattening the stripes' shading makes skin texture stand out; calm the
        # finest detail with an edge-preserving filter, most where the stripes were.
        if Q["smooth"] > 0:
            nL32 = nL.astype(np.float32)
            calm = cv2.bilateralFilter(nL32, 0, Q["smooth_c"], 1.5 * k)
            ws = Q["smooth"] * (0.4 + 0.6 * cv2.GaussianBlur(cv2.dilate(s, R(3)), (0, 0), 2 * k)) * (1 - hair)
            nL = nL32 + ws * (calm - nL32)

        # Fade the correction out towards the edge of the region: no hard seams.
        fe = np.clip(cv2.GaussianBlur(cv2.dilate(rf, R(2)), (0, 0), 2 * k) * 2, 0, 1)
        fe *= cv2.dilate(rf, R(4)) * np.maximum(notbg, rf)   # never spill onto the wall
        fe *= 1 - cv2.GaussianBlur(cloth.astype(np.float32), (0, 0), k)   # ... or the collar
        for c, new in enumerate((nL, nA, nB)):
            out[..., c] += fe * (new - lab[..., c])

    res = (np.clip(cv2.cvtColor(out, cv2.COLOR_Lab2BGR), 0, 1) * 255 + 0.5).astype(np.uint8)
    return res, S, regions


def save_like(src, dst, bgr):
    """Write dst keeping src's colour profile (e.g. Display P3), EXIF and resolution."""
    from PIL import Image
    try:
        import pillow_heif
        pillow_heif.register_heif_opener()
    except ImportError:
        pass
    with Image.open(src) as im:
        info = im.info
        exif = im.getexif()
    if exif:
        exif[0x0112] = 1  # pixels were made upright when read
    kw = {k: info[k] for k in ("icc_profile", "dpi") if k in info}
    if exif:
        kw["exif"] = exif.tobytes()
    out = Image.fromarray(bgr[..., ::-1])
    if dst.lower().endswith((".jpg", ".jpeg")):
        kw.update(quality=95, subsampling=0)
    elif dst.lower().endswith((".heic", ".heif")):
        kw.update(quality=90)  # pillow-heif's default is much lower
    out.save(dst, **kw)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input")
    ap.add_argument("output")
    ap.add_argument("--debug", help="directory for stripe map and region mask")
    ap.add_argument("--set", action="append", default=[], metavar="KEY=VALUE",
                    help="override a tuning value, e.g. --set lum=0.6 (see DEFAULTS)")
    ap.add_argument("--cache", default=os.path.expanduser("~/.cache/face_stripes"))
    args = ap.parse_args()

    P = dict(DEFAULTS)
    for kv in args.set:
        k, v = kv.split("=", 1)
        if k not in P:
            ap.error(f"unknown key {k}")
        P[k] = type(P[k])(float(v))

    try:
        bgr = load(args.input)
    except Exception as e:
        ap.error(f"cannot read {args.input}: {e}")
    cat = segment(bgr, args.cache)
    if cat.shape != bgr.shape[:2]:
        cat = cv2.resize(cat, bgr.shape[1::-1], interpolation=cv2.INTER_NEAREST)
    res, S, regions = correct(bgr, cat, P)
    save_like(args.input, args.output, res)
    if args.debug:
        os.makedirs(args.debug, exist_ok=True)
        cv2.imwrite(os.path.join(args.debug, "stripes.png"), (S * 255).astype(np.uint8))
        cv2.imwrite(os.path.join(args.debug, "regions.png"), regions * 255)
    print(f"wrote {args.output}")


if __name__ == "__main__":
    main()
