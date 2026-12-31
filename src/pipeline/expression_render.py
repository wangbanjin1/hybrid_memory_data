"""Select per-utterance expression constraints without copying story-level answers."""
import hashlib
import re
from functools import cache

from src.pipeline.stock_factors import ROOT, leaves, load


@cache
def expression_paths():
    tree = load(ROOT/'因子树/因子树.json')
    return {p for d in tree['维度'] if d['名称']=='意图表达' for p in leaves(d)}


STYLES = {
    '使用礼貌用语': ('有礼貌的请求（须包含“请/麻烦/谢谢/感谢/您好/辛苦”等礼貌词）', r'请|麻烦|谢谢|感谢|劳驾|辛苦|您好|拜托|有劳|烦请|不好意思'),
    '寒暄过渡到任务': ('先简短问候再进入正题（句首以“你好/您好/早上好/晚上好/在吗/打扰”等问候开头）', r'^.{0,3}(?:你好|您好|早上好|晚上好|嗨|哈喽|在吗|早安|午安|早呀|打扰)'),
    '委婉请求对方做事': ('以询问形式委婉提出请求（如“能否/能不能/可不可以/方便/行吗/好吗/能帮”）', r'能否|能不能|可不可以|可以.*[吗么]|方便|行吗|好吗|能.*[吗么]|能帮|能给|能请|能让|好不好|行不行'),
    '中性无情绪色彩': ('平实直接，无强烈情绪（不要使用感叹号）', r'^[^！!😡😭]+$'),
}
FORM = '意图表达 / 信息呈现 / 输入形态 / 自然语言'


def expression_plan(identity, paths=(), *, history=False):
    """Only carry over compatible surface factors. The local task owns facts and disclosure."""
    tree = expression_paths()
    choices = {p.rsplit(' / ',1)[-1]:p for p in tree if p.rsplit(' / ',1)[-1] in STYLES}
    selected = sorted({p for p in paths if p in choices.values()})
    # History must not inherit the current request's intent, arguments or memory answers.
    if history:
        selected = [p for p in selected if p.endswith(('使用礼貌用语','中性无情绪色彩'))]
    seed = int(hashlib.sha256(identity.encode()).hexdigest(),16)
    if not selected:
        selected = [choices[list(STYLES)[seed % len(STYLES)]]]
    rewrite = '意图表达 / 句式修饰 / 语言变体 / 句式改写'
    # Only surface variations here; no inferred acts, task labels or historical answers.
    compatible = ('话语铺垫 / 语用方式 / 寒暄过渡到任务','句式修饰 / 标准用词与句法 / ',
                  '句式修饰 / 语言变体 / ','句式修饰 / 复杂表达 / ','节奏噪声 / 句法组织 / 槽位次序重排')
    if not history:
        selected += [p for p in paths if p in tree and p.startswith(tuple('意图表达 / '+x for x in compatible))
                     and not p.endswith(('等价单位换算','数量词变化','限定词变化','显式负面情绪','显式正面情绪'))]
    selected = sorted(set(selected))
    paths = sorted({FORM, rewrite, *selected})
    if set(paths) - tree:
        raise ValueError('意图表达路径失效')
    return {'路径':paths, '表达要求':[STYLES.get(p.rsplit(' / ',1)[-1],(p.rsplit(' / ',1)[-1],))[0] for p in selected if p != rewrite],
            '组织方式':['先交代对象再说明诉求','先说主要诉求再补充细节','用短句分清各项要求',
                         '按自然口语连贯叙述'][seed//7 % 4],
            '边界':'只用本轮允许的信息，业务语义、信息缺失和禁止项优先。不得照抄指导、套用统一句首或句尾。'}


def expression_errors(plan, text):
    errors = []
    if not plan:
        return errors
    if not isinstance(text,str) or not text.strip() or re.search(
        r'意图表达 /|表达要求|组织方式|只限这个用途，今天不用安排|槽位逻辑关系',text
    ):
        return ['表达为空、复述指导或复用了固定句式']
    for path in plan['路径']:
        leaf = path.rsplit(' / ',1)[-1]
        if leaf in STYLES and not re.search(STYLES[leaf][1], text):
            errors.append(STYLES[leaf][0])
    return errors
