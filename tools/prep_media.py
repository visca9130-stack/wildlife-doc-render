"""prep_media.py <content_dir> <ep> <work_dir> <res(2160|1440|1080)>
episodes/<ep>/assets.json : {"user_agent": "...", "items": [{name, url, kind: film|music|sfx, license, author, source}]}
   url may be "gen:testsrc:<sec>" or "gen:tone:<sec>" for tests, or "dvids:<video id>" (official DVIDS API, best landscape mp4; needs DVIDS_API_KEY).
episodes/<ep>/cuts.json   : {clip: {src, ss, t}}  (films not used as a cut source become one whole clip)
episodes/<ep>/narration/  : sNN.mp3 + timing.json (from narrate.yml)
Builds public/<ep>/{clips,music,voice}/, public/<ep>/timeline.json, and a report folder (media.json, proofs, warnings).
REVIEW MODE (res <= 480): each film is fetched small, given a 12-frame proof sheet (6x2, frame k at k*dur/12) and its source deleted at once; no edl or timeline needed."""
import json, os, subprocess, sys, shutil
from concurrent.futures import ThreadPoolExecutor
C, EP, W, RES = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4])
H = RES; Wd = RES * 16 // 9
E = os.path.join(C, 'episodes', EP); P = os.path.join(C, 'public', EP)
REP = os.path.join(W, 'report'); SRC = os.path.join(W, 'src')
for d in [SRC, REP, REP + '/proofs', P + '/clips', P + '/music', P + '/voice']:
    os.makedirs(d, exist_ok=True)
def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode: raise RuntimeError(' '.join(cmd[:6]) + '\n' + r.stderr[-1500:])
    return r.stdout
def probe(f):
    j = json.loads(run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration:stream=codec_type,width,height', '-of', 'json', f]))
    v = [s for s in j['streams'] if s['codec_type'] == 'video']
    return {'dur': float(j['format']['duration']), 'w': v[0]['width'] if v else 0, 'h': v[0]['height'] if v else 0,
            'audio': any(s['codec_type'] == 'audio' for s in j['streams'])}
A = json.load(open(os.path.join(E, 'assets.json')))
items = A['items'] if isinstance(A, dict) else A
UA = (A.get('user_agent') if isinstance(A, dict) else None) or 'wildlife-doc-prep/1.0 (https://github.com/visca9130-stack/wildlife-doc-render)'
warn = []
def fetch(a):
    u = a['url']; ext = os.path.splitext(u.split('?')[0])[1][:6] or '.bin'
    if u.startswith('gen:'):
        _, kind, sec = u.split(':')
        if kind == 'testsrc':
            out = f'{SRC}/{a["name"]}.mp4'
            run(['ffmpeg', '-v', 'error', '-y', '-f', 'lavfi', '-i', f'testsrc2=size=1920x1080:rate=30:d={sec}', '-f', 'lavfi', '-i', f'sine=f=330:d={sec}',
                 '-c:v', 'libx264', '-preset', 'veryfast', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-shortest', out])
        else:
            out = f'{SRC}/{a["name"]}.mp3'
            run(['ffmpeg', '-v', 'error', '-y', '-f', 'lavfi', '-i', f'sine=f=220:d={sec}', '-f', 'lavfi', '-i', f'sine=f=330:d={sec}',
                 '-filter_complex', 'amix=inputs=2,volume=0.5', '-c:a', 'libmp3lame', out])
        return a['name'], out
    if u.startswith('dvids:'):
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import dvids
        u, info = dvids.best_file(u.split(':', 1)[1], 720 if RES <= 480 else None); ext = '.mp4'
        a['dvids'] = info
    out = f'{SRC}/{a["name"]}{ext}'
    for i in range(4):
        r = subprocess.run(['curl', '-sSL', '--fail', '--retry', '3', '-A', UA, '-o', out, u], capture_output=True, text=True)
        if r.returncode == 0: return a['name'], out
        subprocess.run(['sleep', str(5 * (i + 1))])
    raise RuntimeError(f'download failed: {a["name"]} {r.stderr[-300:]}')
if RES <= 480:
    def review(a):
        try:
            n, f = fetch(a); info = probe(f); out = f'{P}/clips/{n}.mp4'
            run(['ffmpeg', '-v', 'error', '-y', '-i', f, '-vf', VF0, '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '28', '-an', out])
            d = info['dur']
            run(['ffmpeg', '-v', 'error', '-y', '-i', out, '-vf', f"fps=12/{max(d, 1):.3f},scale=320:-2,tile=6x2", '-frames:v', '1', '-q:v', '4', f'{REP}/proofs/{n}.jpg'])
            os.remove(f)
            return n, {'dur': d, 'src_res': f'{info["w"]}x{info["h"]}', 'audio': info['audio'], 'dvids': a.get('dvids')}
        except Exception as e:
            warn.append(f'{a["name"]}: {str(e)[:300]}'); return a['name'], None
    VF0 = f'scale={Wd}:{H}:force_original_aspect_ratio=increase,crop={Wd}:{H},fps=30,setsar=1,format=yuv420p'
    with ThreadPoolExecutor(3) as ex:
        res = dict(ex.map(review, [a for a in items if a.get('kind', 'film') == 'film']))
    json.dump({'clips': {k: v for k, v in res.items() if v}, 'res': f'{Wd}x{H}', 'review': True}, open(f'{REP}/media.json', 'w'), indent=1)
    open(f'{REP}/warnings.txt', 'w').write(chr(10).join(warn) + chr(10))
    shutil.rmtree(SRC, ignore_errors=True)
    print(f'review: {sum(1 for v in res.values() if v)} of {len(res)} clips, {len(warn)} warnings'); sys.exit(0)
kind = {a['name']: a.get('kind', 'film') for a in items}
cp = os.path.join(E, 'cuts.json')
cuts = json.load(open(cp)) if os.path.exists(cp) else {}
used = {c['src'] for c in cuts.values()}
jobs = {k: (v['src'], v.get('ss', 0), v.get('t')) for k, v in cuts.items()}
for n, k in kind.items():
    if k == 'film' and n not in used:
        jobs[n] = (n, 0, None)
VF = f'scale={Wd}:{H}:force_original_aspect_ratio=increase,crop={Wd}:{H},fps=30,setsar=1,format=yuv420p'
def make_clip(name, s, ss, t, f, info):
    out = f'{P}/clips/{name}.mp4'
    cmd = ['ffmpeg', '-v', 'error', '-y', '-ss', str(ss)] + (['-t', str(t)] if t else []) + ['-i', f]
    if not info['audio']:
        cmd += ['-f', 'lavfi', '-i', 'anullsrc=r=48000:cl=stereo', '-shortest', '-map', '0:v', '-map', '1:a']
    else:
        cmd += ['-map', '0:v:0', '-map', '0:a:0']
    cmd += ['-vf', VF, '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '19', '-threads', '2',
            '-c:a', 'aac', '-b:a', '160k', '-ar', '48000', '-ac', '2', '-movflags', '+faststart', out]
    run(cmd)
    m = probe(out); m['source'] = s; m['src_res'] = f'{info["w"]}x{info["h"]}'
    if info['h'] and info['h'] < H * 0.66: warn.append(f'{name}: source is only {info["w"]}x{info["h"]} (upscaled to {Wd}x{H})')
    n = max(1, int(m['dur'] * 30 / 4))
    run(['ffmpeg', '-v', 'error', '-y', '-i', out, '-vf', f"select='not(mod(n\\,{n}))',scale=480:-2,tile=4x1", '-frames:v', '1', '-q:v', '4', f'{REP}/proofs/{name}.jpg'])
    return name, m
def do_source(a):
    # stream: fetch one source, cut every clip it feeds, delete it (keeps the runner disk small)
    n, f = fetch(a); info = probe(f)
    out = [make_clip(c, s, ss, t, f, info) for c, (s, ss, t) in sorted(jobs.items()) if s == n]
    os.remove(f); print(f'{n}: {len(out)} clips', flush=True)
    return out
films = [a for a in items if kind[a['name']] == 'film' and a['name'] in {s for s, _, _ in jobs.values()}]
with ThreadPoolExecutor(2) as ex:
    clips = dict(x for lst in ex.map(do_source, films) for x in lst)
src = dict(fetch(a) for a in items if kind[a['name']] in ('music', 'sfx'))
credits = {a['name']: a.get('dvids') for a in films if a.get('dvids')}
music = {}
for n, k in kind.items():
    if k in ('music', 'sfx'):
        out = f'{P}/music/{n}.mp3'
        run(['ffmpeg', '-v', 'error', '-y', '-i', src[n], '-vn', '-ar', '48000', '-ac', '2', '-c:a', 'libmp3lame', '-b:a', '192k', out])
        music[n] = probe(out)['dur']
nd = os.path.join(E, 'narration')
if os.path.isdir(nd):
    for f in os.listdir(nd):
        if f.endswith('.mp3') or f == 'timing.json': shutil.copy(os.path.join(nd, f), f'{P}/voice/{f}')
media = {'clips': clips, 'music': music, 'res': f'{Wd}x{H}', 'credits': credits}
json.dump(media, open(f'{REP}/media.json', 'w'), indent=1)
shutil.rmtree(SRC)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_timeline
t, w2 = build_timeline.build(EP, json.load(open(os.path.join(E, 'edl.json'))),
                             json.load(open(f'{P}/voice/timing.json')) if os.path.exists(f'{P}/voice/timing.json') else {'sections': []}, media)
json.dump(t, open(f'{P}/timeline.json', 'w'))
shutil.copy(f'{P}/timeline.json', f'{REP}/timeline.json')
open(f'{REP}/warnings.txt', 'w').write('\n'.join(warn + w2) + '\n')
print(f'{len(clips)} clips, {len(music)} music, {t["durationInFrames"]} frames ({t["durationInFrames"]/30/60:.1f} min), {len(warn + w2)} warnings')
