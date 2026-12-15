# rawcut — LUXT raw-take editor (v0.1, 14 Dec 2026)

One phone take of Ty talking → a 1080×1920 review MP4: fillers and false starts cut, dead air trimmed (cuts snapped to word edges), hook text in the top third from frame 0, native-style captions with one cyan accent word, optional keyword card, wordmark outro. Rendered locally with HyperFrames (Apache 2.0). No HeyGen sign-in, no cloud render, telemetry off.

Setup: `npm i` (hyperframes, gsap), Node 22+, ffmpeg, Chrome. Speech-to-text runs locally (whisper.cpp) but its model downloads once from huggingface.co, which must be on the workspace allowlist.

    python3 rawcut.py take.mp4 out.mp4 --cta SYSTEM --cta-line "Free: the 5 automations every business needs" --engagement "Miss calls after 6? Yes or no?"
    python3 rawcut.py take.mp4 out.mp4 --words words.json   # skip ASR with your own word timings

Every decision is written to `<out>_work/cutplan.json` (what was dropped and why, kept spans).
