"""Builds the light assets the page actually loads (run by prepare.py, or locally: python3 tools/web_assets.py).

The page never loads the clips or the big posters up front. Instead, for all films together it loads:
  web/thumb-N.webp   sheets of small sharp frames (256x144), 64 films per sheet
  web/light-N.webp   the slightly out-of-focus look (thin rainbow edge), baked here instead of in the browser
  web/heavy-N.webp   the fully out-of-focus look (soft colour blob), baked here instead of in the browser
  web/index.json     titles, authors, durations and where each film sits in the sheets
and, only for frames shown large and sharp, one web/hd/<id>_1280.webp (1280 px) per film, once.
Frames in view play web/mini/<id>.mp4: the same clip made small (384x216, no sound, about 150-300 KB instead
of 3-5 MB), each loaded once. The full clip (films/...) is loaded only when a visitor opens a film.

The out-of-focus looks are the Figma "Lens distortion" shader (lateral mode, chromatic aberration) that the
page used to compute on every visitor's device; here it is computed once with numpy.
Needs numpy and Pillow (with WebP).
"""
import csv, hashlib, io, json, math, os, random, shutil, subprocess, unicodedata
import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FILMS, POSTERS, TABLE, WEB = (os.path.join(ROOT, x) for x in ("films", "posters", "films.csv", "web"))
PHOTO = (".jpg", ".jpeg", ".png", ".webp", ".gif")
nfc = lambda s: unicodedata.normalize("NFC", s)

TW, TH = 256, 144          # sharp thumbnail cell
BW, BH = 192, 108          # size the lens look is computed at (it is blurred, so small is enough)
COLS, PER = 8, 64          # 8 x 8 cells per sheet
LOOKS = {                  # pad = how far the look spreads outside the frame (fraction of its size)
    "light": dict(pad=.04, scale=1.0),
    "heavy": dict(pad=.24, scale=.5),
}

def read_rows():
    if not os.path.exists(TABLE): return []
    text = open(TABLE, encoding="utf-8-sig").read()
    first = text.splitlines()[0] if text.strip() else ""
    delim = ";" if first.count(";") >= first.count(",") else ","
    rows = [{(k or "").strip().lower(): (v or "").strip() for k, v in r.items()} for r in csv.DictReader(io.StringIO(text), delimiter=delim)]
    return [r for r in rows if r.get("video")]

def find_poster(video):
    stem, ext = os.path.splitext(video)
    if ext.lower() in PHOTO:
        p = os.path.join(FILMS, video)
        return p if os.path.exists(p) else None
    for name in os.listdir(POSTERS) if os.path.isdir(POSTERS) else []:
        s, e = os.path.splitext(name)
        if e.lower() in (".jpg", ".jpeg", ".png", ".webp") and nfc(s) == nfc(stem):
            return os.path.join(POSTERS, name)
    return None

def cover(img, w, h):
    img = img.convert("RGB"); iw, ih = img.size; s = max(w / iw, h / ih)
    sw, sh = w / s, h / s; x, y = (iw - sw) / 2, (ih - sh) / 2
    return img.resize((w, h), Image.LANCZOS, box=(x, y, x + sw, y + sh))

# ---------- the lens shader, ported from the page's WebGL code ----------
def bilinear(tex, x, y):
    h, w, _ = tex.shape
    x = np.clip(x - .5, 0, w - 1); y = np.clip(y - .5, 0, h - 1)
    x0 = np.floor(x).astype(int); y0 = np.floor(y).astype(int); x1 = np.minimum(x0 + 1, w - 1); y1 = np.minimum(y0 + 1, h - 1)
    fx = (x - x0)[..., None]; fy = (y - y0)[..., None]
    return (tex[y0, x0] * (1 - fx) + tex[y0, x1] * fx) * (1 - fy) + (tex[y1, x0] * (1 - fx) + tex[y1, x1] * fx) * fy

def lens(tex, amount, aberr, cx, cy, taps=16):
    h, w, _ = tex.shape
    chroma = (1 + abs(amount)) * aberr; radius = math.hypot(w, h) / 2; C = np.array([w * cx, h * cy])
    ys, xs = np.mgrid[0:h, 0:w].astype(np.float64); acc = np.zeros((h, w, 4))
    for jit in ((0, 0), (.5, -1 / 3)):
        tx, ty = xs + .5 + jit[0] * 1.4, ys + .5 + jit[1] * 1.4
        cxp, cyp = tx - C[0], ty - C[1]; d2 = (cxp / radius) ** 2 + (cyp / radius) ** 2; k = d2 + d2 * d2
        tc = np.zeros((h, w, 4)); ws = 0.
        for i in range(taps):
            fi = i / (taps - 1) - .5; wt = 1 - abs(fi * 2)
            chans, alphas = [], []
            for ch, off in ((0, fi + .5), (1, fi), (2, fi - .5)):
                a = amount + off * chroma
                sx, sy = cxp * (1 + a * k) + C[0], cyp * (1 + a * k) + C[1]
                inside = ((sx >= 0) & (sx <= w) & (sy >= 0) & (sy <= h)).astype(np.float64)
                chans.append(np.where(inside > .01, bilinear(tex, sx, sy)[..., ch], 1.)); alphas.append(inside)
            al = np.maximum(np.maximum(alphas[0], alphas[1]), alphas[2])
            tc += np.stack([chans[0] * al, chans[1] * al, chans[2] * al, al], -1) * wt; ws += wt
        acc += tc / max(ws, 1e-4)
    return acc / 2                                   # premultiplied RGBA

def gauss(a, sigma):
    if sigma < .3: return a
    r = int(math.ceil(sigma * 3)); k = np.exp(-np.arange(-r, r + 1) ** 2 / (2 * sigma * sigma)); k /= k.sum()
    for axis in (0, 1):
        pad = [(0, 0)] * a.ndim; pad[axis] = (r, r); p = np.pad(a, pad)
        a = sum(k[i] * np.take(p, range(i, i + a.shape[axis]), axis=axis) for i in range(len(k)))
    return a

def saturate(rgb, s):                                 # CSS saturate()
    m = np.array([[.213 + .787 * s, .715 - .715 * s, .072 - .072 * s],
                  [.213 - .213 * s, .715 + .285 * s, .072 - .072 * s],
                  [.213 - .213 * s, .715 - .715 * s, .072 + .928 * s]])
    return np.clip(rgb @ m.T, 0, 1)

def look(img, kind, seed):
    r = random.Random(seed); h1, h2, h3, h4 = (r.random() for _ in range(4))
    if kind == "heavy":   # half pushed outwards (warm rims), half pulled inwards (cool smears)
        pr = (dict(d=.15 + .4 * h1, ab=.75 + .25 * h2, cx=.3 + .4 * h3, cy=.12 + .3 * h4, blur=.06, sat=1.25) if h1 < .5 else
              dict(d=-(.5 + .8 * (h1 - .5)), ab=.85 + .15 * h2, cx=.3 + .4 * h3, cy=.2 + .4 * h4, blur=.06, sat=1.35))
    else:
        pr = dict(d=-(.12 + .1 * h1), ab=.25 + .2 * h2, cx=.35 + .3 * h3, cy=.3 + .3 * h4, blur=.006, sat=1.1)
    tex = np.asarray(cover(img, BW, BH), dtype=np.float64) / 255
    out = lens(tex, pr["d"], pr["ab"], pr["cx"], pr["cy"])
    pad = LOOKS[kind]["pad"]; px, py = round(BW * pad), round(BH * pad)
    big = np.zeros((BH + 2 * py, BW + 2 * px, 4)); big[py:py + BH, px:px + BW] = out
    big = gauss(big, BW * pr["blur"])
    a = big[..., 3:4]; rgb = np.where(a > 1e-4, big[..., :3] / np.maximum(a, 1e-4), 0)
    rgb = saturate(np.clip(rgb, 0, 1), pr["sat"])
    im = Image.fromarray((np.concatenate([rgb, np.clip(a, 0, 1)], -1) * 255 + .5).astype(np.uint8), "RGBA")
    sc = LOOKS[kind]["scale"]
    return im.resize((round(im.width * sc), round(im.height * sc)), Image.LANCZOS) if sc != 1 else im

def mini_clip(video, key):
    """Small looping copy of a clip for the frames in view. Needs ffmpeg; without it frames stay still."""
    rel = f"mini/{key}.mp4"; out = os.path.join(WEB, rel)
    if os.path.exists(out): return rel
    if not shutil.which("ffmpeg"): return None
    tmp = out + ".tmp.mp4"
    try:
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", video, "-t", "8", "-an",
                        "-vf", "scale=384:216:force_original_aspect_ratio=increase,crop=384:216,fps=24",
                        "-c:v", "libx264", "-profile:v", "main", "-preset", "slow", "-crf", "30", "-maxrate", "320k", "-bufsize", "640k",
                        "-pix_fmt", "yuv420p", "-movflags", "+faststart", tmp], check=True)
        os.replace(tmp, out); return rel
    except Exception as e:
        print("mini clip failed for", video, e)
        if os.path.exists(tmp): os.remove(tmp)
        return None

def sheets(images, cw, ch, name, quality, alpha):
    files = []
    for s in range(0, len(images), PER):
        part = images[s:s + PER]; rows = math.ceil(len(part) / COLS)
        sheet = Image.new("RGBA" if alpha else "RGB", (cw * min(COLS, len(part)), ch * rows), (0, 0, 0, 0) if alpha else (234, 233, 222))
        for i, im in enumerate(part): sheet.paste(im, ((i % COLS) * cw, (i // COLS) * ch))
        buf = io.BytesIO(); sheet.save(buf, "WEBP", quality=quality, method=6, **({"alpha_quality": 70} if alpha else {}))
        data = buf.getvalue(); fn = f"{name}-{len(files)}.{hashlib.sha1(data).hexdigest()[:8]}.webp"
        open(os.path.join(WEB, fn), "wb").write(data); files.append(fn)
    return files

def main():
    os.makedirs(os.path.join(WEB, "hd"), exist_ok=True); os.makedirs(os.path.join(WEB, "mini"), exist_ok=True)
    films, thumbs, light, heavy, keep = [], [], [], [], set()
    for row in read_rows():
        src = find_poster(row["video"])
        if not src: print("no poster yet for", row["video"]); continue
        img = Image.open(src); img.load()
        key = hashlib.sha1(open(src, "rb").read()).hexdigest()[:12]
        thumbs.append(cover(img, TW, TH))
        light.append(look(img, "light", key)); heavy.append(look(img, "heavy", key))
        hd = f"hd/{key}_1280.webp"; keep.add(hd)
        if not os.path.exists(os.path.join(WEB, hd)):
            cover(img, 1280, 720).save(os.path.join(WEB, hd), "WEBP", quality=78, method=6)
        video = row["video"]; is_photo = os.path.splitext(video)[1].lower() in PHOTO; mini = None
        vpath = os.path.join(FILMS, video)
        if not is_photo and os.path.exists(vpath):
            h = hashlib.sha1()
            with open(vpath, "rb") as fh:
                for chunk in iter(lambda: fh.read(1 << 20), b""): h.update(chunk)
            vkey = h.hexdigest()[:12]
            mini = mini_clip(vpath, vkey)
            if mini: keep.add(mini)
        films.append({"title": row.get("title", ""), "author": row.get("author", ""), "year": row.get("year", ""), "duration": row.get("duration", ""),
                      "clip": None if is_photo else "films/" + video, "hd": "web/" + hd, "mini": "web/" + mini if mini else None})
    for old in os.listdir(WEB):                       # old sheets
        if old.endswith(".webp"): os.remove(os.path.join(WEB, old))
    for sub in ("hd", "mini"):                        # stills and small clips of removed or replaced films
        for old in os.listdir(os.path.join(WEB, sub)):
            if f"{sub}/{old}" not in keep: os.remove(os.path.join(WEB, sub, old))
    index = {"cols": COLS, "per": PER, "films": films}
    for name, ims, q, alpha in (("thumb", thumbs, 72, False), ("light", light, 70, True), ("heavy", heavy, 60, True)):
        cw, ch = (ims[0].size if ims else (TW, TH))
        index[name] = {"w": cw, "h": ch, "pad": LOOKS.get(name, {"pad": 0})["pad"],
                       "files": ["web/" + f for f in sheets(ims, cw, ch, name, q, alpha)]}
    json.dump(index, open(os.path.join(WEB, "index.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    total = sum(os.path.getsize(os.path.join(WEB, f)) for f in os.listdir(WEB) if f.endswith((".webp", ".json")))
    mini = sum(os.path.getsize(os.path.join(WEB, "mini", f)) for f in os.listdir(os.path.join(WEB, "mini")))
    print(f"web assets: {len(films)} films, {total / 1e6:.2f} MB loaded up front, small clips {mini / 1e6:.1f} MB in all "
          f"({mini / max(1, len(os.listdir(os.path.join(WEB, 'mini')))) / 1e3:.0f} KB each)")

if __name__ == "__main__":
    main()
