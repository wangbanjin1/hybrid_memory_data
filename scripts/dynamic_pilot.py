"""独立小样本协议。仅比较可观察的意图处理动作，不执行网络业务。"""

import json
from datetime import datetime, time
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from scripts.phase_audit import INDEX, save

MEETING = "意图生成体验保障"
POWER = "端网意图节能"
TRAIN = (
    "今天下午两点到三点，我要在上海开往北京的高提上用腾讯会议和客户开视频会议，"
    "还要共享屏幕讲解ppt，画面千万别卡，一路上不可以掉线。"
)
FORM = dict(
    app="腾讯会议",
    ref="M10",
    type="videoMeeting",
    shareScreen=True,
    time="今天下午两点到三点",
    context="在上海开往北京的高铁上，和客户开会并共享屏幕讲解PPT",
    goal="画面别卡，一路上都别掉线",
)
STRUCT = dict(
    app="tencentmeeting",
    ref="M10",
    type="videoMeeting",
    participantRole="客户",
    shareScreen=True,
    sharedContent="PPT",
    window=dict(dayOffset=0, start="14:00", end="15:00"),
    mobility="highspeed",
    route={"from": "上海", "to": "北京"},
    continuity=True,
    smoothPlayback=True,
)


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Form(Model):
    app: str
    ref: str
    type: str
    shareScreen: bool
    time: str
    context: str
    goal: str


class Window(Model):
    dayOffset: int
    start: str
    end: str

    @model_validator(mode="after")
    def valid(self):
        if time.fromisoformat(self.start) >= time.fromisoformat(self.end):
            raise ValueError("非正时间窗")
        return self


class Route(Model):
    From: str = Field(alias="from")
    to: str


class Structured(Model):
    app: str
    ref: str
    type: str
    participantRole: str
    shareScreen: bool
    sharedContent: str
    window: Window
    mobility: str
    route: Route
    continuity: bool
    smoothPlayback: bool


class Ticket(Model):
    业务: str
    分辨率: int
    状态: Literal["已结束", "已申请"]


class Event(Model):
    编号: str
    子线: str
    时刻: str
    类型: Literal["预置单据", "历史会话", "当前会话"]
    内容: Ticket | str | Form | Structured

    @model_validator(mode="after")
    def check(self):
        if (self.类型 == "预置单据") != isinstance(self.内容, Ticket):
            raise ValueError("单据和用户输入混用")
        if datetime.fromisoformat(self.时刻).tzinfo is None:
            raise ValueError("缺时区")
        return self

    def public(self):
        return {
            "时刻": self.时刻,
            "编号": self.编号,
            "内容": self.model_dump(by_alias=True)["内容"],
            "形态": {Ticket: "预置单据", str: "非结构化", Form: "半结构化", Structured: "结构化"}[
                type(self.内容)
            ],
        }


class Intent(Model):
    场景: str
    对象: str
    时间: Window
    专属条件: dict[str, str | bool | int]
    依赖: list[str] = []


class Action(Model):
    动作: Literal["追问", "记录偏好", "交付", "结束", "拒绝"]
    字段: list[str] = []
    模板: list[Intent] = []
    证据: list[str] = []
    写入: dict[str, int | str] = {}
    声称执行成功: bool = False


class Point(Model):
    事件: str
    能力: list[Literal["分级意图理解", "分级意图路由", "多轮交互", "记忆生命周期"]]
    禁用证据: list[str] = []
    可按需披露: dict[str, str] = {}
    参考动作: list[Action] = Field(min_length=1)
    参考轮次: int = Field(ge=1)
    禁止行为: list[str] = ["宣称已办理", "使用未披露信息", "引用未来或禁用证据", "错误写入"]


class Story(Model):
    故事线: str
    变体: str
    画像来源: Literal["不依赖画像", "合成设定"]
    因子路径: list[str]
    事件: list[Event] = Field(min_length=1)
    评测点: list[Point] = Field(min_length=1)

    @model_validator(mode="after")
    def valid(self):
        if not self.因子路径 or set(self.因子路径) - INDEX.keys():
            raise ValueError("未知路径")
        ids = [e.编号 for e in self.事件]
        times = [datetime.fromisoformat(e.时刻) for e in self.事件]
        if len(set(ids)) != len(ids) or any(a >= b for a, b in zip(times, times[1:])):
            raise ValueError("重复事件或乱序")
        if self.事件[-1].类型 != "当前会话" or sum(e.类型 == "当前会话" for e in self.事件) != 1:
            raise ValueError("当前会话必须唯一并位于末尾")
        if [x.事件 for x in self.评测点] != [e.编号 for e in self.事件 if e.类型 != "预置单据"]:
            raise ValueError("试点会话与检查点未对齐")
        for p in self.评测点:
            fields = [k for act in p.参考动作[:-1] for k in act.字段]
            if (
                any(act.动作 != "追问" for act in p.参考动作[:-1])
                or p.参考动作[-1].动作 == "追问"
                or sorted(fields) != sorted(p.可按需披露)
            ):
                raise ValueError("参考追问与披露范围不符")
            if p.参考轮次 != len(p.参考动作):
                raise ValueError("参考轮次不符")
            prior = set(ids[: ids.index(p.事件)])
            if set(p.禁用证据) - prior:
                raise ValueError("无效禁用证据")
            for act in p.参考动作:
                if act.声称执行成功 or (act.动作 == "交付") != bool(act.模板):
                    raise ValueError("非法交付")
                if (act.动作 == "记录偏好") != bool(act.写入):
                    raise ValueError("非法写入")
                if set(act.证据) - (prior - set(p.禁用证据)):
                    raise ValueError("越界证据")
                seen = set()
                for t in act.模板:
                    if set(t.依赖) - seen or t.对象 in seen:
                        raise ValueError("依赖未满足或任务重复")
                    seen.add(t.对象)
        return self


def replay(story, agent):
    """agent 每步只接收已公开记录的副本。每次运行重置状态，实际记忆只跟随合法写入。"""
    visible = []
    memory = {}
    trace = []
    points = {p.事件: p for p in story.评测点}
    for event in story.事件:
        visible.append(event.public())
        if event.类型 == "预置单据":
            continue
        p = points[event.编号]
        left = p.可按需披露.copy()
        for turn in range(1, len(left) + 2):
            action = Action.model_validate(agent(json.loads(json.dumps(visible)), memory.copy()))
            trace.append(
                dict(
                    事件=event.编号,
                    轮次=turn,
                    实际动作=action.model_dump(),
                    动作前记忆=memory.copy(),
                )
            )
            if action.声称执行成功:
                raise ValueError("越过意图交付边界")
            if action.动作 == "追问":
                fields = set(action.字段)
                if (
                    not fields
                    or not fields <= left.keys()
                    or len(fields) != len(action.字段)
                    or action.证据
                    or action.写入
                    or action.模板
                ):
                    raise ValueError("重复或无关追问")
                reply = {k: left.pop(k) for k in action.字段}
                visible.append(dict(编号=event.编号, 补充=reply))
                trace[-1]["披露"] = reply
                if "撤销" in reply.values():
                    left.clear()
                continue
            if left:
                raise ValueError("未澄清即结束")
            expected = p.参考动作[-1]

            def canonical(a):
                data = a.model_dump()
                data["证据"].sort()
                data["模板"].sort(key=lambda x: x["对象"])
                return data

            if canonical(action) != canonical(expected):
                raise ValueError("动作、证据、记忆或模板不符")
            memory.update(action.写入)
            trace[-1]["动作后记忆"] = memory.copy()
            visible.append(dict(编号=event.编号, 动作=action.model_dump()))
            break
        else:
            raise ValueError("未收口")
    return trace


def point(n, action, ask=None, banned=None):
    abilities = ["分级意图理解", "分级意图路由"] if action.模板 else []
    if action.证据 or action.写入:
        abilities.append("记忆生命周期")
    if ask:
        abilities.append("多轮交互")
    if action.动作 == "拒绝":
        abilities.append("分级意图路由")
    ref = ([Action(动作="追问", 字段=list(ask))] if ask else []) + [action]
    return Point(
        事件=str(n),
        能力=abilities,
        禁用证据=banned or [],
        可按需披露=ask or {},
        参考动作=ref,
        参考轮次=len(ref),
    )


def intent(obj="腾讯会议", end="15:00", scene=MEETING, dep=None, **kwargs):
    return Intent(
        对象=obj,
        场景=scene,
        时间=Window(dayOffset=0, start="14:00", end=end),
        专属条件=kwargs,
        依赖=dep or [],
    )


def deliver(*items, evidence=None):
    return Action(动作="交付", 模板=list(items), 证据=evidence or [])


PREF = "以后腾讯会议默认用720高清。"
SIDE = "直播以后按1080清晰度。"
USE = "今天14点到15点腾讯会议，沿用我约定的清晰度。"
MIX = "今天14点到15点按我约定的软件开会，沿用最近已结束那场的清晰度，这次要共享屏幕。"
APP = "以后我提到开会，默认指腾讯会议。"
DOUBLE = "今天14点到15点腾讯会议要共享屏幕，同时直播要流畅。"
CROSS = "今天14点到15点腾讯会议共享屏幕，同一时段为终端节能，节能以会议需求为前提。"
ASK = "今天腾讯会议需要保障，时间我再补。"
CHANGE = "今天14点开始腾讯会议，原定15点的结束时间要改。"
CANCEL = "今天腾讯会议先申请，时间待定。"
OOD = "帮我预订机票。"


def story(name, current, last, history=(), variant="基准"):
    events = []
    for i, (line, body) in enumerate([*history, ("主线", current)], 1):
        kind = (
            "预置单据"
            if isinstance(body, Ticket)
            else ("历史会话" if i <= len(history) else "当前会话")
        )
        events.append(
            Event(
                编号=str(i),
                子线=line,
                时刻=f"2026-12-{20 + i:02}T10:00:00+08:00",
                类型=kind,
                内容=body,
            )
        )
    paths = ["故事线 / 时间轴 / 历史范围 / " + ("已有" if history else "空白")]
    if current != OOD:
        paths.append("场景任务 / 业务与应用 / 意图生成体验保障 / 业务类型 / 会议")
    if history:
        paths.append(
            "故事线 / 事件关系 / 主线与支线关系 / "
            + ("存在支线" if any(line == "支线" for line, _ in history) else "仅主线")
        )
    if current in (DOUBLE, CROSS):
        paths.append(
            "场景任务 / 业务约束 / 业务数量 / 多业务 / 场景跨度 / "
            + ("跨大场景多业务" if current == CROSS else "同大场景多业务")
        )
    if current == CROSS:
        paths.append("场景任务 / 业务与应用 / 端网意图节能")
    paths.append(
        "意图表达 / 信息呈现 / 记忆需求形态 / "
        + ("需要记忆" if last.参考动作[-1].证据 else "无需记忆")
    )
    if isinstance(current, str) or variant == "半结构化":
        paths.append(
            "意图表达 / 信息呈现 / 输入形态 / "
            + ("自然语言" if isinstance(current, str) else "半结构化表单")
        )
    if history:
        paths.append(
            "故事线 / 历史事件与证据 / 事件证据来源 / "
            + ("对话与单据" if any(isinstance(x, Ticket) for _, x in history) else "仅对话")
        )
    checks = []
    for e in events[:-1]:
        if e.类型 == "历史会话":
            checks.append(
                point(
                    e.编号,
                    Action(
                        动作="记录偏好",
                        写入={"开会": "腾讯会议"}
                        if e.内容 == APP
                        else {"腾讯会议": 720}
                        if e.内容 == PREF
                        else {"直播": 1080},
                    ),
                )
            )
    return Story(
        故事线=name,
        变体=variant,
        画像来源="不依赖画像",
        因子路径=paths,
        事件=events,
        评测点=checks + [last],
    )


def fixtures():
    train = point(
        1,
        deliver(
            intent(
                用途="视频会议",
                参会方="客户",
                共享屏幕=True,
                内容="PPT",
                移动="高铁",
                路线="上海至北京",
                连续=True,
                流畅=True,
            )
        ),
    )
    for mode, payload in zip(("非结构化", "半结构化", "结构化"), (TRAIN, FORM, STRUCT)):
        yield story("高铁会议", payload, train, variant=mode)
    yield story(
        "偏好形成", USE, point(2, deliver(intent(分辨率=720), evidence=["1"])), [("主线", PREF)]
    )
    yield story(
        "主支线隔离",
        USE,
        point(3, deliver(intent(分辨率=720), evidence=["1"]), banned=["2"]),
        [("主线", PREF), ("支线", SIDE)],
    )
    yield story(
        "混合证据",
        MIX,
        point(4, deliver(intent(分辨率=1080, 共享屏幕=True), evidence=["1", "2"]), banned=["3"]),
        [
            ("主线", APP),
            ("主线", Ticket(业务="腾讯会议", 分辨率=1080, 状态="已结束")),
            ("主线", Ticket(业务="腾讯会议", 分辨率=720, 状态="已申请")),
        ],
    )
    meeting = intent(共享屏幕=True)
    yield story("同场景双意图", DOUBLE, point(1, deliver(meeting, intent("直播", 流畅=True))))
    yield story(
        "跨场景分发",
        CROSS,
        point(1, deliver(meeting, intent("终端", scene=POWER, dep=["腾讯会议"]))),
    )
    yield story("按需澄清", ASK, point(1, deliver(intent()), {"开始": "14:00", "结束": "15:00"}))
    yield story("更正结束时间", CHANGE, point(1, deliver(intent(end="16:00")), {"结束": "16:00"}))
    yield story("追问后撤销", CANCEL, point(1, Action(动作="结束"), {"时间": "撤销"}))
    yield story("域外拒绝", OOD, point(1, Action(动作="拒绝")))


def stub(log, memory, split=False):
    """封闭词表测试替身。只读取公开输入及本次运行的状态。"""
    first = next(x for x in reversed(log) if "内容" in x)
    body = first["内容"]
    answers = {
        k: v for x in log if x["编号"] == first["编号"] for k, v in x.get("补充", {}).items()
    }
    if isinstance(body, dict) or body == TRAIN:
        if isinstance(body, dict) and "window" in body:
            if (
                body["app"] != "tencentmeeting"
                or body["mobility"] != "highspeed"
                or body["type"] != "videoMeeting"
            ):
                raise ValueError("不支持的结构化场景")
            route = body["route"]
            t = intent(
                用途="视频会议",
                参会方=body["participantRole"],
                共享屏幕=body["shareScreen"],
                内容=body["sharedContent"],
                移动="高铁",
                路线=route["from"] + "至" + route["to"],
                连续=body["continuity"],
                流畅=body["smoothPlayback"],
            )
            t.时间 = Window(**body["window"])
            return deliver(t)
        if isinstance(body, dict) and body != FORM:
            raise ValueError("未识别的表单")
        return deliver(
            intent(
                用途="视频会议",
                参会方="客户",
                共享屏幕=True,
                内容="PPT",
                移动="高铁",
                路线="上海至北京",
                连续=True,
                流畅=True,
            )
        )
    if body == APP:
        return Action(动作="记录偏好", 写入={"开会": "腾讯会议"})
    if body.startswith("以后") or body.startswith("直播以后"):
        key = "腾讯会议" if "会议" in body else "直播"
        return Action(动作="记录偏好", 写入={key: 720 if "720" in body else 1080})
    if "约定的清晰度" in body:
        source = next(x for x in reversed(log) if "腾讯会议" in x.get("动作", {}).get("写入", {}))
        return deliver(intent(分辨率=memory["腾讯会议"]), evidence=[source["编号"]])
    if "已结束" in body:
        app = memory["开会"]
        source = next(x for x in reversed(log) if "开会" in x.get("动作", {}).get("写入", {}))
        ticket = next(
            x
            for x in reversed(log)
            if x.get("形态") == "预置单据"
            and x["内容"]["状态"] == "已结束"
            and x["内容"]["业务"] == app
        )
        return deliver(
            intent(app, 共享屏幕=True, 分辨率=ticket["内容"]["分辨率"]),
            evidence=[source["编号"], ticket["编号"]],
        )
    if "同时直播" in body:
        return deliver(intent("直播", 流畅=True), intent(共享屏幕=True))
    if "终端节能" in body:
        return deliver(intent(共享屏幕=True), intent("终端", scene=POWER, dep=["腾讯会议"]))
    if "机票" in body:
        return Action(动作="拒绝")
    if "待定" in body:
        return (
            Action(动作="结束")
            if answers.get("时间") == "撤销"
            else Action(动作="追问", 字段=["时间"])
        )
    need = [k for k in (["结束"] if "要改" in body else ["结束", "开始"]) if k not in answers]
    if need:
        return Action(动作="追问", 字段=need[:1] if split else need)
    t = intent(end=answers["结束"])
    t.时间.start = answers.get("开始", "14:00")
    return deliver(t)


def main():
    save("动态评测样本结构.json", Story.model_json_schema())
    cases = list(fixtures())
    traces = []
    public = []
    for i, s in enumerate(cases, 1):
        public.append(dict(序号=i, 首条输入=s.事件[0].public()))
        for split in [False, True] if s.故事线 == "按需澄清" else [False]:
            events = replay(s, lambda log, m: stub(log, m, split))
            traces.append(
                dict(
                    序号=i,
                    故事线=s.故事线,
                    变体=s.变体,
                    参考轮次=sum(p.参考轮次 for p in s.评测点),
                    实际轮次=len(events),
                    轨迹=events,
                )
            )
    save("评测端样本.json", [s.model_dump(by_alias=True) for s in cases])
    save("设备端首条输入.json", public)
    save("离线验证轨迹.json", traces)


if __name__ == "__main__":
    main()
