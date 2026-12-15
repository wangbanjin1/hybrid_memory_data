"""Map independent open descriptions only after extraction."""
from intent_second import *
themes={'201':'用系统提示或他人承诺与实际结果对照','202':'借熟悉的参照对象询问是否相同','203':'要求对多个对象分别给出结果','204':'提出备选方案或说明优先顺序','205':'先排除不想要的方案再表达要求','206':'把多个可选答案列出来让对方判断','207':'通过重复动作或尝试次数说明问题持续存在'}
map_prompt="""对每条已提取的表达特征做语义归类。输入为[表达方式,原文摘录]。输出JSON对象，键为输入序号，值为一个最贴合的数字编号。仅匹配表达手法本身，不根据业务名词强行匹配。优先匹配已有因子中的精确子类；若只匹配宽泛的咨询、背景、情绪，而下列待核细分能表达关键差异，选待核细分。没有对应类别返回0，无法判断返回-1。不要凭空补全上下文。字典："""+book+'\n待核细分：'+'；'.join(n+t for n,t in themes.items())
def mapjobs():
    for j in range(0,len(ordered),40):
        yield 'mapping',ordered[j:j+40],f'mapping_{j:04d}'
def align(job):
    mode,part,name=job
    data={}
    j=int(name.split('_')[1])
    for offset in (0,20):
        path=base/f'open_{j+offset:04d}.json'
        for _ in range(400):
            if path.exists() and path.stat().st_size:break
            time.sleep(2)
        b=json.loads(path.read_bytes())
        for i,k in enumerate(b['ids'],1):
            assert k==part[offset+i-1]['id']
            data[str(offset+i)]=b['data'].get(str(i))
    ask(job,(models['closed'],map_prompt,data))
if __name__=='__main__':
    with ThreadPoolExecutor(2) as pool:list(pool.map(align,mapjobs()))
