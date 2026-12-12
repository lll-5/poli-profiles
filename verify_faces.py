import argparse
import copy
import json
import os
import shutil
import time

import cv2

WEB = os.path.dirname(os.path.abspath(__file__))
AVATAR = os.path.join(WEB, 'static/avatars')
YUNET = '/data/lwn/workspace/models/yunet.onnx'
SFACE = '/data/lwn/workspace/models/sface.onnx'

def build_engine():
    det = cv2.FaceDetectorYN.create(YUNET, "", (320, 320), 0.5, 0.3, 5000)
    rec = cv2.FaceRecognizerSF.create(SFACE, "")
    return det, rec

def faces_of(det, img):
    h, w = img.shape[:2]
    det.setInputSize((w, h))
    _, fs = det.detect(img)
    return [] if fs is None else list(fs)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--th', type=float, default=0.35, help='最大脸的余弦相似度下限')
    ap.add_argument('--dry', action='store_true', help='只统计，不写回')
    args = ap.parse_args()

    det, rec = build_engine()
    dst = os.path.join(WEB, 'data', 'typical_clips.json')
    tj = json.load(open(dst, encoding='utf-8'))

    if not args.dry:
        bak = dst + '.bak_face%d' % int(args.th * 100)
        if not os.path.exists(bak):
            shutil.copy2(dst, bak)

    report = {}
    for slug, arr in list(tj.items()):
        if not isinstance(arr, list) or not arr:
            continue
        av_path = os.path.join(AVATAR, slug + '.jpg')
        if not os.path.exists(av_path):
            report[slug] = {'cards': len(arr), 'kept': len(arr), 'dropped': 0, 'note': '无头像'}
            continue
        av = cv2.imread(av_path)
        afs = faces_of(det, av) if av is not None else []
        if not afs:
            report[slug] = {'cards': len(arr), 'kept': len(arr), 'dropped': 0, 'note': '头像无脸'}
            continue
        ref = rec.feature(rec.alignCrop(av, max(afs, key=lambda f: f[2])))

        keep = []
        for x in arr:
            p = os.path.join(WEB, 'static', x.get('frame') or '')
            img = cv2.imread(p) if os.path.exists(p) else None
            if img is None:
                x['face_sim'] = None
                continue
            fs = faces_of(det, img)
            if not fs:
                x['face_sim'] = None
                continue
            big = max(fs, key=lambda f: f[2])
            sim = float(rec.match(ref, rec.feature(rec.alignCrop(img, big)),
                                  cv2.FaceRecognizerSF_FR_COSINE))
            x['face_sim'] = round(sim, 3)
            if sim >= args.th:
                keep.append(x)
        report[slug] = {'cards': len(arr), 'kept': len(keep),
                        'dropped': len(arr) - len(keep)}
        tj[slug] = keep

    tot = sum(r['cards'] for r in report.values())
    kept = sum(r['kept'] for r in report.values())
    print('%-15s %6s %6s %6s' % ('slug', '原卡片', '保留', '挡掉'))
    for s, r in sorted(report.items(), key=lambda kv: -kv[1]['dropped']):
        print('%-15s %6d %6d %6d %s' % (s, r['cards'], r['kept'], r['dropped'],
                                        r.get('note', '')))
    print('合计 %d -> %d（挡掉 %d, %.0f%%）' % (tot, kept, tot - kept,
                                           100.0 * (tot - kept) / max(tot, 1)))

    if args.dry:
        print('\n--dry：未写回')
        return
    tj.setdefault('_meta', {})
    if isinstance(tj['_meta'], dict):
        tj['_meta']['face_verify'] = {
            'threshold': args.th,
            'at': time.strftime('%Y-%m-%d %H:%M:%S'),
            'cards_before': tot, 'cards_after': kept,
            'per_slug': report,
        }
    json.dump(tj, open(dst, 'w', encoding='utf-8'), ensure_ascii=False)
    print('\n已写回', dst)

if __name__ == '__main__':
    main()
