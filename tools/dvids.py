"""dvids.py: look up DVIDS clips through the official API (key in env DVIDS_API_KEY; never printed).
  python3 tools/dvids.py check <id> <out.mp4>  -> prints the available file sizes, downloads the best one, prints its probe.
  As a module: best_file(id) -> (url, info) for prep_media.py (asset url "dvids:<id>")."""
import json, os, subprocess, sys, urllib.request, urllib.parse, urllib.error
API = 'https://api.dvidshub.net/asset'
import re as _re
def _key():
    m = _re.search(r'key-[A-Za-z0-9]+', os.environ.get('DVIDS_API_KEY', ''))
    if not m: raise RuntimeError('DVIDS_API_KEY secret has no key-... value')
    return m.group(0)
def asset(vid):
    q = urllib.parse.urlencode({'id': f'video:{vid}', 'api_key': _key()})
    req = urllib.request.Request(f'{API}?{q}', headers={'Accept': 'application/json', 'User-Agent': 'wildlife-doc-prep/1.0'})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)['results']
    except urllib.error.HTTPError as e:
        k = _key()
        raise RuntimeError(f'DVIDS API {e.code}: ' + e.read().decode('utf-8', 'ignore')[:600].replace(k, '***') + f' | key length {len(k)}, starts with key-: {k.startswith("key-")}, key- found at: {k.find("key-")}, lines: {len(k.splitlines())}, line lengths: {[len(x) for x in k.splitlines()]}, kinds: {sorted(set("letter" if c.isalpha() else "digit" if c.isdigit() else repr(c) for c in k))}')
def _num(x):
    try: return float(str(x).lower().replace('kbps', '').strip() or 0)
    except ValueError: return 0
def best_file(vid, max_h=None):
    a = asset(vid)
    files = [f for f in (a.get('files') or []) if isinstance(f, dict) and str(f.get('src', f.get('url', ''))).split('?')[0].endswith('.mp4')]
    if not files: raise RuntimeError(f'dvids {vid}: no mp4 files listed')
    land = [f for f in files if _num(f.get('width')) >= _num(f.get('height'))]
    files = land or files
    top = max(files, key=lambda f: (_num(f.get('height')) * _num(f.get('width')), _num(f.get('size'))))
    if max_h:
        small = [f for f in files if _num(f.get('height')) <= max_h]
        files = small or files
    f = max(files, key=lambda f: (_num(f.get('height')) * _num(f.get('width')), _num(f.get('bitrate')), _num(f.get('size'))))
    return f.get('src') or f.get('url'), {'title': a.get('title'), 'credit': a.get('credit'), 'unit': a.get('unit_name'), 'virin': a.get('virin'),
        'url': a.get('url'), 'duration': a.get('duration'), 'w': f.get('width'), 'h': f.get('height'), 'bitrate': f.get('bitrate'), 'best_w': top.get('width'), 'best_h': top.get('height')}
if __name__ == '__main__' and sys.argv[1] == 'check':
    vid, out = sys.argv[2], sys.argv[3]
    a = asset(vid)
    fs = a.get('files') or []
    print('title:', a.get('title')); print('duration:', a.get('duration'), 's')
    print('file fields:', sorted(fs[0].keys()) if fs and isinstance(fs[0], dict) else type(fs))
    for f in fs if isinstance(fs, list) else []:
        print('  file:', {k: v for k, v in f.items() if k not in ('src', 'url')})
    url, info = best_file(vid)
    subprocess.run(['curl', '-sSL', '--fail', '-o', out, url], check=True)
    p = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration,size:stream=codec_name,width,height,bit_rate', '-of', 'json', out], capture_output=True, text=True)
    print('downloaded probe:', p.stdout)
