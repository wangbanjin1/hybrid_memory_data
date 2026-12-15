from intent_third_match import *
from intent_third import discover
def execute(pair):
    for attempt in range(4):
        try:
            discover(pair)
            if (out/f"redo_{pair[0]:04d}.json").exists():
                from intent_third_repair import repair
                repair(*pair)
            else:match(pair)
            return
        except RuntimeError:time.sleep(4*(attempt+1))
    print('incomplete',pair[0],flush=True)
if __name__=='__main__':
    with ThreadPoolExecutor(4) as pool:list(pool.map(execute,sorted(chunks(),key=lambda x:(out/f'discover_{x[0]:04d}.json').exists())))
