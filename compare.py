"""Serial OpenAI-compatible, short-context comparisons. Never execute generated code."""
import argparse, datetime, json, pathlib, statistics, time, urllib.request
parser=argparse.ArgumentParser()
parser.add_argument('label')
parser.add_argument('--port',type=int,default=8096)
parser.add_argument('--only',default='')
parser.add_argument('--quality',action='store_true',help='compact complete responses for manual review')
args=parser.parse_args()
tasks=[
 ('warmup','請只回答 17 + 25 的結果。',16,'42'),
 ('math','一本書 240 元，先打八折，再用優惠券減 17 元。買一本，最後付幾元？只輸出數字。',32,'175'),
 ('logic','甲比乙高，丙比甲高，丁比乙矮。誰最高？請只輸出一個中文字。',20,'丙'),
 ('extract','從這段文字取出訂單號，僅回答單號。昨日取消 AL-2718，今天重新下單，新的單號是 BT-9142。請給新單號。',32,'BT-9142'),
 ('sort','Sort these integers in ascending order. Return only a JSON array. 7, -3, 17, 0, -3',48,[-3,-3,0,7,17]),
 ('python','What is printed by Python? Answer with just the number. print(sum(i*i for i in range(8) if i%2))',20,'84'),
 ('units','一輛車在 90 分鐘內移動了 108 公里，平均時速是幾公里？請只輸出數字。',20,'72'),
 ('zh','用繁體中文寫一個至少五百字的故事，主角是澎湖一位不願離開燈塔的守塔人。',160,None),
 ('en','Write a clear 400-word explanation for a ten-year-old of why the Moon has phases, with a demonstration using a ball and a lamp.',160,None),
 ('code','用 Python 實作一個有容量限制的 LRU 快取，包含完整類別、例子及測試。請用繁體中文解釋。',160,None),
]
if args.quality:
    tasks=[
        ('summary','請用繁體中文將通知改寫成一句簡訊，保留新舊日期、時間、地點，不要添加其他資訊。通知：原訂 4 月 8 日上午 10 點的講座，延至 4 月 10 日下午 2 點，地點仍為三樓 301 室。',112,None),
        ('explain','小明說「每次看到半月，都是地球的影子遮掉另一半月亮」。請用繁體中文兩句話解釋他錯在哪裡，並說明地球的影子什麼時候才會遮到月球。',144,None),
        ('function','Write only a short Python function named unique(xs) that removes duplicates from a list of integers, keeping the first appearance order. Include one assert showing the behavior on [3,1,3,2].',144,None),
    ]
base=f'http://127.0.0.1:{args.port}/v1'
with urllib.request.urlopen(base+'/models',timeout=10) as r:
    name=json.load(r)['data'][0]['id']
assert 'ernie' in name.lower()
path=pathlib.Path('experiments')/(args.label+'.jsonl')
with path.open('x',encoding='utf8') as f:
 for task,prompt,limit,expected in tasks:
    if args.only and task not in args.only.split(','):continue
    payload=dict(model=name,messages=[dict(role='user',content=prompt)],temperature=0,top_p=1,seed=123,reasoning_effort='none',max_tokens=limit,stream=False)
    t=time.perf_counter()
    req=urllib.request.Request(base+'/chat/completions',data=json.dumps(payload).encode(),headers={'Content-Type':'application/json'})
    with urllib.request.urlopen(req,timeout=2400) as r: res=json.load(r)
    wall=time.perf_counter()-t
    text=res['choices'][0]['message']['content'] or ''
    n=res['usage']['completion_tokens']
    met=res['timings']
    try: correct=None if expected is None else (json.loads(text) if type(expected)==list else text.strip())==expected
    except ValueError:correct=False
    rate=(n-1)*1000/met['predicted_ms'] if n>1 and met['predicted_ms'] else None
    row=dict(task=task,time=datetime.datetime.now().isoformat(),request=payload,text=text,expected=expected,correct=correct,n=n,timings=met,wall=wall,rate=rate,finish=res['choices'][0]['finish_reason'])
    print(json.dumps(row,ensure_ascii=False),file=f,flush=True)
    print(task,correct,n,round(rate or 0,2),met.get('draft_n_accepted'),met.get('draft_n'),text[:32],flush=True)
