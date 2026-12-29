"""Generate review-only expression variants without changing any slot or edge."""
import json
import re

from scripts.semantic_training import LIB, DOMAINS, SLOT, material, validate_material


def candidates():
    active = material('意图表达/语义片段.json')
    rules = material('意图表达/等义替换.json')
    seen = {m['片段'] for m in active}
    for record in active:
        source = record['片段']
        # Only rewrite text between annotations, never the slots themselves.
        pieces = re.split(r'(\{[^{}]+\})', source)
        for old, new in rules.items():
            phrase = ''.join(part if i % 2 else part.replace(old, new)
                             for i, part in enumerate(pieces))
            if phrase in seen:
                continue
            if SLOT.findall(phrase) != SLOT.findall(source):
                raise ValueError('扩增改变了槽位')
            validate_material(DOMAINS.index(record['场景']), record['业务'], phrase, record['关系'])
            seen.add(phrase)
            yield dict(状态='待审核', 原片段=source, 替换=[old, new],
                       候选={**record, '片段': phrase})


if __name__ == '__main__':
    path = LIB / '待审核素材/表达候选.json'
    path.parent.mkdir(exist_ok=True)
    records = json.loads(path.read_text(encoding='utf8')) if path.exists() else []
    known = {r['候选']['片段'] for r in records}
    additions = [r for r in candidates() if r['候选']['片段'] not in known]
    if additions:
        tmp = path.with_suffix('.tmp')
        tmp.write_text(json.dumps(records + additions, ensure_ascii=False, indent=2) + '\n',
                       encoding='utf8')
        tmp.replace(path)
    print(f'新增待审核素材 {len(additions)} 条')
