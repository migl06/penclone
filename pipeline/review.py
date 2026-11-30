"""Check the cut letters of a profile by eye: every letter that the alignment cut out of the sample sentences is shown in
its word, and a click marks a wrong cut (stub, piece of the next letter, wrong letter, missing part).

Usage:
    python3 review.py PROFILE [--limit 0.9] [--port 0] [--no-open]

Why: the alignment (align_v2.py) cuts letters out of sentences by shape cost and is not flawless. Cut errors (stubs, wrong
letters, overlaps) are what a person sees at once and what image measures do not see (docs/paper/realism.md §7.4).
Haines et al. (ACM TOG 2016; their output came close to chance in a side-by-side test) had every cut checked and corrected
by a person, in a tagging interface. This is that step. The check is a few minutes, because the label is
already known and only "is this exactly one clean <letter>?" has to be answered.

A small web server listens on this computer only (127.0.0.1, random secret in the link) while the page is open. The result is
saved as review.json in the profile folder, after every click. `penclone profile build NAME` then leaves the marked cuts
out of the glyph variants (build_glyphs_v2.py --review). Nothing leaves the computer.
"""
import argparse
import datetime
import json
import os
import secrets
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import profiles as PR  # noqa: E402
from build_glyphs_v2 import aligned_occurrences, line_baselines, load_review, normalise, occ_key, pages_from_pdf  # noqa: E402

CONTEXT = 3                    # neighbouring letters shown on each side
PX_PER_XH = 22                 # drawing size: x-height in pixels
TOP, BOT = 3.0, 1.3            # drawing window above / below the baseline, in x-heights
UNCERTAIN = 0.6                # alignment cost above which a cut is marked as uncertain (docs/paper/realism.md I6)
TARGET = 8                     # usable cuts wanted per character (Haines et al.: inexact matches only below 8 exact ones)
MAX_BODY = 2 * 1024 * 1024


def tile_svg(o, group, fits, xh_pt):
    """SVG of one cut letter (dark) between its neighbours in the word (grey), page units scaled to PX_PER_XH per x-height."""
    k = PX_PER_XH / xh_pt
    near = [g for g in group if abs(g['ci'] - o['ci']) <= CONTEXT]
    allp = np.concatenate([np.concatenate(g['strokes']) for g in near])
    pad = 0.5 * xh_pt
    x0, x1 = allp[:, 0].min() - pad, allp[:, 0].max() + pad
    m, b = fits[o['line']]
    base = m * float(np.concatenate(o['strokes'])[:, 0].mean()) + b
    y0, y1 = base - TOP * xh_pt, base + BOT * xh_pt
    w, h = (x1 - x0) * k, (y1 - y0) * k
    sw = 0.13 * PX_PER_XH
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w:.0f}" height="{h:.0f}" viewBox="0 0 {w:.1f} {h:.1f}">',
             f'<line x1="0" x2="{w:.1f}" y1="{(base - y0) * k:.1f}" y2="{(base - y0) * k:.1f}" class="bl"/>']
    for g in sorted(near, key=lambda g: g is o):          # the cut letter last, so it lies on top
        d = []
        for s in g['strokes']:
            pts = [f'{(x - x0) * k:.1f},{(y - y0) * k:.1f}' for x, y in s]
            if len(pts) == 1:
                pts.append(f'{(s[0][0] - x0) * k + 0.01:.2f},{(s[0][1] - y0) * k:.1f}')
            d.append('M' + 'L'.join(pts))
        parts.append(f'<path d="{" ".join(d)}" class="{"hit" if g is o else "ctx"}" stroke-width="{sw * (1.3 if g is o else 1):.2f}"/>')
    parts.append('</svg>')
    return ''.join(parts)


def collect(P, limit):
    """Cut letters of the profile's sample sheet v2 with their drawings. Returns the data the page shows."""
    src = PR.source_dir(P, PR.V2)
    man = json.load(open(os.path.join(src, 'sheet.json'), encoding='utf-8'))
    pages = pages_from_pdf(PR.written_file(P, PR.V2), max(ln['page'] for ln in man['lines']))
    tmpl = None
    if os.path.isfile(PR.glyphs_path(P)):
        tmpl = json.load(open(PR.glyphs_path(P), encoding='utf-8'))
    else:
        print('note: no sheet-v1 glyphs; only words whose strokes match the letters one by one are shown')
    print('aligning the sentences (about a minute) ...', flush=True)
    occ, stats, _ = aligned_occurrences(pages, man, tmpl, limit)
    _, sc, xh_pt = normalise(occ)
    fits = line_baselines(occ)
    by_word = {}
    for o in occ:
        by_word.setdefault(o['word'], []).append(o)
    tiles = []
    for o in occ:
        g = by_word[o['word']]
        word = man['lines'][o['word'][0]]['text'].split()[o['word'][1]]
        tiles.append({'k': occ_key(o), 'c': o['char'], 'w': word, 'i': o['ci'],
                      'cost': None if o.get('cost') is None else round(float(o['cost']), 2),
                      'svg': tile_svg(o, g, fits, xh_pt)})
    wanted = sorted({c for ln in man['lines'] for c in ln['text'] if not c.isspace()})
    found = {t['c'] for t in tiles}
    return {'tiles': tiles, 'missing': [c for c in wanted if c not in found], 'target': TARGET, 'uncertain': UNCERTAIN,
            'words': [stats['words_ok'], stats['words']], 'limit': limit, 'lines': len(man['lines'])}


def save_state(fn, data, body):
    """Write review.json atomically from what the page sends."""
    rej = sorted({k for k in body.get('rejected', []) if isinstance(k, str) and len(k) < 24})
    checked = sorted({c for c in body.get('checked', []) if isinstance(c, str) and len(c) == 1})
    out = {'format': 'penclone-review', 'version': 1, 'sheet': PR.V2, 'limit': data['limit'], 'lines': data['lines'],
           'date': datetime.datetime.now().isoformat(timespec='seconds'), 'rejected': rej, 'checked': checked}
    tmp = fn + '.tmp'
    json.dump(out, open(tmp, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    os.replace(tmp, fn)
    return out


PAGE = r'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>penclone: check the cut letters</title>
<style>
:root{color-scheme:light dark;--bg:#fafafa;--fg:#161616;--mut:#6b6b6b;--card:#fff;--line:#d8d8d8;--ctx:#b9b9b9;--bad:#c62828;--warn:#b26a00;--ok:#2e7d32}
@media (prefers-color-scheme:dark){:root{--bg:#161616;--fg:#eee;--mut:#9a9a9a;--card:#1f1f1f;--line:#3a3a3a;--ctx:#5a5a5a;--bad:#ef5350;--warn:#ffb74d;--ok:#81c784}}
body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.45 system-ui,sans-serif}
header{position:sticky;top:0;z-index:5;background:var(--bg);border-bottom:1px solid var(--line);padding:.6rem 1rem}
h1{font-size:1.05rem;margin:0 0 .2rem}
p{margin:.2rem 0;color:var(--mut)}
main{padding:1rem}
section{margin:0 0 1.4rem}
h2{font-size:1rem;margin:0 0 .4rem;display:flex;gap:.8rem;align-items:baseline;flex-wrap:wrap}
h2 .n{font-weight:400;color:var(--mut);font-size:.9rem}
h2 .low{color:var(--warn)}
.grid{display:flex;flex-wrap:wrap;gap:6px}
.tile{position:relative;background:var(--card);border:1px solid var(--line);border-radius:6px;padding:2px 2px 0;cursor:pointer;user-select:none}
.tile.unc{border-style:dashed;border-color:var(--warn)}
.tile.rej{border-color:var(--bad);opacity:.55}
.tile.rej::after{content:"\2715";position:absolute;inset:0;display:grid;place-items:center;font-size:2.2rem;color:var(--bad)}
.tile .m{display:block;font-size:.68rem;color:var(--mut);text-align:center;line-height:1.1;padding-bottom:2px}
svg path{fill:none;stroke-linecap:round;stroke-linejoin:round}
.hit{stroke:currentColor}.ctx{stroke:var(--ctx)}.bl{stroke:var(--line);stroke-width:1}
button{font:inherit;padding:.25rem .7rem;border:1px solid var(--line);border-radius:6px;background:var(--card);color:var(--fg);cursor:pointer}
button.on{border-color:var(--ok);color:var(--ok)}
#st{margin-left:.6rem;color:var(--mut)}
label{margin-left:.8rem}
</style></head><body>
<header><h1>Check the cut letters</h1>
<p>Each box shows one letter cut out of your sentences: the <b>dark</b> strokes should be exactly one clean letter, as named above the box. The grey strokes are its neighbours.
<b>Click a box if it is wrong</b> (extra piece, missing part, another letter, a stub). Dashed boxes were uncertain for the computer. Everything is saved at once.</p>
<p><span id="sum"></span><span id="st"></span>
<label><input type="checkbox" id="low"> only characters with fewer than <span id="tg"></span> usable cuts</label>
<label><input type="checkbox" id="open"> hide characters I marked as checked</label>
<button id="done" style="margin-left:.8rem">Done</button></p></header>
<main id="main">Loading ...</main>
<script>
const base=location.pathname;let D,rej=new Set(),chk=new Set(),timer;
const $=s=>document.querySelector(s);
function flush(){fetch(base+'save',{method:'POST',body:JSON.stringify({rejected:[...rej],checked:[...chk]})}).then(r=>r.ok?($('#st').textContent='saved'):($('#st').textContent='NOT saved')).catch(()=>$('#st').textContent='NOT saved');}
function save(){$('#st').textContent='...';clearTimeout(timer);timer=setTimeout(flush,300);}
function counts(c){const t=D.tiles.filter(x=>x.c===c);const r=t.filter(x=>rej.has(x.k)).length;return[t.length,r,t.length-r];}
function head(c,h2){const[n,r,u]=counts(c);h2.innerHTML='';const a=document.createElement('span');a.textContent=c;a.style.fontSize='1.4rem';h2.append(a);
 const s=document.createElement('span');s.className='n'+(u<D.target?' low':'');s.textContent=n+' cuts, '+r+' marked wrong, '+u+' usable'+(u<D.target?' (fewer than '+D.target+')':'');h2.append(s);
 const b=document.createElement('button');b.textContent=chk.has(c)?'checked':'mark as checked';b.className=chk.has(c)?'on':'';b.onclick=()=>{chk.has(c)?chk.delete(c):chk.add(c);save();render();};h2.append(b);}
function summary(){const all=D.tiles.length;$('#sum').textContent=all+' cuts from '+D.words[0]+' of '+D.words[1]+' words; '+rej.size+' marked wrong; '+chk.size+' characters checked.'+(D.missing.length?' Not found at all: '+D.missing.join(' ')+'.':'');}
function render(){const m=$('#main');m.innerHTML='';const low=$('#low').checked,hide=$('#open').checked;
 const cs=[...new Set(D.tiles.map(t=>t.c))].sort((a,b)=>a.localeCompare(b,'de'));
 for(const c of cs){if(hide&&chk.has(c))continue;if(low&&counts(c)[2]>=D.target)continue;
  const sec=document.createElement('section');const h=document.createElement('h2');head(c,h);sec.append(h);
  const g=document.createElement('div');g.className='grid';
  const ts=D.tiles.filter(t=>t.c===c).sort((a,b)=>(b.cost??0)-(a.cost??0));
  for(const t of ts){const d=document.createElement('div');d.className='tile'+(t.cost!=null&&t.cost>D.uncertain?' unc':'')+(rej.has(t.k)?' rej':'');
   d.innerHTML=t.svg+'<span class="m">'+t.w.replace(/[<&]/g,'')+(t.cost!=null?' · '+t.cost:'')+'</span>';
   d.onclick=()=>{rej.has(t.k)?rej.delete(t.k):rej.add(t.k);d.classList.toggle('rej');head(c,h);summary();save();};g.append(d);}
  sec.append(g);m.append(sec);}
 summary();}
fetch(base+'data.json').then(r=>r.json()).then(d=>{D=d.data;rej=new Set(d.state.rejected||[]);chk=new Set(d.state.checked||[]);$('#tg').textContent=D.target;
 $('#low').onchange=$('#open').onchange=render;render();});
$('#done').onclick=()=>{clearTimeout(timer);fetch(base+'save',{method:'POST',body:JSON.stringify({rejected:[...rej],checked:[...chk]})}).then(()=>fetch(base+'done',{method:'POST'})).then(()=>{document.body.innerHTML='<main><h1>Saved.</h1><p>You can close this tab. Next: <code>penclone profile build NAME</code></p></main>';});};
</script></body></html>'''


def serve(P, data, port, open_browser):
    fn = os.path.join(P['_dir'], 'review.json')
    token = secrets.token_hex(16)
    prev = load_review(fn)
    state = json.load(open(fn, encoding='utf-8')) if prev else {'rejected': [], 'checked': []}
    stop = threading.Event()

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def send(self, code, kind, body):
            b = body.encode('utf-8') if isinstance(body, str) else body
            self.send_response(code)
            self.send_header('content-type', kind)
            self.send_header('cache-control', 'no-store')
            self.send_header('x-content-type-options', 'nosniff')
            self.send_header('content-length', str(len(b)))
            self.end_headers()
            self.wfile.write(b)

        def route(self):
            p = self.path.split('?')[0]
            return p[len(token) + 2:] if p.startswith(f'/{token}/') else None

        def do_GET(self):
            r = self.route()
            if r == '':
                return self.send(200, 'text/html; charset=utf-8', PAGE)
            if r == 'data.json':
                return self.send(200, 'application/json', json.dumps({'data': data, 'state': state}, ensure_ascii=False))
            self.send(404, 'text/plain', 'not found')

        def do_POST(self):
            r = self.route()
            if r not in ('save', 'done'):
                return self.send(404, 'text/plain', 'not found')
            n = int(self.headers.get('content-length') or 0)
            if n > MAX_BODY:
                return self.send(413, 'text/plain', 'too large')
            if r == 'save':
                try:
                    state.update(save_state(fn, data, json.loads(self.rfile.read(n) or b'{}')))
                except ValueError:
                    return self.send(400, 'text/plain', 'bad request')
                return self.send(200, 'application/json', '{"ok":true}')
            self.send(200, 'application/json', '{"ok":true}')
            stop.set()

    srv = ThreadingHTTPServer(('127.0.0.1', port), H)
    url = f'http://127.0.0.1:{srv.server_address[1]}/{token}/'
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    print(f'Open this in your browser (only this computer can reach it):\n  {url}\nClick the wrong cuts, then press Done. Ctrl+C stops it.', flush=True)
    if open_browser:
        webbrowser.open(url)
    try:
        stop.wait()
    except KeyboardInterrupt:
        pass
    srv.shutdown()
    if os.path.isfile(fn):
        r = load_review(fn)
        print(f'{fn}: {len(r["rejected"])} cuts marked as wrong. Now: penclone profile build <name>')


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('profile')
    ap.add_argument('--limit', type=float, default=None, help='largest accepted shape cost (default: the one of an earlier review, else 0.9; '
                    'higher shows more words, with more wrong cuts to mark)')
    ap.add_argument('--port', type=int, default=0)
    ap.add_argument('--no-open', action='store_true', help='do not open the browser')
    a = ap.parse_args()
    P = PR.load(a.profile)
    prev = load_review(os.path.join(P['_dir'], 'review.json'))
    limit = a.limit if a.limit is not None else (prev['limit'] if prev and prev['limit'] else 0.9)
    if prev and prev['limit'] and abs(prev['limit'] - limit) > 1e-9:
        print(f'note: the earlier review used limit {prev["limit"]}; cuts are named by line, word and position, '
              'so marks stay valid for words that are found again')
    data = collect(P, limit)
    serve(P, data, a.port, not a.no_open)


if __name__ == '__main__':
    main()
