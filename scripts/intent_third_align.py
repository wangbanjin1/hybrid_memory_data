from intent_third import *
import time
parents=dict(enumerate(dict.fromkeys(r['group'] for r in factors.values()),1))
directory=book
for i,g in parents.items():directory=directory.replace('\n'+g+'：',f'\nP{i} '+g+'：')
align_prompt="""你是语义审核员。输入每个请求为[原文,特征候选列表]，每个候选为[表达手法,原文摘录]，可能同义重叠或误标。只分析原文。逐项核对具体表达手法本身，不能以业务主题或大致意图代替。严格返回JSON对象，键为请求序号，值为空格分隔的字符串，按候选顺序每项恰好一个代码，不丢位置。示意：{"1":"26 P32 133 D U"}。
数字=完整匹配下方细粒度因子；P加父类号=只能归入该父类，缺少精确子类；X=确有表达特征但父类也不适合；U=缺上下文、业务或对照证据无法判断；D=与此前特征同义重复，或候选明显误读原文、并非表达特征。不能强制贴标签。仅询问信息与列出备选项让对方判断是不同特征，后者不能被泛化为查询。推荐和查信息不是实际办理。寒暄后有请求不算单独问候。文为文本，上为上下文，业为业务，对为对照。""" +directory
def normalize(v):
    if isinstance(v,list) and len(v)%2==0 and all(isinstance(e,str) for e in v):return list(zip(v[::2],v[1::2]))
    return v if isinstance(v,list) else []
def prepare(j,p):
    src=out/f'discover_{j:04d}.json'
    if (out/f'redo_{j:04d}.json').exists():src=out/f'redo_{j:04d}.json'
    for _ in range(400):
        if src.exists() and src.stat().st_size:break
        time.sleep(1)
    b=json.loads(src.read_bytes())
    assert b['ids']==[r['id'] for r in p]
    all_items={}
    for i,r in enumerate(p,1):
        k=r['id'];x=prior[k]
        raw=b['data'].get(str(i))
        items=[]
        def add(label,quote,source):
            if isinstance(label,str) and isinstance(quote,str) and label.strip() and quote.strip() and quote in x['text']:
                items.append([label,quote,source])
        for pair in normalize(raw):
            if isinstance(pair,(list,tuple)) and len(pair)==2:add(*pair,'本轮独立提取')
        if x['ok']:add(x['op'],x['quote'],'上轮开集')
        for n,e in x['kept'].items():add(history[n]['label'],e,'上轮闭集')
        all_items[k]=items
    return all_items
def submit(j,p,items,name='align',extra=''):
    data={str(i):[prior[r['id']]['text'],[a[:2] for a in items[r['id']]]] for i,r in enumerate(p,1)}
    call(name,j,p,models['closed'],align_prompt+extra,data)
def run(pair):
    j,p=pair
    submit(j,p,prepare(j,p))
if __name__=='__main__':
    with ThreadPoolExecutor(4) as pool:list(pool.map(run,list(chunks())[:int(sys.argv[1])]))
