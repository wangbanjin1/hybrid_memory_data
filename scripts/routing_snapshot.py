"""Publish one timestamped routing release, retaining the existing Bench entry points."""
from collections import Counter
from datetime import datetime
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

FILES = ('network.jsonl', 'network.json')


def publish_snapshot(root: Path, bundle: dict, *, now=None):
    root.mkdir(parents=True, exist_ok=True)
    samples = bundle['samples']
    if any('direction' in i for r in samples for i in r.get('intents',[])) or bundle.get('direction_schema'):
        from scripts.routing_direction import bind, VERSION
        from scripts.routing_physics import engine
        rules = engine()
        for row in samples:
            bind(rules,row,validate=True)
        bundle = dict(bundle,direction_schema=VERSION)
    count = len(samples)
    if not count or len({r['id'] for r in samples}) != count or len({r['text'] for r in samples}) != count:
        raise ValueError('训练集为空或存在重复样本')
    if bundle.get('batches') and sum(b['size'] for b in bundle['batches']) != count:
        raise ValueError('生成记录与样本数量不一致')
    instant = now or datetime.now().astimezone()
    name = instant.strftime('batch_%Y%m%d_%H%M%S')
    dest = root / name
    live = root / 'network.json'
    if live.exists():
        previous = json.loads(live.read_text('utf8'))
        prior = previous.get('batch_id')
        if prior and (root/prior/'manifest.json').is_file():
            if all(previous.get(k)==bundle.get(k) for k in previous.keys() | bundle.keys() if k!='batch_id'):
                if all((root/prior/f).read_bytes()==(root/f).read_bytes() for f in FILES):
                    return root/prior
    if dest.exists():
        raise FileExistsError(dest)
    release = dict(bundle,batch_id=name)
    with TemporaryDirectory(dir=root,prefix='.routing-') as tmp:
        work=Path(tmp)
        candidate=work/'release'
        candidate.mkdir()
        (candidate/'network.json').write_text(json.dumps(release,ensure_ascii=False)+'\n',encoding='utf8')
        with (candidate/'network.jsonl').open('w',encoding='utf8') as stream:
            for row in samples:
                stream.write(json.dumps(row,ensure_ascii=False)+'\n')
        manifest=dict(batch_id=name,direction_schema=bundle.get("direction_schema"),migrated_from=bundle.get("migrated_from"),created_at=instant.isoformat(timespec='seconds'),sample_count=count,
                      generation_count=len(bundle.get('batches',[])),structure=dict(Counter(r['structure'] for r in samples)),
                      quality=bundle.get('quality'),isolation=bundle.get('isolation'),
                      sha256={f:hashlib.sha256((candidate/f).read_bytes()).hexdigest() for f in FILES})
        (candidate/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
        # Independent active files protect older releases from edits by legacy consumers.
        for f in FILES:
            (work/f).write_bytes((candidate/f).read_bytes())
        backup=work/'previous.jsonl'
        if (root/'network.jsonl').exists():
            backup.write_bytes((root/'network.jsonl').read_bytes())
        candidate.rename(dest)
        try:
            (work/'network.jsonl').replace(root/'network.jsonl')
            (work/'network.json').replace(live)
        except OSError:
            if backup.exists():
                backup.replace(root/'network.jsonl')
            elif not (work/'network.jsonl').exists():
                (root/'network.jsonl').unlink(missing_ok=True)
            dest.rename(candidate)
            raise
    return dest


if __name__=='__main__':
    from scripts.routing_increment import current, OUT
    print(publish_snapshot(OUT,current()))
