"""Separate re-extraction only for batches with unusable discovery evidence."""
from intent_third_match import *
from intent_third import prompt
def repair(j,p):
    call('redo',j,p,models['open'],prompt+'每条必须使用嵌套数组，如{"1":[["礼貌称呼","您好"],["追问原因","为什么"]]}。证据不要附加引号。',{str(i):'｜'.join(r['turns']) for i,r in enumerate(p,1)})
    it=prepare(j,p)
    call('rematch',j,p,models['closed'],rule,{str(i):a[:2] for i,(k,a) in enumerate(flatten(p,it),1)})
if __name__=='__main__':repair(2700,ordered[2700:2720])
