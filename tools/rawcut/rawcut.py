#!/usr/bin/env python3
"""LUXT raw-take editor (step 1 of the raw-take pipeline).

Turns one phone take of Ty talking into a 1080x1920 review MP4:
  1. normalise the take (H.264, 30 fps, vertical fill)
  2. word timestamps (hyperframes transcribe, or a words JSON / SRT you pass in)
  3. cut plan: drop fillers, drop false starts (a sentence that is restarted), trim dead air,
     every cut snapped to word edges
  4. cut the footage with ffmpeg (tiny audio fades so cuts don't click)
  5. HyperFrames composition on top: hook text in the top third from frame 0, native-style
     captions at ~64% height with one accent word, optional keyword card, small wordmark outro
  6. hyperframes render -> MP4

Usage:
  python3 rawcut.py TAKE.mp4 OUT.mp4 [--words words.json|captions.srt] [--model small.en]
                    [--cta SYSTEM --cta-line "the 5 automations every business needs"]
                    [--engagement "Which one is you: 1 or 2?"] [--keep-dir DIR]
Writes DIR/cutplan.json so every decision can be reviewed. Never uploads anything.
"""
import argparse, json, os, re, shutil, subprocess, sys, html

HERE = os.path.dirname(os.path.abspath(__file__))
FILLERS = {"um", "uh", "erm", "er", "ah", "hmm", "mm", "uhm"}
STOP = set("a an the and or but so to of in on at for with is are was were be it its it's this that you your i we our they their my me if as by from not no do does did can just".split())
GAP_SPLIT = 0.35   # silence longer than this between kept words becomes a cut
PAD_IN, PAD_OUT = 0.06, 0.10
FPS = 30
W, H = 1080, 1920


def sh(cmd, **kw):
    r = subprocess.run(cmd, capture_output=True, text=True, **kw)
    if r.returncode:
        sys.exit(f"command failed: {' '.join(cmd[:4])}…\n{r.stderr[-1500:]}")
    return r.stdout


def norm(w):
    return re.sub(r"[^a-z0-9']", "", w.lower())


def load_words(path):
    d = json.load(open(path))
    items = d.get("words", d.get("segments", d)) if isinstance(d, dict) else d
    out = []
    for it in items:
        if "words" in it and isinstance(it["words"], list):  # whisper segments
            out += [{"text": (x.get("text") or x.get("word")).strip(), "start": float(x["start"]), "end": float(x["end"])} for x in it["words"]]
        else:
            out.append({"text": (it.get("text") or it.get("word")).strip(), "start": float(it["start"]), "end": float(it["end"])})
    return [w for w in out if w["text"]]


def transcribe(take, workdir, model):
    """Word timestamps via HyperFrames (local whisper.cpp; the model downloads once)."""
    proj = os.path.join(workdir, "asr")
    os.makedirs(proj, exist_ok=True)
    wav = os.path.join(proj, "audio.wav")
    sh(["ffmpeg", "-loglevel", "error", "-y", "-i", take, "-ac", "1", "-ar", "16000", wav])
    out = sh(["npx", "--prefix", HERE, "hyperframes", "transcribe", wav, "--model", model, "--engine", "whisper", "--json", "-d", proj], cwd=HERE)
    res = json.loads(out.strip().splitlines()[-1])
    if not res.get("ok", True):
        sys.exit(f"transcribe failed: {res}")
    for cand in [res.get("transcriptPath"), res.get("data", {}).get("transcriptPath") if isinstance(res.get("data"), dict) else None, os.path.join(proj, "transcript.json")]:
        if cand and os.path.exists(cand):
            return load_words(cand)
    sys.exit(f"no transcript found in {proj}: {out[-500:]}")


def sentences(words):
    sents, cur = [], []
    for i, w in enumerate(words):
        cur.append(i)
        if re.search(r"[.?!]$", w["text"]):
            sents.append(cur); cur = []
    if cur:
        sents.append(cur)
    return sents


def plan(words):
    drop = {}
    for i, w in enumerate(words):
        if norm(w["text"]) in FILLERS:
            drop[i] = "filler"
    sents = sentences(words)
    for a, b in zip(sents, sents[1:]):  # false start: sentence restarted by the next one
        ta = [norm(words[i]["text"]) for i in a if i not in drop]
        tb = [norm(words[i]["text"]) for i in b if i not in drop]
        if ta and len(ta) <= len(tb) and tb[:len(ta)] == ta:
            for i in a:
                drop.setdefault(i, "false start")
    keep = [i for i in range(len(words)) if i not in drop]
    segs, cur = [], [keep[0]] if keep else []
    for p, q in zip(keep, keep[1:]):
        contiguous = all(k in drop for k in range(p + 1, q)) is False or q == p + 1
        if q == p + 1 and words[q]["start"] - words[p]["end"] <= GAP_SPLIT:
            cur.append(q)
        else:
            segs.append(cur); cur = [q]
    if cur:
        segs.append(cur)
    spans = []
    for s in segs:
        a = max(0.0, words[s[0]]["start"] - PAD_IN)
        b = words[s[-1]]["end"] + PAD_OUT
        if spans and a < spans[-1][1]:
            a = spans[-1][1]
        spans.append([round(a, 3), round(b, 3), s])
    return keep, drop, spans


def cut(take, spans, out):
    parts, labels = [], []
    for n, (a, b, _) in enumerate(spans):
        d = b - a
        parts.append(f"[0:v]trim={a}:{b},setpts=PTS-STARTPTS[v{n}];"
                     f"[0:a]atrim={a}:{b},asetpts=PTS-STARTPTS,afade=t=in:d=0.012,afade=t=out:st={max(0, d - 0.015):.3f}:d=0.015[a{n}];")
        labels.append(f"[v{n}][a{n}]")
    fc = "".join(parts) + "".join(labels) + f"concat=n={len(spans)}:v=1:a=1[v][a]"
    sh(["ffmpeg", "-loglevel", "error", "-y", "-i", take, "-filter_complex", fc, "-map", "[v]", "-map", "[a]",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", "-r", str(FPS), "-c:a", "aac", "-b:a", "192k", out])


def remap(words, spans):
    out, t = [], 0.0
    for a, b, idx in spans:
        for i in idx:
            w = words[i]
            out.append({"text": w["text"], "start": round(t + w["start"] - a, 3), "end": round(t + w["end"] - a, 3)})
        t += b - a
    return out, t


def accent_of(ws):
    cands = [w for w in ws if norm(w["text"]) not in STOP and len(norm(w["text"])) >= 4]
    return max(cands, key=lambda w: len(norm(w["text"])))["text"] if cands else None


def groups(words, start_idx):
    gs, cur = [], []
    for w in words[start_idx:]:
        cur.append(w)
        if len(cur) == 3 or re.search(r"[,.?!]$", w["text"]):
            gs.append(cur); cur = []
    if cur:
        gs.append(cur)
    return gs


def esc(s):
    return html.escape(s, quote=True)


def compose(proj, cutmp4, words, total, a):
    os.makedirs(proj, exist_ok=True)
    shutil.copy(cutmp4, os.path.join(proj, "cut.mp4"))
    shutil.copy(os.path.join(HERE, "assets", "luxt-wordmark-ivory.png"), os.path.join(proj, "wordmark.png"))
    shutil.copy(os.path.join(HERE, "node_modules", "gsap", "dist", "gsap.min.js"), os.path.join(proj, "gsap.min.js"))
    outro = 1.4 if not a.cta else 2.6
    dur = round(total + outro, 3)
    sents = sentences(words)
    hook_idx = sents[0] if sents else []
    hook = " ".join(words[i]["text"] for i in hook_idx)
    hook_end = words[hook_idx[-1]]["end"] + 0.25 if hook_idx else 0
    acc = accent_of([words[i] for i in hook_idx]) if hook_idx else None
    hook_html = " ".join(f'<span class="acc">{esc(w)}</span>' if w == acc else esc(w) for w in hook.split())
    caps, anim = [], []
    gs = groups(words, len(hook_idx))
    for n, g in enumerate(gs):
        s = g[0]["start"]
        e = gs[n + 1][0]["start"] if n + 1 < len(gs) else min(total, g[-1]["end"] + 0.5)
        ac = accent_of(g)
        txt = " ".join(f'<span class="acc">{esc(w["text"])}</span>' if w["text"] == ac else esc(w["text"]) for w in g)
        caps.append(f'<div id="c{n}" class="cap clip" data-start="{s:.3f}" data-duration="{max(0.2, e - s):.3f}"><span class="box">{txt}</span></div>')
        anim.append(f'tl.fromTo("#c{n} .box",{{scale:.86,opacity:0}},{{scale:1,opacity:1,duration:.12}},{s:.3f});')
    # pattern interrupts (iart-ai short-form rules): a punch-in every ~2-4 s, uneven, snapped to group starts
    t_next, flip = 2.2, False
    for g in gs:
        s = g[0]["start"]
        if s >= t_next and s < total - 0.6:
            sc = 1.12 if not flip else 1.0
            anim.append(f'tl.to("#take",{{scale:{sc},duration:.08}},{s:.3f});')
            flip = not flip
            t_next = s + (2.0 if flip else 3.4)
    cta = ""
    if a.cta:
        cta = (f'<div id="cta" class="clip" data-start="{total:.3f}" data-duration="{outro:.3f}">'
               f'<div class="eng">{esc(a.engagement or "")}</div>'
               f'<div class="kw">Comment <b>{esc(a.cta)}</b></div><div class="line">{esc(a.cta_line or "")}</div></div>')
        anim.append(f'tl.fromTo("#cta",{{y:30,opacity:0}},{{y:0,opacity:1,duration:.3}},{total:.3f});')
    doc = f"""<!doctype html><html><head><meta charset="utf-8"><style>
*{{margin:0;box-sizing:border-box}}
#root{{position:relative;width:{W}px;height:{H}px;overflow:hidden;background:#0B0A1A;font-family:Inter,'Inter Display',system-ui,sans-serif}}
.clip{{position:absolute;inset:0}}
#take{{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;transform-origin:50% 42%}}
#hook{{top:280px;bottom:auto;left:120px;right:120px;text-align:center;padding:18px 20px;border-radius:18px;background:rgba(11,10,26,.55);font-weight:800;font-size:78px;line-height:1.08;color:#F5F2EA;text-shadow:0 4px 24px rgba(0,0,0,.65)}}
.cap{{inset:auto;left:120px;right:120px;top:1160px;text-align:center}}
.box{{display:inline-block;padding:10px 22px;border-radius:14px;background:rgba(11,10,26,.8);color:#F5F2EA;font-weight:800;font-size:64px;line-height:1.1}}
.acc{{color:#3FD0FF}}
#cta{{background:rgba(11,10,26,.86);display:flex;flex-direction:column;align-items:center;justify-content:center;gap:26px;color:#F5F2EA;text-align:center;padding:120px 120px 320px}}
.eng{{font-size:56px;font-weight:700}} .kw{{font-size:84px;font-weight:800}} .kw b{{color:#3FD0FF}} .line{{font-size:40px;opacity:.85}}
#mark{{left:50%;top:auto;bottom:150px;inset:auto;position:absolute;left:390px;bottom:140px;width:300px}}
</style></head><body>
<div id="root" data-composition-id="root" data-width="{W}" data-height="{H}" data-start="0" data-duration="{dur}">
<video id="take" class="clip" src="cut.mp4" data-start="0" data-duration="{total:.3f}" data-has-audio="true"></video>
<div id="hook" class="clip" data-start="0" data-duration="{hook_end:.3f}">{hook_html}</div>
{''.join(caps)}
{cta}
<img id="mark" class="clip" src="wordmark.png" alt="LUXT" data-start="{total:.3f}" data-duration="{outro:.3f}">
</div>
<script src="gsap.min.js"></script>
<script>const tl=gsap.timeline({{paused:true}});{''.join(anim)}window.__timelines=window.__timelines||{{}};window.__timelines["root"]=tl;</script>
</body></html>"""
    open(os.path.join(proj, "index.html"), "w").write(doc)
    return dur


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("take"); ap.add_argument("out")
    ap.add_argument("--words"); ap.add_argument("--model", default="small.en")
    ap.add_argument("--cta"); ap.add_argument("--cta-line"); ap.add_argument("--engagement")
    ap.add_argument("--keep-dir")
    a = ap.parse_args()
    wd = a.keep_dir or os.path.splitext(a.out)[0] + "_work"
    os.makedirs(wd, exist_ok=True)
    norm_mp4 = os.path.join(wd, "take_norm.mp4")
    sh(["ffmpeg", "-loglevel", "error", "-y", "-i", a.take, "-vf",
        f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps={FPS}",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "aac", "-ar", "48000", norm_mp4])
    if a.words and a.words.lower().endswith((".srt", ".vtt")):
        a.words = None  # imported cue files go through hyperframes transcribe import
    words = load_words(a.words) if a.words else transcribe(norm_mp4, wd, a.model)
    keep, drop, spans = plan(words)
    json.dump({"dropped": [{"text": words[i]["text"], "at": words[i]["start"], "why": why} for i, why in sorted(drop.items())],
               "spans": [[s[0], s[1]] for s in spans]}, open(os.path.join(wd, "cutplan.json"), "w"), indent=1)
    cutmp4 = os.path.join(wd, "cut.mp4")
    cut(norm_mp4, spans, cutmp4)
    cw, total = remap(words, spans)
    total = float(sh(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", cutmp4]).strip())
    proj = os.path.join(wd, "comp")
    dur = compose(proj, cutmp4, cw, total, a)
    sh(["npx", "--prefix", HERE, "hyperframes", "render", "-o", os.path.abspath(a.out)], cwd=proj)
    print(json.dumps({"out": a.out, "cut_seconds": round(total, 2), "final_seconds": dur, "dropped": len(drop), "cuts": len(spans) - 1}))


if __name__ == "__main__":
    main()
