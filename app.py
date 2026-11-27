"""
人物数据来自 data/profiles/*.json
"""
import json

from flask import Flask, jsonify, render_template

import build
import config

app = Flask(__name__)
app.config['JSON_AS_ASCII'] = False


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
    return jsonify({'ok': True, 'profiles_dir': config.PROFILES_DIR})


if __name__ == '__main__':
    payload = build.cached_payload()
    print('loaded %d profiles from %s' % (len(payload['people']), config.PROFILES_DIR))
    print('open  http://127.0.0.1:%d   (or http://<server-ip>:%d)' % (config.PORT, config.PORT))
    app.run(host=config.HOST, port=config.PORT, debug=config.DEBUG, threaded=True)
