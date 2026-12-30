"""Render from typed evidence, never from a completed surface sentence."""
import re
from scripts.routing_entities import ENTITIES,NEGATIVES
from scripts.routing_pool import OPS
from src.pipeline.expression_render import expression_plan, expression_errors

GUIDANCE = {
    '实时字幕': '字幕首字时延不超过给定上限',
    '智能摘要': '摘要字数是近似值',
    '网内语音交互': '首包响应不超过上限',
    '低电量触发': '触发条件已含比较符，关键消息不能漏',
    '息屏信令节能': '保留指定来电，不屏蔽',
    '关键消息可达': '手机和网络协同，消息必须可达，额外延迟相对平时为上限',
    '后台通信节能': '手机和网络协同省电，指定业务例外，不限制它',
}
PROMPT = """根据每项结构化意图、表达因子与约束重新创作中文用户原话。返回同键JSON字符串，勿输出分析。
原样逐一写出每个【值】，含括号，以自然语序表达，每个仅一次。括号外由你独立组织自然语言，
不要添加任何实体、数值、时段、条件或答复，不补全省略项。时间统一作用于各意图。
日期与开始时刻相邻；仅结束要明确截止，仅时长不假定立即开始。多个意图独立并列，禁止先后执行。
不要写执行成功。咨询要明确说只咨询或先别执行。域外只写用户问题，不加额外意图。
按意图顺序、参数清单顺序说出，两个画质前写分辨率。保留各自的方向、比较、否定、纠正、优先和条件。兆指速率。每一条的句式和衔接要有差异。
避免复制语义说明，不得出现内部术语或序号。网络保障要自然说出指标名称、运算符和单位，如分辨率、时延、上行速率等。只在标明纠正时改口，区间用两个比较词。弱网接管时间用低于。不要把指导语说出来。"""


def surface_plan(index, row):
    plan = expression_plan(f"train:{index}", row['factor_paths'])
    plan['路径'] = sorted(set(plan['路径']) | {p for p in row['factor_paths'] if p.startswith('意图表达 / ')})
    return plan


def guidance(row, intent):
    own = [s for s in row['slots'] if intent['id'] in s['owners'] and s['group']!='时间']
    scene = intent['scene']
    hints = [GUIDANCE.get(scene, scene)]
    if 'direction' in intent:
        hints.append('仅按给定槽位呈现方向，不补充默认策略，不改变方向或否定方向')
        if any(e['source']=='体验描述' for e in intent['direction']['evidence']):
            hints.append('原样保留通话体验描述，不说上行或下行')
    for s in own:
        if s['type']=='分辨率':
            hints.append(dict(排除='不要',指定='改用',首选='优先',备选='不行再用',候选='两项用或者连接')[s['role']])
        elif s['operator']!='=' and s['type']!='触发电量':
            hints.append(s['type']+'必须紧接使用“'+OPS[s['operator']]+'”再写'+s['value'])
    if intent.get('entity_form')=='省略应用':
        hints.append('禁止补充任何应用名或品牌，只提给定业务')
    if intent.get('constraint_mode')=='无体验参数':
        hints.append('只表达业务诉求，不补画质、时延、速率等指标')
    if intent.get('constraint_mode')=='改口纠正':
        hints.append('两个数值之间必须说不对改成')
    if intent.get('constraint_mode')=='区间':
        hints.append('两个数值同时满足，用且连接，不能改口')
    if scene=='弱网本地接管':
        hints.append('弱网由本地接管网侧语音')
    return '，'.join(hints)


def job(index, row):
    fields = []
    for s in row['slots']:
        fields.append(dict(类型=s['type'], 原样保留='【'+s['value']+'】', 归属=s['owners'],
                           运算=s['operator'], 角色=s['role']))
    return dict(表达=surface_plan(index,row), 风格=row['pattern'],
                时间=row['time_truth']['form'] if row['time_truth'] else '未提及',
                值=fields, 关系=row['slot_relations'],
                要求=[dict(业务=i['scene'],含义=guidance(row,i)) for i in row['intents']])


def verify(index, row, rendered):
    text = row['text']
    errors = expression_errors(surface_plan(index,row),text)
    if any('direction' in i for i in row['intents']):
        # Direction words in another intent cannot substitute for the planned span.
        masked = list(text)
        for s in row['slots']:
            if s['type'] in ('操作','传输方向'):
                masked[s['start']:s['end']] = ' ' * len(s['value'])
                if s['type']=='传输方向' and re.search(r'(不要|不用|别|取消|排除|不需要)(优先|保障|优先保障)?$', text[:s['start']]):
                    errors.append('用户否定了计划的传输方向')
        rest = ''.join(masked)
        if re.search(r'上下行|双向|下行|上行(?!速率)',rest):
            errors.append('渲染新增了未标注的传输方向')
    if not row['intent_count']:
        item=NEGATIVES[row['negative_id']]
        if re.search('包含|关键词|关键字|必须出现|务必|保留全部|请变化|原话|以上词|逐字|只改写|拒识|域外|答复用户|要求中|字样|高混淆|业务诉求',text):
            errors.append('域外问题不能复述提示语')
        if any(a not in text for a in item['anchors']) or re.search('开网络保障|开播放保障|给我加速|帮我提速|保障上行|低延迟保障',text):
            errors.append('域外请求须保留全部关键词和原始诉求，不附加域内请求')
        if errors:
            raise ValueError('、'.join(errors))
        return
    outside = re.sub(r'\[[^\]]+\]', '', rendered)
    if row['intent_count'] and re.search(r'今天|明天|后天|周[一二三四五六日]|今晚|小时|分钟|立即|立刻|马上|现在|毫秒|[0-9]|(?<!优)先(?:处理|办理|安排|完成).{0,40}再(?:处理|办理|安排|完成)|上限值|指定值|原样保留',outside):
        errors.append('额外时间、数值或先后依赖')
    if row['time_truth'] and row['time_truth']['form'] in ('仅结束','结束时间与时长') and not re.search('结束|截止|截至|到.*为止|止于|持续到|保障到|用到|保到|为止',text):
        errors.append('请明确结束时刻')
    if re.search('减少减少|闭区间|指定值|各自独立|不用分先后|两项独立|两项并列',text):
        errors.append('避免重复和内部术语')
    if row.get('time_truth') and row['time_truth']['form']=='仅时长' and '接下来' in text:
        errors.append('不能暗示现在开始')
    if re.search(r'下\[周五|结束到|结束前|先处理|再处理|并列满足|关键业务是|保留业务是|若网络状态满足条件|时间先说|先打个招呼|先说时间|如果网络变差时|手机能不能到',rendered):
        errors.append('避免指导语、歧义时间或改变并列语义')
    if re.search('网侧接管时间|网侧任务也要接管|上行速率提到',text):
        errors.append('弱网由本地接管网侧语音，不要另加任务；上行速率应为范围')
    if re.search('；再给|进行网内语音助手|的微信保流畅|的开网络保障|的开播放保障|网络变好|满足条件|礼貌地|才生效|安排一并说明|网络良好|任一满足|唯一确定|是否提及|共享|槽位|参数约束|的保流畅|接管语音对话.*接管网侧|关键业务微信|同一时间段内的两项',text):
        errors.append('去掉额外条件、重复接管和内部指导语')
    if re.search('先说主要诉求|开启开启|腾讯会议视频会议|手机设置成持续|不要排除|别排除|无需排除|不排除|不必保留|不需要保留',text):
        errors.append('去掉重复措辞和指导语，例外业务用除外，不得说不要排除')
    if re.search(r'(?:时延|延迟)(?:要求|要|必须|至少|需|为|希望|控制在|保持在|应该|得|是|在|\s)*(?:高于|大于|不低于|不少于|至少|不得低于|不小于|下限|超过|不能低于|[>≥])',text) or re.search(r'(?:时延|延迟)[^，。；！？]{0,8}\d+(?:毫秒)?(?:到|至|~|～|—|-)\d+毫秒',text):
        errors.append('时延仅允许上限，不得添加下界或区间')
    if '息屏' in outside and not any(s['value']=='息屏后' for s in row['slots']):
        errors.append('不要额外添加息屏条件')
    if re.search('两个时段|这个对象|条件说明|音视频通话保障视频通话|的网内语音交互|息屏后用两小时|保留微信消息不能漏|微信消息关键业务|触发电量|先用平板|保流畅音视频通话|做保障游戏网络|的保障手游网络',text):
        errors.append('避免重复和指导语，直接用自然措辞，时间只对应一个时段')
    if '手机' in outside or '平板' in outside:
        errors.append('不要重复或额外添加手机或平板')
    if any(name in outside for spec in ENTITIES['网络保障'].values() for name in spec['应用']):
        errors.append('不要在清单外补充应用名')
    if row['intent_count']:
        # Plans in this cohort are parallel ordered clauses. Only time may be shared.
        order = [s['owners'][0] for s in sorted(row['slots'],key=lambda x:x['start']) if s['group']!='时间']
        if order != sorted(order):
            errors.append('不同意图的槽位交叉，逐个意图分句说完，第二个意图的终端不要放到第一个意图中')
        if ('咨询' in row['intent_labels']) != bool(re.search('只咨询|咨询|先别|不办|不执行|只问|别执行',text)):
            errors.append('办理边界')
        checks = {'智能摘要':r'大概|左右|约|上下|差不多',
                  '低电量触发':r'可达|不能漏|别漏|不漏|漏掉|收到|不丢|不能错过|送达|正常接收|正常收|能到|不能丢|别丢|照常|不受影响|不能延误',
                  '后台通信节能':r'除外|例外|保留|不受|别动|别影响|不影响|不要影响|排除|正常|照常|不限制|放行|不包括|不包含'}
        for intent in row['intents']:
            scene = intent['scene']
            if scene in ('后台通信节能','关键消息可达','息屏信令节能') and not re.search('网络配合|网络协同|网络一起|网络共同|端网|网侧配合|和网络|与网络|网络侧|网络帮', text):
                errors.append('要说出网络配合')
            own = [s for s in row['slots'] if intent['id'] in s['owners'] and s['group']!='时间']
            params = [s for s in own if s['type'] in ('分辨率','时延','上行速率','接管时间','字幕首字时延','首包响应','额外延迟')]
            if params and params[0]['start'] < own[0]['start']:
                errors.append('先说业务，再说参数')
            if params and params[0]['type']=='分辨率' and not re.search('画质|分辨率',text[own[0]['start']:params[0]['start']]):
                errors.append('明确说分辨率')
            if intent.get('constraint_mode')=='区间' and re.search('改成|不对|更正',text[params[0]['end']:params[1]['start']]):
                errors.append('区间不能渲染为改口')
            prev = 0
            for s in params:
                before = text[prev:s['start']]
                if s['type']=='分辨率':
                    pattern = {'排除':'不要$', '指定':'改用$','首选':'优先$', '备选':'不行再用$', '候选':'或者$' if prev else '画质|分辨率'}[s['role']]
                    if not re.search(pattern,before):
                        errors.append(scene+'中'+s['value']+'需要'+pattern.strip('$'))
                else:
                    op = OPS[s['operator']]
                    if not before.endswith(op) or before.endswith('不'+op):
                        errors.append(s['value']+'前必须紧贴'+op)
                    if intent.get('constraint_mode')=='改口纠正' and prev and not re.search('不对|改|更正',before):
                        errors.append('两个值之间要明确改口')
                prev=s['end']
            if scene=='视频会议' and '钉钉' in intent['evidence'].values() and '会议' not in text:
                errors.append('明确是钉钉视频会议')
            if scene=='弱网本地接管' and not re.search('(?:网侧|网内)(?:的)?'+re.escape(next(s['value'] for s in own if s['type']=='对象')),text):
                errors.append('接管网侧的指定语音对象')
            if scene=='后台通信节能':
                exception = next(s for s in own if s['type']=='保留业务')
                if not re.search(re.escape(exception['value'])+'(?:必须|要)?(?:除外|例外|不受影响|不限制|正常|照常)|(?:保留|不限制|别影响|不要影响)'+re.escape(exception['value']),text):
                    errors.append('后台唤醒的例外业务后面直接写除外')
            if scene=='音视频通话' and '视频通话' not in text:
                errors.append('请写视频通话')
            if scene=='直播' and not re.search('直播|开播',text):
                errors.append('请写开直播')
            if scene in checks and not re.search(checks[scene],text):
                errors.append(GUIDANCE[scene])
    if errors:
        raise ValueError('、'.join(errors))
