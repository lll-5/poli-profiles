import argparse
import datetime
import json
import os
import sys

import cv2
import numpy as np
import requests
from sklearn.cluster import DBSCAN

HERE = os.path.dirname(os.path.abspath(__file__))
BASE = os.path.dirname(HERE)
CRAWL = os.path.join(BASE, "video_crawl", "output")
AVATAR_DIR = os.path.join(HERE, "static", "avatars")
CACHE_DIR = os.path.join(HERE, "data", "thumbs")
YUNET = "/data/lwn/workspace/models/yunet.onnx"
SFACE = "/data/lwn/workspace/models/sface.onnx"

DEFAULT_PROXY = "http://127.0.0.1:7893"
THUMB_ORDER = ("maxresdefault", "sddefault", "hqdefault")
MIN_THUMB_BYTES = 15000

W_SIM, W_FW, W_LAP, W_DATE, W_FRONTAL = 0.30, 0.18, 0.16, 0.12, 0.05
W_BRIGHT, W_COMPLETE = 0.10, 0.09

def log(*a):
    print(*a, flush=True)

def fetch_thumb(vid, cache, proxy):
    dst = os.path.join(cache, vid + ".jpg")
    if os.path.exists(dst) and os.path.getsize(dst) > MIN_THUMB_BYTES:
        return dst
    proxies = {"http": proxy, "https": proxy} if proxy else None
    for quality in THUMB_ORDER:
        url = "https://i.ytimg.com/vi/%s/%s.jpg" % (vid, quality)
        try:
            r = requests.get(url, proxies=proxies, timeout=25)
        except Exception:
            continue
        if r.status_code == 200 and len(r.content) > MIN_THUMB_BYTES:
            with open(dst, "wb") as fp:
                fp.write(r.content)
            return dst
    return None

def _iou(a, b):
    x1, y1 = max(a[0], b[0]), max(a[1], b[1])
    x2 = min(a[0] + a[2], b[0] + b[2])
    y2 = min(a[1] + a[3], b[1] + b[3])
    iw, ih = max(0.0, x2 - x1), max(0.0, y2 - y1)
    inter = iw * ih
    return inter / (a[2] * a[3] + b[2] * b[3] - inter + 1e-6)

class FaceEngine(object):
    def __init__(self, yunet=YUNET, sface=SFACE):
        self.det = cv2.FaceDetectorYN.create(yunet, "", (320, 320), 0.5, 0.3, 5000)
        self.rec = cv2.FaceRecognizerSF.create(sface, "")

    def detect(self, img):
        h, w = img.shape[:2]
        cands = []
        for sc in (1.0, 0.5, 1.5):
            rw, rh = int(w * sc), int(h * sc)
            if rw < 40 or rh < 40:
                continue
            im = cv2.resize(img, (rw, rh),
                            interpolation=cv2.INTER_AREA if sc < 1 else cv2.INTER_LINEAR)
            self.det.setInputSize((rw, rh))
            try:
                _, faces = self.det.detect(im)
            except Exception:
                continue
            if faces is None:
                continue
            for f in faces:
                g = f.copy().astype(np.float32)
                g[:14] /= sc
                g[0] = max(0.0, g[0])
                g[1] = max(0.0, g[1])
                g[2] = min(w - g[0], g[2])
                g[3] = min(h - g[1], g[3])
                if g[2] > 8 and g[3] > 8:
                    cands.append(g)
        if not cands:
            return []
        order = sorted(range(len(cands)), key=lambda i: cands[i][-1], reverse=True)
        keep, used = [], []
        for i in order:
            if all(_iou(cands[i][:4], cands[j][:4]) < 0.3 for j in used):
                used.append(i)
                keep.append(cands[i])
        return keep

    def embed(self, img, face):
        return self.rec.feature(self.rec.alignCrop(img, face))

    def sim(self, a, b):
        return float(self.rec.match(a, b, cv2.FaceRecognizerSF_FR_COSINE))

def frontal(face):
    le, re_, nose = face[4:6], face[6:8], face[8:10]
    bw = max(float(face[2]), 1e-3)
    eye = float(np.linalg.norm(le - re_) / bw)
    off = float(abs(nose[0] - (le[0] + re_[0]) / 2.0) / bw)
    return eye, off

PROFILES_DIR = os.environ.get(
    "PROFILES_DIR", os.path.join(HERE, "data", "profiles"))

def resolve_name(slug, out_name):
    if out_name:
        return out_name
    try:
        stems = [f[:-5] for f in sorted(os.listdir(PROFILES_DIR)) if f.endswith(".json")]
    except OSError:
        stems = []
    if slug in stems:
        return slug
    tail = slug.split("_")[-1].lower()
    for s in stems:
        if s.lower() == tail or slug.lower().endswith("_" + s.lower()):
            return s
    return slug

def crop_square(img, face, size=512, margin=1.7, lift=0.05):
    H, W = img.shape[:2]
    bx, by, bw, bh = [float(x) for x in face[:4]]
    cx, cy = int(bx + bw / 2), int(by + bh / 2)
    side = int(max(bw, bh) * margin)
    x1 = max(0, cx - side // 2)
    y1 = max(0, cy - side // 2 - int(bh * lift))
    crop = img[y1:min(H, y1 + side), x1:min(W, x1 + side)]
    if crop.size == 0:
        return None
    return cv2.resize(crop, (size, size), interpolation=cv2.INTER_LANCZOS4)

def intrusion(face, others, margin=1.7, lift=0.05, ratio=0.45, overlap=0.15):
    bx, by, bw, bh = [float(x) for x in face[:4]]
    cx, cy = bx + bw / 2.0, by + bh / 2.0
    side = max(bw, bh) * margin
    x1, y1 = cx - side / 2.0, cy - side / 2.0 - bh * lift
    x2, y2 = x1 + side, y1 + side
    for o in others:
        ox, oy, ow, oh = [float(x) for x in o[:4]]
        if ow < ratio * max(bw, bh):
            continue
        ix1, iy1 = max(x1, ox), max(y1, oy)
        ix2, iy2 = min(x2, ox + ow), min(y2, oy + oh)
        iw, ih = max(0.0, ix2 - ix1), max(0.0, iy2 - iy1)
        if iw * ih > overlap * ow * oh:
            return True
    return False

_ocr = None

def overlay_text(crop_bgr):
    global _ocr
    if _ocr is None:
        from rapidocr_onnxruntime import RapidOCR
        _ocr = RapidOCR()
    res, _ = _ocr(crop_bgr)
    if not res:
        return []
    out = []
    for box, txt, score in res:
        if score < 0.60:
            continue
        t = " ".join(txt.split())
        if len(t) >= 4:
            out.append((t, round(float(score), 2)))
    return out

def nrm(v, lo, hi):
    return max(0.0, min(1.0, (float(v) - lo) / (hi - lo + 1e-9)))

def daynum(s):
    y, m, d = [int(x) for x in s.split("-")]
    return datetime.date(y, m, d).toordinal()

def bright_norm(b):
    if b < 40:
        return 0.0
    if b < 90:
        return (b - 40) / 50.0
    if b <= 165:
        return 1.0
    return max(0.0, 1.0 - (b - 165) / 90.0)

def completeness(top_ratio, touch):
    t = nrm(top_ratio, 0.10, 0.30)
    return round(t * (1.0 - 0.5 * touch), 4)

def score_rows(rows):
    dates = [r["_day"] for r in rows if r["_day"]]
    dmin, dmax = (min(dates), max(dates)) if dates else (0, 1)
    for r in rows:
        dn = nrm(r["_day"] or dmin, dmin, dmax)
        fw_n = nrm(r["fw"], 100, 500)
        lap_n = nrm(r["lap"], 100, 1200)
        fr = nrm(r["eye"], 0.30, 0.55) * (1.0 - nrm(r["off"], 0.0, 0.25))
        r["date_n"] = round(dn, 3)
        r["bright_n"] = round(bright_norm(r.get("bright") or 0.0), 3)
        r["score"] = round(W_SIM * r["sim"] + W_FW * fw_n + W_LAP * lap_n
                           + W_DATE * dn + W_FRONTAL * fr
                           + W_BRIGHT * r["bright_n"]
                           + W_COMPLETE * (r.get("complete") or 0.0), 4)
    return rows

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--slug", default="donald_trump")
    ap.add_argument("--top", type=int, default=5, help="保留前 N 名候选")
    ap.add_argument("--proxy", default=os.environ.get("YT_PROXY", DEFAULT_PROXY))
    ap.add_argument("--no-write", action="store_true", help="只出报告，不覆盖头像")
    ap.add_argument("--min-fw", type=int, default=110, help="合格池最小脸宽")
    ap.add_argument("--min-sim", type=float, default=0.60, help="合格池最小相似度")
    ap.add_argument("--min-avatar-fw", type=int, default=0,
                    help="头像候选的脸宽下限，0 表示不设门槛（默认）；"
                         "设了之后脸小于该值的封面不进头像池")
    ap.add_argument("--cluster-eps", type=float, default=0.50,
                    help="聚类距离阈值（=1-余弦相似度），越小越严")
    ap.add_argument("--cluster-min", type=int, default=3,
                    help="成簇最少脸数；素材碎片化时可降到 2")
    ap.add_argument("--suspect-cov", type=float, default=0.60,
                    help="主簇覆盖视频比例低于此值且倍数也低时判存疑")
    ap.add_argument("--suspect-ratio", type=float, default=2.0,
                    help="主簇/次簇视频数倍数低于此值且覆盖也低时判存疑")
    ap.add_argument("--out-name", default="",
                    help="落盘用的文件名（不含扩展名）。"
                         "视频目录 slug 和页面人物 slug 常常不一致"
                         "（如 video_crawl 里是 donald_trump，页面引用的是 trump.jpg），"
                         "不指定时沿用 --slug")
    args = ap.parse_args()

    meta_path = os.path.join(CRAWL, args.slug, "videos.json")
    if not os.path.exists(meta_path):
        sys.exit("找不到 %s" % meta_path)
    vids = json.load(open(meta_path))
    cache = os.path.join(CACHE_DIR, args.slug)
    os.makedirs(cache, exist_ok=True)
    os.makedirs(AVATAR_DIR, exist_ok=True)

    engine = FaceEngine()
    log("视频数:", len(vids))

    MIN_FW, MIN_SCORE = 45.0, 0.70
    allf = []
    for i, v in enumerate(vids, 1):
        vid = v["video_id"]
        p = fetch_thumb(vid, cache, args.proxy)
        if not p:
            log("[%d/%d] %s 封面抓取失败" % (i, len(vids), vid))
            continue
        img = cv2.imread(p)
        if img is None:
            continue
        faces = engine.detect(img)
        if not [f for f in faces if f[2] >= MIN_FW]:
            big = cv2.resize(img, None, fx=1.5, fy=1.5, interpolation=cv2.INTER_LINEAR)
            for f in engine.detect(big):
                g = f.copy()
                g[:14] /= 1.5
                faces.append(g)
        keep = [f for f in faces if f[2] >= MIN_FW and f[-1] >= MIN_SCORE]
        if not keep:
            log("[%d/%d] %-12s 无合格人脸" % (i, len(vids), vid))
            continue
        for f in keep:
            allf.append({"vid": vid, "img": p, "face": f, "fw": float(f[2]),
                         "emb": engine.embed(img, f), "v": v})
        log("[%d/%d] %-12s 脸x%d 最大宽%3.0f"
            % (i, len(vids), vid, len(keep), max(float(f[2]) for f in keep)))

    if not allf:
        sys.exit("没有可用封面")

    X = np.vstack([a["emb"].reshape(1, -1) for a in allf]).astype(np.float32)
    Xn = X / (np.linalg.norm(X, axis=1, keepdims=True) + 1e-9)
    Dm = np.clip(1.0 - Xn @ Xn.T, 0, 2)
    lab = DBSCAN(eps=args.cluster_eps, min_samples=args.cluster_min,
                 metric="precomputed").fit_predict(Dm)

    groups = {}
    for i2, l2 in enumerate(lab):
        if l2 >= 0:
            groups.setdefault(int(l2), []).append(i2)
    if not groups:
        sys.exit("聚类为空：没有簇达到 --cluster-min=%d，可降到 2 再试" % args.cluster_min)

    def _vids_of(idx):
        return set(allf[i2]["vid"] for i2 in idx)

    ranked = sorted(groups.items(), key=lambda kv: len(_vids_of(kv[1])), reverse=True)
    main_idx = ranked[0][1]
    main_vids = _vids_of(main_idx)
    runner = len(_vids_of(ranked[1][1])) if len(ranked) > 1 else 0
    cov = len(main_vids) / float(max(len(vids), 1))
    ratio = (len(main_vids) / float(runner)) if runner else 99.0
    suspect = (cov < args.suspect_cov and ratio < args.suspect_ratio)
    log("\n聚类 %d 簇 | 主簇 视频%d/%d (%.0f%%) 次簇视频%d 倍数%.1f %s"
        % (len(groups), len(main_vids), len(vids), cov * 100, runner, ratio,
           "-> 存疑" if suspect else ""))

    by_vid = {}
    for i2 in main_idx:
        a = allf[i2]
        if a["vid"] not in by_vid or a["fw"] > by_vid[a["vid"]]["fw"]:
            by_vid[a["vid"]] = a

    vid_faces = {}
    for a in allf:
        vid_faces.setdefault(a["vid"], []).append(a["face"])

    items = []
    for vid, a in by_vid.items():
        v = a["v"]
        img = cv2.imread(a["img"])
        if img is None:
            continue
        best = a["face"]
        eye, off = frontal(best)
        grey = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        lap = float(cv2.Laplacian(grey, cv2.CV_64F).var())
        bx, by, bw, bh = [float(x) for x in best[:4]]
        gx0, gy0 = max(0, int(bx)), max(0, int(by))
        gx1, gy1 = min(grey.shape[1], int(bx + bw)), min(grey.shape[0], int(by + bh))
        patch = grey[gy0:gy1, gx0:gx1]
        bright = float(patch.mean()) if patch.size else float(grey.mean())
        H, W = img.shape[:2]
        eye_y = (float(best[5]) + float(best[7])) / 2.0
        top_ratio = (eye_y - by) / max(bh, 1.0)
        touch = 1.0 if (bx <= 1 or by <= 1 or bx + bw >= W - 1 or by + bh >= H - 1) else 0.0
        items.append({
            "vid": vid, "date": v.get("upload_date", ""),
            "_day": daynum(v["upload_date"]) if v.get("upload_date") else 0,
            "img": a["img"], "face": best, "emb": a["emb"],
            "fw": a["fw"], "lap": lap, "eye": eye, "off": off,
            "bright": bright, "complete": completeness(top_ratio, touch),
            "title": v.get("title", "")[:70], "channel": v.get("channel", ""),
            "_others": [f for f in vid_faces.get(vid, []) if f is not best],
        })

    if not items:
        sys.exit("主簇里没有可用的封面")

    ref = np.mean(np.vstack([allf[i2]["emb"].reshape(1, -1) for i2 in main_idx]),
                  axis=0).reshape(1, -1)
    for it in items:
        it["sim"] = round(engine.sim(ref, it["emb"]), 3)

    rows = score_rows([{
        "vid": it["vid"], "date": it["date"], "_day": it["_day"],
        "sim": it["sim"], "fw": it["fw"], "lap": it["lap"],
        "eye": it["eye"], "off": it["off"],
        "bright": it["bright"], "complete": it["complete"],
        "title": it["title"], "channel": it["channel"], "_it": it,
    } for it in items])

    pool = [r for r in rows if r["sim"] >= args.min_sim and r["fw"] >= args.min_fw]
    pool.sort(key=lambda r: r["score"], reverse=True)
    if not pool:
        sys.exit("合格池为空，试试放宽 --min-sim / --min-fw")

    log("\n=== 合格池 top %d ===" % min(12, len(pool)))
    for r in pool[:12]:
        log("  %-13s %-11s fw=%3.0f lap=%4.0f sim=%.2f 亮=%3.0f 整=%.2f score=%.3f" %
            (r["vid"], r["date"], r["fw"], r["lap"], r["sim"],
             r.get("bright") or 0, r.get("complete") or 0, r["score"]))

    best = pool[0]
    avatar_pool = ([r for r in pool if r["fw"] >= args.min_avatar_fw]
                   if args.min_avatar_fw > 0 else list(pool))
    log("\n头像候选池（%s）: %d 张"
        % ("脸宽>=%d" % args.min_avatar_fw if args.min_avatar_fw > 0 else "不设脸宽门槛",
           len(avatar_pool)))
    for r in avatar_pool:
        it = r["_it"]
        img = cv2.imread(it["img"])
        sq = crop_square(img, it["face"])
        r["_crop"] = sq
        r["texts"] = overlay_text(sq) if sq is not None else []
        r["crowd"] = intrusion(it["face"], it.get("_others") or [])
    clean = [r for r in avatar_pool if not r["texts"] and not r["crowd"]]
    solo = [r for r in avatar_pool if not r["crowd"]]
    use = clean or solo or avatar_pool
    avatar_pick = use[0]
    for r in avatar_pool[:8]:
        mark = ("文字:" + "/".join(t for t, _ in r["texts"])) if r["texts"] else "干净"
        if r.get("crowd"):
            mark += " 多主体"
        log("  %-13s %-11s fw=%3.0f lap=%4.0f sim=%.2f score=%.3f  %s" %
            (r["vid"], r["date"], r["fw"], r["lap"], r["sim"], r["score"], mark))
    log("=> 头像选定: %s (fw=%.0f sim=%.2f, 无叠加文字 %d/%d 可选)"
        % (avatar_pick["vid"], avatar_pick["fw"], avatar_pick["sim"], len(clean), len(avatar_pool)))
    name = resolve_name(args.slug, args.out_name)
    if name != args.slug:
        log("页面 slug 命中: %s -> 写入 %s.jpg" % (args.slug, name))
    out_avatar = os.path.join(AVATAR_DIR, name + ".jpg")
    cand_dir = os.path.join(AVATAR_DIR, name + "_candidates")
    os.makedirs(cand_dir, exist_ok=True)

    saved = []
    for rank, r in enumerate(pool[:args.top], 1):
        it = r["_it"]
        img = cv2.imread(it["img"])
        sq = crop_square(img, it["face"])
        if sq is None:
            continue
        dst = os.path.join(cand_dir, "%02d_%s_%s_s%.3f.jpg" % (rank, r["vid"], r["date"], r["score"]))
        cv2.imwrite(dst, sq)
        saved.append({"rank": rank, "file": dst, "vid": r["vid"], "date": r["date"],
                      "score": r["score"], "sim": r["sim"], "fw": int(r["fw"]),
                      "lap": int(r["lap"])})

    if suspect:
        args.no_write = True
        log("!! 存疑：主簇覆盖 %.0f%%、倍数 %.1f，保留原头像不覆盖" % (cov * 100, ratio))
    if not args.no_write:
        sq = avatar_pick.get("_crop")
        if sq is not None:
            cv2.imwrite(out_avatar, sq, [cv2.IMWRITE_JPEG_QUALITY, 92])
            log("\n头像已写入: %s  (来源 %s, fw=%.0f)"
                % (out_avatar, avatar_pick["vid"], avatar_pick["fw"]))

    report = {
        "slug": args.slug,
        "written_as": name,
        "generated_at": datetime.datetime.now().isoformat(timespec="seconds"),
        "picked": {k: v for k, v in avatar_pick.items() if not k.startswith("_")},
        "candidates": saved,
        "pool": [{k: v for k, v in r.items() if not k.startswith("_")} for r in pool],
        "all": [{k: v for k, v in r.items() if not k.startswith("_")} for r in rows],
        "cluster": {"covers": len(vids), "main_videos": len(main_vids),
                    "cov": round(cov, 3), "runner": runner,
                    "ratio": round(ratio, 2), "suspect": bool(suspect)},
        "weights": {"sim": W_SIM, "face_w": W_FW, "lap": W_LAP, "date": W_DATE, "frontal": W_FRONTAL},
    }
    rp = os.path.join(AVATAR_DIR, name + "_report.json")
    json.dump(report, open(rp, "w"), indent=1, ensure_ascii=False)
    log("报告:", rp)
    log("候选目录:", cand_dir, "共", len(saved), "张")

if __name__ == "__main__":
    main()
