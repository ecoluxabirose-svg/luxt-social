"""Kai voice v5.3 — free (Kokoro), clear + warm, smooth flow, clean, word-level timing.

usage: python3 voice.py script.json out_prefix

History (Ty, 11 Dec): v4 "clunky" → v5.0 "distorted" → v5.2 "muffled".
Measured cause of the muffle: the v1.1 ONNX export (needed only for its duration output) renders the same voice much
darker than v1.0 (1–4 kHz band 7% vs 12%, centroid ~510 vs ~740 Hz, same voices file), and the old "warm" EQ cut
3 kHz presence and added echo smear.

v5.3 chain:
  1. SYNTH  audio from the v1.0 full-precision model (the model the locked Kai Warm Three Blend was built on), one beat at a time
  2. TIME   word positions from the v1.1 model's duration output for the same beat, scaled onto the v1.0 audio
  3. JOIN   beats joined with natural 110 ms gaps (170 ms after a question); in-beat pauses >170 ms trimmed with 12 ms crossfades
  4. TONE   clear-warm chain: low shelf warmth, low-mid cleanup, presence and air lift, light de-ess, gentle 2:1 compression,
            no echo, no pitch shift, no time-stretch
  5. GAIN   plain linear gain to −16 LUFS, written as 32-bit float (never clips before the master)
"""
import json, re, subprocess, sys
import numpy as np
import soundfile as sf
from kokoro_onnx import Kokoro

script, pre = sys.argv[1], sys.argv[2]
BLEND = {"am_liam": .45, "am_fenrir": .25, "am_michael": .30}  # locked 2026-12-11
SPEED = 1.16
AUDIO_MODEL, TIMING_MODEL, VOICES = "models/kokoro-v10.fp32.onnx", "models/kokoro-v11.fp32.onnx", "models/voices.bin"
TONE = ("highpass=f=75,equalizer=f=140:t=q:w=0.8:g=1.5,equalizer=f=320:t=q:w=1.2:g=-2,"
        "equalizer=f=3500:t=q:w=1.0:g=2.5,highshelf=f=8000:g=3,deesser=i=0.25,"
        "acompressor=threshold=-20dB:ratio=2:attack=10:release=150:makeup=1.5")
SKIP = set(" ˈˌː.,!?;:—-…'\"()")
beats = json.load(open(script))["beats"]


def lufs(path):
    e = subprocess.run(["ffmpeg", "-i", path, "-af", "ebur128", "-f", "null", "-"], capture_output=True, text=True).stderr
    return float(re.findall(r"I:\s+(-?[\d.]+) LUFS", e)[-1])


def speech_span(x, sr, thr_db=-40):
    hop = int(sr * .005); r = np.sqrt(np.convolve(x ** 2, np.ones(hop) / hop, "same")); on = np.where(r > 10 ** (thr_db / 20))[0]
    return (on[0] / sr, on[-1] / sr) if len(on) else (0.0, len(x) / sr)


def trim_pauses(x, sr):
    """Shorten in-beat pauses >170 ms to 130 ms with equal-power crossfades."""
    hop = int(sr * .01); r = np.sqrt(np.convolve(x ** 2, np.ones(hop) / hop, "same")); q = r < 10 ** (-42 / 20)
    cuts, j = [], 0
    while j < len(x):
        if q[j]:
            e = j
            while e < len(x) and q[e]: e += 1
            if e - j > int(.17 * sr) and j > 0 and e < len(x):
                c0 = j + int(.065 * sr); cuts.append((c0, c0 + (e - j) - int(.13 * sr)))
            j = e
        else:
            j += 1
    X = int(.012 * sr); out, pos = [], 0
    for c0, c1 in cuts + [(len(x), len(x))]:
        p = x[pos:c0]
        if out:
            n = min(X, len(out[-1]), len(p)); t_ = np.linspace(0, np.pi / 2, max(n, 1))
            if n: out[-1] = np.concatenate([out[-1][:-n], out[-1][-n:] * np.cos(t_) + p[:n] * np.sin(t_)]); p = p[n:]
        out.append(p); pos = c1
    return np.concatenate(out)


ka = Kokoro(AUDIO_MODEL, VOICES); kt = Kokoro(TIMING_MODEL, VOICES)
sa = sum(ka.get_voice_style(n) * w for n, w in BLEND.items()); st = sum(kt.get_voice_style(n) * w for n, w in BLEND.items())
sr = 24000; parts, words, t_cursor = [], [], 0.0
for bi, b in enumerate(beats):
    a, sr = ka.create(b["text"], voice=sa, speed=SPEED, lang="en-us")
    a = trim_pauses(a.astype(np.float64), sr)
    _, _, tim = kt.create_timed(b["text"], voice=st, speed=SPEED, lang="en-us")
    stream = [(t.phoneme, t.start, t.end) for t in tim if t.phoneme not in SKIP]
    t0, t1 = stream[0][1], stream[-1][2]
    s0, s1 = speech_span(a, sr)
    i = 0
    for w in b["text"].split():  # word fractions on the timing model, scaled onto this beat's real speech span
        cw = re.sub(r"[^\w']", "", w)
        n = len([c for c in kt.tokenizer.phonemize(cw, "en-us") if c not in SKIP]) if cw else 0
        seg = stream[i:i + max(n, 1)] or stream[-1:]; i += max(n, 1)
        f0, f1 = (seg[0][1] - t0) / (t1 - t0), (seg[-1][2] - t0) / (t1 - t0)
        words.append({"w": w, "beat": bi, "start": round(t_cursor + s0 + f0 * (s1 - s0), 3), "end": round(t_cursor + s0 + f1 * (s1 - s0), 3)})
    if bi < len(beats) - 1:
        a = np.concatenate([a, np.zeros(int((.17 if b["text"].rstrip().endswith("?") else .11) * sr))])
    parts.append(a); t_cursor += len(a) / sr
clean = np.concatenate(parts)
sf.write(f"{pre}.clean.wav", clean, sr, subtype="FLOAT")
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", f"{pre}.clean.wav", "-af", TONE, "-ar", "44100", "-c:a", "pcm_f32le", f"{pre}.pre.wav"], check=True)
g = -16 - lufs(f"{pre}.pre.wav")
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", f"{pre}.pre.wav", "-af", f"volume={g:.2f}dB", "-ar", "44100", "-c:a", "pcm_f32le", f"{pre}.wav"], check=True)
y, _ = sf.read(f"{pre}.wav")
json.dump({"duration": round(len(clean) / sr, 3), "drift_phonemes": 0, "words": words}, open(f"{pre}.words.json", "w"), indent=1)
print(f"v5.3 voice: {len(clean)/sr:.2f}s; {len(words)} words; peak {np.abs(y).max():.2f} (float)")
