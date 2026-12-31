"""One reviewed utterance, two read-only retrieval views."""
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", str_min_length=1)


class Evidence(Record):
    start: int = Field(ge=0)
    end: int = Field(gt=0)
    text: str


class Slot(Record):
    id: str
    key: str
    operator: Literal["=", "!=", "<", "<=", ">", ">=", "+", "-", "定性", "引用"]
    value: str | int | float
    unit: str | None = None
    status: Literal["有效", "排除", "被替换", "备选"] = "有效"
    evidence: Evidence


class Intent(Record):
    id: str
    domain: Literal["体验保障", "算网助端", "端网节能", "域外"]
    action: str
    goal: str
    evidence: Evidence
    slot_ids: list[str]
    missing: list[str] = Field(default_factory=list)


class Relation(Record):
    source: str
    target: str
    kind: str
    evidence: Evidence


class SemanticSample(Record):
    sample_id: str
    group_id: str
    text: str
    source: str
    review_status: Literal["待审核", "已通过", "已拒绝"] = "待审核"
    intents: list[Intent] = Field(min_length=1)
    slots: list[Slot]
    slot_relations: list[Relation] = Field(default_factory=list)
    intent_relations: list[Relation] = Field(default_factory=list)

    @model_validator(mode="after")
    def check_graph(self):
        for item in [*self.slots, *self.intents, *self.slot_relations, *self.intent_relations]:
            e = item.evidence
            if e.end > len(self.text) or self.text[e.start:e.end] != e.text:
                raise ValueError("原文证据位置错误")
        for nodes, edges in [(self.slots,self.slot_relations),(self.intents,self.intent_relations)]:
            ids = {n.id for n in nodes}
            if len(ids) != len(nodes):
                raise ValueError("编号重复")
            for edge in edges:
                if edge.source == edge.target or not {edge.source,edge.target} <= ids:
                    raise ValueError("关系端点错误")
        slots = {s.id:s for s in self.slots}
        if {k for g in self.intents for k in g.slot_ids} != set(slots):
            raise ValueError("槽位归属错误")
        for g in self.intents:
            if len(set(g.slot_ids)) != len(g.slot_ids):
                raise ValueError("重复绑定")
            active = {slots[k].key for k in g.slot_ids if slots[k].status == "有效"}
            if active.intersection(g.missing):
                raise ValueError("已给出且标记为缺失")
        return self

    def views(self, *, preview=False):
        if self.review_status != "已通过" and not (preview and self.review_status == "待审核"):
            raise ValueError("仅审核通过的记录可用于正式检索")
        routing = dict(sample_id=self.sample_id, text=self.text,
                       candidates=[g.model_dump(include={"id","domain","goal","evidence"})
                                   for g in self.intents])
        return {"routing":routing, "understanding_reference":self.model_dump(
            include={"sample_id","text","intents","slots","slot_relations","intent_relations"})}
