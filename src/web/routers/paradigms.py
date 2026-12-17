"""Paradigm, dimension/mode management, and scenario registry endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from src.web.deps import AdminGuardDep, ParadigmSvcDep, RunSvcDep
from src.web.schemas import (
    DimensionUpsertRequest,
    ExpressionFactorCreateRequest,
    ExpressionFactorStatusRequest,
    ExpressionSamplePreviewRequest,
    ExpressionSpecParamsUpdateRequest,
    InteractionModeUpsertRequest,
    ParadigmCreateRequest,
    ParadigmUpdateRequest,
    PersonaArchetypeUpsertRequest,
    PersonaExpressionUpsertRequest,
    PersonaTagUpsertRequest,
    QaRuleUpsertRequest,
    ScenarioRegistryUpsertRequest,
)

router = APIRouter(prefix="/api/paradigms", tags=["paradigms"])


@router.get("")
def list_paradigms(svc: ParadigmSvcDep) -> dict[str, Any]:
    return {"items": svc.list_paradigms()}


@router.post("", status_code=201)
def create_paradigm(body: ParadigmCreateRequest, svc: ParadigmSvcDep, _: AdminGuardDep) -> dict[str, Any]:
    return svc.create_paradigm(body)


@router.get("/registry/effective")
def get_effective_registry(svc: ParadigmSvcDep) -> dict[str, Any]:
    return svc.get_effective_registry()


@router.post("/dimensions")
def upsert_dimension(body: DimensionUpsertRequest, svc: ParadigmSvcDep, _: AdminGuardDep) -> dict[str, Any]:
    return svc.upsert_dimension(body)


@router.delete("/dimensions/{code}")
def delete_custom_dimension(code: str, svc: ParadigmSvcDep, _: AdminGuardDep) -> dict[str, Any]:
    return svc.delete_custom_dimension(code)


@router.post("/modes")
def upsert_interaction_mode(body: InteractionModeUpsertRequest, svc: ParadigmSvcDep, _: AdminGuardDep) -> dict[str, Any]:
    return svc.upsert_interaction_mode(body)


@router.post("/scenarios")
def upsert_scenario_capability(body: ScenarioRegistryUpsertRequest, svc: ParadigmSvcDep, _: AdminGuardDep) -> dict[str, Any]:
    return {"capability_registry": svc.upsert_scenario_capability(body)}


@router.get("/qa-rules")
def get_qa_rules(svc: ParadigmSvcDep) -> dict[str, Any]:
    return svc.get_qa_rules()


@router.post("/qa-rules")
def upsert_qa_rule(body: QaRuleUpsertRequest, svc: ParadigmSvcDep, run_svc: RunSvcDep, _: AdminGuardDep) -> dict[str, Any]:
    res = svc.upsert_qa_rule(body)
    run_svc.invalidate()
    return res


@router.delete("/qa-rules/{rule_id}")
def delete_qa_rule(rule_id: str, svc: ParadigmSvcDep, run_svc: RunSvcDep, _: AdminGuardDep) -> dict[str, Any]:
    res = svc.delete_qa_rule(rule_id)
    run_svc.invalidate()
    return res


@router.get("/persona-catalog")
def get_persona_catalog(svc: ParadigmSvcDep) -> dict[str, Any]:
    return svc.get_persona_catalog()


@router.post("/persona-catalog/archetypes")
def upsert_persona_archetype(body: PersonaArchetypeUpsertRequest, svc: ParadigmSvcDep, _: AdminGuardDep) -> dict[str, Any]:
    return svc.upsert_persona_archetype(body)


@router.delete("/persona-catalog/archetypes/{item_id}")
def delete_persona_archetype(item_id: str, svc: ParadigmSvcDep, _: AdminGuardDep) -> dict[str, Any]:
    return svc.delete_persona_archetype(item_id)


@router.post("/persona-catalog/tags")
def upsert_persona_tag(body: PersonaTagUpsertRequest, svc: ParadigmSvcDep, _: AdminGuardDep) -> dict[str, Any]:
    return svc.upsert_persona_tag(body)


@router.delete("/persona-catalog/tags/{item_id}")
def delete_persona_tag(item_id: str, svc: ParadigmSvcDep, _: AdminGuardDep) -> dict[str, Any]:
    return svc.delete_persona_tag(item_id)


@router.post("/persona-catalog/expressions")
def upsert_persona_expression(body: PersonaExpressionUpsertRequest, svc: ParadigmSvcDep, _: AdminGuardDep) -> dict[str, Any]:
    return svc.upsert_persona_expression(body)


@router.delete("/persona-catalog/expressions/{item_id}")
def delete_persona_expression(item_id: str, svc: ParadigmSvcDep, _: AdminGuardDep) -> dict[str, Any]:
    return svc.delete_persona_expression(item_id)


@router.get("/expression-spec")
def get_expression_spec(svc: ParadigmSvcDep) -> dict[str, Any]:
    return svc.expression_spec.get_effective_spec()


@router.post("/expression-spec/sync")
def sync_expression_spec(svc: ParadigmSvcDep, _: AdminGuardDep) -> dict[str, Any]:
    return svc.expression_spec.sync_from_excel()


@router.put("/expression-spec/params")
def update_expression_spec_params(
    body: ExpressionSpecParamsUpdateRequest, svc: ParadigmSvcDep, _: AdminGuardDep
) -> dict[str, Any]:
    return svc.expression_spec.update_params(body)


@router.post("/expression-spec/factors/status")
def update_expression_factor_status(
    body: ExpressionFactorStatusRequest, svc: ParadigmSvcDep, _: AdminGuardDep
) -> dict[str, Any]:
    return svc.expression_spec.update_factor_status(body)


@router.post("/expression-spec/factors", status_code=201)
def create_expression_factor(
    body: ExpressionFactorCreateRequest, svc: ParadigmSvcDep, _: AdminGuardDep
) -> dict[str, Any]:
    return svc.expression_spec.create_factor(body)


@router.post("/expression-spec/sample-preview")
def preview_expression_sampling(body: ExpressionSamplePreviewRequest, svc: ParadigmSvcDep) -> dict[str, Any]:
    return svc.expression_spec.preview_sampling(body)


@router.get("/{paradigm_id}")
def get_paradigm(paradigm_id: str, svc: ParadigmSvcDep) -> dict[str, Any]:
    return svc.get_paradigm_detail(paradigm_id)


@router.put("/{paradigm_id}")
def update_paradigm(paradigm_id: str, body: ParadigmUpdateRequest, svc: ParadigmSvcDep, _: AdminGuardDep) -> dict[str, Any]:
    return svc.update_paradigm(paradigm_id, body)
