"""Kai reel v5 build: voice timeline → immersive template → frames → music/SFX → master → QA gate.
usage: python3 build.py script.json vo_prefix out.mp4
"""
import asyncio, json, os, re, subprocess, sys
import numpy as np
from scipy.io import wavfile
from scipy.signal import butter, sosfilt

script, pre, out = sys.argv[1], sys.argv[2], sys.argv[3]
HERE = os.path.dirname(os.path.abspath(__file__))
FPS, LEAD, TAIL = 30, 0.25, 1.1
S = json.load(open(script)); V = json.load(open(f"{pre}.words.json"))

# ---------- timeline ----------
norm = lambda s: re.sub(r"[^\w']", "", s).lower()
beats = []
for bi, b in enumerate(S["beats"]):
    ws = [w for w in V["words"] if w["beat"] == bi]
    acc = norm(b.get("accent", ""))
    words = [{"w": w["w"], "s": round(w["start"] + LEAD, 3), "e": round(w["end"] + LEAD, 3), "acc": False} for w in ws]
    hit_ = next((w for w in words if norm(w["w"]) == acc), None)  # one accent per line
    if hit_: hit_["acc"] = True
    beats.append({"id": b["id"], "prop": b["prop"], "pose": b["pose"], "start": words[0]["s"], "end": words[-1]["e"], "words": words})
total = round(beats[-1]["end"] + TAIL, 3)

# lip-sync envelope from the clean (pre-tone) voice
sr, x = wavfile.read(f"{pre}.clean.wav"); x = x.astype(np.float32) / 32768
if x.ndim > 1: x = x.mean(1)
hop = sr // FPS; amp = []
for i in range(int(total * FPS)):
    a = int((i / FPS - LEAD) * sr); seg = x[max(0, a):max(0, a) + hop]
    amp.append(float(np.sqrt(np.mean(seg ** 2))) if a >= 0 and len(seg) else 0.0)
amp = np.array(amp); amp = np.clip(amp / np.percentile(amp[amp > 0], 95), 0, 1); amp = np.convolve(amp, [.25, .5, .25], "same")

# ---------- page ----------
tpl = open(os.path.join(HERE, "reel5.tpl.html")).read()
src = open(os.path.join(HERE, "reel.html")).read()
kai = re.search(r'<svg id="kai".*?</svg>', src, re.S).group(0)  # locked canon SVG, unmodified
page = os.path.join(HERE, "reel5.html")
open(page, "w").write(tpl.replace("__KAI__", kai))
json.dump({"beats": beats, "total": total, "cta": S.get("cta", {})}, open(os.path.join(HERE, "timeline.json"), "w"), indent=1)

# ---------- audio: warm house bed + SFX on the timeline ----------
SR = 44100; N = int((total + .3) * SR); bed = np.zeros((N, 2)); fx = np.zeros((N, 2)); rng = np.random.default_rng(5)
def place(buf, sig, t, g=1.0, pan=0.0):
    i = int(t * SR); j = min(N, i + len(sig))
    if i < 0 or i >= N: return
    buf[i:j, 0] += sig[:j - i] * g * np.sqrt((1 - pan) / 2) * 1.41; buf[i:j, 1] += sig[:j - i] * g * np.sqrt((1 + pan) / 2) * 1.41
env = lambda n, a, d: np.minimum(1, np.arange(n) / SR / max(a, 1e-4)) * np.exp(-np.arange(n) / SR / d)
filt = lambda s, kind, f: sosfilt(butter(2, f, btype=kind, fs=SR, output="sos"), s)
def kick():
    n = int(.35 * SR); t = np.arange(n) / SR; return np.sin(2 * np.pi * np.cumsum(48 + 70 * np.exp(-t * 30)) / SR) * env(n, .002, .14)
def hat(open_=False):
    n = int((.16 if open_ else .05) * SR); return filt(rng.standard_normal(n), "high", 8000) * env(n, .001, .07 if open_ else .015) * .45
def clap():
    n = int(.22 * SR); s = filt(rng.standard_normal(n), "band", [1100, 3800]); e = sum(env(n, .001, .012) * (np.arange(n) >= int(k * SR)) for k in (0, .011, .022)) + env(n, .001, .09) * .6
    return s * e * .7
def keys(freqs, dur):  # warm EP-like chord: sines + soft 2nd harmonic, slow attack, gentle tremolo (not a buzzy saw)
    n = int(dur * SR); t = np.arange(n) / SR
    s = sum(np.sin(2 * np.pi * f * t + .4 * np.sin(2 * np.pi * f * 2 * t) * np.exp(-t * 3)) for f in freqs) / len(freqs)
    return s * np.minimum(1, t / .02) * np.exp(-t / 1.1) * (1 + .12 * np.sin(2 * np.pi * 5 * t)) * .5
def bass(f, dur):
    n = int(dur * SR); t = np.arange(n) / SR; return np.tanh(1.6 * np.sin(2 * np.pi * f * t)) * env(n, .004, dur * .7) * .6
bpm = 122; beat = 60 / bpm
prog_ = [([220, 261.6, 329.6, 392], 55), ([174.6, 220, 261.6, 329.6], 43.65), ([196, 246.9, 293.7, 370], 49), ([164.8, 207.7, 246.9, 329.6], 41.2)]  # Am9-ish → Fmaj7 → G6 → E7sus: deep-house color
first = beats[0]["start"]; t0 = 0.0; bar = 0
while t0 < total:
    ch, root = prog_[bar % 4]
    for k in range(4):
        tb = t0 + k * beat
        place(bed, kick(), tb, .85)
        place(bed, hat(True), tb + beat / 2, .35, .25)
        if k % 2: place(bed, clap(), tb, .42, -.1)
        place(bed, hat(), tb + beat * .25, .18, -.3); place(bed, hat(), tb + beat * .75, .18, .3)
        place(bed, bass(root, beat * .45), tb + beat / 2, .7)
    for st in (0, 1.5, 2.5): place(bed, keys(ch, beat * 1.4), t0 + st * beat, .55, .1)
    t0 += 4 * beat; bar += 1
# sidechain pump on the bed (house feel), then lowpass the intro for the hook
pump = np.ones(N)
for k in np.arange(0, total + 1, beat):
    i = int(k * SR); j = min(N, i + int(.22 * SR))
    if j <= i: continue
    pump[i:j] = np.minimum(pump[i:j], .45 + .55 * np.linspace(0, 1, j - i) ** .6)
bed *= pump[:, None]
intro = int(beats[1]["start"] * SR); bed[:intro] = np.stack([filt(bed[:intro, c], "low", 900) for c in (0, 1)], 1)
def whoosh(d=.45):
    n = int(d * SR); s = rng.standard_normal(n); o = np.zeros(n)
    for k in range(10):
        a, b = k * n // 10, (k + 1) * n // 10; fc = 500 + 4000 * k / 10; o[a:b] = filt(s[a:b], "band", [fc * .7, fc * 1.3])
    return o * np.sin(np.pi * np.linspace(0, 1, n)) ** 2 * .55
def tick():
    n = int(.08 * SR); t = np.arange(n) / SR; return np.sin(2 * np.pi * 1760 * t) * env(n, .001, .018) * .35
def hit():
    n = int(.9 * SR); t = np.arange(n) / SR; return (np.sin(2 * np.pi * (42 + 40 * np.exp(-t * 8)) * t) * env(n, .003, .3) + filt(rng.standard_normal(n), "band", [300, 2500]) * env(n, .001, .05) * .8)
def riser(d=1.2):
    n = int(d * SR); t = np.arange(n) / SR; return filt(rng.standard_normal(n), "high", 2000) * (t / d) ** 2 * .35
for k, b in enumerate(beats):
    if k: place(fx, whoosh(), b["start"] - .18 - .3, .55, (-1) ** k * .4)
    for w in b["words"]:
        if w["acc"]: place(fx, tick(), w["s"], .6)
for b in beats:  # impact hit on every shock beat's accent word
    if b["pose"] == "shock":
        ts = next((w["s"] for w in b["words"] if w["acc"]), b["start"]); place(fx, hit(), ts, .9)
place(fx, riser(), beats[-1]["start"] - 1.1, .7)
def wav(path, a): wavfile.write(path, SR, (np.clip(a, -1, 1) * 32767).astype(np.int16))
wav(os.path.join(HERE, "bed.wav"), np.tanh(bed * .9) * .5); wav(os.path.join(HERE, "fx.wav"), fx * .6)

# ---------- frames ----------
async def capture():
    from playwright.async_api import async_playwright
    os.makedirs(os.path.join(HERE, "frames"), exist_ok=True)
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        pg = await b.new_page(viewport={"width": 540, "height": 960}, device_scale_factor=2)
        await pg.add_init_script(f"window.TL={json.dumps({'beats': beats, 'cta': S.get('cta', {})})};window.AMP={json.dumps([round(v, 3) for v in amp])};")
        await pg.goto("file://" + page); await pg.evaluate("document.fonts.ready"); await pg.wait_for_timeout(400)
        n = int(total * FPS)
        only = [int(v) for v in os.environ.get("REFRAMES", "").split(",") if v.strip()]  # re-capture glitched frames only
        for i in (only or range(n)):
            await pg.evaluate(f"render({i / FPS})")
            await pg.screenshot(path=os.path.join(HERE, f"frames/f{i:05d}.jpg"), type="jpeg", quality=90, clip={"x": 0, "y": 0, "width": 540, "height": 960})
        await b.close()
async def stills(times):
    from playwright.async_api import async_playwright
    os.makedirs(os.path.join(HERE, "stills"), exist_ok=True)
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        pg = await b.new_page(viewport={"width": 540, "height": 960}, device_scale_factor=1)
        await pg.add_init_script(f"window.TL={json.dumps({'beats': beats, 'cta': S.get('cta', {})})};window.AMP={json.dumps([round(v, 3) for v in amp])};")
        errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
        await pg.goto("file://" + page); await pg.evaluate("document.fonts.ready"); await pg.wait_for_timeout(400)
        for t in times:
            await pg.evaluate(f"render({t})"); await pg.screenshot(path=os.path.join(HERE, f"stills/t{t:05.2f}.jpg"), type="jpeg", quality=85)
        print("page errors:", errs[:5]); await b.close()
if os.environ.get("STILLS"):
    asyncio.run(stills([float(v) for v in os.environ["STILLS"].split(",")])); sys.exit()
if os.environ.get("AUDIO_ONLY") and os.path.exists(os.path.join(HERE, "frames/f00000.jpg")):
    print("AUDIO_ONLY: reusing frames")
elif os.environ.get("REFRAMES") and os.path.exists(os.path.join(HERE, "frames/f00000.jpg")):
    print("REFRAMES: re-capturing", os.environ["REFRAMES"]); asyncio.run(capture())
else:
    subprocess.run(["rm", "-rf", os.path.join(HERE, "frames")])
    asyncio.run(capture())

# ---------- mix + master (v5.2: voice-first, no dynamic loudnorm; one linear gain to −14 LUFS + gentle peak catch) ----------
d = int(LEAD * 1000)
fc = (f"[0:a]adelay={d}|{d},aformat=channel_layouts=stereo,apad=whole_dur={total:.3f}[v];[v]asplit[v1][v2];"
      f"[1:a]volume=0.38,equalizer=f=350:t=q:w=1:g=-3,equalizer=f=2800:t=q:w=1.2:g=-5[bd];[bd][v1]sidechaincompress=threshold=0.03:ratio=6:attack=15:release=250[b];"
      f"[2:a]volume=0.8[f];[b][v2][f]amix=inputs=3:normalize=0[a]")
mixwav = os.path.join(HERE, "mix.wav")
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", f"{pre}.wav", "-i", os.path.join(HERE, "bed.wav"), "-i", os.path.join(HERE, "fx.wav"),
                "-filter_complex", fc, "-map", "[a]", "-t", f"{total:.3f}", "-c:a", "pcm_f32le", mixwav], check=True)
e = subprocess.run(["ffmpeg", "-i", mixwav, "-af", "ebur128", "-f", "null", "-"], capture_output=True, text=True).stderr
gain = -14.0 - float(re.findall(r"I:\s+(-?[\d.]+) LUFS", e)[-1])
master = f"volume={gain:.2f}dB,aresample=192000,alimiter=limit=0.82:attack=3:release=60:level=disabled,aresample=48000,afade=t=out:st={total - .35:.2f}:d=0.35"
subprocess.run(["ffmpeg", "-v", "error", "-y", "-framerate", str(FPS), "-i", os.path.join(HERE, "frames/f%05d.jpg"), "-i", mixwav,
                "-af", master, "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
                "-vf", "scale=1080:1920:flags=lanczos", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-t", f"{total:.3f}", "-movflags", "+faststart", out], check=True)
print("rendered", out, total, f"master gain {gain:+.1f} dB")
