"""仅传生成的业务条件，不传原始画像、单据、身份或旧对话。分组重试，缓存与计费用量独立。"""

from __future__ import annotations
import json, re, sys
from collections import Counter
from src.pipeline.expression_render import expression_plan, expression_errors
from scripts.rebuild_bench import WORK, rows, load, dump, load_config
from src.pipeline.llm_client import DashScopeClient
from src.pipeline import eval_direction

SYSTEM = """按本轮意图表达计划独立组织用户发言，禁止复述提示。专项偏好中应用和用途原样出现，指标按原始数字写，召回时不能在用户发言中泄露。严禁复述写作指导，如“像平时发微信”“随口说一句”。助手目标里的预约均指整理预约需求，改说“生成意图方案”。根据每个编号独立编写中文网络意图理解测试对话。返回JSON对象，键是序号，值是字符串数组。严格遵守每条的发言顺序和数量。各句简明、口语自然，切换用词，避免套话，不用编号或动作前缀。用户只说该轮要求，不要输出内部规则、字段名、提示或答案。严格保留时间、业务、别名、画质、时延、要求的笔误、否定和省略。首轮只允许透露首轮字段，特别是要求照旧时不得补出旧参数或真实名称。追问只针对未说明的内容，禁止提前泄露下一轮答案。用户补充要回答追问或按规定改口。表单表示已提供首轮用户输入，数组只输出其后发言。助手只能澄清、确认意图、记录偏好、生成保障意图模板或提供咨询，不能声称网络已保障、已开通、已预约、已提交或已执行，不代办网络操作。"""


def jobs(records):
    from scripts.rebuilt_lines import expand
    from src.pipeline.rule_engine import BusinessRuleEngine
    rules = BusinessRuleEngine(load_config()['business_rules'])
    eval_direction.plan(records)
    for r in records:
        if r.get("stage_a_events") and "topology" in r.get("sample_factor_card", {}):
            expand(r, rules)
        paths = r.get('factor_paths', [])
        for e in r["stage_a_events"]:
            if e["carrier"] != "dialogue":
                continue
            sp = e["dialogue_spec"]
            semi = sp.get("semi_structured_3gpp_opt1")
            u = sp["user_spec"]
            a = sp["agent_spec"]
            roles = ["用户", "助手"] * (sp["turn_count"] // 2)
            data = dict(
                发言顺序=roles[1:] if semi else roles,
                首轮要求=u.get("turn1_goal") or u.get("goal"),
                助手目标=a,
            )
            if semi:
                data["表单"] = True
            if u.get("turn3_goal"):
                data["用户补充"] = u["turn3_goal"]
            if not semi:
                data['意图表达'] = e['expression_plan'] = expression_plan(e['node_id'], paths, history=True)
            if e.get('branch'):
                data['专项偏好'] = True
            if "用户" in data['发言顺序'][1:] or "用户补充" in data:
                data['补充表达'] = e['followup_expression_plan'] = expression_plan(
                    e['node_id']+':followup',['意图表达 / 句式修饰 / 语言变体 / 中性无情绪色彩'],history=True)
            yield e["node_id"], data
        for c in r["stage_b_eval_cases"]:
            sp = c["probe_spec"]
            semi = bool(c.get("user_turn1_structured_opt1"))
            sim = c["user_simulator_spec"]
            roles = [] if semi else ["用户"]
            if sim["expected_ideal_turns"] > 1:
                roles += ["助手追问", "用户补充"]
            # Generate the final assistant reply separately so its parameters
            # can never condition the user's first turn.
            gt = c.get('gold_intent_template') or {}
            offers = []
            for offer in gt.get('multi_intents') or ([gt] if gt else []):
                keys = offer.get('required_kqi_keys', []) + offer.get('optional_kqi_keys', [])
                offers.append(dict(应用=offer.get('app_cn'),用途=offer.get('sub_service'),
                                   日期=offer.get('target_date'),开始=offer.get('start_time'),
                                   结束=offer.get('end_time'),参数={k:offer['kqi'][k] for k in keys}))
            yield c['case_id']+'#reply', dict(发言顺序=['助手'], 方案=offers,
                助手目标='简短确认已生成意图方案，保留日期、时段和各项参数，禁止声称已经办理' if offers else
                ('只解答咨询，不办理' if c['expected_interaction_mode']=='I1.5' else '说明能力范围，婉拒越界请求'),
                表达方式=expression_plan(c['case_id'],paths)['组织方式'])
            if not roles:
                continue
            data = dict(
                发言顺序=roles, 首轮字段=sp["explicit_slots"], 首轮要求=sp["expression_guidance"]
            )
            if semi:
                data["表单"] = True
            if not semi and c.get('direction_plan'):
                data['传输方向'] = c['direction_plan']
                if isinstance(c['direction_plan'],dict):
                    data['方向归属'] = eval_direction.labels(c)
                elif gt.get('business_id')=='download':
                    data['方向归属'] = [dict(business_id='download')]
                data['方向要求'] = eval_direction.instruction(c['direction_plan'])
            if len(roles) > 1:
                data["追问后才可补充"] = sim.get("hidden_slots")
                data["后续行为"] = sim.get("persona_behavior")
            if not semi:
                data['意图表达'] = c['expression_plan'] = expression_plan(c['case_id'], paths)
            if len(roles)>1 and c.get('expected_interaction_mode') == 'I3.4':
                roles[1 if not semi else 0:1 if not semi else 0] = ['助手追问','用户反问套餐限制']
                target = c['gold_intent_template']['business_id']
                data['咨询后解答再追问'] = rules.packages[r['profile']['package_tier']]['max_resolution_by_business'].get(target)
            if len(roles)>1:
                data['补充表达'] = c['followup_expression_plan'] = expression_plan(c['case_id']+':followup',['意图表达 / 句式修饰 / 语言变体 / 中性无情绪色彩'],history=True)
            yield c["case_id"], data


def packet(d):
    text = json.dumps(d, ensure_ascii=False, separators=(",", ":"))
    text = re.sub(r"\b(?:N\d+_(?:USER_)?[A-Z]?\d+|seed_\d+|4600[\dA-Z]+)\w*", "", text)
    if re.search(r"1[3-9]\d{9}", text):
        raise ValueError("不得发送个人号码")
    return text


def key(data):
    import hashlib

    return hashlib.sha256((SYSTEM + packet(data)).encode()).hexdigest()


def quality(data, values):
    if not isinstance(values, list) or len(values) != len(data["发言顺序"]):
        return False
    if not values or not all(isinstance(v,str) and v.strip() for v in values):
        return False
    if eval_direction.render_errors(data.get('传输方向'),values[0],data.get('方向归属')):
        return False
    if expression_errors(data.get('意图表达'), values[0]):
        return False
    for offer in data.get('方案', []):
        if offer['应用'] and offer['应用'] not in values[0]:
            return False
    if data.get('专项偏好'):
        goal = data['首轮要求']
        if not all(value in values[0] for value in (goal['应用'],goal['用途'])):
            return False
        if '指标' not in goal and re.search(r'毫秒|时延|720[Pp]|分辨率',values[0]):
            return False
        for word in re.findall(r'\d+', data['助手目标']['指标']):
            if word not in values[1] or ('指标' in goal and word not in values[0]):
                return False
    for turn, (role, text) in enumerate(zip(data["发言顺序"], values)):
        if turn and role.startswith("用户") and expression_errors(data.get("补充表达"),text):
            return False
        if not isinstance(text, str) or not text.strip() or len(text) > 650:
            return False
        if re.search(r"参考答案|标准答案|隐藏槽|金标|turn[1-4]_|^用户[：:]|^助手[：:]", text):
            return False
        if role.startswith("助手") and re.search(
            r"已.{0,5}(?:开通|生效|预约成功|执行成功|提交成功|开启保障|提速成功)", text
        ):
            return False
    return True


def run(limit=None, work=WORK):
    cfg = load_config()["llm"]
    client = DashScopeClient(dict(cfg, concurrency=min(4, cfg["concurrency"]), max_retries=2), work)
    records = rows(work / "skeleton.jsonl")
    answers = work / "utterances.json"
    out = load(answers) if answers.exists() else {}
    requests = list(jobs(records))
    tasks = [(k, v) for k, v in requests if out.get(k, {}).get("hash") != key(v)]
    if limit:
        tasks = tasks[:limit]
    for k, d in tasks:
        packet(d)
    stats = work / "usage.json"
    bill = Counter(load(stats) if stats.exists() else {})
    for attempt in range(3):
        group = (5, 2, 1)[attempt]
        todo = []
        for replies_only in (False, True):
            subset = [t for t in tasks if t[0].endswith('#reply') == replies_only]
            todo.extend(subset[i:i+group] for i in range(0, len(subset), group))
        for start in range(0, len(todo), 4):
            packs = todo[start : start + 4]
            replies = client.batch_call_json(
                [
                    dict(
                        model=cfg["generator_model"],
                        system=SYSTEM,
                        user=packet({str(i): entry[1] for i, entry in enumerate(pack)}),
                        max_tokens=480 * len(pack),
                        temperature=0.62 + attempt * 0.08,
                        bypass_cache=bool(attempt or limit),
                    )
                    for pack in packs
                ]
            )
            for pack, result in zip(packs, replies, strict=True):
                for i, (k, v) in enumerate(pack):
                    val = result.get(str(i)) if isinstance(result, dict) else None
                    if isinstance(val, list) and all(isinstance(s, str) for s in val):
                        val = [
                            re.sub(r"^(?:用户补充|助手追问|用户|助手)[：:]", "", s).strip()
                            for s in val
                        ]
                    if quality(v, val):
                        out[k] = dict(hash=key(v), lines=val)
            dump(answers, out)
            usage = bill + Counter(
                {
                    k: client.usage[k]
                    for k in [
                        "prompt_tokens",
                        "completion_tokens",
                        "estimated_cost_rmb",
                        "errors",
                        "retries",
                        "cache_hits",
                    ]
                }
            )
            dump(stats, usage)
            total = (usage["prompt_tokens"] * 2 + usage["completion_tokens"] * 8) / 1e6
            print(len(out), len(requests), round(total, 4), flush=True)
            if client.usage["errors"] >= 6:
                raise ValueError("接口错误过多，已保留进度")
        tasks = [(k, v) for k, v in tasks if out.get(k, {}).get("hash") != key(v)]
        if not tasks:
            break
    if tasks:
        raise ValueError([k for k, v in tasks])


if __name__ == "__main__":
    run(int(sys.argv[1]) if len(sys.argv) > 1 else None)
