from copy import deepcopy
import pytest

from scripts.semantic_release import DATA, assemble, baseline_reference, read
from scripts.semantic_sync import sha
from src.pipeline.semantic_library import SemanticSample


def test_snapshot():
    folder = DATA/'release'
    manifest = read(folder/'manifest.json')
    assert manifest['sha256']==read(DATA/'regression.json')['release']
    for name, digest in manifest['sha256'].items():
        assert sha(folder/name)==digest
    source = DATA/'source'
    base = read(source/'domain.json')
    extra = read(source/'extra.json')
    rows = assemble(base, extra, read(source/'increment.json'))
    assert rows==read(folder/'samples.json')['samples']
    assert len(rows)==manifest['indexed_rows']==512
    assert len(extra)==12
    labels = read(source/'group_labels.json')
    refs = read(folder/'references.json')
    assert len(refs)==manifest['structured']==412
    assert [baseline_reference(r, labels) for r in base if r['scene_id']!='in_network_intent']==refs[:400]
    assert [(s.sample_id,s.text) for s in map(SemanticSample.model_validate,refs)]==[
        (r['sample_id'],r['text']) for r in rows if r['scene_id']!='in_network_intent']


def test_rejection_and_leakage():
    a=read(DATA/'source/increment.json')[0]
    b=deepcopy(a)
    b['sample_id']='renamed'
    with pytest.raises(ValueError,match='重复'):
        assemble([],[],[a,b])
    with pytest.raises(ValueError,match='隔离集'):
        assemble([],[],[a],[a['text']+'！'])
    b['review_status']='已拒绝'
    assert assemble([],[],[b])==[]
