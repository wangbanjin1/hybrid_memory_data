import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from scripts.routing_snapshot import publish_snapshot


def bundle(n):
    return dict(samples=[dict(id=i,text=str(i),structure='单场景单意图') for i in range(n)],
                batches=[dict(size=1) for _ in range(n)])


def test_snapshot_history_and_no_duplicate_release(tmp_path):
    ts=datetime(2026,12,30,14,35,31,tzinfo=timezone.utc)
    first=publish_snapshot(tmp_path,bundle(2),now=ts)
    assert first.name=='batch_20261230_143531'
    assert publish_snapshot(tmp_path,bundle(2),now=ts)==first
    with pytest.raises(FileExistsError):
        publish_snapshot(tmp_path,bundle(3),now=ts)
    second=publish_snapshot(tmp_path,bundle(3),now=ts.replace(second=32))
    for folder,n in [(first,2),(second,3)]:
        meta=json.loads((folder/'manifest.json').read_text('utf8'))
        assert meta['sample_count']==n
        assert meta['batch_id']==folder.name
        for name,digest in meta['sha256'].items():
            assert hashlib.sha256((folder/name).read_bytes()).hexdigest()==digest
        assert json.loads((folder/'network.json').read_text('utf8'))['samples']==bundle(n)['samples']
    assert (tmp_path/'network.json').read_bytes()==(second/'network.json').read_bytes()


def test_snapshot_rejects_duplicates_and_rolls_back(tmp_path,monkeypatch):
    ts=datetime(2026,12,30,14,35,31,tzinfo=timezone.utc)
    first=publish_snapshot(tmp_path,bundle(2),now=ts)
    bad=bundle(3)
    bad['samples'][2]['text']='0'
    with pytest.raises(ValueError):
        publish_snapshot(tmp_path,bad)
    replace=Path.replace
    def refuse(self,path):
        if path==tmp_path/'network.json':
            raise PermissionError('busy')
        return replace(self,path)
    monkeypatch.setattr(Path,'replace',refuse)
    with pytest.raises(PermissionError):
        publish_snapshot(tmp_path,bundle(3),now=ts.replace(second=33))
    assert list(tmp_path.glob('batch_*'))==[first]
    for name in ('network.json','network.jsonl'):
        assert (tmp_path/name).read_bytes()==(first/name).read_bytes()
