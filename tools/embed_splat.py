"""Wrap a Gaussian splat (.spz/.ply/.splat/.ksplat) into viewer/splat/scene.js so the demo auto-loads it,
even when index.html is opened straight from disk (no web server needed).

Usage:  python tools/embed_splat.py path/to/capture.spz
Optional alignment (same as the viewer sliders):
        python tools/embed_splat.py capture.spz --sx 0 --sy -1.5 --sz 0 --sr 90 --ss 1
"""
import sys, base64, json, os, argparse
ap = argparse.ArgumentParser()
ap.add_argument("file")
for k in ("sx", "sy", "sz", "sr", "ss"): ap.add_argument("--" + k, type=float)
ap.add_argument("--noflip", action="store_true")
a = ap.parse_args()
here = os.path.dirname(os.path.abspath(__file__))
out_dir = os.path.join(here, "..", "viewer", "splat"); os.makedirs(out_dir, exist_ok=True)
data = open(a.file, "rb").read()
xf = {k: getattr(a, k) for k in ("sx", "sy", "sz", "sr", "ss") if getattr(a, k) is not None}
if a.noflip: xf["sflip"] = False
payload = {"name": os.path.basename(a.file), "b64": base64.b64encode(data).decode(), "xf": xf}
open(os.path.join(out_dir, "scene.js"), "w").write("window.SPLAT_FILE=" + json.dumps(payload) + ";")
print(f"Wrote viewer/splat/scene.js ({len(data)/1e6:.1f} MB splat). Open viewer/index.html.")
