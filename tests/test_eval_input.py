from src.pipeline.eval_input import paired_input


def test_asr_eval_only():
    pair = paired_input('虎牙直播', 1, 2, '呀', source='语音转写错误', form='同音替换', target='业务或应用名')
    assert pair['probe']=={'text':'虎呀直播'}
    assert pair['control']=={'text':'虎牙直播'}
    assert len(pair['audit']['factor_paths']) == 3
