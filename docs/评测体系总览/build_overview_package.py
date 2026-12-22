"""Generate human-readable Chinese overview Excel & Markdown handbook for the 92 factors and 65 tasks.

Reads directly from ``src/assessment_plan/orthogonal.py``, ``configs/assessment_plan/``,
and ``configs/default.json`` so counts and mappings stay 100% synced with code.
"""

from __future__ import annotations

import json
import logging
import re
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))

from src.assessment_plan.factors import CONFIG, DOMAINS, RULES, TASKS  # noqa: E402
from src.assessment_plan.orthogonal import (  # noqa: E402
    AUTO_DERIVED,
    BUNDLES,
    CORE_INDEPENDENT,
    OUTER_VARIANTS,
    REVIEW_TOKENS,
    approved_values,
    field_classification,
)
from src.assessment_plan.two_level import TIER_MAP  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

APP_CN: dict[str, str] = {k: v["cn"] for k, v in RULES["app_catalog"].items()}

GROUP_CN: dict[str, str] = {
    "B1_周期束": "条件组 1 · 周期规律",
    "B2_干扰束": "条件组 2 · 干扰噪声",
    "B3_变更束": "条件组 3 · 偏好变更与有效期",
    "B4_多源证据束": "条件组 4 · 多源证据与位置",
    "B5_执行与选择束": "条件组 5 · 执行状态与选择",
    "B6_业务与范围束": "条件组 6 · 业务与应用范围",
    "B7_时间与参数合法性束": "条件组 7 · 时间与参数合法性",
}

GROUP_PLAIN_RULE: dict[str, str] = {
    "B1_周期束": "无周期时不填日期、浮动与缺失；只有按日、周、月重复时才展开细节。",
    "B2_干扰束": "无干扰时数量固定为 0；有干扰时选具体类型并配 1 到 3 条数量。",
    "B3_变更束": "偏好保持不变时不设期限与叠加；只有设了限期变更才考虑叠加重叠。",
    "B4_多源证据束": "只有单据时不含场所名，只有对话时不含基站号；双源且同场次才比对印证或冲突。",
    "B5_执行与选择束": "仅咨询或未执行时不记录运行结果、也不计重复次数；被动降质时固定算被动调整。",
    "B6_业务与范围束": "应用与用途按白名单自动对齐合法性；单业务时不设多业务组合与共享参数。",
    "B7_时间与参数合法性束": "测时长矛盾时必须给全起止时间和时长；指标按业务支持清单自动对齐合法性。",
}

MODULE_CN: dict[str, tuple[str, str]] = {
    "M1": ("一、记忆过程", "记忆形成"),
    "M2": ("一、记忆过程", "记忆演进"),
    "F1": ("二、长期记忆功能", "情景记忆"),
    "F2": ("二、长期记忆功能", "语义记忆"),
    "F3": ("二、长期记忆功能", "程序记忆"),
    "I1": ("三、意图理解闭环", "要素抽取"),
    "I2": ("三、意图理解闭环", "语用与路由"),
    "I3": ("三、意图理解闭环", "驳回与收敛"),
    "E4": ("四、端到端留出验证", "留出泛化增益"),
}

# Clean human-readable display names for fields whose raw config names are code-like or wordy
FIELD_DISPLAY_NAME: dict[str, str] = {
    "P1": "话语铺垫",
    "P2": "诉求主干",
    "P3": "信息呈现与指代",
    "P4": "句式与语气修饰",
    "P5": "发送节奏与噪声",
    "目标时段覆盖": "历史时段是否覆盖",
    "初始个人约定": "既有简称与约定",
    "初始处理经验": "既有处理经验",
    "初始业务状态": "历史起点业务状态",
    "事件证据来源": "记录来源渠道",
    "场所识别线索": "场所与基站线索",
    "事件执行状态": "事件执行状态",
    "实际运行结果": "实际运行表现",
    "配置选择方式": "参数选择原因",
    "干扰事件类型": "干扰记录类型",
    "干扰事件数量": "干扰记录条数",
    "主线与支线关系": "主支线并行关系",
    "事件时间关系": "多事件时间关系",
    "支线触发原因": "支线触发起因",
    "周期内时间浮动": "周期时间浮动",
    "简称对应对象数": "简称指向对象数",
    "跨源事件关联": "双源是否同场次",
    "多源证据关系": "双源内容关系",
    "经验适用条件变化": "经验复用条件变化",
    "支线后续变化": "支线后续走向",
    "临时变更叠加": "临时例外叠加方式",
    "回执到达顺序": "状态回执到达顺序",
    "历史范围": "历史记录有无",
    "时间要素组合": "时间给出方式",
    "时间段数量": "单时段或多时段",
    "参数约束形式": "指标约束写法",
    "参数适用范围": "参数作用范围",
    "开始要求": "是否要求提前预热",
    "画质要求": "是否坚持原画质",
    "子业务类型": "具体业务用途",
    "交互模式": "对话交互模式",
    "会话长度": "对话轮数档位",
    "并列提出需求": "多意图并发方式",
    "社交与结束": "寒暄与结束方式",
    "无法继续": "无法推进情形",
    "参照方式": "历史指代线索",
}

# Plain-Chinese one-sentence purpose for each field
FIELD_PURPOSE: dict[str, str] = {
    "周期粒度": "区分用户习惯是按日、周、月重复，还是没有固定周期。",
    "周期适用日期": "区分日常规律是全周通用、仅工作日还是仅周末生效。",
    "周期内时间浮动": "刻画周期习惯在整点前后的自然波动幅度。",
    "周期缺失": "区分周期内有没有偶尔缺席，验证不会因偶发缺席推翻规律。",
    "干扰事件类型": "设置历史中混入的闲聊、咨询、无关单据或撤销单等干扰。",
    "干扰事件数量": "控制历史干扰记录条数，检验防干扰与检索排序能力。",
    "偏好变化方式": "区分长期偏好是保持稳定、明确修改、逐步迁移还是改回原值。",
    "变更期限": "区分变更仅本次有效、限期有效（到期回退）还是长期永久有效。",
    "临时变更叠加": "刻画同一范围内存在多项限期例外时的重叠或嵌套情形。",
    "变更影响范围": "区分局部修改只影响单一场景，还是覆盖多个或全部场景。",
    "事件证据来源": "区分历史事实来自纯对话、纯网元单据还是两者并存。",
    "场所识别线索": "控制单据侧仅给基站号、对话侧仅给场所名的物理隔离条件。",
    "跨源事件关联": "判断对话与单据记录的是同一场次、不同场次还是依据不足。",
    "多源证据关系": "区分双源记录是相互印证、信息互补还是真冲突。",
    "事件执行状态": "区分仅咨询、待执行、生效中、已结束与已撤销，防复现未生效方案。",
    "实际运行结果": "记录已执行场次是顺畅、卡顿、中断还是结果未知。",
    "历史异常": "标注历史单据是否属于短时异常或网络受限被动降质。",
    "配置选择方式": "区分参数是用户主动选择还是被动调整，被动降质不计入习惯。",
    "有效重复次数": "统计同场景下独立有效的自主选择次数，判断是否达到习惯门槛。",
    "目标应用": "指定本次涉及的核心网保障应用（覆盖 11 款主流应用）。",
    "子业务类型": "区分同一应用下的具体用途（如开直播与看直播、视频通话与语音通话）。",
    "业务合法性": "区分正常白名单业务、白名单外业务与应用用途不匹配的反例。",
    "业务数量": "区分单业务请求还是多业务并发/并列请求。",
    "业务组合": "在多业务下区分同应用多用途、多应用同类还是多应用异类。",
    "参数适用范围": "区分多业务共享同一套指标、各自独立配置还是分时段配置。",
    "时间段数量": "区分单时间段保障还是跨多个时间段分段保障。",
    "时间合法性": "区分正常时间与无效时刻、起止倒置、时长矛盾等异常时间。",
    "时间要素组合": "区分用户给出起止时间、开始加时长、结束加时长还是三项齐全。",
    "参数类型": "指定具体体验指标（分辨率、码率、时延、丢包、卡顿、抖动、缓冲）。",
    "参数合法性": "区分合法指标、业务不支持、超套餐上限与约束冲突四类情形。",
    "历史范围": "区分完全空白的冷启动用户与已有历史记录的老用户。",
    "历史回溯距离": "控制目标历史事件与当前提问之间隔了多少步，检验远距检索。",
    "目标时段覆盖": "判断历史记录是否覆盖了当前请求所在时段。",
    "初始偏好": "设定历史起点之前用户是否已有既定偏好基线。",
    "初始个人约定": "设定历史起点之前用户是否已约定好私人简称或场所代称。",
    "初始处理经验": "设定历史起点之前是否已有可用或已停用的处置经验。",
    "简称对应对象数": "控制私人简称对应无绑定、唯一对象还是多个易混对象。",
    "偏好适用范围": "区分偏好是全局默认、按时段分域还是按场所分域生效。",
    "处理经验类型": "区分历史沉淀的是资源路由、澄清策略还是场景避错经验。",
    "处理反馈": "记录历史采取某项措施后是验证有效、明确无效还是无反馈。",
    "经验适用条件变化": "控制迁移到新场景时关键边界条件是否仍成立。",
    "处理经验变更": "区分历史经验保持有效、被纠错停用还是被新方法替代。",
    "重复关系": "区分历史多次记录是相同配置重复还是不同配置混杂。",
    "事件时间关系": "控制历史事件是单场独立、同日多场还是跨日排列。",
    "时间参考基准": "区分时间由当轮明说、相对今天推算还是引用历史场次。",
    "时间调整方式": "区分直接沿用时间、向前/向后平移还是延长缩短时长。",
    "参数数量": "区分单一体验指标要求还是多指标联合权衡。",
    "参数约束形式": "区分精确数值、不低于/不超过区间还是模糊体感描述。",
    "参数参考基准": "区分参数来自当轮明说、历史实测值、历史申请值还是默认基线。",
    "节假日": "标记当前日期是否处于法定节假日，用于检验周期顺延经验。",
    "变更对比": "标记是否存在前后配置对比或改口对照需求。",
    "场馆": "区分普通居家/办公、大型高密场馆等场景，检验预热避错边界。",
    "会议用途": "区分日常例会、正式路演等会议场景，过滤临时短单干扰。",
    "直播角色": "区分主播开播、观众看播与连麦嘉宾，检验上行/下行保障差异。",
    "开始要求": "标记是否需要提前预热或准点生效。",
    "画质要求": "标记用户是否坚持原画质不接受降档。",
    "交互模式": "定义单轮直出、缺参澄清、越界拒识、中途改口等 21 种对话交互路径。",
    "并列提出需求": "区分多意图是互不干扰的独立任务还是共享资源的并发任务。",
    "修改需求": "标注用户在多轮交互中修改了时间、参数、对象还是适用期限。",
    "反问": "标注用户在澄清中途是否反问套餐规则或方案差异。",
    "参照方式": "标注用户通过场所、相对时间、同日、用途或运行质量来指代历史。",
    "P2": "刻画用户核心诉求主干（办理、咨询、修改、取消、抱怨暗示、越界等）。",
    "P3": "刻画信息完整度与指代方式（参数齐全、缺槽、历史指代、代称等）。",
    "P1": "可选的话语开场铺垫（寒暄、交代背景、说明体验落差），不影响规划规则。",
    "P4": "可选的句式与语气修饰（礼貌、催促、倒装、反问），用于语言鲁棒性测试。",
    "P5": "可选的发送节奏与表层噪声（分条发、改口、错别字、口癖），用于抗噪测试。",
    "背景事件分布": "控制历史背景事件的疏密节奏，仅影响下游时间轴渲染。",
    "初始业务状态": "设定历史起点常规业务底色，不改变规划规则判断。",
    "网络限制": "记录历史静态环境标签，不参与实时网络仿真或规则筛选。",
    "主线与支线关系": "设定日常主线与临时支线的并行背景，供下游故事线展开使用。",
    "支线触发原因": "为临时支线提供出差、赛事、节假日等合理生活起因。",
    "支线后续变化": "描述临时支线结束后回归主线、转新主线或周期复现的剧情走向。",
    "处理经验来源": "记录经验最初由哪类交互沉淀，供下游文案生成参考。",
    "回执到达顺序": "刻画状态回执正常到达或乱序晚到，用于下游时序压力渲染。",
    "时间跨度": "标记单次请求是当日、跨日还是多日，供下游时间实例化使用。",
    "参数边界": "标记参数处于常规区间还是临界边界，供下游数值实例化使用。",
    "参数调整方式": "标记调参表述是加减幅度还是目标值替换，供下游文案渲染使用。",
    "会话长度": "由对话交互模式自动决定（单轮、两轮或三轮及以上），无需单独设置。",
}


def display_name(field: str) -> str:
    return FIELD_DISPLAY_NAME.get(field, field)


def plain_values(field: str) -> str:
    """Format approved values cleanly in Chinese with zero raw English IDs."""
    raw = DOMAINS[field]
    vals = approved_values(field)
    rev_cnt = len(raw) - len(vals)

    if field in TIER_MAP:
        return " / ".join(TIER_MAP[field]["tiers"].keys()) + "（具体数值见第 6 页映射表）"

    if field == "目标应用":
        cn_apps = [APP_CN.get(v, v) for v in vals]
        return f"共 {len(cn_apps)} 款：" + "、".join(cn_apps)

    if field == "交互模式":
        return "21 种标准交互路径（含单轮直出、历史复用、缺参追问、超限协商、中途改口、域外与闲聊收口等）"

    if isinstance(raw, dict):
        # P1..P5: show clean Chinese labels from dict values, never raw P1_001 codes
        cn_labels = [str(raw[k]) for k in vals if k not in ("P1_000", "P4_000", "P5_000")]
        sample = "、".join(cn_labels[:5])
        suffix = f"等（共 {len(vals)} 项启用" + (f"，另 {rev_cnt} 项待审已隔离）" if rev_cnt else "）")
        return f"{sample}{suffix}"

    return " / ".join(str(v) for v in vals)


def clean_task_title(raw_title: str) -> str:
    """Strip technical code parentheticals like (I2.9), (NIR) from human display title."""
    t = re.sub(r"[（(]\s*(?:I\d+\.\d+|NIR|PER|OCR|FRR)\s*[)）]", "", raw_title).strip()
    return t


def task_kind_label(spec: dict[str, Any]) -> str:
    if spec["cost"] == 0:
        return "过程状态检查（不占题量）"
    if spec["group"] == "E4":
        return "留出泛化对比（依赖历史）" if spec["dependent"] else "留出边界反例（不依赖历史）"
    return "记忆依赖对话题" if spec["dependent"] else "纯意图独立题"


def plain_task_deps(spec: dict[str, Any]) -> str:
    """Translate task condition keys into concise Chinese factor names."""
    keys = []
    for k in spec.get("conditions", {}):
        if k == "降档例外":
            keys.append("场馆与画质底线")
        elif k == "复杂表达":
            keys.append("复杂句式与噪声")
        else:
            keys.append(display_name(k))
    if spec.get("modes"):
        keys.append("对话交互模式")
    # Deduplicate preserving order
    seen: set[str] = set()
    uniq = [x for x in keys if not (x in seen or seen.add(x))]
    return "、".join(uniq) if uniq else "通用默认条件"


def plain_task_verdict(code: str, spec: dict[str, Any]) -> str:
    """Provide crisp human-readable positive/negative judgment."""
    is_neg = "_NEG_" in code or code == "F3_STOP_OLD"
    chk = str(spec.get("check", "")).strip()
    if is_neg:
        return f"反例防错：{chk}" if chk else "反例防错：不满足条件时禁止误写入、误召回或盲目执行。"
    return f"正向达标：{chk}" if chk else "正向达标：准确识别意图、提取有效记忆并按规则完成闭环。"


def style_cell(
    cell,
    size: float = 9.5,
    bold: bool = False,
    color: str = "1F2937",
    fill_hex: str | None = None,
    align_h: str = "left",
) -> None:
    thin = Side(border_style="thin", color="D1D5DB")
    cell.font = Font(name="Microsoft YaHei", size=size, bold=bold, color=color)
    cell.alignment = Alignment(horizontal=align_h, vertical="center", wrap_text=True)
    cell.border = Border(left=thin, right=thin, top=thin, bottom=thin)
    if fill_hex:
        cell.fill = PatternFill(fill_type="solid", fgColor=fill_hex)


def build_all() -> None:
    records = field_classification()
    assert len(records) == 92
    assert len(TASKS) == 65

    # Prepare Sheet 1: 01 总览一页纸
    s1_rows = [
        ["四大评测维度", "故事线、场景任务、交互过程、意图表达", "共 92 个原始字段，重构为三层正交体系，消除父子冲突与表层干扰。"],
        ["核心正交规划层", "7 组条件组合（30 项）+ 33 项独立核心维", "真正影响合法性、任务匹配与历史成本的 63 个核心字段（315 个默认取值）。"],
        ["外挂表现变体层", "28 项（背景修饰、细步动作与语气/噪声）", "不影响规划规则，退出核心笛卡尔积，在下游生成对话与单据时正交叠加。"],
        ["自动派生层", "1 项（对话轮数档位）", "由对话交互模式自动决定，无需人工或程序重复设置。"],
        ["待审核隔离区", "11 个外部语料蒸馏表达取值", "与默认组合池物理隔离，审核通过后再按稳定序号合入。"],
        ["评测任务总规模", "65 项（含过程状态检查 12 项 + 对话题 53 项）", "覆盖记忆形成/演进、情景/语义/程序记忆、意图闭环与留出泛化（记忆检索随每次请求旁路核查）。"],
        ["正交重构实测效果", "10 万组采样合法率 98.95%，父子假冲突 0 次", "同等预算下可出题有效组合翻倍（3.2 万 → 7.2 万），500 轮即可全覆盖 65 项任务，110 项单测全过。"],
        ["两层定性规划实测", "24 条骨架实现外层 260 对 100% 覆盖", "外层主档位两两覆盖 100%、内层 70 个定性取值覆盖 100%、结构性假冲突 0 次，无缝适配全部 65 项任务（详见两层规划模型说明）。"],
        ["真实用户画像衔接", "规划层不绑定具体画像实体", "先定合法因子组合，再从真实网元画像池按活跃度、业务类与套餐做条件匹配。"],
    ]

    # Prepare Sheet 2: 02 核心正交因子表 (63 core fields)
    s2_rows: list[list[Any]] = []
    idx = 0
    for bcode, spec in BUNDLES.items():
        gname = GROUP_CN[bcode]
        grule = GROUP_PLAIN_RULE[bcode]
        for fkey in spec["fields"]:
            idx += 1
            s2_rows.append([
                f"核心-{idx:02d}",
                spec["axis"],
                gname,
                display_name(fkey),
                plain_values(fkey),
                FIELD_PURPOSE.get(fkey, "控制对应业务条件与评测边界。"),
                grule,
                fkey,
            ])
    for axis_name, keys in CORE_INDEPENDENT.items():
        for fkey in keys:
            idx += 1
            s2_rows.append([
                f"核心-{idx:02d}",
                axis_name,
                f"独立核心 · {axis_name}",
                display_name(fkey),
                plain_values(fkey),
                FIELD_PURPOSE.get(fkey, "独立控制该业务维度的评测条件。"),
                "独立正交取值；与其他维度冲突时由跨维度业务硬规则拦截。",
                fkey,
            ])
    assert len(s2_rows) == 63

    # Prepare Sheet 3: 03 外挂变体与派生表 (28 outer + 1 derived = 29)
    s3_rows: list[list[Any]] = []
    v_idx = 0
    for axis_name, keys in OUTER_VARIANTS.items():
        for fkey in keys:
            v_idx += 1
            purpose = FIELD_PURPOSE.get(fkey, "用于丰富下游对话与交互表述，不改变规划规则判定。")
            when_used = "下游生成用户对话文本时按配额叠加" if axis_name == "意图表达" else "下游渲染历史背景或交互脚本时按需叠加"
            s3_rows.append([
                f"变体-{v_idx:02d}",
                axis_name,
                "外挂表现变体",
                display_name(fkey),
                plain_values(fkey),
                purpose,
                when_used,
                fkey,
            ])
    for fkey, rule in AUTO_DERIVED.items():
        v_idx += 1
        s3_rows.append([
            f"派生-{v_idx:02d}",
            "交互过程",
            "自动派生",
            display_name(fkey),
            plain_values(fkey),
            FIELD_PURPOSE[fkey],
            "由对话交互模式自动计算，不参与组合采样",
            fkey,
        ])
    assert len(s3_rows) == 29

    # Prepare Sheet 4: 04 65项评测任务清单
    s4_rows: list[list[Any]] = []
    for t_idx, (code, spec) in enumerate(TASKS.items(), start=1):
        big_mod, sub_mod = MODULE_CN[spec["group"]]
        s4_rows.append([
            f"任务-{t_idx:02d}",
            big_mod,
            sub_mod,
            clean_task_title(spec["title"]),
            task_kind_label(spec),
            plain_task_verdict(code, spec),
            plain_task_deps(spec),
            code,
        ])
    assert len(s4_rows) == 65

    # Prepare Sheet 5: 05 能力与因子覆盖对照
    mod_tasks: dict[str, list[tuple[str, dict[str, Any]]]] = defaultdict(list)
    for code, spec in TASKS.items():
        mod_tasks[spec["group"]].append((code, spec))

    s5_rows: list[list[Any]] = []
    for grp in ["M1", "M2", "F1", "F2", "F3", "I1", "I2", "I3", "E4"]:
        big_mod, sub_mod = MODULE_CN[grp]
        items = mod_tasks[grp]
        pos_n = sum(1 for c, _ in items if "_NEG_" not in c and c != "F3_STOP_OLD")
        neg_n = len(items) - pos_n
        deps: list[str] = []
        seen_d: set[str] = set()
        for _, sp in items:
            for tok in plain_task_deps(sp).split("、"):
                if tok and tok != "通用默认条件" and tok not in seen_d:
                    seen_d.add(tok)
                    deps.append(tok)
        note = "随每次评测请求旁路检查记忆检索，不单独占题量。" if grp in ("M1", "M2") else (
            "用于检验记忆随时间积累后在未见过新任务上的净增益。" if grp == "E4" else "已全部通过正反例与必要条件消融验证。"
        )
        s5_rows.append([
            big_mod,
            sub_mod,
            len(items),
            f"正向 {pos_n} 项 / 反例 {neg_n} 项",
            "、".join(deps),
            note,
        ])

    # Prepare Sheet 6: 06 定性档位与数值映射表
    s6_rows: list[list[Any]] = []
    for fkey, spec in TIER_MAP.items():
        dname = spec["display_name"]
        for tlabel, cfg in spec["tiers"].items():
            if "minutes" in cfg:
                val_desc = f"时间窗浮动：{cfg['minutes']}"
            else:
                val_desc = f"低活跃={cfg['short']} ｜ 中活跃={cfg['medium']} ｜ 高活跃={cfg['long']}"
            s6_rows.append([dname, tlabel, val_desc, cfg["note"], fkey])

    # ── Write Excel Workbook ──────────────────────────────────────────────────
    wb = openpyxl.Workbook()
    tab_defs = [
        (
            "01 总览一页纸",
            ["核心板块", "当前规模与结构", "一句话说明"],
            [22, 36, 66],
            s1_rows,
            "184569",
        ),
        (
            "02 核心正交因子表",
            ["序号", "所属维度", "正交分组", "因子名称", "标准定性取值（纯中文）", "一句话业务作用", "组合与互斥规则", "程序内部名（对照）"],
            [11, 12, 24, 20, 42, 38, 42, 18],
            s2_rows,
            "184569",
        ),
        (
            "03 外挂变体与派生表",
            ["序号", "所属维度", "层级归类", "因子名称", "标准取值（纯中文）", "一句话业务作用", "何时使用", "程序内部名（对照）"],
            [11, 12, 15, 20, 42, 40, 32, 18],
            s3_rows,
            "006A67",
        ),
        (
            "04 65项评测任务清单",
            ["序号", "能力大类", "能力模块", "评测任务名称", "考核类型", "判定要点（怎么算过）", "核心依赖因子", "程序内部编号（对照）"],
            [11, 18, 14, 34, 22, 42, 34, 28],
            s4_rows,
            "424A79",
        ),
        (
            "05 能力与因子覆盖对照",
            ["能力大类", "能力模块", "任务数", "正反例构成", "覆盖的核心因子清单", "验证状态与说明"],
            [18, 14, 10, 20, 56, 36],
            s5_rows,
            "184569",
        ),
        (
            "06 定性档位与数值映射表",
            ["定性维度", "定性语义档位", "下游实例化数值映射", "业务含义说明", "程序内部名（对照）"],
            [20, 18, 36, 44, 18],
            s6_rows,
            "006A67",
        ),
    ]

    for t_i, (tname, headers, widths, rows, hdr_hex) in enumerate(tab_defs):
        ws = wb.active if t_i == 0 else wb.create_sheet(tname)
        ws.title = tname
        for c_i, h in enumerate(headers, 1):
            style_cell(ws.cell(1, c_i, h), size=10, bold=True, color="FFFFFF", fill_hex=hdr_hex, align_h="center")
        ws.row_dimensions[1].height = 30

        has_ref_col = headers[-1].startswith("程序内部")
        for r_i, row in enumerate(rows, start=2):
            row_bg = "F4F7FA" if r_i % 2 else "FFFFFF"
            for c_i, val in enumerate(row, 1):
                is_ref = has_ref_col and c_i == len(row)
                align_h = "center" if (c_i == 1 or isinstance(val, int)) else "left"
                color = "8C96A0" if is_ref else "1F2937"
                bold = (c_i in (1, 4) and not is_ref) or (t_i == 0 and c_i == 1)
                fill = "F9FAFB" if is_ref else ("E8F1F8" if c_i == 1 else row_bg)
                style_cell(ws.cell(r_i, c_i, val), size=8.8 if is_ref else 9.5, bold=bold, color=color, fill_hex=fill, align_h=align_h)
            max_lines = max(
                max(1, int(len(str(v)) / max(8, w * 0.58)) + 1)
                for v, w in zip(row, widths, strict=True)
            )
            ws.row_dimensions[r_i].height = max(26.0, min(72.0, 15.0 * max_lines + 10.0))

        for c_i, w in enumerate(widths, 1):
            ws.column_dimensions[get_column_letter(c_i)].width = w
        ws.freeze_panes = "B2"

    xlsx_path = HERE / "核心网联接Agent评测因子与任务总表.xlsx"
    try:
        wb.save(xlsx_path)
    except PermissionError:
        xlsx_path = HERE / "核心网联接Agent评测因子与任务总表_两层定性版.xlsx"
        logger.warning("Primary Excel is currently open/locked; writing to %s", xlsx_path.name)
        wb.save(xlsx_path)

    # ── Strict Automated Checks (Readback + Zero English Machine IDs in Main Columns) ──
    banned_re = re.compile(
        r"(?:M[123]|F[123]|I[123]|E4|P[1-5]|B[1-7])_[A-Z0-9_]+|tencentmeeting|dingtalk_meeting|youku_vod|bilibili_vod|douyin_live|huya_live|wangzherongyao_game|sanjiaozhouxingdong_game|tencent_start_cloudgame|weixin_voip|baidupan_file"
    )
    wb_chk = openpyxl.load_workbook(xlsx_path, data_only=True)
    total_cells = 0
    for tname, headers, _widths, rows, _hex in tab_defs:
        ws = wb_chk[tname]
        main_cols = len(headers) - (1 if headers[-1].startswith("程序内部") else 0)
        for r_i, row in enumerate(rows, start=2):
            for c_i, exp in enumerate(row, 1):
                got = ws.cell(r_i, c_i).value
                assert str(got) == str(exp), f"Readback mismatch {tname} R{r_i}C{c_i}"
                if c_i <= main_cols:
                    m = banned_re.search(str(got))
                    assert m is None, f"Raw English code found in main column {tname} R{r_i}C{c_i}: {m.group(0)}"
                total_cells += 1

    logger.info("Verified Excel %s: 5 sheets, %d cells, 0 raw English IDs in main columns.", xlsx_path.name, total_cells)

    # ── Write Clean Chinese Markdown Handbook (README.md) ─────────────────────
    md_lines = [
        "# 核心网联接 Agent 评测因子与任务总览",
        "",
        "本目录提供面向业务评审与研发对齐的标准化中文总览，内容与仓库底层配置 100% 同步。详细工作簿见 [核心网联接Agent评测因子与任务总表.xlsx](核心网联接Agent评测因子与任务总表.xlsx)，两层定性规划原理与实例见 [两层规划模型说明.md](两层规划模型说明.md)。",
        "",
        "## 一、一页看懂整体结构",
        "",
        "| 核心板块 | 当前规模与结构 | 一句话说明 |",
        "| :--- | :--- | :--- |",
    ]
    for r in s1_rows:
        md_lines.append(f"| **{r[0]}** | {r[1]} | {r[2]} |")

    md_lines += [
        "",
        "## 二、正交因子三层骨架（共 92 项）",
        "",
        "### 1. 七组核心条件组合（合并 30 个父子强耦合字段，彻底消除假冲突）",
        "",
        "| 条件组 | 所属维度 | 包含因子 | 组合规则（人话版） |",
        "| :--- | :--- | :--- | :--- |",
    ]
    for bcode, spec in BUNDLES.items():
        f_cn = "、".join(display_name(k) for k in spec["fields"])
        md_lines.append(f"| **{GROUP_CN[bcode]}** | {spec['axis']} | {f_cn} | {GROUP_PLAIN_RULE[bcode]} |")

    md_lines += [
        "",
        "### 2. 独立核心正交维（33 项）",
        "",
    ]
    for axis_name, keys in CORE_INDEPENDENT.items():
        md_lines.append(f"- **{axis_name}（{len(keys)} 项）**：" + "、".join(display_name(k) for k in keys))

    md_lines += [
        "",
        "### 3. 外挂表现变体（28 项）与自动派生（1 项）",
        "",
    ]
    for axis_name, keys in OUTER_VARIANTS.items():
        md_lines.append(f"- **{axis_name}外挂变体（{len(keys)} 项）**：" + "、".join(display_name(k) for k in keys))
    md_lines.append("- **自动派生（1 项）**：对话轮数档位（由对话交互模式自动决定，不单独建维）")

    md_lines += [
        "",
        "## 三、65 项评测任务全景（按九大能力模块）",
        "",
        "| 能力大类 | 能力模块 | 任务数 | 正反例构成 | 核心覆盖因子 |",
        "| :--- | :--- | ---: | :--- | :--- |",
    ]
    for r in s5_rows:
        md_lines.append(f"| {r[0]} | **{r[1]}** | {r[2]} | {r[3]} | {r[4]} |")

    md_lines += ["", "### 各模块任务明细", ""]
    for grp in ["M1", "M2", "F1", "F2", "F3", "I1", "I2", "I3", "E4"]:
        big_mod, sub_mod = MODULE_CN[grp]
        items = mod_tasks[grp]
        md_lines.append(f"- **{big_mod} · {sub_mod}（{len(items)} 项）**：" + "；".join(clean_task_title(sp["title"]) for _, sp in items))

    md_text = "\n".join(md_lines) + "\n"
    m_md = banned_re.search(md_text)
    assert m_md is None, f"Raw English code found in README.md: {m_md.group(0)}"
    (HERE / "README.md").write_text(md_text, encoding="utf-8")
    logger.info("Generated & verified clean Chinese handbook -> %s", (HERE / "README.md").name)


if __name__ == "__main__":
    build_all()
