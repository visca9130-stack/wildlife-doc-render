"""narrate.py <episode_dir> <out_dir> <voice> <speed> <pause>
Reads script.md: one '## ' heading per section, paragraphs separated by blank lines.
[VISUAL: ...] notes, '>' quote lines and <!-- comments --> are skipped. Stops at a 'Fact sheet' or 'Sources' heading.
say.json (optional) maps written text to spoken text, e.g. {"1627 BC": "sixteen twenty-seven B.C."}.
Writes sNN.wav per section and timing.json with every paragraph's start/end (seconds, within its section)."""
import json, os, re, sys
import numpy as np, soundfile as sf
from kokoro import KPipeline

ep, out, voice, speed, pause = sys.argv[1], sys.argv[2], sys.argv[3], float(sys.argv[4]), float(sys.argv[5])
os.makedirs(out, exist_ok=True)
script = open(os.path.join(ep, 'script.md'), encoding='utf-8').read()
script = re.sub(r'<!--.*?-->', '', script, flags=re.S)
sp = os.path.join(ep, 'say.json')
say = json.load(open(sp, encoding='utf-8')) if os.path.exists(sp) else {}
sections = []
for block in re.split(r'^## ', script, flags=re.M)[1:]:
    head, _, body = block.partition('\n')
    if re.search(r'fact sheet|sources', head, re.I):
        break
    body = re.sub(r'\[VISUAL:[^\]]*\]', '', body, flags=re.S)
    paras = []
    for p in re.split(r'\n\s*\n', body):
        lines = [l for l in p.splitlines() if l.strip() and not l.lstrip().startswith('>')]
        t = re.sub(r'\s+', ' ', ' '.join(lines)).strip().replace('*', '')
        if t:
            paras.append(t)
    if paras:
        sections.append((head.strip(), paras))
SR = 24000
pipe = KPipeline(lang_code='b' if voice[0] == 'b' else 'a', repo_id='hexgrad/Kokoro-82M')
timing = {'voice': voice, 'speed': speed, 'pause': pause, 'sections': []}
for i, (head, paras) in enumerate(sections, 1):
    sid = f's{i:02d}'
    parts, plist, t = [], [], 0.0
    for p in paras:
        text = p
        for k, v in say.items():
            text = text.replace(k, v)
        chunks = []
        for r in pipe(text, voice=voice, speed=speed):
            a = r.audio if hasattr(r, 'audio') else r[2]
            if a is not None:
                chunks.append(a.numpy() if hasattr(a, 'numpy') else np.asarray(a))
        a = np.concatenate(chunks) if chunks else np.zeros(0, dtype=np.float32)
        plist.append({'start': round(t, 3), 'end': round(t + len(a) / SR, 3), 'text': p[:90]})
        t += len(a) / SR + pause
        parts += [a, np.zeros(int(pause * SR), dtype=np.float32)]
    sf.write(os.path.join(out, f'{sid}.wav'), np.concatenate(parts), SR)
    timing['sections'].append({'id': sid, 'title': head, 'file': f'{sid}.mp3', 'duration': round(t, 3), 'paragraphs': plist})
    print(sid, head[:40], f'{t:.1f}s', len(paras), 'paragraphs')
json.dump(timing, open(os.path.join(out, 'timing.json'), 'w'), indent=1)
