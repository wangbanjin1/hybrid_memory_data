"""Pydantic request and response schemas for EvalBench Studio API."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

ReleaseStatus = Literal["Draft", "Verified", "Released"]
ReviewStatus = Literal["", "ok", "issue"]


class ReleaseUpdateRequest(BaseModel):
    release_status: ReleaseStatus
    release_tag: str = Field(default="", max_length=64)
    release_notes: str = Field(default="", max_length=2000)
    owner: str = Field(default="", max_length=64)


class EmployeeLoginRequest(BaseModel):
    employee_id: str = Field(..., min_length=2, max_length=64)
    display_name: str = Field(default="", max_length=64)


class QaReviewUpsertRequest(BaseModel):
    status: ReviewStatus = ""
    taxonomy: str = Field(default="", max_length=64)
    note: str = Field(default="", max_length=2000)
    reviewer: str = Field(default="", max_length=64)
    reviewer_id: str = Field(default="", max_length=64)


class QaReviewsClearRequest(BaseModel):
    case_ids: list[str] = Field(default_factory=list, max_length=500)
    reviewer_id: str = Field(default="", max_length=64)


class StageBCaseEditRequest(BaseModel):
    user_turn1: str | None = None
    user_turn1_structured_opt1: dict[str, Any] | None = None
    gold_intent_template: dict[str, Any] | None = None
    clear_gold_intent: bool = False
    user_simulator_spec: dict[str, Any] | None = None
    clear_user_simulator: bool = False
    editor: str = Field(default="", max_length=64)
    reason: str = Field(default="", max_length=500)
    dry_validate_only: bool = False


class StageADialogueEditRequest(BaseModel):
    dialogue_turns: list[dict[str, Any]]
    editor: str = Field(default="", max_length=64)
    reason: str = Field(default="", max_length=500)


class RollbackRequest(BaseModel):
    editor: str = Field(default="", max_length=64)
    reason: str = Field(default="手动回滚至历史版本", max_length=500)


class LaunchJobRequest(BaseModel):
    paradigm_id: str = Field(default="network_assurance", max_length=64)
    preset_id: str = Field(default="smoke_6", max_length=64)
    run_id: str = Field(default="", max_length=80)
    dry_run: bool = True
    max_users: int | None = Field(default=None, ge=1, le=500)
    semi_structured_ratio: float | None = Field(default=None, ge=0.0, le=1.0)
    seed: int | None = None
    llm_base_url: str = Field(default="", max_length=300)
    llm_api_key: str = Field(default="", max_length=300)
    llm_generator_model: str = Field(default="", max_length=120)
    llm_judge_model: str = Field(default="", max_length=120)


class DimensionUpsertRequest(BaseModel):
    code: str = Field(..., min_length=1, max_length=32)
    module: str = Field(default="自定义评测维度", max_length=80)
    name: str = Field(..., min_length=1, max_length=100)
    scenarios: str = Field(default="", max_length=2000)
    metrics: str = Field(default="", max_length=1000)
    quota_weight: float = Field(default=1.0, ge=0.0, le=10.0)
    enabled: bool = True
    interaction_modes_pos: list[str] = Field(default_factory=lambda: ["I1.3"])
    interaction_modes_neg: list[str] = Field(default_factory=lambda: ["I2.1"])


class InteractionModeUpsertRequest(BaseModel):
    code: str = Field(..., min_length=1, max_length=32)
    turn_group: str = Field(default="2 轮（标准澄清与协商）", max_length=80)
    name: str = Field(..., min_length=1, max_length=100)
    transaction: str = Field(default="意图创建", max_length=100)
    flow: str = Field(default="", max_length=1500)
    eval_role: str = Field(default="", max_length=1500)
    simulator_rule: str = Field(default="", max_length=1500)


class ParadigmUpdateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    version: str = Field(..., min_length=1, max_length=32)
    status: str = Field(default="active", max_length=32)
    owner: str = Field(default="", max_length=80)
    summary: str = Field(default="", max_length=2000)
    five_stage_contract: list[dict[str, Any]] = Field(default_factory=list)
    onboarding_checklist: list[str] = Field(default_factory=list)
    upgrade_note: str = Field(default="", max_length=500)


class ParadigmCreateRequest(BaseModel):
    paradigm_id: str = Field(..., min_length=2, max_length=64)
    name: str = Field(..., min_length=1, max_length=120)
    version: str = Field(default="1.0", max_length=32)
    owner: str = Field(default="", max_length=80)
    summary: str = Field(default="", max_length=2000)
    clone_from: str = Field(default="network_assurance", max_length=64)


class ScenarioRegistryUpsertRequest(BaseModel):
    domain_id: str = Field(..., min_length=2, max_length=64)
    cn: str = Field(..., min_length=1, max_length=120)
    status: Literal["active", "reserved"] = "reserved"
    capability_id: str = Field(..., min_length=2, max_length=120)
    capability_cn: str = Field(..., min_length=1, max_length=200)
    supported_modes: list[str] = Field(default_factory=lambda: ["single", "parallel"])


class QaRuleUpsertRequest(BaseModel):
    rule_id: str = Field(..., min_length=2, max_length=64)
    name: str = Field(..., min_length=1, max_length=120)
    severity: Literal["red", "yellow"] = "yellow"
    enabled: bool = True
    check_type: str = Field(..., min_length=2, max_length=64)
    params: dict[str, Any] = Field(default_factory=dict)
    description: str = Field(default="", max_length=1000)


class PersonaArchetypeUpsertRequest(BaseModel):
    id: str = Field(..., min_length=2, max_length=64)
    archetype: str = Field(..., min_length=1, max_length=80)
    enabled: bool = True
    primary_apps: list[str] = Field(default_factory=list)
    venues: list[str] = Field(default_factory=list)
    style: str = Field(default="", max_length=500)
    habits: list[str] = Field(default_factory=list)
    forbidden: list[str] = Field(default_factory=list)
    aliases: dict[str, str] = Field(default_factory=dict)
    match_hints: str = Field(default="", max_length=500)


class PersonaTagUpsertRequest(BaseModel):
    id: str = Field(..., min_length=2, max_length=64)
    name: str = Field(..., min_length=1, max_length=80)
    category: str = Field(default="自定义标签", max_length=60)
    enabled: bool = True
    trigger_hint: str = Field(default="", max_length=500)
    prompt_effect: str = Field(default="", max_length=500)


class PersonaExpressionUpsertRequest(BaseModel):
    id: str = Field(..., min_length=2, max_length=64)
    target_type: Literal["app", "habit_phrase", "venue"] = "app"
    target_id: str = Field(..., min_length=1, max_length=80)
    target_cn: str = Field(..., min_length=1, max_length=120)
    enabled: bool = True
    expressions: list[str] = Field(default_factory=list)


class AdminLoginRequest(BaseModel):
    username: str = Field(default="admin", max_length=64)
    password: str = Field(..., min_length=1, max_length=256)


class GitHubIssueSubmitRequest(BaseModel):
    scope_type: Literal["batch", "case"] = "batch"
    case_id: str = Field(default="", max_length=80)
    linked_case_ids: list[str] = Field(default_factory=list, max_length=200)
    taxonomy: str = Field(default="", max_length=64)
    note: str = Field(default="", max_length=8000)
    exported_markdown: str = Field(default="", max_length=24000)
    reviewer: str = Field(default="", max_length=64)
    reviewer_id: str = Field(default="", max_length=64)


class GitPushEditsRequest(BaseModel):
    run_id: str = Field(default="", max_length=120)
    message: str = Field(default="", max_length=300)
    editor: str = Field(default="", max_length=80)


class ExpressionSpecParamsUpdateRequest(BaseModel):
    state_weight_overrides: dict[str, float] = Field(default_factory=dict)
    forbidden_rule_overrides: dict[str, bool] = Field(default_factory=dict)
    synergy_multiplier_overrides: dict[str, float] = Field(default_factory=dict)
    base_sample_total: int | None = Field(default=None, ge=10, le=100000)
    high_freq_threshold: float | None = Field(default=None, ge=0.10, le=0.99)


class ExpressionFactorStatusRequest(BaseModel):
    factor_id: str = Field(..., min_length=3, max_length=32)
    source_status: Literal["自顶向下已有基线", "正式启用", "外部反哺待审核", "已停用"] = "正式启用"


class ExpressionFactorCreateRequest(BaseModel):
    formula_slot: str = Field(..., min_length=2, max_length=80)
    subcategory: str = Field(..., min_length=1, max_length=80)
    label: str = Field(..., min_length=1, max_length=200)
    decision_basis: Literal["单句文本", "需业务规则", "需历史上下文", "需基准对照"] = "单句文本"
    linked_axes: str = Field(default="沟通方式与态度", max_length=120)
    example: str = Field(default="", max_length=500)
    source_status: Literal["正式启用", "外部反哺待审核"] = "外部反哺待审核"


class ExpressionSamplePreviewRequest(BaseModel):
    total_samples: int = Field(default=1000, ge=50, le=20000)
    seed: int = Field(default=20261216)
    include_pending: bool = False




