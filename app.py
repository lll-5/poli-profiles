import json
import os
import re

from flask import Flask, jsonify, render_template, request

import build
import config
import datasource as ds
import profile_edits

app = Flask(__name__)
app.config['JSON_AS_ASCII'] = False

SLUG_RE = re.compile(r'^[A-Za-z0-9_\-]+$')

@app.after_request
def _no_cache(resp):
    resp.headers['Cache-Control'] = 'no-store, no-cache, must-revalidate, max-age=0'
    resp.headers['Pragma'] = 'no-cache'
    resp.headers['Expires'] = '0'
    return resp

@app.route('/')
def index():
    payload = build.cached_payload()
    return render_template('index.html', data=json.dumps(payload, ensure_ascii=False),
                           stats=payload['stats'], generated_at=payload['generated_at'],
                           profiles_dir=payload['profiles_dir'])

@app.route('/api/data')
def api_data():
    return jsonify(build.cached_payload())

@app.route('/api/person/<slug>')
def api_person(slug):
    payload = build.cached_payload()
    for p in payload['people']:
        if p['slug'] == slug:
            return jsonify(p)
    return jsonify({'error': 'not found'}), 404

@app.route('/health')
def health():
    return jsonify({'ok': True, 'profiles_dir': config.PROFILES_DIR,
                    'edits': profile_edits.stats()})

def _profile_path(slug):
    if not SLUG_RE.match(slug or ''):
        return None
    p = os.path.join(config.PROFILES_DIR, slug + '.json')
    return p if os.path.exists(p) else None

def _load_raw(slug):
    p = _profile_path(slug)
    if not p:
        return None
    try:
        return ds.load_profile(p)
    except Exception:
        return None

@app.route('/api/profile/<slug>/panel')
def api_profile_panel(slug):
    raw = _load_raw(slug)
    if raw is None:
        return jsonify({'ok': False, 'error': '未知人物'}), 404
    return jsonify({'ok': True, 'panel': profile_edits.panel(slug, raw)})

@app.route('/api/profile/<slug>/edit', methods=['POST'])
def api_profile_edit(slug):
    raw = _load_raw(slug)
    if raw is None:
        return jsonify({'ok': False, 'error': '未知人物'}), 404
    body = request.get_json(force=True, silent=True) or {}
    changes = body.get('changes')
    if not isinstance(changes, dict):
        return jsonify({'ok': False, 'error': 'changes 必须是 {路径: 新值}'}), 400
    fields = raw.get('fields') or {}
    changed = profile_edits.commit(slug, fields, changes)
    build.invalidate()
    return jsonify({'ok': True, 'changed': changed, 'count': len(changed)})

@app.route('/api/profile/<slug>/revert', methods=['POST'])
def api_profile_revert(slug):
    raw = _load_raw(slug)
    if raw is None:
        return jsonify({'ok': False, 'error': '未知人物'}), 404
    changed = profile_edits.revert_slug(slug, raw.get('fields') or {})
    build.invalidate()
    return jsonify({'ok': True, 'changed': changed, 'count': len(changed)})

@app.route('/api/profile/<slug>/undo', methods=['POST'])
def api_profile_undo(slug):
    raw = _load_raw(slug)
    if raw is None:
        return jsonify({'ok': False, 'error': '未知人物'}), 404
    changed = profile_edits.undo_last(slug, raw.get('fields') or {})
    build.invalidate()
    return jsonify({'ok': True, 'changed': changed, 'count': len(changed)})

@app.route('/api/profile/edits')
def api_profile_edits():
    slug = request.args.get('slug')
    limit = request.args.get('limit', type=int) or 300
    return jsonify({'ok': True, 'stats': profile_edits.stats(),
                    'rows': profile_edits.history(slug, limit)})

@app.route('/api/profile/<slug>/reload', methods=['POST'])
def api_profile_reload(slug):
    raw = _load_raw(slug)
    if raw is None:
        return jsonify({'ok': False, 'error': 'unknown'}), 404
    return jsonify({'ok': True, 'fields': raw.get('fields') or {}})

if __name__ == '__main__':
    payload = build.cached_payload()
    print('loaded %d profiles from %s' % (len(payload['people']), config.PROFILES_DIR))
    print('edits: %s' % json.dumps(profile_edits.stats(), ensure_ascii=False))
    print('open  http://127.0.0.1:%d   (or http://<server-ip>:%d)' % (config.PORT, config.PORT))
    app.run(host=config.HOST, port=config.PORT, debug=config.DEBUG, threaded=True)
