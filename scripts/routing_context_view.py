"""Offline comparison view for a routing context batch."""
from html import escape
from itertools import groupby
import json

STYLE = """
*{box-sizing:border-box}body{margin:0;background:#f3f5f7;color:#142e42;font:15px/1.65 system-ui,"Microsoft YaHei",sans-serif}
main{max-width:1160px;margin:auto;padding:32px 20px}header{padding:30px;background:#10334a;color:#fff;border-radius:18px}
header small{color:#8ce4d1;letter-spacing:1px}h1,h2,p{margin:6px 0}h2{font-size:19px}nav{display:flex;flex-wrap:wrap;gap:8px;margin:16px 0}
a{color:#176756;text-decoration:none;padding:5px 10px;border:1px solid #bfd3d1;border-radius:7px;background:white}
section{margin:32px 0;scroll-margin:16px}article{border-radius:13px;background:white;border:1px solid #dbe3e6;padding:18px;min-width:0;display:flex;flex-direction:column}
.grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;margin-top:14px}
small{color:#607688}strong{display:block;margin:12px 0 6px;padding:9px 12px;border-radius:8px;background:#e1f5ed;color:#086855}
.warn{background:#fff1d6;color:#905509}summary{cursor:pointer;color:#236d87}pre{white-space:pre-wrap;overflow-wrap:anywhere;font-size:13px}
details{margin-top:auto}b{color:#b84825}footer{color:#5c6c79} @media(max-width:700px){.grid{grid-template-columns:1fr}main{padding:14px}header{padding:18px}h1{font-size:24px}}
"""


def card(row):
    inp=row['input']
    route=row['target']['routing']
    history='、'.join(' · '.join(t[k] for k in ('task_id','scope','application','business','status'))
                     for t in inp.get('history_candidates',[]))
    hit=inp.get('rag')
    expected=route['scene'] or ('域外' if route['decision']=='域外拒识' else None)
    info='未提供'
    if hit:
        info=escape(f"{hit['scene']} · {hit['text']}") + f"<br><small>相似度 {hit['similarity']:.4f}　与其他场景最高分相差 {hit['margin']:.4f}</small>"
        if expected and expected!=hit['scene']:
            info+=' <b>场景不一致</b>'
    label=' · '.join(filter(None,[route['decision'],route['scene'],route['task'],route['reason']]))
    color='warn' if route['decision']=='澄清' else ''
    return f"""<article id="{row['id']}"><small>{row['id']}　{escape(row['variant'])}</small>
    <p>历史任务　{escape(history or '未提供')}</p><p>语义检索　{info}</p>
    <strong class="{color}">{escape(label)}</strong><details><summary>查看完整输入与训练标签</summary>
    <pre>{escape(json.dumps(row,ensure_ascii=False,indent=2))}</pre></details></article>"""


def render(dest,rows):
    groups=[]
    nav=[]
    for n,(key,it) in enumerate(groupby(rows,key=lambda r:r['group_id']),1):
        cases=list(it)
        nav.append(f'<a href="#g{n}">{n:02}</a>')
        groups.append(f"""<section id="g{n}"><small>{n:02}　{escape(key)}</small>
        <h2>{escape(cases[0]['input']['text'])}</h2><div class="grid">{''.join(map(card,cases))}</div>
        <p><a href="#top">回到目录 ↑</a></p></section>""")
    html=f"""<!doctype html><html lang="zh-CN"><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1">
    <title>分级意图路由 · 历史与检索对照</title><style>{STYLE}</style><main id="top"><header>
    <small>分级意图路由　/　{escape(dest.name)}</small><h1>同一句请求，历史和检索如何影响路由？</h1>
    <p>{len(groups)} 条原始请求 · {len(rows)} 条训练样本 · {sum('history_candidates' in r['input'] for r in rows)} 条带模拟历史 · {sum('rag' in r['input'] for r in rows)} 条带真实检索</p>
    <p>绿色和黄色栏展示标准答案。历史任务可用于定位修改对象，检索样例仅供参考。相似度为语义库首条命中的余弦分数。</p>
    </header><nav>{''.join(nav)}</nav>{''.join(groups)}<footer>数据划分时，同一原始请求及其所有变体应留在同一集合。</footer></main></html>"""
    (dest/'查看样本.html').write_text(html,encoding='utf8')
