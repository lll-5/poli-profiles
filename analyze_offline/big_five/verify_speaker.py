#!/usr/bin/env python3
"""为大五人格输入逐条记录做说话人核验，产出 sidecar 打标文件。

不修改原始 <slug>_clean_score.jsonl，只在 out 目录生成 _speaker_verify.json，
供 web_v1/big_five.py 聚合时过滤"片段说话人明显不是本人"的记录。

两级判据：
  片段级：把记录对到同视频里字幕包含该段发言的片段，取该片段截图做人脸比对。
          conf=high 且 speaker != slug -> keep=False
          conf=medium 且 speaker != slug -> keep=True + suspect=True
  视频级：整条视频已判定帧里，若 >=3 帧且 >=70% 指向别人、且 0 帧指向本人，
          则该视频在本 slug 名下的所有记录 keep=False（兜住截图脸太小判不出的情况）。

用法::

    /data/lwn/anaconda3/envs/poli_searcher/bin/python verify_speaker.py
"""
import collections
import datetime
import glob
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
BASE = os.path.dirname(os.path.dirname(HERE))
BF_DIR = os.path.join(BASE, 'analyse_offline', 'big_five', 'output', 'video')
SPEAKER_JSON = os.path.join(BASE, 'analyse_offline', 'video', 'out_speaker', 'utt_speaker_web.json')
CLIP_FILE = os.path.join(BASE, 'web_v1', 'data', 'typical_clips.json')
OUT_FILE = os.path.join(BF_DIR, '_speaker_verify.json')

ALIAS = {'donald_trump': 'trump', 'trump': 'trump'}

VOTE_MIN = 3
VOTE_SHARE = 0.7


def nz(s):
    s = (s or '').lower()
    s = re.sub(r"[^\w' ]+", ' ', s, flags=re.U)
    return re.sub(r'\s+', ' ', s).strip()


def key_of(rec):
    return '%s\x1f%s' % (rec.get('video_id') or '', rec.get('quote') or '')


def frame_of(clip):
    """返回 (video_id, basename) 或 None。"""
    fr = (clip or {}).get('frame') or ''
    parts = fr.split('frames/', 1)[-1].split('/')
    if len(parts) < 2:
        return None
    return parts[0], parts[1]


def load_clips(slug):
    p = os.path.join(BF_DIR, slug + '_clips.json')
    if os.path.exists(p):
        try:
            raw = json.load(open(p, encoding='utf-8'))
            clips = raw.get('clips') if isinstance(raw, dict) else raw
            if clips:
                return clips, 'clips.json'
        except (OSError, ValueError):
            pass
    try:
        raw = json.load(open(CLIP_FILE, encoding='utf-8'))
        return (raw.get(slug) or []), 'typical_clips'
    except (OSError, ValueError):
        return [], 'none'


def match_clip(cands, utterances):
    us = [u for u in (nz(x) for x in utterances) if len(u) >= 24]
    if not us:
        return None, 0
    best, best_hit = None, 0
    for c in cands:
        blob = nz(' '.join((L.get('text') or '') if isinstance(L, dict) else str(L)
                           for L in (c.get('lines') or [])))
        if not blob:
            continue
        hit = sum(1 for u in us if u[:60] in blob)
        if hit > best_hit:
            best, best_hit = c, hit
    return best, best_hit


def build_votes(slug, clips, sp):
    """统计每条视频的已判定帧指向谁。"""
    votes = collections.defaultdict(collections.Counter)
    seen = collections.defaultdict(set)
    for c in clips:
        fb = frame_of(c)
        if not fb:
            continue
        vid, base = fb
        if base in seen[vid]:
            continue
        seen[vid].add(base)
        r = (sp.get(vid) or {}).get(base)
        if not r or not r.get('speaker'):
            continue
        votes[vid][ALIAS.get(r['speaker'], r['speaker'])] += 1
    return votes


def video_verdict(slug, votes, vid):
    v = votes.get(vid)
    if not v:
        return None
    top, n = v.most_common(1)[0]
    total = sum(v.values())
    if top != slug and n >= VOTE_MIN and total and n / float(total) >= VOTE_SHARE and v.get(slug, 0) == 0:
        return top
    return None


def main():
    sp = json.load(open(SPEAKER_JSON, encoding='utf-8'))['items']
    out = {}
    rows = []
    for cp in sorted(glob.glob(BF_DIR + '/*_clean_score.jsonl')):
        slug = os.path.basename(cp)[:-len('_clean_score.jsonl')]
        clips, src = load_clips(slug)
        if not clips:
            continue
        byvid = collections.defaultdict(list)
        for c in clips:
            byvid[c.get('video_id')].append(c)
        votes = build_votes(slug, clips, sp)

        marks = {}
        stat = collections.Counter()
        for line in open(cp, encoding='utf-8'):
            line = line.strip()
            if not line:
                continue
            try:
                r = json.loads(line)
            except ValueError:
                continue
            stat['rec'] += 1
            k = key_of(r)
            vid = r.get('video_id')
            clip, hit = match_clip(byvid.get(vid) or [], r.get('utterances') or [])
            if clip is not None and hit >= 1:
                fb = frame_of(clip)
                if fb:
                    rec = (sp.get(fb[0]) or {}).get(fb[1])
                    if rec is not None:
                        _t1 = rec.get('top1')
                        _sim = rec.get('sim')
                        _t1n = ALIAS.get(_t1, _t1) if _t1 else None
                        if _t1n and _t1n != slug and isinstance(_sim, (int, float)) and _sim >= 0.35:
                            stat['drop'] += 1
                            marks[k] = {'speaker': _t1n, 'keep': False, 'sim': _sim,
                                        'conf': rec.get('conf'), 'face_w': rec.get('face_w'),
                                        'frame': clip.get('frame'), 'rule': 'top1'}
                            continue
                        speaker = rec.get('speaker')
                        conf = rec.get('conf')
                        if speaker:
                            sp_n = ALIAS.get(speaker, speaker)
                            if sp_n == slug:
                                stat['ok'] += 1
                                marks[k] = {'speaker': sp_n, 'keep': True, 'sim': rec.get('sim'),
                                            'conf': conf, 'frame': clip.get('frame')}
                                continue
                            if conf == 'high':
                                stat['drop'] += 1
                                marks[k] = {'speaker': sp_n, 'keep': False, 'sim': rec.get('sim'),
                                            'conf': conf, 'face_w': rec.get('face_w'),
                                            'frame': clip.get('frame')}
                                continue
                            stat['suspect'] += 1
                            marks[k] = {'speaker': sp_n, 'keep': True, 'suspect': True,
                                        'sim': rec.get('sim'), 'conf': conf,
                                        'frame': clip.get('frame')}
                            continue
                        # 有截图但判不出 -> 交给视频级
                        reason = rec.get('method')
                    else:
                        reason = 'nojudge'
                else:
                    reason = 'noframe'
            else:
                reason = 'nomatch'

            vv = video_verdict(slug, votes, vid)
            if vv:
                stat['drop_video'] += 1
                marks[k] = {'speaker': vv, 'keep': False, 'conf': 'video',
                            'video_votes': dict(votes.get(vid) or {}), 'reason': reason}
            else:
                stat['unknown'] += 1
                marks[k] = {'speaker': None, 'keep': True, 'reason': reason}
        out[slug] = marks
        rows.append((slug, src, stat))

    payload = {
        'generated_at': datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'source': SPEAKER_JSON,
        'rule': 'clip: top1-other&sim>=0.35 or conf=high&speaker!=slug -> drop; video: >=3 votes, >=70%, 0 for slug -> drop',
        'people': out,
    }
    with open(OUT_FILE, 'w', encoding='utf-8') as f:
        json.dump(payload, f, ensure_ascii=False)

    print('%-16s %-14s %5s %5s %6s %5s %5s %5s' % ('slug', 'src', 'rec', 'ok', 'drop', 'd_vid', 'susp', 'unk'))
    tot = collections.Counter()
    for slug, src, s in rows:
        print('%-16s %-14s %5d %5d %6d %5d %5d %5d' % (slug, src, s['rec'], s['ok'], s['drop'],
                                                       s['drop_video'], s['suspect'], s['unknown']))
        for k, v in s.items():
            tot[k] += v
    print('TOTAL', dict(tot))
    print('written', OUT_FILE)


if __name__ == '__main__':
    main()
