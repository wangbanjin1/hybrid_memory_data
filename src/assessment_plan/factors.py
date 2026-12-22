"""Finite experiment grids over the four dimensions. No instance materialization."""

import json
from itertools import product
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / "configs"


def read(name):
    return json.loads((ROOT / name).read_text(encoding="utf8"))


CONFIG = read("assessment_plan/factors.json")
TASKS = read("assessment_plan/tasks.json")
DEFAULT = read("default.json")
RULES = DEFAULT["business_rules"]
DOMAINS = CONFIG["domains"]
COUNTS = {"有效重复次数", "干扰事件数量", "历史回溯距离", "简称对应对象数"}
METRICS = dict(
    zip(
        DOMAINS["参数类型"],
        [
            "resolution",
            "bitrate_kbps",
            "rtt_ms",
            "loss_ratio",
            "stall_ratio",
            "jitter_ms",
            "buffer_ms",
        ],
        strict=True,
    )
)


def grid(axes):
    """Enumerate a bounded user-supplied grid, deduplicating each axis."""
    values = []
    for key, options in axes.items():
        if key not in DOMAINS or not isinstance(options, list) or not options:
            raise ValueError(f"未知因子或取值列表为空 {key}")
        for value in options:
            if key in COUNTS:
                valid = type(value) is int and value >= 0
            else:
                valid = value in DOMAINS[key]
            if not valid:
                raise ValueError(f"取值不在域内 {key}={value}")
        values.append(dict.fromkeys(options))
    for row in product(*values):
        yield dict(zip(axes, row))


def invalid(f, profile):
    """Return reasons. Deliberate invalid-business probes need an explicit negative label."""
    for key, allowed in profile.get("allow", {}).items():
        if key not in DOMAINS:
            raise ValueError(key)
        if key in f and f[key] not in allowed:
            yield f"用户画像不允许 {key}={f[key]}"
    for key in ("目标应用", "子业务类型", "交互模式", "P2", "P3"):
        if key not in f:
            yield "缺少 " + key
    app = RULES["app_catalog"].get(f.get("目标应用"))
    if not app:
        return
    sub = f.get("子业务类型")
    wrong = sub not in app["sub_services"]
    if wrong != (f.get("业务合法性") == "应用与用途不匹配"):
        yield "应用与用途不符或负例标签错误"
    if "参数类型" in f and sub:
        rule = business_constraints(f, profile)
        metric = METRICS[f["参数类型"]]
        unsupported = metric not in rule["required"] + rule["optional"]
        if unsupported != (f.get("参数合法性") == "业务不支持"):
            yield "指标适用范围与正负例不符"
    if f.get("业务数量") == "单业务" and "业务组合" in f:
        yield "单业务不能设置多业务组合"
    if f.get("参数适用范围") in ("多业务共享", "各业务独立") and f.get("业务数量") != "多业务":
        yield "参数范围要求多业务"
    if f.get("参数适用范围") == "分时段配置" and f.get("时间段数量") != "多时间段":
        yield "分时段配置需要多个时间段"
    if f.get("时间合法性") == "时长矛盾" and f.get("时间要素组合") != "三项齐全":
        yield "时长矛盾需要起止时间和时长"
    mode = f.get("交互模式", "")
    # The registered closing task also covers social turns during cancellation.
    if f.get("P2") in ("P2_025", "P2_026") and mode not in ("I1.4", "I2.8", "I2.11"):
        yield "单独问候或告别需社交模式"
    if f.get("P2") == "P2_006" and mode == "I1.1":
        yield "假设性咨询不是直接办理"
    if "会话长度" in f and mode and f["会话长度"][0] != mode[1]:
        yield "会话长度与交互模式冲突"
    if mode == "I1.1" and f.get("P3") in {"P3_005", "P3_011", "P3_012"}:
        yield "单轮直述和跨会话指代不符"
    if (
        mode == "I1.3"
        and f.get("P3") in {"P3_002", "P3_003"}
        and f.get("P5") not in ("P5_009", "P5_010", "P5_011")
    ):
        yield "历史复用需明确历史线索或省略信息"
    if mode == "I1.2" and f.get("业务数量") == "单业务":
        yield "多业务模式与单业务冲突"
    if f.get("业务合法性") == "白名单外" and f.get("P2") not in (
        "P2_010",
        "P2_011",
        "P2_027",
        "P2_033",
    ):
        yield "白名单外业务需配套越界表达"
    if f.get("业务组合") == "同应用多用途" and len(app["sub_services"]) < 2:
        yield "应用没有多个子业务"
    if f.get("事件执行状态") in ("仅咨询", "待执行") and f.get("有效重复次数", 0):
        yield "未执行的目标事件不能累计有效使用次数"
    if f.get("事件证据来源") == "仅单据" and f.get("事件执行状态") == "仅咨询":
        yield "仅咨询缺少对话证据"
    if not profile.get("allow_review") and set(f.values()).intersection(CONFIG["review"]):
        yield "表达因子尚待审核"
    if f.get("事件执行状态") in ("仅咨询", "待执行") and "实际运行结果" in f:
        yield "未执行无运行结果"
    source = f.get("事件证据来源")
    if source == "仅单据" and f.get("简称对应对象数") and f.get("初始个人约定", "无") == "无":
        yield "新简称绑定需要对话证据"
    if source in ("仅对话", "仅单据") and any(k in f for k in ("跨源事件关联", "多源证据关系")):
        yield "单源不能设置跨源关系"
    if source == "仅单据" and f.get("场所识别线索") in ("仅场所名", "两者都有"):
        yield "单据不含场所名"
    if source == "仅对话" and f.get("场所识别线索") in ("仅基站", "两者都有"):
        yield "对话不含基站编号"
    if "多源证据关系" in f and f.get("跨源事件关联", "同一场次") != "同一场次":
        yield "不同场次不可比较同一属性"
    if f.get("主线与支线关系") == "仅主线" and ("支线触发原因" in f or "支线后续变化" in f):
        yield "无支线"
    if f.get("临时变更叠加", "无叠加") != "无叠加" and f.get("变更期限") != "限期":
        yield "叠加需要限期变更"
    if f.get("偏好变化方式") == "保持" and "变更期限" in f:
        yield "保持与变更冲突"
    if "干扰事件类型" in f and (f["干扰事件类型"] == "无") != (not f.get("干扰事件数量", 0)):
        yield "干扰类型和数量不一致"
    if f.get("周期粒度", "无固定周期") == "无固定周期" and any(
        k in f for k in ("周期适用日期", "周期内时间浮动", "周期缺失")
    ):
        yield "无周期时不选周期修饰"
    if f.get("历史范围") == "空白" and (
        "变更期限" in f
        or f.get("偏好变化方式", "保持") != "保持"
        or f.get("有效重复次数")
        or f.get("初始偏好", "无") != "无"
        or f.get("初始个人约定", "无") != "无"
        or f.get("初始处理经验", "无") != "无"
        or f.get("事件执行状态") in ("生效中", "已结束")
        or f.get("简称对应对象数")
    ):
        yield "目标范围空白与已有记录冲突"
    if f.get("历史异常") == "被动降质" and f.get("配置选择方式", "被动调整") != "被动调整":
        yield "被动降质与自主选择冲突"


def business_constraints(f, profile):
    app = RULES["app_catalog"][f["目标应用"]]
    biz = app.get("sub_service_business_override", {}).get(f["子业务类型"], app["business_id"])
    rule = RULES["businesses"][biz]
    package = RULES["packages"][profile.get("package", "normal")]
    cap = package["max_resolution_by_business"].get(biz)
    required = rule.get("required_kqi_by_sub_service", {}).get(
        f["子业务类型"], rule["required_kqi"]
    )
    optional = [v for v in rule["optional_kqi"] if v not in required]
    levels = rule["resolutions"] if "resolution" in required + optional else []
    return dict(
        business=biz,
        required=required,
        optional=optional,
        max_resolution=cap if levels else None,
        legal_resolutions=[r for r in levels if not cap or r <= cap],
    )


def span_days(f, next_period=False):
    """Calendar lower bound only. Actual dates are deliberately left open."""
    count = f.get("有效重复次数", 0)
    if not count:
        return 0
    gaps = {"单次缺失": 1, "连续缺失": 2, "间断缺失": 2}.get(f.get("周期缺失"), 0)
    n = count - 1 + gaps + int(next_period)
    unit = f.get("周期粒度")
    if unit == "周":
        return 7 * n
    if unit == "月":
        years, months = divmod(n, 12)
        lengths = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31] * 2
        return years * 365 + min(sum(lengths[i : i + months]) for i in range(12))
    if unit == "日":
        days = {"仅工作日": 5, "仅周末": 2}.get(f.get("周期适用日期"), 7)
        return n // days * 7 + n % days
    return 0
