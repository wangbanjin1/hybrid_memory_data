"""Fixed, nested intent-expression cohorts. No model calls during sample preparation."""
from pathlib import Path
import hashlib
import json
import re
import zipfile

BASE = Path('D:/coding/external_benchmarks')
OUT = Path(__file__).resolve().parents[1]/'docs'/'意图表达实验'/'20261215_194205'
DATA = BASE/'intent_corpora'
QUOTA = {'MobileCS':20,'CSDS':30,'BQ':20,'CrossWOZ':10,'RiSAWOZ':10,'ClarifyBench':5,'IndirectRequests':5}
STEPS = (100,500,3000)

def digest(s):
    return hashlib.sha256(s.encode()).hexdigest()

def mobile():
    # The dev file contains previous user turn + current turn. Check continuity before grouping.
    seq = []
    prev = ''
    for i,line in enumerate((DATA/'S2KG/response_gen/data/dev.json').read_bytes().splitlines(),1):
        old,cur = [t.strip() for t in json.loads(line)['dialogue'].split('用户0:')[1].split('用户:')]
        if not old:
            seq.append((i,[]))
        elif old != prev:
            raise ValueError('MobileCS adjacency changed')
        seq[-1][1].append(re.sub(r'\s+','',cur))
        prev=cur
    for i,turns in seq:
        # Combine leading greeting/fragments through the first substantive request.
        for j,txt in enumerate(turns[:4]):
            if len(txt)>=10 and re.search('查|咨询|问|想|麻烦|什么|帮|为啥|多少|开通|取消|不是|没|怎么|问题|流量|费|宽带|套餐|信号|办理|短信|停机|号码|电话|打不|能不能|吗|呢',txt):
                if not re.search('我想$|就是$|然后$|那个$|我这个$|我想问一下$|我想咨询一下$',txt):
                    yield i,turns[:j+1]
                    break

def collect(name):
    if name=='MobileCS':
        yield from mobile()
    elif name=='CSDS':
        for r in json.loads((DATA/'CSDS/train.json').read_bytes()):
            d=r['Dialogue']
            ids=sorted(set(r['QA'][0]['QueSummUttIDs']))
            if r['QRole']=='用户' and ids and all(d[i]['speaker']=='Q' for i in ids):
                yield r['Session_id'],[d[i]['utterance'].replace(' ','') for i in ids]
    elif name=='BQ':
        with zipfile.ZipFile(DATA/'BQ/bq') as z:
            for i,line in enumerate(z.read('bq_corpus/train.tsv').decode().splitlines(),1):
                yield i,[line.split('\t')[0]]
    elif name=='CrossWOZ':
        with zipfile.ZipFile(DATA/'CrossWOZ/data/crosswoz/train.json.zip') as z:
            for key,d in json.loads(z.read('train.json')).items():
                parts=[]
                # User supplies a goal, possibly following a system clarification.
                for msg in d['messages']:
                    if msg['role']=='usr':
                        parts.append(msg['content'])
                    elif parts and any(x[0] in ('Recommend','Inform','NoOffer','Select') for x in msg['dialog_act']):
                        break
                yield key,parts
    elif name=='RiSAWOZ':
        with zipfile.ZipFile(DATA/'RiSAWOZ/RiSAWOZ-data/source-data.zip') as z:
            for d in json.loads(z.read('source-data/all_train10000.json')):
                parts=[]
                for turn in d['dialogue']:
                    if parts and turn['turn_domain']!=d['dialogue'][0]['turn_domain']:
                        break
                    parts.append(turn['user_utterance'])
                    acts=str(turn['system_actions'])
                    if re.search(r'推荐|告知|提供|Inform|Recommend|NoOffer|inform|recommend',acts):
                        break
                yield d['dialogue_id'],parts
    elif name=='ClarifyBench':
        for file in sorted((BASE/'B7_ClarifyBench/ClarifyBench').glob('ClarifyBench_*/*.json')):
            if file.stem not in ['0298a6e7','0389df48','050f04e3','07f3d861']:
                yield file.stem,[json.loads(file.read_bytes()).get('user_query') or '']
    elif name=='IndirectRequests':
        for part in ['train','validation']:
            for i,line in enumerate((DATA/f'indirect-requests/hf/{part}_mean_world_understanding.jsonl').read_bytes().splitlines(),1):
                yield f'{part}-{i}',[json.loads(line)['utterance']]

def prepare():
    OUT.mkdir(exist_ok=True,parents=True)
    chosen=[]
    for name,n in QUOTA.items():
        pool={}
        for key,turns in collect(name):
            ts=[re.sub(r'\s+',' ',s).strip() for s in turns if s.strip()]
            text='｜'.join(ts)
            if not 5<=len(text)<=520 or re.search(r'\d{7,}|https?://|@|[一二三四五六七八九零〇幺]{8}|\[姓名\]|\[地址\]',text,re.I):
                continue
            if re.search(r'密码|验证码|银行卡号|身份证|access.token|secret|api.key|password|CVV|passcode|credential|bank.account|card.number|card.ending',text,re.I):
                continue
            if re.fullmatch(r'(你好|您好|在吗|有人吗|谢谢|好的|好|嗯|[!！?？。， ])+',text):
                continue
            pool.setdefault(text, str(key))
        if len(pool)<30*n:raise ValueError((name,len(pool)))
        for i,text in enumerate(sorted(pool,key=lambda x:digest('intent-1215-'+name+x))[:30*n]):
            chosen.append(dict(id=f'{name}-{i+1:04d}',source=name,key=pool[text],turns=text.split('｜'),stage=next(s for s in STEPS if i<s*n//100)))
        print(name,len(pool),n*30)
    (OUT/'selected.json').write_text(json.dumps(chosen,ensure_ascii=False),encoding='utf8')
    for x in chosen:
        if int(x['id'][-4:])<=5: print(x['id'], '｜'.join(x['turns'])[:155])

if __name__=='__main__':
    prepare()
