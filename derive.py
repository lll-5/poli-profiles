import re

import geocities as gc
import normalize as nz

KIN_RANK = {
    'father': 1, 'mother': 2, 'stepfather': 3, 'stepmother': 3,
    'spouse': 4, 'wife': 4, 'husband': 4, 'ex-spouse': 5, 'partner': 5,
    'unmarried partner': 6, 'child': 7, 'son': 8, 'daughter': 8,
    'stepson': 9, 'stepdaughter': 9, 'sibling': 10, 'brother': 11, 'sister': 11,
    'brother/rival': 11, 'grandfather': 12, 'grandmother': 12,
    'grandson': 13, 'granddaughter': 13, 'nephew': 14, 'niece': 14,
    'uncle': 14, 'aunt': 14,
}


def kin_rank(rel):
    k = re.sub(r'\s*\([^)]*\)', '', str(rel or '').lower()).strip()
    if k in KIN_RANK:
        return KIN_RANK[k]
    if 'grand' in k:
        return 12
    if re.search(r'nephew|niece|uncle|aunt|cousin|in-law', k):
        return 14
    return 0


def stance_of(s):
    t = str(s or '').strip().lower()
    if not t:
        return 'u'
    if re.search(r'pos|support|approv|favou?r|trust', t):
        return 'p'
    if re.search(r'neg|oppos|disapprov|critic|distrust', t):
        return 'n'
    if re.search(r'mix|partial|both', t):
        return 'm'
    if re.search(r'neutral|moderate|balanced', t):
        return 'm'
    return 'u'


def stance_stats(eval_rows):
    st = {'p': 0, 'n': 0, 'm': 0, 'u': 0}
    for r in eval_rows:
        st[stance_of(r.get('stance'))] += 1
    return st


CITY_SPLIT = re.compile(r'[，,]')


def place_stats(activity_rows, schedule_rows):
    bag = {}
    for rows, key in ((activity_rows, 'location'), (schedule_rows, 'location')):
        for r in rows:
            loc = str(r.get(key) or '').strip()
            if not loc:
                continue
            first = CITY_SPLIT.split(loc)[0].strip()
            if not first:
                continue
            item = bag.setdefault(first, {'name': first, 'n': 0, 'raw': loc, 'urls': [],
                                          'lng': None, 'lat': None, 'level': None})
            item['n'] += 1
            if item['lng'] is None:
                co = gc.geo_of(loc)
                if co:
                    item['lng'], item['lat'], item['level'] = co
            if r.get('url') and r['url'] not in item['urls']:
                item['urls'].append(r['url'])
    return sorted(bag.values(), key=lambda x: -x['n'])


def timeline(activity_rows, schedule_rows, limit=40):
    out = []
    for r in activity_rows:
        out.append({'time': r.get('time', ''), 'kind': 'activity',
                    'text': r.get('activity', ''), 'place': r.get('location', ''), 'url': r.get('url')})
    for r in schedule_rows:
        out.append({'time': r.get('time', ''), 'kind': 'schedule',
                    'text': r.get('schedule', ''), 'place': r.get('location', ''), 'url': r.get('url')})
    out.sort(key=lambda x: str(x['time']), reverse=True)
    return out[:limit]


def gantt_rows(rows, label_keys, note_keys=('notes',), org_keys=(), skip_values=()):
    skip = set(str(x).strip().lower() for x in skip_values)
    out = []
    for r in rows:
        span = nz.time_span(r.get('time_range'))
        title = ''
        for k in label_keys:
            if r.get(k):
                title = str(r[k])
                break
        parts = [p.strip() for p in re.split(r'[;；]', title) if p.strip()]
        label = parts[0] if parts else title
        subs = parts[1:]
        orgs = []
        for k in org_keys:
            org = str(r.get(k) or '').strip()
            if org and org.lower() not in skip and org not in orgs and org not in subs:
                orgs.append(org)
        subs = orgs + subs
        note = ''
        for k in note_keys:
            if r.get(k):
                note = r[k]
                break
        out.append({'label': label, 'sub': ' · '.join(subs), 'org': (subs[0] if subs else ''),
                    'range': str(r.get('time_range') or '').replace('.00', ''), 'note': note,
                    'span': span, 'url': r.get('url')})
    return out


def _norm_label(s):
    t = str(s or '').lower()
    t = re.sub(r'\(.*?\)', ' ', t)
    t = t.replace('government of the russian federation', 'russia')
    t = t.replace('government of russia', 'russia')
    t = t.replace('the russian federation', 'russia').replace('russian federation', 'russia')
    t = t.replace('republic of korea', 'south korea')
    t = re.sub(r'\b(?:the\s+)?(?:federal\s+)?republic\s+of\s+', '', t)
    t = re.sub(r'\b(?:the\s+)?(?:kingdom|state|commonwealth)\s+of\s+', '', t)
    t = re.sub(r'\bgovernment\s+of\s+(the\s+)?', '', t)
    for org, us in (('defence', 'defense'), ('labour', 'labor'), ('centre', 'center'),
                    ('programme', 'program'), ('organisation', 'organization'),
                    ('recognise', 'recognize'), ('favour', 'favor'), ('colour', 'color')):
        t = t.replace(org, us)
    t = re.sub(r'\s+of russia\b', ' russia', t)
    t = re.sub(r'[^a-z0-9\u4e00-\u9fff]+', ' ', t)
    return re.sub(r'\s+', ' ', t).strip()


def _norm_school(s):
    t = str(s or '').lower()
    t = re.sub(r'\(.*?\)', ' ', t)
    t = t.replace('&', ' and ')
    t = re.sub(r'\bst\.?\s+', 'saint ', t)
    t = re.sub(r'\buniv\.?\b', 'university', t)
    t = re.sub(r'[^a-z0-9\u4e00-\u9fff]+', ' ', t)
    return re.sub(r'\s+', ' ', t).strip()


def _same_post(a, b):
    if not a or not b:
        return False
    if a == b:
        return True
    short, long = (a, b) if len(a) <= len(b) else (b, a)
    return len(short) >= 12 and long.startswith(short) and (len(long) - len(short)) <= 30


def merge_tenure(rows, gap=0.5, norm=None, same_span=False):
    nf = norm or _norm_label
    keyed = {}
    order = []
    passthrough = []
    for r in rows:
        if not r.get('span'):
            passthrough.append(r)
            continue
        k = (nf(r.get('label')), nf(r.get('sub')))
        if k not in keyed:
            keyed[k] = []
            order.append(k)
        keyed[k].append(dict(r))

    groups = []
    for k in order:
        seg = sorted(keyed[k], key=lambda x: x['span'][0])
        merged = []
        for r in seg:
            if merged and r['span'][0] <= merged[-1]['span'][1] + gap:
                cur = merged[-1]
                cur['span'] = (min(cur['span'][0], r['span'][0]),
                               max(cur['span'][1], r['span'][1]))
                cur['range'] = _join_range(cur['range'], r['range'])
                if r.get('note') and r['note'] not in str(cur.get('note') or ''):
                    cur['note'] = ((cur.get('note') or '') + ' · ' + str(r['note'])).strip(' ·')
                cur['_n'] = cur.get('_n', 1) + 1
            else:
                merged.append(dict(r))
        groups.append({'key': k, 'label': nf(seg[0].get('label')),
                       'sub': k[1], 'rows': merged,
                       'span': (min(m['span'][0] for m in merged),
                                max(m['span'][1] for m in merged))})

    buckets = []
    no_org = []
    for g in groups:
        if not g['sub']:
            no_org.append(g)
            continue
        for b in buckets:
            same = False
            if g['sub'] == b['sub'] or (g['sub'] and b['sub'] and _same_post(b['sub'], g['sub'])):
                same = _same_post(b['label'], g['label']) or b['label'] == g['label']
            elif g['label'] == b['label']:
                ov = min(b['span'][1], g['span'][1]) - max(b['span'][0], g['span'][0])
                same = ov > 0.05
            if not same and same_span:
                same = (abs(b['span'][0] - g['span'][0]) < 0.1
                        and abs(b['span'][1] - g['span'][1]) < 0.1)
            if same:
                b['rows'].extend(g['rows'])
                b['span'] = (min(b['span'][0], g['span'][0]), max(b['span'][1], g['span'][1]))
                if len(g['label']) > len(b['label']):
                    b['label'] = g['label']
                if not b.get('sub') and g.get('sub'):
                    b['sub'] = g['sub']
                break
        else:
            buckets.append(g)

    for g in no_org:
        cands = [b for b in buckets if _same_post(b['label'], g['label'])]
        if len(cands) == 1:
            cands[0]['rows'].extend(g['rows'])
            if len(g['label']) > len(cands[0]['label']):
                cands[0]['label'] = g['label']
            continue
        subs = [c['sub'] for c in cands if c.get('sub')]
        if cands and subs and all(_same_post(subs[0], s) for s in subs):
            host = cands[0]
            for c in cands[1:]:
                host['rows'].extend(c['rows'])
                buckets.remove(c)
            host['rows'].extend(g['rows'])
            continue
        buckets.append(g)

    out = []
    for b in buckets:
        seg = sorted(b['rows'], key=lambda x: x['span'][0])
        merged = []
        for r in seg:
            if merged and r['span'][0] <= merged[-1]['span'][1] + gap:
                cur = merged[-1]
                cur['span'] = (min(cur['span'][0], r['span'][0]),
                               max(cur['span'][1], r['span'][1]))
                cur['range'] = _join_range(cur['range'], r['range'])
                cur['_n'] = cur.get('_n', 1) + 1
            else:
                merged.append(dict(r))
        merged.sort(key=lambda x: x['span'][0])
        for m in merged:
            m.pop('_n', None)
        out.extend(merged)

    out.extend(passthrough)
    out.sort(key=lambda x: (x['span'][0] if x.get('span') else 0))
    return out


def _join_range(a, b):
    a = str(a or '')
    b = str(b or '')
    if not a:
        return b
    if not b:
        return a
    ha, hb = re.split(r'[-–~]', a)[0].strip(), re.split(r'[-–~]', b)[0].strip()
    ta, tb = re.split(r'[-–~]', a)[-1].strip(), re.split(r'[-–~]', b)[-1].strip()
    head = min(x for x in (ha, hb) if x) if (ha or hb) else ''
    tail = max(x for x in (ta, tb) if x) if (ta or tb) else ''
    if not head or not tail:
        return a
    return '%s-%s' % (head, tail)


def gantt_axis(rows):
    spans = [r['span'] for r in rows if r['span']]
    if not spans:
        return None
    lo = min(s[0] for s in spans)
    hi = max(s[1] for s in spans)
    lo, hi = int(lo), int(hi + 0.999)
    return {'lo': lo, 'hi': hi}


def dedupe_family(family_rows):
    index = {}
    out = []
    for r in family_rows:
        name = re.sub(r'\s+', ' ', str(r.get('full_name') or r.get('name') or '')).strip()
        if not name:
            continue
        key = re.sub(r'\([^)]*\)', '', name).lower()
        key = re.sub(r'\s+', ' ', key).strip()
        if key in index:
            alt = index[key]
            rel = str(r.get('relation') or '')
            if rel and rel not in alt.setdefault('alt', []):
                if rel != alt['relation']:
                    alt['alt'].append(rel)
            continue
        item = {'name': name, 'relation': str(r.get('relation') or ''), 'notes': r.get('notes', ''),
                'url': r.get('url'), 'alt': []}
        index[key] = item
        out.append(item)
    return out


def score_of(kpi):
    keys = ['rel', 'evt', 'eval', 'org', 'occ', 'award']
    return {k: kpi[k] for k in keys}


def norm_scores(kpis):
    mx = {k: max((x[k] for x in kpis), default=0) or 1 for k in ['rel', 'evt', 'eval', 'org', 'occ', 'award']}
    out = []
    for kp in kpis:
        vals = [round(kp[k] / mx[k] * 100) for k in mx]
        out.append(round(sum(vals) / len(vals)))
    return out


ORG_STOP = re.compile(r'^(russian federation|people\'s republic of china|united states|china)$', re.I)


def org_names(occ_rows):
    names = {}
    for r in occ_rows:
        n = str(r.get('organization_name') or '').strip()
        if n and not ORG_STOP.match(n):
            names[n] = names.get(n, 0) + 1
    return sorted(names.items(), key=lambda x: -x[1])
