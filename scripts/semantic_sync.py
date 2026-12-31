"""Copy only verified release data to a new version directory. Never commit or activate it."""
from pathlib import Path
import argparse
import hashlib
from tempfile import TemporaryDirectory

from scripts.semantic_release import DATA, read

FILES = {'samples.json','references.json','ood_extra.json'}


def sync(consumer, source=DATA):
    folder = source/'release'
    manifest = read(folder/'manifest.json')
    hashes = manifest['sha256']
    report = read(source/'regression.json')
    cfg = consumer/'domain_routing/resources/semantic'
    if (set(hashes)!=FILES or report['release']!=hashes
            or report['matcher']!=sha(consumer/'domain_routing/semantic/__init__.py')
            or report['thresholds']!=sha(cfg/'thresholds.json')
            or read(cfg/'ood_extra.json')!=read(folder/'ood_extra.json')):
        raise ValueError('回归结果与目标版本不匹配')
    for subset in ('development','probes'):
        result=report[subset]
        if (result['regressions'] or result['after']['wrong_direct']>result['before']['wrong_direct']
                or result['after']['correct']<result['before']['correct']):
            raise ValueError('回归退化')
    version=manifest['version']
    if not version.startswith('domain-extension-') or not version.removeprefix('domain-extension-').isdigit():
        raise ValueError('无效版本')
    dest=cfg/'releases'/version
    dest.parent.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=dest.parent) as tmp:
        stage=Path(tmp)/version
        stage.mkdir()
        for name in FILES|{'manifest.json'}:
            target=stage/name
            target.write_bytes((folder/name).read_bytes())
            if name in hashes and sha(target)!=hashes[name]:
                raise ValueError('发布文件校验失败')
        if dest.exists():
            if any(sha(dest/f.name)!=sha(f) for f in stage.iterdir()):
                raise ValueError('版本已存在且内容不同')
        else:
            stage.rename(dest)
    return dest


def sha(path):
    return hashlib.sha256(path.read_bytes().replace(b'\r\n', b'\n') if path.parent.name.startswith('domain-extension-') else path.read_bytes()).hexdigest()


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('consumer',type=Path)
    print(sync(parser.parse_args().consumer))
