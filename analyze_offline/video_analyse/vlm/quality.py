import glob
import json
import os
import sys

import cv2

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FRAMES = os.path.join(BASE, "vlm", "frames")
MODEL = os.environ.get("YUENET_MODEL") or os.path.join(BASE, "vlm", "yunet.onnx")
DET_W = 640

DET = cv2.FaceDetectorYN.create(MODEL, "", (DET_W, 360), 0.6, 0.3, 5000)

def measure(path):
    im = cv2.imread(path)
    if im is None:
        return None
    h, w = im.shape[:2]
    gray = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY)
    lap = float(cv2.Laplacian(gray, cv2.CV_64F).var())

    scale = DET_W / float(w)
    small = cv2.resize(im, (DET_W, max(1, int(h * scale))))
    sh, sw = small.shape[:2]
    DET.setInputSize((sw, sh))
    n, faces = DET.detect(small)
    ratio = 0.0
    cnt = 0
    if faces is not None and len(faces):
        cnt = len(faces)
        best = max(faces, key=lambda f: float(f[2]) * float(f[3]))
        ratio = float(best[2]) * float(best[3]) / float(sw * sh)
    return {"w": int(w), "h": int(h), "lap": round(lap, 1),
            "face_ratio": round(ratio, 4), "faces": int(cnt)}

def main():
    only = set(sys.argv[1:])
    for d in sorted(glob.glob(os.path.join(FRAMES, "*"))):
        vid = os.path.basename(d)
        if only and vid not in only:
            continue
        if not os.path.isdir(d):
            continue
        out = {}
        for f in sorted(glob.glob(os.path.join(d, "*.jpg"))):
            oid = int(os.path.basename(f)[:2])
            r = measure(f)
            if r:
                out[oid] = r
        if not out:
            continue
        json.dump(out, open(os.path.join(d, "quality.json"), "w"), indent=1)
        print("%s  %d 帧" % (vid, len(out)))
        for oid, v in sorted(out.items()):
            print("   %02d lap=%7.1f  face=%.3f  n=%d" % (oid, v["lap"], v["face_ratio"], v["faces"]))

if __name__ == "__main__":
    main()
