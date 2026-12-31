"""评测侧构造输入对照。仅用于检验预处理前的输入错误。"""

from src.pipeline.expression_render import expression_paths

ERROR = '意图表达 / 节奏噪声 / 边界表达 / 输入错误 / '


def paired_input(clean, start, end, replacement, *, source, form, target):
    """字符区间左闭右开。隐藏原文、标签和改动位置仅供评测。"""
    paths = [ERROR + axis + ' / ' + v for axis, v in (
        ('错误来源', source), ('错误形式', form), ('错误影响对象', target))]
    if not set(paths) <= expression_paths():
        raise ValueError('未定义的输入错误因子')
    if not 0 <= start <= end <= len(clean) or clean[start:end] == replacement:
        raise ValueError('改动位置或内容无效')
    noisy = clean[:start] + replacement + clean[end:]
    if not noisy.strip():
        raise ValueError('输入不能为空')
    return dict(control={'text': clean}, probe={'text': noisy},
                audit=dict(factor_paths=paths, original=[start,end],
                           observed=[start,start+len(replacement)]))
