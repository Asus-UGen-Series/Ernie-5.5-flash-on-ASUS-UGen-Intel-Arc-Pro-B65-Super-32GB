"""Rebuild the charts and CSV from compare.py logs using only Python 3.11+."""
import argparse
import csv
import json
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TASKS = 'warmup math logic extract sort python units zh en code summary explain function zh en code'.split()
TIMED = (7, 8, 9, 13, 14, 15)


def read(folder, tag):
    rows = []
    for suffix in ('', '-quality', '-repeat'):
        path = folder / (tag + suffix + '.jsonl')
        rows += [json.loads(line) for line in path.read_text(encoding='utf8').splitlines()]
    if [r['task'] for r in rows] != TASKS:
        raise ValueError(f'{tag}: incomplete run or incorrect order')
    if any(r['timings']['draft_n'] or r['timings']['draft_n_accepted'] for r in rows):
        raise ValueError(f'{tag}: drafts detected')
    for r in rows:
        if r['request']['temperature'] != 0 or r['request']['seed'] != 123 or r['request']['reasoning_effort'] != 'none':
            raise ValueError(f'{tag}: sampling mismatch')
    return rows


def rate(row):
    return (row['n'] - 1) * 1000 / row['timings']['predicted_ms']


def metrics(rows):
    runs = [rows[i] for i in TIMED]
    if any(r['n'] < 2 or r['timings']['predicted_ms'] <= 0 for r in runs):
        raise ValueError('Missing decode steps')
    pooled = sum(r['n'] - 1 for r in runs) * 1000 / sum(r['timings']['predicted_ms'] for r in runs)
    return pooled, statistics.median(map(rate, runs))


def svg(height):
    return [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1060 {height}" width="1060" height="{height}" role="img">',
            '<title>ERNIE 5.5 Flash Preview · B65 Super decode throughput in tokens per second</title>',
            '<rect width="100%" height="100%" rx="16" fill="#f6f8fc"/>',
            '<g font-family="Segoe UI,Arial,sans-serif" fill="#162740">']


def label(s, x, y, value, size=18, weight=500, color='#162740', anchor='start'):
    s.append(f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" fill="{color}" text-anchor="{anchor}">{value}</text>')


def line(s, x1, y1, x2, y2, color='#dae2ed', w=1):
    s.append(f'<path d="M{x1} {y1}L{x2} {y2}" stroke="{color}" stroke-width="{w}"/>')


def save(path, content):
    path.write_text('\n'.join(content + ['</g>', '</svg>'])+'\n', encoding='utf8', newline='\n')


def charts(out, pair):
    colors = ['#536986', '#007869']
    s = svg(334)
    label(s, 40, 42, 'B65 SUPER    /    ERNIE 5.5 FLASH PREVIEW', 16, 700, '#50647d')
    label(s, 40, 87, 'Decode throughput', 34, 700)
    label(s, 1015, 42, '6 requests per build    ·    tok/s', 18, 500, '#50647d', 'end')
    values = [metrics(t)[0] for t in pair]
    limit = max(25, 5 * (int(max(values) / 5) + 1))
    label(s, 1015, 89, f'{(values[1]/values[0]-1):+.1%}', 38, 700, colors[1], 'end')
    for i in range(6):
        x = 150 + i*160
        line(s, x, 118, x, 275)
        label(s, x, 305, f'{i * limit/5:g}', 17, 500, '#50647d', 'middle')
    for i, (name, value) in enumerate(zip(('Stock', 'Fast'), values)):
        y = 134 + 74*i
        width = value / limit * 800
        label(s, 40, y+32, name, 23, 650)
        s.append(f'<rect x="150" y="{y}" width="{width:.2f}" height="48" rx="5" fill="{colors[i]}"/>')
        label(s, round(164+width), y+33, f'{value:.2f}', 25, 700, colors[i])
    save(out / 'throughput.svg', s)

    s = svg(502)
    label(s, 36, 49, 'Request-level comparison', 29, 700)
    label(s, 1021, 47, 'Decode speed    ·    tok/s', 18, 500, '#50647d', 'end')
    for x, name, color in [(803, 'Stock', colors[0]), (910, 'Fast', colors[1]), (1022, 'Change', '#50647d')]:
        label(s, x, 97, name, 18, 650, color, 'end')
    rates = [[rate(t[i]) for i in TIMED] for t in pair]
    import math
    low = 2*math.floor((min(map(min, rates))-0.2)/2)
    high = 2*math.ceil((max(map(max, rates))+0.2)/2)
    def scale(n):
        return round(216 + (n-low)/(high-low)*472, 2)
    for j in range(6):
        n = low + j*(high-low)/5
        x = scale(n)
        line(s,x,112,x,461)
        label(s,x,97,f'{n:g}',16,500,'#50647d','middle')
    line(s,35,112,1025,112)
    line(s,35,287,1025,287)
    for i,(a,b) in enumerate(zip(*rates)):
        y = 144 + i*58
        label(s, 36, y+6, f'0{i//3+1}', 16, 600, '#60738b')
        label(s, 79, y+7, ('Story','Science','Python')[i%3], 20, 600)
        line(s,scale(a),y,scale(b),y,'#94b8c4',5)
        s.append(f'<circle cx="{scale(a)}" cy="{y}" r="8" stroke="{colors[0]}" stroke-width="4" fill="#fff"/>')
        s.append(f'<rect x="{scale(b)-7}" y="{y-7}" width="14" height="14" rx="2" fill="{colors[1]}"/>')
        for x,val,c in [(803,f'{a:.2f}',colors[0]), (910,f'{b:.2f}',colors[1]),(1022,f'{b/a-1:+.1%}', '#162740')]:
            label(s, x, y+7, val, 20, 650, c, 'end')
    save(out / 'requests.svg', s)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--reference-dir', type=Path, help='Archived Stock log directory')
    p.add_argument('--input', type=Path, default=ROOT/'data')
    p.add_argument('--stock', default='b65-r2-stock')
    p.add_argument('--fast', default='b65-r2-fast')
    p.add_argument('--out', type=Path, default=ROOT/'assets')
    args = p.parse_args()
    tags = (args.stock, args.fast)
    pair = [read(args.reference_dir or args.input, args.stock), read(args.input, args.fast)]
    if any(a['request']!=b['request'] for a,b in zip(*pair)):
        raise ValueError('Requests differ between arms')
    args.out.mkdir(exist_ok=True, parents=True)
    with (args.out/'speed.csv').open('w', newline='', encoding='utf8') as f:
        w = csv.writer(f)
        w.writerow(['build','round','task','tokens','finish','predicted_ms','tok_s'])
        for tag, rows in zip(tags,pair):
            for k,i in enumerate(TIMED):
                r=rows[i]
                w.writerow([tag,1+k//3,r['task'],r['n'],r['finish'],r['timings']['predicted_ms'],round(rate(r),6)])
            pooled,median = metrics(rows)
            print(f'{tag}: pooled {pooled:.3f}, median {median:.3f} tok/s, short {sum(r["correct"] is True for r in rows[1:7])}/6')
            if any(rows[i]['n']!=160 for i in TIMED):
                print('Warning: not all responses reached 160 tokens. Inspect speed.csv.')
    different=[f'{i+1}/{a["task"]}' for i,(a,b) in enumerate(zip(*pair)) if a['text']!=b['text']]
    print(f'Pooled change {metrics(pair[1])[0]/metrics(pair[0])[0]-1:+.2%}, identical {16-len(different)}/16, differences {different}')
    charts(args.out, pair)


if __name__=='__main__':
    main()
