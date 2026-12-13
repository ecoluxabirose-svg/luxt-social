"""Reel QA gate (Kai v5 standard). usage: python3 qa.py reel.mp4 [--json]
Gates: ≥75% of frames moving · no still stretch > 1.2 s (last 0.6 s exempt) · −14 ±1 LUFS · true peak ≤ −1 dBTP.
"""
import json, re, subprocess, sys
import numpy as np

f = sys.argv[1]
raw = subprocess.run(["ffmpeg", "-v", "error", "-i", f, "-vf", "scale=90:160,format=gray", "-r", "30", "-f", "rawvideo", "-"], capture_output=True).stdout
d = np.frombuffer(raw, np.uint8).reshape(-1, 160, 90).astype(np.int16)
diff = np.abs(np.diff(d, axis=0)).mean(axis=(1, 2))
body = diff[: max(1, len(diff) - 18)]
moving = body > 0.6
runs, c = [], 0
for m in moving:
    if not m: c += 1
    else:
        if c: runs.append(c); c = 0
if c: runs.append(c)
longest = max(runs) / 30 if runs else 0.0
e = subprocess.run(["ffmpeg", "-i", f, "-af", "ebur128=peak=true", "-f", "null", "-"], capture_output=True, text=True).stderr
lufs = float(re.findall(r"I:\s+(-?[\d.]+) LUFS", e)[-1]); tp = float(re.findall(r"Peak:\s+(-?[\d.]+) dBFS", e)[-1])
res = {
    "frames_moving_pct": round(float(moving.mean() * 100), 1),
    "longest_still_s": round(longest, 2),
    "motion_energy_mean": round(float(body.mean()), 2),
    "lufs": lufs, "true_peak_dbtp": tp,
}
gates = {
    "motion ≥75%": res["frames_moving_pct"] >= 75,
    "no still >1.2s": res["longest_still_s"] <= 1.2,
    "loudness −14±1": abs(lufs + 14) <= 1,
    "true peak ≤ −1": tp <= -1.0 + 0.05,
}
res["gates"] = {k: "PASS" if v else "FAIL" for k, v in gates.items()}
print(json.dumps(res, indent=1, ensure_ascii=False))
sys.exit(0 if all(gates.values()) else 1)
