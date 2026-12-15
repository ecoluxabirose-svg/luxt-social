#!/usr/bin/env python3
"""LUXT "Signal Brutalist" reel style (reverse-engineered from a reference Ty liked, 14 Dec 2026).
Look: strict black + paper white, photocopy/threshold imagery with grain, horizontal slice glitches and
black bars on cuts, black strobe frames between shots, Swiss poster type (left-aligned, heavy, hairline
rules), VHS timestamp, halftone dot dissolve. Shots and words come from shots.json, so the style is reusable."""
import json, sys, os, numpy as np, cv2
from PIL import Image, ImageDraw, ImageFont

W, H, FPS = 1080, 1920, 30
PAPER = (235, 240, 242)  # BGR of #F2F0EB
INK = (8, 8, 8)
F = '/usr/share/fonts/opentype/inter/'
def font(name, size): return ImageFont.truetype(F + name, size)
MONO = '/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf'

def load(path, crop=None, zoom=1.0, cx=.5, cy=.5):
    im = cv2.imread(path, cv2.IMREAD_GRAYSCALE)
    if crop: x0, y0, x1, y1 = crop; im = im[y0:y1, x0:x1]
    h, w = im.shape; s = max(W / w, H / h) * zoom
    im = cv2.resize(im, (int(w * s), int(h * s)), interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_CUBIC)
    h, w = im.shape; x = int((w - W) * cx); y = int((h - H) * cy)
    return im[y:y + H, x:x + W]

def photocopy(g, seed, invert=False, hard=2.6):
    rng = np.random.default_rng(seed)
    g = cv2.GaussianBlur(g, (0, 0), 1.2)
    g = cv2.equalizeHist(g).astype(np.float32)
    g = (g - 128) * hard + 150
    g += rng.normal(0, 22, g.shape).astype(np.float32)
    g = np.clip(g, 0, 255).astype(np.uint8)
    if invert: g = 255 - g
    out = np.empty((H, W, 3), np.uint8)
    # map to ink/paper rather than pure black/white
    for c in range(3):
        out[..., c] = (INK[c] + (g.astype(np.uint16) * (PAPER[c] - INK[c]) // 255)).astype(np.uint8)
    return out

def halftone(g, t, cell=34):
    img = np.full((H, W, 3), PAPER, np.uint8)
    small = cv2.resize(g, (W // cell + 1, H // cell + 1), interpolation=cv2.INTER_AREA)
    for j in range(small.shape[0]):
        for i in range(small.shape[1]):
            v = 1 - small[j, i] / 255.0
            r = int(cell * .62 * (v ** 1.2) * (0.6 + 0.4 * np.sin(t * 6 + i * .3 + j * .2) ** 2))
            if r > 1: cv2.circle(img, (i * cell, j * cell), r, INK, -1, cv2.LINE_AA)
    return img

def poster(lines, rules=True):
    im = Image.new('RGB', (W, H), PAPER[::-1]); d = ImageDraw.Draw(im)
    y = 240
    for txt, size, weight in lines:
        f = font({'black': 'InterDisplay-Black.otf', 'bold': 'InterDisplay-Bold.otf', 'reg': 'Inter-Regular.otf'}[weight], size)
        d.text((120, y), txt, font=f, fill=INK[::-1])
        y += int(size * 1.08)
        if rules and weight != 'reg':
            pass
    if rules:
        for ry in (200, y + 40):
            d.line([(120, ry), (W - 120, ry)], fill=INK[::-1], width=3)
    return cv2.cvtColor(np.array(im), cv2.COLOR_RGB2BGR)

def black_card(text=None, sub=None, size=76):
    im = Image.new('RGB', (W, H), INK[::-1]); d = ImageDraw.Draw(im)
    if text:
        f = ImageFont.truetype(MONO, size); y = 1080
        for ln in text.split('\n'):
            d.text((150, y), ln, font=f, fill=PAPER[::-1]); y += int(size * 1.25)
    if sub:
        d.text((150, 1500), sub, font=ImageFont.truetype(MONO, 30), fill=(150, 150, 150))
    return cv2.cvtColor(np.array(im), cv2.COLOR_RGB2BGR)

def end_card(cta):
    im = Image.new('RGB', (W, H), INK[::-1]); d = ImageDraw.Draw(im)
    wm = Image.open(os.path.join(os.path.dirname(__file__), 'assets', 'luxt-wordmark-ivory.png')).convert('RGBA')
    s = 520 / wm.width; wm = wm.resize((520, int(wm.height * s)))
    im.paste(wm, ((W - wm.width) // 2, 840), wm)
    f = font('Inter-Medium.otf', 38); tw = d.textlength(cta, font=f)
    x0 = (W - tw) / 2 - 44; d.rounded_rectangle([x0, 1060, x0 + tw + 88, 1150], radius=45, outline=PAPER[::-1], width=3)
    d.text(((W - tw) / 2, 1082), cta, font=f, fill=PAPER[::-1])
    return cv2.cvtColor(np.array(im), cv2.COLOR_RGB2BGR)

def glitch(img, rng, strength=1.0):
    out = img.copy()
    for _ in range(int(6 + 10 * strength)):
        h = int(rng.integers(8, 120)); y = int(rng.integers(0, H - h)); dx = int(rng.integers(-260, 260) * strength)
        out[y:y + h] = np.roll(out[y:y + h], dx, axis=1)
    for _ in range(int(2 + 5 * strength)):
        h = int(rng.integers(20, 150)); w = int(rng.integers(160, 700)); y = int(rng.integers(0, H - h)); x = int(rng.integers(0, W - w))
        out[y:y + h, x:x + w] = INK if rng.random() < .75 else PAPER
    return out

def vhs(base, t, text):
    im = base.copy()
    pil = Image.fromarray(cv2.cvtColor(im, cv2.COLOR_BGR2RGB)); d = ImageDraw.Draw(pil)
    f = ImageFont.truetype(MONO, 58); jx = int(3 * np.sin(t * 40))
    y = 1440
    for ln in text.split('\n'):
        d.text((110 + jx, y), ln, font=f, fill=(238, 238, 238)); y += 74
    im = cv2.cvtColor(np.array(pil), cv2.COLOR_RGB2BGR)
    im[::4] = (im[::4] * .55).astype(np.uint8)
    return im

def main(spec_path, out_dir):
    spec = json.load(open(spec_path)); base = os.path.dirname(os.path.abspath(spec_path))
    os.makedirs(out_dir, exist_ok=True)
    cache = {}
    def plate(s, idx):
        k = s['kind']
        if k in ('photo', 'invert'):
            g = load(os.path.join(base, s['src']), s.get('crop'), s.get('zoom', 1.0), s.get('cx', .5), s.get('cy', .5))
            return photocopy(g, idx, invert=(k == 'invert'))
        if k == 'poster': return poster([tuple(x) for x in s['lines']])
        if k == 'black': return black_card()
        if k == 'end': return end_card(spec['cta'])
        if k in ('vhs', 'halftone'):
            return load(os.path.join(base, s['src']), s.get('crop'), s.get('zoom', 1.0)) if s.get('src') else None
    total = spec['duration']; n = int(total * FPS)
    shots = spec['shots']
    for i in range(n):
        t = i / FPS
        si = max(j for j, s in enumerate(shots) if s['at'] <= t)
        s = shots[si]; lt = t - s['at']
        if si not in cache: cache[si] = plate(s, si)
        p = cache[si]; rng = np.random.default_rng(i * 7 + 3)
        if s['kind'] == 'halftone': frame = halftone(p, t)
        elif s['kind'] == 'vhs': frame = vhs(black_card(), t, s['text'])
        else: frame = p
        # slow push on photos
        if s['kind'] in ('photo', 'invert'):
            z = 1 + .035 * lt
            M = cv2.getRotationMatrix2D((W / 2, H / 2), 0, z); frame = cv2.warpAffine(frame, M, (W, H), borderValue=PAPER)
        # glitch on entry and on marked hits
        g_in = s.get('glitch_in', 4)
        if lt * FPS < g_in and s['kind'] not in ('black', 'end'):
            frame = glitch(frame, rng, 1.0 - (lt * FPS) / max(1, g_in) * .5)
        for hit in s.get('hits', []):
            if 0 <= lt - hit < 3 / FPS: frame = glitch(frame, rng, .8)
        cv2.imwrite(f'{out_dir}/f{i:05d}.jpg', frame, [cv2.IMWRITE_JPEG_QUALITY, 92])
    print('frames', n)

if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
