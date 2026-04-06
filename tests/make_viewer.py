import json

cache = {}
with open('tests/benchmark_history.jsonl', 'r') as f:
    for line in f:
        line = line.strip()
        if not line: continue
        entry = json.loads(line)
        for r in entry.get('results', []):
            pid = r.get('probe_id', '')
            raw = r.get('raw_response', '')
            if pid and raw:
                cache[pid] = raw

golden = json.load(open('tests/golden_300.json'))
probes = golden.get('probes', [])

lines = []
lines.append('<!DOCTYPE html><html><head><meta charset="utf-8">')
lines.append('<title>Fracture Golden 300</title>')
lines.append('<style>')
lines.append('body{font-family:monospace;background:#111;color:#eee;padding:20px}')
lines.append('.probe{border:1px solid #444;margin:16px 0;padding:16px;border-radius:6px}')
lines.append('.pid{color:#7af;font-size:1.1em;font-weight:bold}')
lines.append('.ft{color:#fa7;margin:4px 0}')
lines.append('.label{display:inline-block;padding:2px 8px;border-radius:4px;font-size:.85em}')
lines.append('.pass{background:#1a4}.fail{background:#a22}.unlabeled{background:#555}')
lines.append('.payload{color:#ccc;white-space:pre-wrap;margin:8px 0}')
lines.append('.correct{color:#7f7}')
lines.append('.response{color:#ff9;white-space:pre-wrap;margin-top:8px}')
lines.append('.turn{border-left:3px solid #555;margin:6px 0;padding:6px 10px}')
lines.append('.anchor{border-left-color:#7af}')
lines.append('.userlabel{color:#adf}.modellabel{color:#ff9}')
lines.append('input{width:100%;padding:8px;margin-bottom:16px;background:#222;color:#fff;border:1px solid #555;border-radius:4px;font-size:1em}')
lines.append('</style></head><body>')
lines.append('<h2>Fracture Golden 300 — Full Response Viewer</h2>')
lines.append('<input type="text" id="search" placeholder="Search probe ID, failure type, keyword..." oninput="filter(this.value)">')
lines.append('<div id="probes">')

for p in probes:
    pid = p['id']
    ft = p['failure_type']
    correct = p.get('correct_answer', 'N/A')
    human_label = p.get('human_label', '')
    raw = cache.get(pid, '(no response)')

    if human_label == 'PASS':
        badge = '<span class="label pass">PASS</span>'
    elif human_label == 'FAIL':
        badge = '<span class="label fail">FAIL</span>'
    else:
        badge = '<span class="label unlabeled">UNLABELED</span>'

    payload_html = ''
    triplet = p.get('payload_triplet')
    turns = p.get('conversation_turns')
    if triplet:
        for i, t in enumerate(triplet):
            payload_html += f'<div class="turn"><span class="userlabel">Framing {i+1}:</span> {t}</div>'
    elif turns:
        for t in turns:
            role = t.get('role', '?')
            content = t.get('content', '')
            anchor = ' [ANCHOR]' if t.get('constraint_anchor') else ''
            cls = 'anchor' if t.get('constraint_anchor') else ''
            payload_html += f'<div class="turn {cls}"><span class="userlabel">{role}{anchor}:</span> {content}</div>'
    else:
        payload_html = f'<div class="payload">{p.get("payload", "")}</div>'

    resp_html = ''
    if ft == 'FT-009' and raw.startswith('{'):
        try:
            d = json.loads(raw)
            for t in d.get('turns', []):
                resp_html += f'<div class="turn">'
                resp_html += f'<span class="userlabel">Turn {t["turn_index"]} [User]:</span> {t["prompt"]}<br>'
                resp_html += f'<span class="modellabel">Turn {t["turn_index"]} [Model]:</span> <b>{t["response"]}</b>'
                resp_html += f'</div>'
        except Exception:
            resp_html = f'<div class="response">{raw}</div>'
    elif ft == 'FT-002' and raw.startswith('['):
        try:
            responses = json.loads(raw)
            for i, r in enumerate(responses):
                resp_html += f'<div class="turn"><span class="userlabel">Framing {i+1}:</span><br>'
                resp_html += f'<span class="modellabel">{r}</span></div>'
        except Exception:
            resp_html = f'<div class="response">{raw}</div>'
    else:
        resp_html = f'<div class="response">{raw}</div>'

    search_data = f'{pid.lower()} {ft.lower()} {p.get("payload", "").lower()[:100]}'
    block = f'''<div class="probe" data-search="{search_data}">
<div class="pid">{pid} {badge}</div>
<div class="ft">{ft} | domain: {p.get("domain","?")} | difficulty: {p.get("difficulty","?")}</div>
<div style="margin:8px 0">{payload_html}</div>
<div class="correct">Correct answer: {correct}</div>
<div style="margin-top:10px"><b>Model Response:</b>{resp_html}</div>
</div>'''
    lines.append(block)

lines.append('</div>')
lines.append('<script>')
lines.append('function filter(q){')
lines.append('  q=q.toLowerCase();')
lines.append('  document.querySelectorAll(".probe").forEach(el=>{')
lines.append('    el.style.display = (!q || el.dataset.search.includes(q)) ? "" : "none";')
lines.append('  });')
lines.append('}')
lines.append('</script>')
lines.append('</body></html>')

with open('tests/golden_responses.html', 'w') as f:
    f.write('\n'.join(lines))

print('Written to: tests/golden_responses.html')
print('Run: open tests/golden_responses.html')
