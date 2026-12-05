export interface RunListItem {
  run_id: string;
  paradigm_id: string;
  release_status: 'Draft' | 'Verified' | 'Released';
  release_tag: string;
  release_notes: string;
  owner: string;
  created_at: string;
  schema_version: string;
  dry_run: boolean;
  all_passed: boolean;
  total_users: number;
  total_sessions: number;
  covered_modes_count: number;
  deterministic_errors: number;
  reload_isolation_errors: number;
  red_count: number;
  yellow_count: number;
  green_count: number;
  reviewed_count: number;
  passed_count: number;
  issue_count: number;
  split_user_counts: Record<string, number>;
}

export interface MosBreakdownItem {
  business_id: string;
  app: string;
  formula_group: string;
  q: number;
  i: number;
  v: number;
  mos: number;
  baseline: number;
  margin: number;
  used_bitrate_kbps: number;
}

export interface StageBAudit {
  severity: 'red' | 'yellow' | 'green';
  auto_severity?: 'red' | 'yellow' | 'green';
  manual_cleared?: boolean;
  hard_errors: string[];
  soft_warnings: string[];
  mos_items: MosBreakdownItem[];
  time_summary: string;
  evidence_snippets: Array<{ node_id: string; carrier: string; role: string; snippet: string }>;
  capability_plan: Record<string, any> | null;
}

export interface QaReview {
  status: '' | 'ok' | 'issue';
  taxonomy: string;
  note: string;
  reviewer: string;
  updated_at?: string;
}

export interface StageBCaseRecord {
  case_id: string;
  persona_id: string;
  partition: string;
  package_tier: string;
  package_cn: string;
  cat: string;
  badge: string;
  action_desc: string;
  mode: string;
  mode_cn: string;
  primary_tag: string;
  primary_cn: string;
  polarity: string;
  polarity_cn: string;
  secondary_tags: string[];
  secondary_cn?: string[];
  sim_persona: string | null;
  sim_disp: string;
  checkpoint_anchor: string;
  frequency_band: string;
  query_timestamp: string;
  input_modality: string;
  is_opt1: boolean;
  user_turn1: string;
  user_turn1_structured_opt1: Record<string, any> | null;
  gold_intent_template: Record<string, any> | null;
  gold_3gpp_intent: any;
  user_simulator_spec: Record<string, any> | null;
  expression_tags: string[];
  is_cross: boolean;
  has_opt_kqi: boolean;
  has_typo: boolean;
  is_e4: boolean;
  requires_memory?: boolean;
  primitive?: string;
  memory_guard_mode?: 'use_memory' | 'guard_no_overapply' | 'cold_start_guard' | 'independent_no_memory';
  target_memory_items?: string[];
  linked_module_cn?: string;
  gold_evidence_node_ids?: string[];
  forbidden_evidence_node_ids?: string[];
  multi_rel: string;
  ref_dlg: [string, string][];
  audit: StageBAudit;
  review: QaReview;
  edit_count: number;
}

export interface CoopRow {
  node_id: string;
  timestamp: string;
  carrier_label: string;
  role: string;
  app: string | null;
  checkpoints: string[];
  purpose: string;
  pairing: string;
  detail: string;
  status: 'ok' | 'err';
  issues: string[];
}

export interface LineageRow {
  layer: string;
  item: string;
  lifecycle: string;
  evidence_ids: string[];
  carrier_mix: string;
  snapshot_trace: string;
  status: 'ok' | 'err';
  issues: string[];
}

export interface UserDetail {
  run_id: string;
  persona_id: string;
  partition: string;
  profile: Record<string, any>;
  sample_factor_card: Record<string, any>;
  user_config_summary?: Record<string, any>;
  e4_enabled: boolean;
  user_plan?: Record<string, any> | null;
  active_storyline_modules?: Array<Record<string, any>>;
  causal_memory_design?: Array<Record<string, any>>;
  non_memory_cases?: Array<Record<string, any>>;
  memory_evolution?: Array<Record<string, any>>;
  stage_a_events: Array<Record<string, any>>;
  multi_point_snapshots: Array<Record<string, any>>;
  coop_rows: CoopRow[];
  lineage_rows: LineageRow[];
  cases: StageBCaseRecord[];
}

export interface EditRecord {
  edit_id: number;
  run_id: string;
  target_type: string;
  persona_id: string;
  target_id: string;
  editor: string;
  reason: string;
  before: Record<string, any>;
  after: Record<string, any>;
  created_at: string;
}

export const TAXONOMIES = [
  '',
  '对话不自然',
  '半结构化不合理',
  '真值计算有误',
  '记忆载体不一致',
  '多意图拆解异常',
  '其他',
] as const;

async function req<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    headers: { 'Content-Type': 'application/json', ...(init?.headers || {}) },
    ...init,
  });
  if (!res.ok) {
    let msg = `HTTP ${res.status}`;
    try {
      const err = await res.json();
      msg = err?.error?.message || err?.detail || msg;
    } catch {
      // ignore json parse error
    }
    throw new Error(msg);
  }
  return res.json() as Promise<T>;
}

export const api = {
  listRuns: () => req<{ items: RunListItem[] }>('/api/runs'),
  getRunOverview: (runId: string) => req<Record<string, any>>(`/api/runs/${encodeURIComponent(runId)}`),
  updateRelease: (runId: string, body: { release_status: string; release_tag: string; release_notes: string; owner: string }) =>
    req<{ meta: Record<string, any> }>(`/api/runs/${encodeURIComponent(runId)}/release`, {
      method: 'PATCH',
      body: JSON.stringify(body),
    }),
  compareRuns: (runA: string, runB: string) =>
    req<Record<string, any>>(`/api/runs/compare?run_a=${encodeURIComponent(runA)}&run_b=${encodeURIComponent(runB)}`),
  getTriage: (runId: string, params: Record<string, string | number | boolean>) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== '' && v !== false && v !== undefined) qs.set(k, String(v));
    });
    return req<{ total: number; page: number; page_size: number; total_pages: number; items: StageBCaseRecord[] }>(
      `/api/runs/${encodeURIComponent(runId)}/triage?${qs.toString()}`
    );
  },
  getUserDetail: (runId: string, personaId: string) =>
    req<UserDetail>(`/api/runs/${encodeURIComponent(runId)}/users/${encodeURIComponent(personaId)}`),
  upsertReview: (runId: string, caseId: string, body: QaReview) =>
    req<{ review: QaReview }>(`/api/runs/${encodeURIComponent(runId)}/reviews/${encodeURIComponent(caseId)}`, {
      method: 'PUT',
      body: JSON.stringify(body),
    }),
  exportReviews: (runId: string) =>
    req<{ run_id: string; issue_count: number; markdown: string }>(`/api/runs/${encodeURIComponent(runId)}/reviews/export`),
  editCase: (runId: string, caseId: string, body: Record<string, any>) =>
    req<{ dry_validate_only: boolean; edit_id?: number; case: Record<string, any>; audit: StageBAudit }>(
      `/api/runs/${encodeURIComponent(runId)}/cases/${encodeURIComponent(caseId)}`,
      { method: 'PATCH', body: JSON.stringify(body) }
    ),
  editStageADialogue: (runId: string, personaId: string, nodeId: string, body: { dialogue_turns: any[]; editor: string; reason: string }) =>
    req<{ edit_id: number; event: Record<string, any>; coop_row: CoopRow | null }>(
      `/api/runs/${encodeURIComponent(runId)}/users/${encodeURIComponent(personaId)}/stage-a/${encodeURIComponent(nodeId)}`,
      { method: 'PATCH', body: JSON.stringify(body) }
    ),
  listEdits: (runId: string, targetId?: string) => {
    const qs = targetId ? `?target_id=${encodeURIComponent(targetId)}` : '';
    return req<{ items: EditRecord[] }>(`/api/runs/${encodeURIComponent(runId)}/edits${qs}`);
  },
  rollbackEdit: (runId: string, editId: number, editor: string) =>
    req<{ rolled_back_edit_id: number; new_edit_id: number }>(
      `/api/runs/${encodeURIComponent(runId)}/edits/${editId}/rollback`,
      { method: 'POST', body: JSON.stringify({ editor }) }
    ),
  listParadigms: () => req<{ items: Array<Record<string, any>> }>('/api/paradigms'),
  getParadigm: (id: string) => req<Record<string, any>>(`/api/paradigms/${encodeURIComponent(id)}`),
  createParadigm: (body: Record<string, any>) =>
    req<Record<string, any>>('/api/paradigms', { method: 'POST', body: JSON.stringify(body) }),
  updateParadigm: (id: string, body: Record<string, any>) =>
    req<Record<string, any>>(`/api/paradigms/${encodeURIComponent(id)}`, { method: 'PUT', body: JSON.stringify(body) }),
  upsertDimension: (body: Record<string, any>) =>
    req<Record<string, any>>('/api/paradigms/dimensions', { method: 'POST', body: JSON.stringify(body) }),
  deleteDimension: (code: string) =>
    req<Record<string, any>>(`/api/paradigms/dimensions/${encodeURIComponent(code)}`, { method: 'DELETE' }),
  upsertMode: (body: Record<string, any>) =>
    req<Record<string, any>>('/api/paradigms/modes', { method: 'POST', body: JSON.stringify(body) }),
  upsertScenario: (body: Record<string, any>) =>
    req<Record<string, any>>('/api/paradigms/scenarios', { method: 'POST', body: JSON.stringify(body) }),
  getQaRules: () => req<{ schema_version: string; description: string; rules: Array<Record<string, any>> }>('/api/paradigms/qa-rules'),
  upsertQaRule: (body: Record<string, any>) =>
    req<{ rules: Array<Record<string, any>> }>('/api/paradigms/qa-rules', { method: 'POST', body: JSON.stringify(body) }),
  deleteQaRule: (ruleId: string) =>
    req<{ rules: Array<Record<string, any>> }>(`/api/paradigms/qa-rules/${encodeURIComponent(ruleId)}`, { method: 'DELETE' }),
  getPersonaCatalog: () => req<Record<string, any>>('/api/paradigms/persona-catalog'),
  upsertPersonaArchetype: (body: Record<string, any>) =>
    req<Record<string, any>>('/api/paradigms/persona-catalog/archetypes', { method: 'POST', body: JSON.stringify(body) }),
  deletePersonaArchetype: (id: string) =>
    req<Record<string, any>>(`/api/paradigms/persona-catalog/archetypes/${encodeURIComponent(id)}`, { method: 'DELETE' }),
  upsertPersonaTag: (body: Record<string, any>) =>
    req<Record<string, any>>('/api/paradigms/persona-catalog/tags', { method: 'POST', body: JSON.stringify(body) }),
  deletePersonaTag: (id: string) =>
    req<Record<string, any>>(`/api/paradigms/persona-catalog/tags/${encodeURIComponent(id)}`, { method: 'DELETE' }),
  upsertPersonaExpression: (body: Record<string, any>) =>
    req<Record<string, any>>('/api/paradigms/persona-catalog/expressions', { method: 'POST', body: JSON.stringify(body) }),
  deletePersonaExpression: (id: string) =>
    req<Record<string, any>>(`/api/paradigms/persona-catalog/expressions/${encodeURIComponent(id)}`, { method: 'DELETE' }),
  getLlmDefaults: () => req<Record<string, any>>('/api/jobs/llm-defaults'),
  listJobs: () => req<{ items: Array<Record<string, any>> }>('/api/jobs'),
  launchJob: (body: Record<string, any>) => req<{ job: Record<string, any> }>('/api/jobs', { method: 'POST', body: JSON.stringify(body) }),
  getJob: (jobId: string) => req<{ job: Record<string, any> }>(`/api/jobs/${encodeURIComponent(jobId)}`),
};
