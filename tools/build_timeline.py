"""build_timeline.py <edl.json> <timing.json> <media.json> <ep> <out.json>  (also used as a module by prep_media.py)
edl.json:
{ "fps": 30, "xfade": 18, "grade": null, "music_levels": {"under": 0.09, "gap": 0.2},
  "sections": [
    { "id": "s01",                       # narration section id from timing.json (omit + give "dur_s" for a no-narration section)
      "card": {"kind": "title|chapter", "text": "...", "sub": "...", "over": false, "at_s": 1, "dur_s": 4.5},
      "music": "track-name", "lead_s": 1.5, "tail_s": 1.5,
      "shots": [ {"clip": "orca-01", "para": 0, "label": "Filmed by NOAA, 2019", "nat": 0.3, "rate": 1, "trim_s": 0, "push": 0.02},
                 {"clips": ["a", "b"], "para": 3} ] } ],
  "end": {"text": "...", "sub": "...", "dur_s": 8, "music": "track-name"} }
A card with over=false is shown on black BEFORE the section; over=true is laid over the film at at_s.
A shot with "para": k starts when paragraph k starts; shots without it are spread evenly between anchors."""
import json, sys

def build(ep, edl, timing, media):
    fps = edl.get('fps', 30); X = edl.get('xfade', 18)
    lv = {'under': 0.09, 'gap': 0.2, **edl.get('music_levels', {})}
    S = lambda s: int(round(s * fps))
    tm = {s['id']: s for s in timing.get('sections', [])}
    shots, cards, voice, music, warn = [], [], [], [], []
    uses = {}
    def add_shot(name, start, dur, s):
        m = media['clips'].get(name)
        if not m:
            warn.append(f'missing clip {name}'); return
        uses[name] = uses.get(name, 0) + 1
        rate = s.get('rate', 1.0); trim = s.get('trim_s', 0.0)
        need = (dur + X) / fps * rate; avail = m['dur'] - trim
        if avail < need:
            rate = round(max(0.5, avail / ((dur + X) / fps)) * 0.98, 3)
            if avail < (dur + X) / fps * 0.5: warn.append(f'{name}: clip too short for its slot ({avail:.1f}s for {(dur + X) / fps:.1f}s)')
            else: warn.append(f'{name}: slowed to {rate}x to fill its slot')
        sh = {'src': f'{ep}/clips/{name}.mp4', 'from': start, 'dur': dur, 'trim': S(trim), 'rate': rate, 'nat': s.get('nat', 0.3)}
        if s.get('label'): sh['label'] = s['label']
        if 'push' in s: sh['push'] = s['push']
        shots.append(sh)
    def place(lst, start, end, pstart):
        n = len(lst)
        if n == 0: warn.append(f'no shots for frames {start}-{end}'); return
        A = [None] * n; A[0] = start
        for i, s in enumerate(lst):
            if i and 'para' in s:
                if s['para'] in pstart: A[i] = pstart[s['para']]
                else: warn.append(f'para {s["para"]} not found')
        known = [(i, a) for i, a in enumerate(A) if a is not None] + [(n, end)]
        for (i0, a0), (i1, a1) in zip(known, known[1:]):
            for j in range(i0 + 1, i1): A[j] = a0 + (a1 - a0) * (j - i0) // (i1 - i0)
        for i, s in enumerate(lst):
            a, b = A[i], (A[i + 1] if i + 1 < n else end)
            if b - a < fps: warn.append(f'shot {s.get("clip") or s.get("clips")} only {b - a} frames')
            if b <= a: continue
            cl = s.get('clips') or [s['clip']]
            for j, c in enumerate(cl):
                x = a + (b - a) * j // len(cl); y = a + (b - a) * (j + 1) // len(cl)
                add_shot(c, x, y - x, s)
    def add_music(name, start, end, speech):
        if not name: return
        if name not in media['music']: warn.append(f'missing music {name}'); return
        dur = end - start
        merged = []
        for a, b in sorted(speech):
            if merged and a - merged[-1][1] < S(1.5): merged[-1][1] = max(merged[-1][1], b)
            else: merged.append([a, b])
        pts = [(0, 0.0), (S(1.0), lv['gap'])]
        for a, b in merged:
            a -= start; b -= start
            pts += [(a - S(0.6), lv['gap']), (a, lv['under']), (b, lv['under']), (b + S(0.6), lv['gap'])]
        pts += [(dur - S(1.5), lv['gap']), (dur, 0.0)]
        at, vol = [], []
        for f, v in sorted(pts):
            f = max(0, min(dur, f))
            if at and f <= at[-1]:
                vol[-1] = min(vol[-1], v); continue
            at.append(f); vol.append(v)
        music.append({'src': f'{ep}/music/{name}.mp3', 'from': start, 'dur': dur, 'at': at, 'vol': vol, 'loop': True})
    cur = 0
    for sec in edl['sections']:
        sstart = cur
        c = sec.get('card')
        if c and not c.get('over'):
            d = S(c.get('dur_s', 4.5))
            cards.append({'kind': c.get('kind', 'chapter'), 'from': cur, 'dur': d, 'text': c['text'], 'sub': c.get('sub'), 'over': False})
            cur += d
        t = tm.get(sec.get('id'))
        speech, pstart = [], {}
        if t:
            v0 = cur + S(sec.get('lead_s', 1.5))
            voice.append({'src': f'{ep}/voice/{t["file"]}', 'from': v0})
            for k, p in enumerate(t['paragraphs']):
                pstart[k] = v0 + S(p['start']); speech.append((v0 + S(p['start']), v0 + S(p['end'])))
            send = v0 + S(t['duration']) + S(sec.get('tail_s', 1.5))
        else:
            if sec.get('id'): warn.append(f'no narration for {sec["id"]}')
            send = cur + S(sec.get('dur_s', 6))
        if c and c.get('over'):
            cards.append({'kind': c.get('kind', 'title'), 'from': cur + S(c.get('at_s', 1)), 'dur': S(c.get('dur_s', 4.5)),
                          'text': c['text'], 'sub': c.get('sub'), 'over': True})
        place(sec.get('shots', []), cur, send, pstart)
        add_music(sec.get('music'), sstart, send, speech)
        cur = send
    e = edl.get('end')
    if e:
        d = S(e.get('dur_s', 8))
        cards.append({'kind': 'end', 'from': cur, 'dur': d, 'text': e['text'], 'sub': e.get('sub'), 'over': False})
        add_music(e.get('music'), cur, cur + d, [])
        cur += d
    for n, k in uses.items():
        if k > 2: warn.append(f'{n} used {k} times (max 2)')
    t = {'fps': fps, 'durationInFrames': cur, 'xfade': X, 'shots': shots, 'cards': cards, 'voice': voice, 'music': music}
    if edl.get('grade'): t['grade'] = edl['grade']
    return t, warn

if __name__ == '__main__':
    edl, timing, media = (json.load(open(f)) for f in sys.argv[1:4])
    t, w = build(sys.argv[4], edl, timing, media)
    json.dump(t, open(sys.argv[5], 'w'))
    print('\n'.join(w) or 'no warnings'); print(t['durationInFrames'], 'frames')
