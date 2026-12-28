"""从已审核的五条基线派生逐会话评测试点，不调用外部模型。"""


from dataclasses import dataclass, replace
from datetime import datetime, timedelta

from scripts.generate_dynamic_batch5 import (
    BusinessRuleEngine,
    _build_canonical_tpl,
    _build_real_five_samples,
    load_config,
    load_full_persona_pool,
    load_raw_persona_pool,
)
from scripts.publish_dynamic_batch5_to_studio import load_preview_bundle, publish_batch5_to_studio
from src.assessment_plan import profile_trial as pt
from src.pipeline.dynamic_engine import DynamicEvent, DynamicStory, ReferenceTurn, SessionAction

LIFE = "故事线 / 状态演进 / 偏好生命周期 / "
MEM = "意图表达 / 信息呈现 / 记忆需求形态 / "
RUN = "batch_dyn_multiline_20261227"


@dataclass(frozen=True)
class BranchPlan:
    relation: str
    initial_rtt: int
    final_rtt: int
    supporting_event: str = ""

    def apply(self, plan):
        main, branch = plan.lines
        if self.relation not in ("相互独立", "相互支持") or (
            bool(self.supporting_event) != (self.relation == "相互支持")
        ):
            raise ValueError("支线关系与跨线引用不一致，资源竞争需另给冲突窗口与裁决条件")
        branch = replace(
            branch,
            memory=True,
            relation=self.relation,
            carrier="对话与单据",
            latency=self.final_rtt,
        )
        return replace(plan, lines=(main, branch))

    def expand(self, story, plan, engine, tier):
        spec = plan.lines[1]
        line = pt.objective(plan)["子线"][1]
        base = line["子线路径"] + line["任务"]["业务路径"]
        name = pt.APPS[spec.app]["cn"]
        key = name + ":时延"
        branch = [e for e in story.事件 if e.子线 == "支线"]
        tickets = [e for e in branch if e.单据]
        if len(tickets) != spec.count or any(e.单据.对象 != name for e in tickets):
            raise ValueError("支线基础单据与规划不符")
        for e in branch:
            e.子线规划路径 = base + pt.event_paths("仅单据" if e.单据 else "仅对话", e.输入形态)
        first = datetime.fromisoformat(tickets[0].发生时刻)
        begin = (first + timedelta(days=1)).replace(hour=9, minute=0)
        support = next((e for e in story.事件 if e.编号 == self.supporting_event), None)
        if self.supporting_event:
            if not support or support.子线 != "主线":
                raise ValueError("找不到主线参照会话")
            anchor = support.参考动作[-1].模板[0]
            start = datetime.fromisoformat(anchor.target_date).replace(
                hour=spec.hour, tzinfo=first.tzinfo
            ) + timedelta(days=1)
        else:
            start = (first + timedelta(days=7)).replace(hour=spec.hour)
        end = start + timedelta(minutes=90 if spec.service == "游戏" else 60)
        latest = start - timedelta(minutes=30)
        if not begin < latest < datetime.fromisoformat(story.事件[-1].发生时刻):
            raise ValueError("支线越出故事线时间范围")

        def add(eid, at, user, reply, action, paths, abilities, reason, cross=None, banned=None):
            event = DynamicEvent(
                编号=eid,
                子线="支线",
                发生时刻=at.isoformat(),
                可见时刻=at.isoformat(),
                类型="历史会话",
                内容=user,
                参考动作=[action],
                评测能力=abilities,
                子线规划路径=base
                + pt.event_paths("仅对话", "自然语言")
                + paths
                + pt.route("交互过程 / 交互轮数 / 会话长度 / 单轮")
                + pt.route("意图表达 / 信息呈现 / 输入形态 / 自然语言"),
                跨线依据=cross or {},
                禁用证据=banned or [],
                日期偏移天数={cid: 1 for cid in (cross or {})},
                参数记忆绑定={"rtt_ms": key} if action.模板 else {},
                预期记忆变化={"应写入": action.记忆写入},
                题目设计用意=reason,
                记忆解决说明=reason,
                动态模拟提示词="按首轮需求提供信息，未明确要求执行网络操作。不得泄露参考答案。",
                参考对话=[
                    ReferenceTurn(轮次=1, 角色="User", 内容=user),
                    ReferenceTurn(轮次=1, 角色="Agent", 内容=reply, 参考动作=action.动作),
                ],
            )
            story.事件.append(event)

        changed = self.initial_rtt != self.final_rtt
        latest_id = "B1"
        for i, value in enumerate(
            [self.initial_rtt, self.final_rtt] if changed else [self.initial_rtt]
        ):
            latest_id = f"B{i + 1}"
            at = latest - timedelta(days=1) if i else begin
            action = SessionAction(动作="记录偏好", 记忆写入={key: value})
            phase = "已形成后演进" if i else "已形成并保持"
            paths = pt.route(LIFE + phase + " / 形成来源 / 直接约定") + pt.route(MEM + "无需记忆")
            if i:
                paths += pt.route(LIFE + phase + " / 变化轨迹 / 明确修改 / 变更期限 / 长期")
            add(
                latest_id,
                at,
                f"以后{name}的时延上限{'改成' if i else '按'}{value}毫秒，请记住。",
                f"已记下{name}的时延上限为{value}毫秒。",
                action,
                paths,
                ["记忆更新" if i else "记忆形成"],
                f"仅{'更新' if i else '建立'}{name}的长期时延偏好，保留主线状态。",
            )

        refs = [latest_id]
        cross = {}
        window = f"{start:%H:%M}到{end:%H:%M}"
        text = f"今天{window}用{name}，时延按我上次定的，"
        if support:
            refs.append(support.编号)
            cross[support.编号] = "只取审片日期，次日上午开会，不沿用视频画质"
            text = f"上次B站审片的第二天{window}要用{name}，时延按我的会议习惯，"
        text += f"画质{spec.resolution}P。" if spec.resolution else "抖动不超过10毫秒。"
        tpl = _build_canonical_tpl(
            engine,
            tier,
            app_id=spec.app,
            sub_service=spec.service,
            target_date=start.date().isoformat(),
            start_time=start.strftime("%H:%M"),
            end_time=end.strftime("%H:%M"),
            resolution=spec.resolution,
            rtt_ms=spec.latency,
            jitter_ms=10 if spec.service == "游戏" else None,
        )
        mem = (
            "双条记忆（2条） / 记忆类型组合 / 情景与语义"
            if support
            else "单条记忆（1条） / 记忆类型组合 / 仅语义记忆"
        )
        add(
            "B3",
            latest,
            text,
            f"{name}保障意图为{window}，时延不超过{spec.latency}毫秒。",
            SessionAction(动作="闭环", 模板=[tpl], 引用证据=refs),
            pt.route(MEM + "需要记忆 / 记忆需求数量 / " + mem),
            ["分级意图理解", "记忆召回", "跨线时间关联" if support else "旧值隔离"],
            "仅跨线取日期，参数来自会议偏好和当前请求。"
            if support
            else "召回最新约定，排除被覆盖的旧值。",
            cross,
            ["B1"] if changed else [],
        )
        story.事件.sort(key=lambda e: datetime.fromisoformat(e.发生时刻))
        story.规划路径 = sorted(
            set(story.规划路径 + [p for e in story.事件 for p in e.子线规划路径])
        )
        purpose = "跨线取日期" if support else "偏好形成、更新与召回"
        story.名称 = f"{plan.name.split('_')[-1]} · {name}支线{purpose}"


def build():
    rules = BusinessRuleEngine(load_config()["business_rules"])
    plans = {
        "REAL_002": BranchPlan("相互独立", 40, 30),
        "REAL_003": BranchPlan("相互支持", 40, 40, "E12"),
    }
    records = _build_real_five_samples(
        load_raw_persona_pool(), load_full_persona_pool(42), rules, branch_plans=plans
    )
    items = load_preview_bundle()
    indexed = {r["story"].故事线编号: r for r in records}
    for item in items:
        story = DynamicStory.model_validate(item["动态样本"])
        story.事件.sort(key=lambda e: datetime.fromisoformat(e.发生时刻))
        rec = indexed[story.故事线编号]
        for source in (story,rec["story"]):
            for event in source.事件:
                if event.单据:
                    end=datetime.fromisoformat(event.内容["end_time"])
                    delay=1+sum(map(ord,event.编号+source.故事线编号))%20
                    event.可见时刻=event.内容["uploaded_at"]=(end+timedelta(minutes=delay)).isoformat()
        from src.pipeline.story_consistency import freeze_plan
        rec["bind"]["因子规划"]=freeze_plan(rec["plan"],rec["story"])
        pb = item["画像绑定"]
        if pb["画像种子"] != rec["persona"]["source_seed_id"]:
            raise ValueError("画像已变化，需要重新渲染已有对话")
        # 旧预览只提供已渲染的会话和单据。规划取自当前路由，独立校验各段内容。
        story.规划路径 = list(rec["story"].规划路径)
        if story.故事线编号 in plans:
            from src.pipeline.story_consistency import freeze_plan
            reference = rec["story"]
            plans[story.故事线编号].expand(
                reference, rec["plan"], rules, rec["persona"]["package_tier"]
            )
            original = rec["bind"]["因子规划"]
            rec["bind"]["因子规划"] = freeze_plan(rec["plan"], reference)
            rec["bind"]["因子规划"]["当前会话路径"] = original["当前会话路径"]

            plans[story.故事线编号].expand(
                story, rec["plan"], rules, rec["persona"]["package_tier"]
            )
        from scripts.usage_demo import extend_demo
        item["运行关联"] = extend_demo(story,rec["persona"])
        extend_demo(rec["story"],rec["persona"])
        previous=rec["bind"]["因子规划"]["当前会话路径"]
        rec["bind"]["因子规划"]=freeze_plan(rec["plan"],rec["story"])
        rec["bind"]["因子规划"]["当前会话路径"]=previous
        item.pop("门禁审核", None)
        item["六维绑定明细"] = rec["bind"]
        pb.update(六维需求=rec["bind"]["需求"], 六维支持=rec["bind"]["支持"])
        item["动态样本"] = DynamicStory.model_validate(story.model_dump()).model_dump()
    return items


if __name__ == "__main__":
    publish_batch5_to_studio(bundle=build(), run_id=RUN)
