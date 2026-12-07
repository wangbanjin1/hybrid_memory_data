import { useEffect, useState } from 'react';
import { Edit3, Plus, ShieldCheck, Trash2, Users } from 'lucide-react';
import { api } from '../api';

interface Props {
  readOnly?: boolean;
  onQaRulesChanged?: () => void;
}

const CHECK_TYPES: Array<{ value: string; label: string; hint: string }> = [
  { value: 'time_diff', label: '子单时间差自洽', hint: '无需参数' },
  { value: 'start_after_query', label: '开始时间晚于提问时间', hint: '无需参数' },
  { value: 'mos_margin_below', label: '体验分低于套餐基线', hint: '{"min_margin": -0.05}' },
  { value: 'mos_margin_tight', label: '体验分擦边达标提醒', hint: '{"max_margin": 0.25}' },
  { value: 'capability_dag', label: '能力编排图（DAG）校验', hint: '无需参数' },
  { value: 'evidence_exists', label: '证据节点存在性校验', hint: '无需参数' },
  { value: 'expression_tag_in', label: '命中指定表达标签', hint: '{"tags": ["cross_day_plus1"]}' },
  { value: 'interaction_mode_in', label: '命中指定交互模式', hint: '{"modes": ["I3.5", "I2.6", "I2.10"]}' },
  { value: 'primary_tag_in', label: '命中指定主考维度', hint: '{"tags": ["M2", "F3"]}' },
  { value: 'is_e4_heldout', label: '记忆积累前后双阶段对比验证题', hint: '无需参数' },
  { value: 'is_multi_intent', label: '双意图拆分题', hint: '无需参数' },
  { value: 'turn1_regex_forbidden', label: '首轮禁用词正则拦截（自定义）', hint: '{"pattern": "MOS|KQI|基站"}' },
  { value: 'turn1_length_max', label: '首轮自然语言字数上限（自定义）', hint: '{"max_chars": 150}' },
];

export function ConfigCatalogManagers({ readOnly = false, onQaRulesChanged }: Props) {
  const [qaRules, setQaRules] = useState<Array<Record<string, any>>>([]);
  const [catalog, setCatalog] = useState<Record<string, any> | null>(null);
  const [catTab, setCatTab] = useState<'archetypes' | 'tags' | 'expressions'>('archetypes');
  const [err, setErr] = useState('');
  const [saving, setSaving] = useState(false);

  // Modals
  const [ruleModal, setRuleModal] = useState<Record<string, any> | null>(null);
  const [archModal, setArchModal] = useState<Record<string, any> | null>(null);
  const [tagModal, setTagModal] = useState<Record<string, any> | null>(null);
  const [exprModal, setExprModal] = useState<Record<string, any> | null>(null);

  async function loadAll() {
    const [qr, pc] = await Promise.all([api.getQaRules(), api.getPersonaCatalog()]);
    setQaRules(qr.rules || []);
    setCatalog(pc);
  }

  useEffect(() => {
    void loadAll();
  }, []);

  async function saveQaRule() {
    if (!ruleModal) return;
    setSaving(true);
    setErr('');
    try {
      const parsedParams = ruleModal.params_json?.trim() ? JSON.parse(ruleModal.params_json) : {};
      const res = await api.upsertQaRule({
        rule_id: String(ruleModal.rule_id || '').trim(),
        name: String(ruleModal.name || '').trim(),
        severity: ruleModal.severity || 'yellow',
        enabled: Boolean(ruleModal.enabled),
        check_type: ruleModal.check_type,
        params: parsedParams,
        description: String(ruleModal.description || '').trim(),
      });
      setQaRules(res.rules || []);
      setRuleModal(null);
      onQaRulesChanged?.();
    } catch (e: any) {
      setErr(e?.message || '保存质检规则失败');
    } finally {
      setSaving(false);
    }
  }

  async function toggleQaRule(r: Record<string, any>) {
    const res = await api.upsertQaRule({
      rule_id: r.rule_id,
      name: r.name,
      severity: r.severity,
      enabled: !r.enabled,
      check_type: r.check_type,
      params: r.params || {},
      description: r.description || '',
    });
    setQaRules(res.rules || []);
    onQaRulesChanged?.();
  }

  async function removeQaRule(ruleId: string) {
    if (!window.confirm(`确认删除质检规则 ${ruleId}？`)) return;
    const res = await api.deleteQaRule(ruleId);
    setQaRules(res.rules || []);
    onQaRulesChanged?.();
  }

  async function saveArchetype() {
    if (!archModal) return;
    setSaving(true);
    setErr('');
    try {
      const aliasesObj = archModal.aliases_json?.trim() ? JSON.parse(archModal.aliases_json) : {};
      const splitCsv = (s: string) => s.split(/[,，、\n]/).map((x) => x.trim()).filter(Boolean);
      const res = await api.upsertPersonaArchetype({
        id: String(archModal.id || '').trim(),
        archetype: String(archModal.archetype || '').trim(),
        enabled: Boolean(archModal.enabled),
        primary_apps: splitCsv(String(archModal.primary_apps_str || '')),
        venues: splitCsv(String(archModal.venues_str || '')),
        style: String(archModal.style || '').trim(),
        habits: splitCsv(String(archModal.habits_str || '')),
        forbidden: splitCsv(String(archModal.forbidden_str || '')),
        aliases: aliasesObj,
        match_hints: String(archModal.match_hints || '').trim(),
      });
      setCatalog(res);
      setArchModal(null);
    } catch (e: any) {
      setErr(e?.message || '保存职业原型失败');
    } finally {
      setSaving(false);
    }
  }

  async function saveTag() {
    if (!tagModal) return;
    setSaving(true);
    setErr('');
    try {
      const res = await api.upsertPersonaTag({
        id: String(tagModal.id || '').trim(),
        name: String(tagModal.name || '').trim(),
        category: String(tagModal.category || '自定义标签').trim(),
        enabled: Boolean(tagModal.enabled),
        trigger_hint: String(tagModal.trigger_hint || '').trim(),
        prompt_effect: String(tagModal.prompt_effect || '').trim(),
      });
      setCatalog(res);
      setTagModal(null);
    } catch (e: any) {
      setErr(e?.message || '保存行为标签失败');
    } finally {
      setSaving(false);
    }
  }

  async function saveExpression() {
    if (!exprModal) return;
    setSaving(true);
    setErr('');
    try {
      const splitCsv = (s: string) => s.split(/[,，、\n]/).map((x) => x.trim()).filter(Boolean);
      const res = await api.upsertPersonaExpression({
        id: String(exprModal.id || '').trim(),
        target_type: exprModal.target_type || 'app',
        target_id: String(exprModal.target_id || '').trim(),
        target_cn: String(exprModal.target_cn || '').trim(),
        enabled: Boolean(exprModal.enabled),
        expressions: splitCsv(String(exprModal.expressions_str || '')),
      });
      setCatalog(res);
      setExprModal(null);
    } catch (e: any) {
      setErr(e?.message || '保存个性化表达组失败');
    } finally {
      setSaving(false);
    }
  }

  const archetypes: Array<Record<string, any>> = catalog?.archetypes || [];
  const tags: Array<Record<string, any>> = catalog?.behavior_tags || [];
  const expressions: Array<Record<string, any>> = catalog?.personalized_expression_pool || [];

  return (
    <div className="space-y-4">
      {/* A. 红/黄/绿质检分级规则配置 */}
      <div className="surface-card p-5 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-sm font-bold m-0 pl-2.5 border-l-4 flex items-center gap-1.5" style={{ borderColor: 'var(--accent)' }}>
              <ShieldCheck size={15} /> 红 / 黄 / 绿质检分级规则配置（共 {qaRules.length} 条 · 启用 {qaRules.filter((r) => r.enabled).length} 条）
            </h3>
            <div className="text-xs mt-0.5" style={{ color: 'var(--muted)' }}>
              持久化在 <code>configs/qa_rules.json</code>，支持新增自定义拦截/提醒规则、调整阈值与一键启停；修改后立即对所有批次的红/黄/绿分级生效。
            </div>
          </div>
          {!readOnly && (
            <button
              className="btn-accent text-xs"
              onClick={() => {
                setErr('');
                setRuleModal({
                  isNew: true,
                  rule_id: '',
                  name: '',
                  severity: 'yellow',
                  enabled: true,
                  check_type: 'turn1_regex_forbidden',
                  params_json: '{"pattern": ""}',
                  description: '',
                });
              }}
            >
              <Plus size={13} /> 新增质检规则
            </button>
          )}
        </div>

        <div className="overflow-x-auto">
          <table className="data-table">
            <thead>
              <tr>
                <th>分级</th>
                <th>规则名称与编号</th>
                <th>检测逻辑与参数</th>
                <th>说明</th>
                <th>状态与操作</th>
              </tr>
            </thead>
            <tbody>
              {qaRules.map((r) => {
                const ctLabel = CHECK_TYPES.find((c) => c.value === r.check_type)?.label || r.check_type;
                return (
                  <tr key={r.rule_id} style={!r.enabled ? { opacity: 0.55 } : undefined}>
                    <td className="whitespace-nowrap">
                      <span className={`pill ${r.severity === 'red' ? 'pill-err' : 'pill-warn'}`}>
                        {r.severity === 'red' ? '红 · 硬错' : '黄 · 边界提醒'}
                      </span>
                    </td>
                    <td className="min-w-[170px]">
                      <div className="font-semibold text-xs">{r.name}</div>
                      <code className="text-[11px]" style={{ color: 'var(--muted)' }}>{r.rule_id}</code>
                    </td>
                    <td className="text-xs min-w-[180px]">
                      <div>{ctLabel}</div>
                      {r.params && Object.keys(r.params).length > 0 && (
                        <code className="text-[11px]" style={{ color: 'var(--muted)' }}>{JSON.stringify(r.params)}</code>
                      )}
                    </td>
                    <td className="text-xs max-w-[320px]" style={{ color: 'var(--muted)' }}>{r.description || '-'}</td>
                    <td className="whitespace-nowrap">
                      {readOnly ? (
                        <span className={`pill border ${r.enabled ? 'pill-ok' : 'pill-gray'}`}>
                          {r.enabled ? '已启用' : '已停用'}
                        </span>
                      ) : (
                        <div className="flex items-center gap-1.5">
                          <button
                            className={`pill cursor-pointer border ${r.enabled ? 'pill-ok' : 'pill-gray'}`}
                            onClick={() => void toggleQaRule(r)}
                          >
                            {r.enabled ? '已启用' : '已停用'}
                          </button>
                          <button
                            className="btn-soft py-1 px-2 text-xs"
                            onClick={() => {
                              setErr('');
                              setRuleModal({
                                ...r,
                                isNew: false,
                                params_json: JSON.stringify(r.params || {}, null, 2),
                              });
                            }}
                          >
                            <Edit3 size={12} /> 编辑
                          </button>
                          <button
                            className="btn-soft py-1 px-2 text-xs"
                            style={{ color: 'var(--err-fg)' }}
                            onClick={() => void removeQaRule(r.rule_id)}
                          >
                            <Trash2 size={12} />
                          </button>
                        </div>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>

      {/* B. 可扩展用户画像、行为标签与个性化表达配置库 */}
      <div className="surface-card p-5 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-sm font-bold m-0 pl-2.5 border-l-4 flex items-center gap-1.5" style={{ borderColor: 'var(--accent)' }}>
              <Users size={15} /> 可扩展用户画像、行为标签与个性化表达库
            </h3>
            <div className="text-xs mt-0.5" style={{ color: 'var(--muted)' }}>
              持久化在 <code>configs/persona_catalog.json</code>，支持随时自由扩展新职业、新标签（如夜猫子）与新个性化口语表达，下次生成时自动参与规则均衡去重与 LLM 风格匹配。
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-1.5">
            <button className={catTab === 'archetypes' ? 'btn-accent text-xs py-1' : 'btn-soft text-xs py-1'} onClick={() => setCatTab('archetypes')}>
              职业原型（{archetypes.length}）
            </button>
            <button className={catTab === 'tags' ? 'btn-accent text-xs py-1' : 'btn-soft text-xs py-1'} onClick={() => setCatTab('tags')}>
              行为特征标签（{tags.length}）
            </button>
            <button className={catTab === 'expressions' ? 'btn-accent text-xs py-1' : 'btn-soft text-xs py-1'} onClick={() => setCatTab('expressions')}>
              个性化表达词库（{expressions.length}）
            </button>
          </div>
        </div>

        {catTab === 'archetypes' && (
          <div className="space-y-2">
            {!readOnly && (
              <div className="flex justify-end">
                <button
                  className="btn-accent text-xs py-1"
                  onClick={() => {
                    setErr('');
                    setArchModal({
                      isNew: true,
                      id: '',
                      archetype: '',
                      enabled: true,
                      primary_apps_str: 'tencentmeeting, bilibili_vod',
                      venues_str: '办公室, 家里书房, 通勤地铁',
                      style: '',
                      habits_str: '稳一点, 老样子',
                      forbidden_str: '敬请协助, 恳请您',
                      aliases_json: '{"tencentmeeting": "腾会"}',
                      match_hints: '',
                    });
                  }}
                >
                  <Plus size={13} /> 新增职业原型
                </button>
              </div>
            )}
            <div className="overflow-x-auto">
              <table className="data-table">
                <thead>
                  <tr><th>职业名称</th><th>常用应用与场所</th><th>说话风格与口头禅</th><th>匹配说明</th>{!readOnly && <th>操作</th>}</tr>
                </thead>
                <tbody>
                  {archetypes.map((a) => (
                    <tr key={a.id} style={!a.enabled ? { opacity: 0.55 } : undefined}>
                      <td className="whitespace-nowrap">
                        <div className="font-semibold text-xs">{a.archetype}</div>
                        <code className="text-[11px]" style={{ color: 'var(--muted)' }}>{a.id}</code>
                      </td>
                      <td className="text-xs min-w-[200px]">
                        <div>应用：<code>{(a.primary_apps || []).join(', ')}</code></div>
                        <div style={{ color: 'var(--muted)' }}>场所：{(a.venues || []).join(' / ')}</div>
                      </td>
                      <td className="text-xs min-w-[220px]">
                        <div>{a.style}</div>
                        <div style={{ color: 'var(--muted)' }}>口头禅：{(a.habits || []).join('、')}</div>
                      </td>
                      <td className="text-xs max-w-[220px]" style={{ color: 'var(--muted)' }}>{a.match_hints || '-'}</td>
                      {!readOnly && (
                        <td className="whitespace-nowrap">
                          <div className="flex items-center gap-1">
                            <button
                              className="btn-soft py-1 px-2 text-xs"
                              onClick={() => {
                                setErr('');
                                setArchModal({
                                  ...a,
                                  isNew: false,
                                  primary_apps_str: (a.primary_apps || []).join(', '),
                                  venues_str: (a.venues || []).join(', '),
                                  habits_str: (a.habits || []).join(', '),
                                  forbidden_str: (a.forbidden || []).join(', '),
                                  aliases_json: JSON.stringify(a.aliases || {}, null, 2),
                                });
                              }}
                            >
                              <Edit3 size={12} /> 编辑
                            </button>
                            <button
                              className="btn-soft py-1 px-2 text-xs"
                              style={{ color: 'var(--err-fg)' }}
                              onClick={async () => {
                                if (!window.confirm(`删除职业原型 ${a.archetype}？`)) return;
                                setCatalog(await api.deletePersonaArchetype(a.id));
                              }}
                            >
                              <Trash2 size={12} />
                            </button>
                          </div>
                        </td>
                      )}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {catTab === 'tags' && (
          <div className="space-y-2">
            {!readOnly && (
              <div className="flex justify-end">
                <button
                  className="btn-accent text-xs py-1"
                  onClick={() => {
                    setErr('');
                    setTagModal({ isNew: true, id: '', name: '', category: '作息时段', enabled: true, trigger_hint: '', prompt_effect: '' });
                  }}
                >
                  <Plus size={13} /> 新增行为特征标签
                </button>
              </div>
            )}
            <div className="overflow-x-auto">
              <table className="data-table">
                <thead>
                  <tr><th>标签名 / 分类</th><th>触发特征提示</th><th>对生成口吻与行为的影响</th>{!readOnly && <th>操作</th>}</tr>
                </thead>
                <tbody>
                  {tags.map((t) => (
                    <tr key={t.id} style={!t.enabled ? { opacity: 0.55 } : undefined}>
                      <td className="whitespace-nowrap">
                        <span className="pill pill-blue mr-1">{t.name}</span>
                        <span className="pill pill-gray">{t.category}</span>
                      </td>
                      <td className="text-xs">{t.trigger_hint}</td>
                      <td className="text-xs" style={{ color: 'var(--muted)' }}>{t.prompt_effect}</td>
                      {!readOnly && (
                        <td className="whitespace-nowrap">
                          <div className="flex items-center gap-1">
                            <button
                              className="btn-soft py-1 px-2 text-xs"
                              onClick={() => {
                                setErr('');
                                setTagModal({ ...t, isNew: false });
                              }}
                            >
                              <Edit3 size={12} /> 编辑
                            </button>
                            <button
                              className="btn-soft py-1 px-2 text-xs"
                              style={{ color: 'var(--err-fg)' }}
                              onClick={async () => {
                                if (!window.confirm(`删除行为标签 ${t.name}？`)) return;
                                setCatalog(await api.deletePersonaTag(t.id));
                              }}
                            >
                              <Trash2 size={12} />
                            </button>
                          </div>
                        </td>
                      )}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {catTab === 'expressions' && (
          <div className="space-y-2">
            {!readOnly && (
              <div className="flex justify-end">
                <button
                  className="btn-accent text-xs py-1"
                  onClick={() => {
                    setErr('');
                    setExprModal({ isNew: true, id: '', target_type: 'app', target_id: '', target_cn: '', enabled: true, expressions_str: '' });
                  }}
                >
                  <Plus size={13} /> 新增个性化表达组
                </button>
              </div>
            )}
            <div className="overflow-x-auto">
              <table className="data-table">
                <thead>
                  <tr><th>对象类型 / 名称</th><th>候选个性化口语表达</th>{!readOnly && <th>操作</th>}</tr>
                </thead>
                <tbody>
                  {expressions.map((ex) => (
                    <tr key={ex.id} style={!ex.enabled ? { opacity: 0.55 } : undefined}>
                      <td className="whitespace-nowrap text-xs">
                        <span className="pill pill-gray mr-1.5">{ex.target_type === 'app' ? '应用' : ex.target_type === 'habit_phrase' ? '习惯短语' : '场所'}</span>
                        <strong>{ex.target_cn}</strong> <code className="ml-1" style={{ color: 'var(--muted)' }}>{ex.target_id}</code>
                      </td>
                      <td className="text-xs">
                        <div className="flex flex-wrap gap-1">
                          {(ex.expressions || []).map((w: string, i: number) => (
                            <span key={i} className="pill pill-blue">{w}</span>
                          ))}
                        </div>
                      </td>
                      {!readOnly && (
                        <td className="whitespace-nowrap">
                          <div className="flex items-center gap-1">
                            <button
                              className="btn-soft py-1 px-2 text-xs"
                              onClick={() => {
                                setErr('');
                                setExprModal({ ...ex, isNew: false, expressions_str: (ex.expressions || []).join(', ') });
                              }}
                            >
                              <Edit3 size={12} /> 编辑
                            </button>
                            <button
                              className="btn-soft py-1 px-2 text-xs"
                              style={{ color: 'var(--err-fg)' }}
                              onClick={async () => {
                                if (!window.confirm(`删除表达组 ${ex.target_cn}？`)) return;
                                setCatalog(await api.deletePersonaExpression(ex.id));
                              }}
                            >
                              <Trash2 size={12} />
                            </button>
                          </div>
                        </td>
                      )}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>

      {/* Modal 1: QA Rule */}
      {ruleModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4" style={{ background: 'rgba(18, 22, 30, 0.5)' }}>
          <div className="surface-card w-full max-w-xl p-5 space-y-3 text-xs">
            <h3 className="text-sm font-bold m-0">{ruleModal.isNew ? '新增质检规则' : `编辑质检规则：${ruleModal.rule_id}`}</h3>
            {err && <div className="pill pill-err block py-1.5 px-2.5">{err}</div>}
            <div className="grid grid-cols-2 gap-2.5">
              <div>
                <label className="font-semibold block mb-1">规则编号（英文/下划线）</label>
                <input className="inp-soft w-full font-mono" disabled={!ruleModal.isNew} value={ruleModal.rule_id} onChange={(e) => setRuleModal({ ...ruleModal, rule_id: e.target.value })} placeholder="如 YELLOW_CUSTOM_WORD" />
              </div>
              <div>
                <label className="font-semibold block mb-1">分级</label>
                <select className="inp-soft w-full" value={ruleModal.severity} onChange={(e) => setRuleModal({ ...ruleModal, severity: e.target.value })}>
                  <option value="red">红 · 硬错</option>
                  <option value="yellow">黄 · 边界提醒</option>
                </select>
              </div>
            </div>
            <div>
              <label className="font-semibold block mb-1">规则中文名称</label>
              <input className="inp-soft w-full" value={ruleModal.name} onChange={(e) => setRuleModal({ ...ruleModal, name: e.target.value })} placeholder="如 首轮禁止泄露术语检查" />
            </div>
            <div>
              <label className="font-semibold block mb-1">检测逻辑类型</label>
              <select className="inp-soft w-full" value={ruleModal.check_type} onChange={(e) => setRuleModal({ ...ruleModal, check_type: e.target.value })}>
                {CHECK_TYPES.map((ct) => (
                  <option key={ct.value} value={ct.value}>{ct.label}（参数示例：{ct.hint}）</option>
                ))}
              </select>
            </div>
            <div>
              <label className="font-semibold block mb-1">规则参数（JSON）</label>
              <textarea className="inp-soft w-full h-20 font-mono" value={ruleModal.params_json} onChange={(e) => setRuleModal({ ...ruleModal, params_json: e.target.value })} />
            </div>
            <div>
              <label className="font-semibold block mb-1">规则说明</label>
              <input className="inp-soft w-full" value={ruleModal.description} onChange={(e) => setRuleModal({ ...ruleModal, description: e.target.value })} />
            </div>
            <label className="flex items-center gap-1.5">
              <input type="checkbox" checked={Boolean(ruleModal.enabled)} onChange={(e) => setRuleModal({ ...ruleModal, enabled: e.target.checked })} />
              启用该规则
            </label>
            <div className="flex justify-end gap-2 pt-2">
              <button className="btn-soft" onClick={() => setRuleModal(null)}>取消</button>
              <button className="btn-accent" disabled={saving} onClick={() => void saveQaRule()}>{saving ? '保存中...' : '保存并立即生效'}</button>
            </div>
          </div>
        </div>
      )}

      {/* Modal 2: Archetype */}
      {archModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4" style={{ background: 'rgba(18, 22, 30, 0.5)' }}>
          <div className="surface-card w-full max-w-2xl p-5 space-y-2.5 text-xs max-h-[90vh] overflow-y-auto">
            <h3 className="text-sm font-bold m-0">{archModal.isNew ? '新增职业原型' : `编辑职业原型：${archModal.archetype}`}</h3>
            {err && <div className="pill pill-err block py-1.5 px-2.5">{err}</div>}
            <div className="grid grid-cols-2 gap-2.5">
              <div>
                <label className="font-semibold block mb-1">唯一标识（英文/下划线）</label>
                <input className="inp-soft w-full font-mono" disabled={!archModal.isNew} value={archModal.id} onChange={(e) => setArchModal({ ...archModal, id: e.target.value })} placeholder="如 delivery_dispatcher" />
              </div>
              <div>
                <label className="font-semibold block mb-1">职业名称</label>
                <input className="inp-soft w-full" value={archModal.archetype} onChange={(e) => setArchModal({ ...archModal, archetype: e.target.value })} placeholder="如 物流调度员" />
              </div>
            </div>
            <div>
              <label className="font-semibold block mb-1">常用应用 ID（逗号分隔）</label>
              <input className="inp-soft w-full font-mono" value={archModal.primary_apps_str} onChange={(e) => setArchModal({ ...archModal, primary_apps_str: e.target.value })} />
            </div>
            <div>
              <label className="font-semibold block mb-1">典型场所（逗号分隔，建议 3 个）</label>
              <input className="inp-soft w-full" value={archModal.venues_str} onChange={(e) => setArchModal({ ...archModal, venues_str: e.target.value })} />
            </div>
            <div>
              <label className="font-semibold block mb-1">说话风格描述</label>
              <input className="inp-soft w-full" value={archModal.style} onChange={(e) => setArchModal({ ...archModal, style: e.target.value })} />
            </div>
            <div className="grid grid-cols-2 gap-2.5">
              <div>
                <label className="font-semibold block mb-1">常用口头禅（逗号分隔）</label>
                <input className="inp-soft w-full" value={archModal.habits_str} onChange={(e) => setArchModal({ ...archModal, habits_str: e.target.value })} />
              </div>
              <div>
                <label className="font-semibold block mb-1">禁用书面套话（逗号分隔）</label>
                <input className="inp-soft w-full" value={archModal.forbidden_str} onChange={(e) => setArchModal({ ...archModal, forbidden_str: e.target.value })} />
              </div>
            </div>
            <div>
              <label className="font-semibold block mb-1">默认个性化表达（JSON）</label>
              <textarea className="inp-soft w-full h-16 font-mono" value={archModal.aliases_json} onChange={(e) => setArchModal({ ...archModal, aliases_json: e.target.value })} />
            </div>
            <div>
              <label className="font-semibold block mb-1">匹配特征说明（供规则与 LLM 匹配参考）</label>
              <input className="inp-soft w-full" value={archModal.match_hints} onChange={(e) => setArchModal({ ...archModal, match_hints: e.target.value })} />
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button className="btn-soft" onClick={() => setArchModal(null)}>取消</button>
              <button className="btn-accent" disabled={saving} onClick={() => void saveArchetype()}>{saving ? '保存中...' : '保存'}</button>
            </div>
          </div>
        </div>
      )}

      {/* Modal 3: Behavior Tag */}
      {tagModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4" style={{ background: 'rgba(18, 22, 30, 0.5)' }}>
          <div className="surface-card w-full max-w-lg p-5 space-y-2.5 text-xs">
            <h3 className="text-sm font-bold m-0">{tagModal.isNew ? '新增行为特征标签' : `编辑标签：${tagModal.name}`}</h3>
            {err && <div className="pill pill-err block py-1.5 px-2.5">{err}</div>}
            <div className="grid grid-cols-2 gap-2.5">
              <div>
                <label className="font-semibold block mb-1">标签标识（英文/下划线）</label>
                <input className="inp-soft w-full font-mono" disabled={!tagModal.isNew} value={tagModal.id} onChange={(e) => setTagModal({ ...tagModal, id: e.target.value })} placeholder="如 early_bird" />
              </div>
              <div>
                <label className="font-semibold block mb-1">标签中文名</label>
                <input className="inp-soft w-full" value={tagModal.name} onChange={(e) => setTagModal({ ...tagModal, name: e.target.value })} placeholder="如 早起打卡族" />
              </div>
            </div>
            <div>
              <label className="font-semibold block mb-1">分类</label>
              <input className="inp-soft w-full" value={tagModal.category} onChange={(e) => setTagModal({ ...tagModal, category: e.target.value })} placeholder="如 作息时段 / 表达习惯 / 体验容忍度" />
            </div>
            <div>
              <label className="font-semibold block mb-1">触发特征说明</label>
              <input className="inp-soft w-full" value={tagModal.trigger_hint} onChange={(e) => setTagModal({ ...tagModal, trigger_hint: e.target.value })} />
            </div>
            <div>
              <label className="font-semibold block mb-1">对对话口吻与行为的影响</label>
              <textarea className="inp-soft w-full h-16" value={tagModal.prompt_effect} onChange={(e) => setTagModal({ ...tagModal, prompt_effect: e.target.value })} />
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button className="btn-soft" onClick={() => setTagModal(null)}>取消</button>
              <button className="btn-accent" disabled={saving} onClick={() => void saveTag()}>{saving ? '保存中...' : '保存'}</button>
            </div>
          </div>
        </div>
      )}

      {/* Modal 4: Personalized Expression Pool */}
      {exprModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4" style={{ background: 'rgba(18, 22, 30, 0.5)' }}>
          <div className="surface-card w-full max-w-lg p-5 space-y-2.5 text-xs">
            <h3 className="text-sm font-bold m-0">{exprModal.isNew ? '新增个性化表达组' : `编辑表达组：${exprModal.target_cn}`}</h3>
            {err && <div className="pill pill-err block py-1.5 px-2.5">{err}</div>}
            <div className="grid grid-cols-2 gap-2.5">
              <div>
                <label className="font-semibold block mb-1">表达组 ID</label>
                <input className="inp-soft w-full font-mono" disabled={!exprModal.isNew} value={exprModal.id} onChange={(e) => setExprModal({ ...exprModal, id: e.target.value })} placeholder="如 expr_qq_voip" />
              </div>
              <div>
                <label className="font-semibold block mb-1">对象类型</label>
                <select className="inp-soft w-full" value={exprModal.target_type} onChange={(e) => setExprModal({ ...exprModal, target_type: e.target.value })}>
                  <option value="app">应用</option>
                  <option value="habit_phrase">习惯短语</option>
                  <option value="venue">场所</option>
                </select>
              </div>
            </div>
            <div className="grid grid-cols-2 gap-2.5">
              <div>
                <label className="font-semibold block mb-1">目标标识（如 app_id）</label>
                <input className="inp-soft w-full font-mono" value={exprModal.target_id} onChange={(e) => setExprModal({ ...exprModal, target_id: e.target.value })} />
              </div>
              <div>
                <label className="font-semibold block mb-1">中文名称</label>
                <input className="inp-soft w-full" value={exprModal.target_cn} onChange={(e) => setExprModal({ ...exprModal, target_cn: e.target.value })} />
              </div>
            </div>
            <div>
              <label className="font-semibold block mb-1">候选个性化表达（逗号或换行分隔）</label>
              <textarea className="inp-soft w-full h-20" value={exprModal.expressions_str} onChange={(e) => setExprModal({ ...exprModal, expressions_str: e.target.value })} placeholder="如 腾会, 视频例会, 开那个会" />
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button className="btn-soft" onClick={() => setExprModal(null)}>取消</button>
              <button className="btn-accent" disabled={saving} onClick={() => void saveExpression()}>{saving ? '保存中...' : '保存'}</button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
