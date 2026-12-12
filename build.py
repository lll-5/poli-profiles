import datetime
import json
import os
import re

import config
import datasource as ds
import derive
import geocities as gc
import normalize as nz
import profile_edits

_cache = {'key': None, 'payload': None}

AVATAR_DIR = os.path.join(config.BASE_DIR, 'static', 'avatars')
CLIP_FILE = os.path.join(config.BASE_DIR, 'data', 'typical_clips.json')

_clip_cache = {'sig': None, 'data': {}}

CLIP_LIMIT = 10

def top_clips(clips, limit=CLIP_LIMIT):
    best = {}
    for c in clips:
        vid = c.get('video_id') or c.get('webpage_url') or c.get('opinion_id')
        cur = best.get(vid)
        if cur is None or (c.get('score') or 0) > (cur.get('score') or 0):
            best[vid] = c
    rows = sorted(best.values(), key=lambda c: -(c.get('score') or 0))
    return rows[:limit]

def load_clips():
    try:
        sig = '%d:%d' % (os.path.getsize(CLIP_FILE), int(os.path.getmtime(CLIP_FILE)))
    except OSError:
        return {}
    if _clip_cache['sig'] == sig:
        return _clip_cache['data']
    try:
        raw = json.load(open(CLIP_FILE, encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    data = {k: v for k, v in raw.items() if not k.startswith('_') and isinstance(v, list)}
    _clip_cache.update({'sig': sig, 'data': data})
    return data

def _avatar_url(slug):
    for ext in ('.jpg', '.png', '.webp', '.jpeg'):
        if os.path.exists(os.path.join(AVATAR_DIR, slug + ext)):
            return '/static/avatars/' + slug + ext
    return ''

def _geo_home(slug):
    return gc.home_of(slug)

def _dir_key(d=None):
    d = d or config.PROFILES_DIR
    try:
        files = sorted(os.listdir(d))
    except OSError:
        return 'missing'
    sig = []
    for f in files:
        if f.endswith(('.json', '.md')):
            st = os.path.join(d, f)
            sig.append('%s:%d:%d' % (f, os.path.getsize(st), int(os.path.getmtime(st))))
    try:
        avatars = sorted(os.listdir(AVATAR_DIR))
        sig.append('avatar:%d' % len(avatars))
    except OSError:
        pass
    try:
        sig.append('clips:%d:%d' % (os.path.getsize(CLIP_FILE), int(os.path.getmtime(CLIP_FILE))))
    except OSError:
        pass
    try:
        sig.append('edits:%s' % profile_edits.signature())
    except Exception:
        pass
    return '|'.join(sig)

def invalidate():
    _cache.update({'key': None, 'payload': None})
    _clip_cache.update({'sig': None, 'data': {}})

def cached_payload():
    key = _dir_key()
    if _cache['key'] == key and _cache['payload'] is not None:
        return _cache['payload']
    payload = build_payload()
    _cache.update({'key': key, 'payload': payload})
    return payload

def _current_title(raw):
    pos = (raw.get('position') or '').strip()
    if pos:
        return pos
    for it in (raw.get('fields', {}).get('occupation_experiences') or []):
        v = nz.value_of(it) or {}
        tr = str(v.get('time_range') or '')
        if re.search(r'present|current|incumbent', tr, re.I):
            t = str(v.get('position_title') or '').strip()
            if t:
                return t
    return ''

def _attrs(fields):
    spec = [
        ('SEX', 'gender'), ('BORN', 'birth_date'), ('NATIVE PLACE', 'native_place'),
        ('BIRTH PLACE', 'birth_place'), ('NATIONALITY', 'nationality'),
        ('ETHNICITY', 'ethnicity'), ('RELIGION', 'religion'),
    ]
    out = []
    for label, key in spec:
        node = fields.get(key)
        if node is None:
            continue
        txt = nz.scalar(node)
        if not txt:
            continue
        out.append({'label': label, 'key': key, 'value': txt, 'url': nz.clean_url(nz.url_of(node))})
    al = fields.get('aliases') or []
    names = []
    for it in al:
        t = nz.scalar(it)
        u = nz.clean_url(nz.url_of(it))
        if t:
            names.append({'value': t, 'url': u})
    if names:
        out.append({'label': 'ALIASES', 'key': 'aliases',
                    'value': ' / '.join(n['value'] for n in names),
                    'url': names[0]['url'], 'list': names})
    return out

def _awards_split(rows):
    award, work = [], []
    for r in rows:
        t = str(r.get('type') or '').lower()
        if re.search(r'work|publication|book|article|dissertation', t):
            work.append(r)
        else:
            award.append(r)
    return award, work

def _person(rec):
    raw, meta, slug = rec['raw'], rec['meta'], rec['slug']
    fields = raw.get('fields') or {}
    clips = top_clips(load_clips().get(slug) or [])

    name = nz.scalar(fields.get('name')) or raw.get('official_name') or slug
    aliases = fields.get('aliases') or []
    alt_names = [nz.scalar(x) for x in aliases]
    short = re.split(r'\s+', name.strip())[-1] if name else slug

    family_raw = nz.row_list(fields.get('social_relations'), ['relation', 'full_name', 'notes'])
    family = derive.dedupe_family(family_raw)
    kin = [f for f in family if derive.kin_rank(f['relation']) > 0]
    others = [f for f in family if derive.kin_rank(f['relation']) == 0]

    evals = nz.row_list(fields.get('public_evaluations'), ['time', 'evaluator', 'stance', 'evaluation'])
    events = nz.row_list(fields.get('major_events'), ['event_name', 'time_range', 'role_in_event', 'organization', 'notes'])
    occ = nz.row_list(fields.get('occupation_experiences'),
                      ['time_range', 'organization_name', 'position_title', 'organization_type', 'notes'])
    edu = nz.row_list(fields.get('education_experiences'),
                      ['time_range', 'organization_name', 'education_level', 'major_or_field', 'notes'])
    acts = nz.row_list(fields.get('recent_activities'), ['time', 'activity', 'location'])
    sched = nz.row_list(fields.get('public_schedules'), ['time', 'schedule', 'location'])
    awards_all = nz.row_list(fields.get('awards_works'), ['time', 'type', 'name', 'notes'])
    views = nz.row_list(fields.get('main_viewpoints'), ['topic', 'viewpoint', 'time'])

    tl = derive.timeline(acts, sched)
    for e in events:
        start = str(e.get('time_range') or '').split('-')[0]
        tl.append({'time': start, 'kind': 'event', 'text': e.get('event_name', ''),
                   'place': e.get('organization', ''), 'url': e.get('url')})
    tl.sort(key=lambda x: str(x['time']), reverse=True)

    ideo = nz.value_of(fields.get('ideology')) if fields.get('ideology') else None
    ideology = None
    if isinstance(ideo, dict):
        ideology = {
            'label': nz.as_text(ideo.get('label')),
            'desc': nz.as_text(ideo.get('description')),
            'evidence': [str(x) for x in (ideo.get('evidence') or [])][:5],
            'url': nz.clean_url(nz.url_of(fields.get('ideology'))),
        }

    identity = [nz.scalar(x) for x in (fields.get('identity_occupation') or [])]
    identity = [x for x in identity if x]

    docs = raw.get('document_count')
    if not isinstance(docs, int):
        docs = None
    urls = raw.get('source_url_count')
    if not isinstance(urls, int):
        urls = None
    cov_w, cov_wo = ds.coverage_of(raw)
    if cov_w is None:
        try:
            cov_w = int(meta.get('with_src'))
        except (TypeError, ValueError):
            cov_w = None
    if cov_wo is None:
        try:
            cov_wo = int(meta.get('without_src'))
        except (TypeError, ValueError):
            cov_wo = None
    src_total = ds.count_sources(raw)

    occ_g = derive.merge_tenure(derive.gantt_rows(occ, ['position_title'], org_keys=['organization_name']))
    edu_g = derive.merge_tenure(derive.gantt_rows(
        edu, ['organization_name'], org_keys=['major_or_field', 'education_level'],
        skip_values=('na', 'n/a', 'none', 'unknown', 'general', 'n.a.', '-')),
        norm=derive._norm_school, same_span=True)
    award_rows, work_rows = _awards_split(awards_all)
    orgs = derive.org_names(occ)

    kpi = {
        'rel': len(family), 'kin': len(kin), 'other': len(others),
        'evt': len(events), 'eval': len(evals), 'org': len(orgs),
        'occ': len(occ), 'edu': len(edu), 'award': len(awards_all),
        'view': len(views), 'act': len(acts) + len(sched),
    }

    return {
        'slug': slug,
        'name': name,
        'short': short,
        'avatar': _avatar_url(slug),
        'alt': alt_names,
        'title_zh': meta.get('title_zh', ''),
        'title_en': _current_title(raw),
        'identity': identity,
        'attrs': _attrs(fields),
        'ideology': ideology,
        'family': kin,
        'family_other': others,
        'stance': derive.stance_stats(evals),
        'evals': evals[:40],
        'events': events,
        'occ': occ_g,
        'edu': edu_g,
        'awards': award_rows,
        'works': work_rows,
        'views': views[:20],
        'timeline': tl[:40],
        'places': derive.place_stats(acts, sched),
        'geo_home': _geo_home(slug),
        'orgs': [{'name': n, 'n': c} for n, c in orgs[:12]],
        'kpi': kpi,
        'docs': docs,
        'urls': urls,
        'src_links': src_total,
        'cov': {'with': cov_w, 'without': cov_wo},
        'created': raw.get('profile_created_at') or '',
        'file': meta.get('file') or (slug + '.json'),
        'occ_axis': derive.gantt_axis(occ_g),
        'edu_axis': derive.gantt_axis(edu_g),
        'clips': clips,
    }

def build_payload():
    recs = ds.load_all()
    profile_edits.apply_all(recs)
    people = [_person(r) for r in recs]
    scores = derive.norm_scores([p['kpi'] for p in people])
    for p, s in zip(people, scores):
        p['score'] = s
    people.sort(key=lambda p: (-p['score'], p['name']))

    docs_total = sum((p['docs'] or 0) for p in people)
    fam_total = sum(len(p['family']) + len(p['family_other']) for p in people)
    return {
        'people': people,
        'stats': {
            'people': len(people),
            'family': fam_total,
            'docs': docs_total,
            'sources': sum((p['src_links'] or 0) for p in people),
        },
        'generated_at': datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'profiles_dir': config.PROFILES_DIR,
    }

if __name__ == '__main__':
    data = build_payload()
    print('people=%d docs=%d relations=%d' % (len(data['people']), data['stats']['docs'], data['stats']['family']))
    print(json.dumps(data['people'][0], ensure_ascii=False)[:600])
