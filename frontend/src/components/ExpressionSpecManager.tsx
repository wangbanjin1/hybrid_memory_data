import { useCallback, useEffect, useMemo, useState } from 'react';
import { CheckCircle2, Play, Plus, RefreshCw, Save, X } from 'lucide-react';
import { api } from '../api';

const FORMULA_SLOT_OPTIONS = [
  '① 话语铺垫（可选）',
  '② 诉求主干（必选·互斥）',
  '③ 信息完整与呈现（必选）',
  '④ 句式与语气修饰（可选）',
  '⑤ 发送节奏与表层噪声（可叠加）',
  '正交·业务内容槽位（与表达公式相乘）',
];

const BASIS_OPTIONS = ['单句文本', '需业务规则', '需历史上下文', '需基准对照'];

export function ExpressionSpecManager({ readOnly = false }: { readOnly?: boolean }) {
  const [spec, setSpec] = useState<Record<string, any> | null>(null);
  const [tab, setTab] = useState<'weights' | 'factors' | 'sampler'>('weights');
  const [weightsDraft, setWeightsDraft] = useState<Record<string, string>>({});
  const [forbDraft, setForbDraft] = useState<Record<string, boolean>>({});
  const [synDraft, setSynDraft] = useState<Record<string, string>>({});
  const [baseTotalDraft, setBaseTotalDraft] = useState('1000');

  const [slotFilter, setSlotFilter] = useState('ALL');
  const [statusFilter, setStatusFilter] = useState('ALL');
  const [basisFilter, setBasisFilter] = useState('ALL');
  const [searchText, setSearchText] = useState('');

  const [newFactorModal, setNewFactorModal] = useState<Record<string, any> | null>(null);
  const [samplePreview, setSamplePreview] = useState<Record<string, any> | null>(null);
  const [includePending, setIncludePending] = useState(true);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState('');
  const [err, setErr] = useState('');

  const hydrateDrafts = useCallback((data: Record<string, any>) => {
    const w: Record<string, string> = {};
    for (const ax of data.axes || []) {
      for (const st of ax.states || []) {
        w[st.key] = String(st.weight);
      }
    }
    const f: Record<string, boolean> = {};
    for (const r of data.forbidden_rules || []) {
      f[r.id] = Boolean(r.enabled);
    }
    const s: Record<string, string> = {};
    for (const r of data.synergy_rules || []) {
      s[r.id] = String(r.multiplier);
    }
    setWeightsDraft(w);
    setForbDraft(f);
    setSynDraft(s);
    setBaseTotalDraft(String(data.base_sample_total || 1000));
  }, []);

  const loadSpec = useCallback(async () => {
    try {
      setErr('');
      const data = await api.getExpressionSpec();
      setSpec(data);
      hydrateDrafts(data);
    } catch (e: any) {
      setErr(e.message || '加载意图表达体系失败');
    }
  }, [hydrateDrafts]);

  useEffect(() => {
    void loadSpec();
  }, [loadSpec]);

  async function handleSyncExcel() {
    setBusy(true);
    setErr('');
    setMsg('');
    try {
      const data = await api.syncExpressionSpec();
      setSpec(data);
      hydrateDrafts(data);
      setMsg('已从 docs/意图表达维度推导.xlsx 热同步最新版本（保留本地覆盖）');
    } catch (e: any) {
      setErr(e.message || '同步 Excel 失败');
    } finally {
      setBusy(false);
    }
  }

  async function handleSaveParams() {
    setBusy(true);
    setErr('');
    setMsg('');
    try {
      const state_weight_overrides: Record<string, number> = {};
      for (const [k, v] of Object.entries(weightsDraft)) {
        state_weight_overrides[k] = Number(v);
      }
      const synergy_multiplier_overrides: Record<string, number> = {};
      for (const [k, v] of Object.entries(synDraft)) {
        synergy_multiplier_overrides[k] = Number(v);
      }
      const data = await api.updateExpressionSpecParams({
        state_weight_overrides,
        forbidden_rule_overrides: forbDraft,
        synergy_multiplier_overrides,
        base_sample_total: Math.max(10, Number(baseTotalDraft) || 1000),
      });
      setSpec(data);
      hydrateDrafts(data);
      setMsg('已保存先验权重与规则覆盖，并实时重算 216 格高频分布与配额');
    } catch (e: any) {
      setErr(e.message || '保存参数失败');
    } finally {
      setBusy(false);
    }
  }

  async function handlePromoteFactor(factorId: string, nextStatus: string) {
    setBusy(true);
    setErr('');
    setMsg('');
    try {
      const data = await api.updateExpressionFactorStatus(factorId, nextStatus);
      setSpec(data);
      setMsg(`已更新因子 ${factorId} 状态为「${nextStatus}」`);
    } catch (e: any) {
      setErr(e.message || '更新因子状态失败');
    } finally {
      setBusy(false);
    }
  }

  async function handleCreateFactor() {
    if (!newFactorModal) return;
    setBusy(true);
    setErr('');
    setMsg('');
    try {
      const res = await api.createExpressionFactor(newFactorModal);
      setSpec(res.spec);
      setNewFactorModal(null);
      setMsg(`已新增蒸馏因子 ${res.created_factor.id}（${res.created_factor.label}）`);
    } catch (e: any) {
      setErr(e.message || '新增因子失败');
    } finally {
      setBusy(false);
    }
  }

  async function handlePreviewSampling() {
    setBusy(true);
    setErr('');
    try {
      const res = await api.previewExpressionSampling({
        total_samples: Math.max(50, Number(baseTotalDraft) || 1000),
        include_pending: includePending,
      });
      setSamplePreview(res);
      setTab('sampler');
    } catch (e: any) {
      setErr(e.message || '生成采样预演失败');
    } finally {
      setBusy(false);
    }
  }

  const filteredFactors = useMemo(() => {
    const q = searchText.trim().toLowerCase();
    return (spec?.factors || []).filter((f: any) => {
      if (slotFilter !== 'ALL' && f.formula_slot !== slotFilter) return false;
      if (statusFilter !== 'ALL' && f.source_status !== statusFilter) return false;
      if (basisFilter !== 'ALL' && f.decision_basis !== basisFilter) return false;
      if (q) {
        const hay = `${f.id} ${f.subcategory} ${f.label} ${f.example}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [spec, slotFilter, statusFilter, basisFilter, searchText]);

  if (!spec) {
    return (
      <div className="surface-card p-5 text-xs">
        {err ? <div style={{ color: 'var(--err-fg)' }}>{err}</div> : '正在加载意图表达体系与蒸馏配置...'}
      </div>
    );
  }

  const summary = spec.summary || {};
  const pendingCount = summary.factor_by_status?.['外部反哺待审核'] || 0;

  return (
    <div className="surface-card p-5 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h3 className="text-sm font-bold m-0 pl-2.5 border-l-4" style={{ borderColor: 'var(--accent)' }}>
            意图表达体系与蒸馏配置（5 槽位公式 + 交互五维 A–E）
          </h3>
          <div className="text-xs mt-0.5" style={{ color: 'var(--muted)' }}>
            单一事实源：docs/意图表达维度推导.xlsx（上次同步：{spec.synced_at || '-'}）；本地调参与蒸馏转正写入非破坏式覆盖层。
          </div>
        </div>
        <div className="flex items-center gap-2 flex-wrap">
          <button className="btn-soft text-xs" disabled={busy} onClick={handlePreviewSampling}>
            <Play size={13} /> 两级采样预演
          </button>
          {!readOnly && (
            <button className="btn-soft text-xs" disabled={busy} onClick={handleSyncExcel}>
              <RefreshCw size={13} /> 从 Excel 热同步
            </button>
          )}
        </div>
      </div>

      {err && <div className="p-2.5 rounded text-xs" style={{ background: 'var(--err-bg)', color: 'var(--err-fg)' }}>{err}</div>}
      {msg && <div className="p-2.5 rounded text-xs" style={{ background: 'var(--ok-bg)', color: 'var(--ok-fg)' }}>{msg}</div>}

      {/* KPI Strip */}
      <div className="grid grid-cols-2 md:grid-cols-6 gap-2.5 text-xs">
        <div className="surface-sub p-2.5">
          <div style={{ color: 'var(--muted)' }}>有效组合空间</div>
          <div className="text-base font-bold mt-0.5">{summary.valid_combinations} / {summary.theoretical_combinations}</div>
        </div>
        <div className="surface-sub p-2.5">
          <div style={{ color: 'var(--muted)' }}>核心高频（前70%）</div>
          <div className="text-base font-bold mt-0.5">{summary.core_high_freq_count} 种（{((summary.core_high_freq_prob || 0) * 100).toFixed(1)}%）</div>
        </div>
        <div className="surface-sub p-2.5">
          <div style={{ color: 'var(--muted)' }}>少见保底（长尾）</div>
          <div className="text-base font-bold mt-0.5">{summary.long_tail_count} 种</div>
        </div>
        <div className="surface-sub p-2.5">
          <div style={{ color: 'var(--muted)' }}>当前建议总配额</div>
          <div className="text-base font-bold mt-0.5">{summary.total_suggested_quota} 条</div>
        </div>
        <div className="surface-sub p-2.5">
          <div style={{ color: 'var(--muted)' }}>稳定编码素材总数</div>
          <div className="text-base font-bold mt-0.5">{summary.factor_total} 项</div>
        </div>
        <div className="surface-sub p-2.5">
          <div style={{ color: 'var(--muted)' }}>外部反哺待审核</div>
          <div className="text-base font-bold mt-0.5" style={{ color: pendingCount > 0 ? 'var(--accent)' : 'var(--ok-fg)' }}>{pendingCount} 项</div>
        </div>
      </div>

      {/* Sub-tabs */}
      <div className="flex items-center gap-2 border-b pb-2" style={{ borderColor: 'var(--border)' }}>
        <button className={tab === 'weights' ? 'btn-accent text-xs' : 'btn-soft text-xs'} onClick={() => setTab('weights')}>
          五维权重与高频 Top 15
        </button>
        <button className={tab === 'factors' ? 'btn-accent text-xs' : 'btn-soft text-xs'} onClick={() => setTab('factors')}>
          稳定编码素材库与蒸馏审阅（{summary.factor_total}）
        </button>
        <button className={tab === 'sampler' ? 'btn-accent text-xs' : 'btn-soft text-xs'} onClick={() => setTab('sampler')}>
          两级配额采样预演
        </button>
      </div>

      {tab === 'weights' && (
        <div className="space-y-4">
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            {/* Editable A-E Weights */}
            <div className="space-y-2">
              <div className="flex items-center justify-between">
                <strong className="text-xs">交互五维（A–E）17 态先验权重</strong>
                <div className="flex items-center gap-2 text-xs">
                  <span>基准总样本量</span>
                  <input
                    className="inp-soft w-20 py-1 text-right"
                    disabled={readOnly}
                    value={baseTotalDraft}
                    onChange={(e) => setBaseTotalDraft(e.target.value)}
                  />
                  {!readOnly && (
                    <button className="btn-accent text-xs py-1" disabled={busy} onClick={handleSaveParams}>
                      <Save size={12} /> 保存并重算
                    </button>
                  )}
                </div>
              </div>
              <table className="data-table text-xs">
                <thead>
                  <tr><th>维度</th><th>键</th><th>细分情况</th><th className="text-right">先验权重</th><th className="text-right">归一化</th></tr>
                </thead>
                <tbody>
                  {(spec.axes || []).flatMap((ax: any) =>
                    (ax.states || []).map((st: any) => (
                      <tr key={st.key}>
                        <td>{ax.axis_name}</td>
                        <td className="font-mono">{st.key}</td>
                        <td>{st.label}</td>
                        <td className="text-right">
                          <input
                            className="inp-soft w-16 py-0.5 text-right"
                            disabled={readOnly}
                            value={weightsDraft[st.key] ?? String(st.weight)}
                            onChange={(e) => setWeightsDraft((p) => ({ ...p, [st.key]: e.target.value }))}
                          />
                        </td>
                        <td className="text-right font-semibold">{((st.normalized_weight || 0) * 100).toFixed(1)}%</td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>

            {/* Top 15 & Rules */}
            <div className="space-y-3">
              <strong className="text-xs block">核心高频五维路径 Top 15（实时联动）</strong>
              <table className="data-table text-xs">
                <thead>
                  <tr><th>#</th><th>五维组合路径</th><th className="text-right">概率</th><th className="text-right">配额</th></tr>
                </thead>
                <tbody>
                  {(spec.top_15 || []).map((t: any) => (
                    <tr key={t.combo_key}>
                      <td>{t.rank}</td>
                      <td>
                        <span className="font-mono text-[11px] mr-1.5" style={{ color: 'var(--muted)' }}>{t.combo_key}</span>
                        {t.labels?.A?.split('（')[0]} · {t.labels?.B?.split('（')[0]} · {t.labels?.C?.split('（')[0]} · {t.labels?.D?.split(' ')[0]} · {t.labels?.E?.split('（')[0]}
                      </td>
                      <td className="text-right font-semibold">{(t.final_prob * 100).toFixed(2)}%</td>
                      <td className="text-right">{t.suggested_quota}</td>
                    </tr>
                  ))}
                </tbody>
              </table>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                <div className="surface-sub p-2.5 space-y-1.5 text-xs">
                  <strong>硬互斥规则（5 条）</strong>
                  {(spec.forbidden_rules || []).map((r: any) => (
                    <label key={r.id} className="flex items-center justify-between gap-2">
                      <span className="truncate" title={r.combination}>{r.id}：{r.combination}</span>
                      <input
                        type="checkbox"
                        disabled={readOnly}
                        checked={Boolean(forbDraft[r.id])}
                        onChange={(e) => setForbDraft((p) => ({ ...p, [r.id]: e.target.checked }))}
                      />
                    </label>
                  ))}
                </div>
                <div className="surface-sub p-2.5 space-y-1.5 text-xs">
                  <strong>联动倍率（6 条）</strong>
                  {(spec.synergy_rules || []).map((r: any) => (
                    <div key={r.id} className="flex items-center justify-between gap-2">
                      <span className="truncate" title={r.condition}>{r.id}：{r.condition}</span>
                      <input
                        className="inp-soft w-14 py-0.5 text-right"
                        disabled={readOnly}
                        value={synDraft[r.id] ?? String(r.multiplier)}
                        onChange={(e) => setSynDraft((p) => ({ ...p, [r.id]: e.target.value }))}
                      />
                    </div>
                  ))}
                </div>
              </div>
            </div>
          </div>
        </div>
      )}

      {tab === 'factors' && (
        <div className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
            <div className="flex flex-wrap items-center gap-2">
              <select className="inp-soft py-1" value={slotFilter} onChange={(e) => setSlotFilter(e.target.value)}>
                <option value="ALL">全部表达公式槽位</option>
                {FORMULA_SLOT_OPTIONS.map((s) => <option key={s} value={s}>{s}</option>)}
              </select>
              <select className="inp-soft py-1" value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
                <option value="ALL">全部来源状态</option>
                <option value="自顶向下已有基线">自顶向下已有基线</option>
                <option value="外部反哺待审核">外部反哺待审核</option>
                <option value="正式启用">正式启用（已转正）</option>
              </select>
              <select className="inp-soft py-1" value={basisFilter} onChange={(e) => setBasisFilter(e.target.value)}>
                <option value="ALL">全部判定依据</option>
                {BASIS_OPTIONS.map((b) => <option key={b} value={b}>{b}</option>)}
              </select>
              <input
                className="inp-soft py-1 w-48"
                placeholder="搜索编码 / 因子 / 示例..."
                value={searchText}
                onChange={(e) => setSearchText(e.target.value)}
              />
              <span style={{ color: 'var(--muted)' }}>命中 {filteredFactors.length} 项</span>
            </div>
            {!readOnly && (
              <button
                className="btn-accent text-xs"
                onClick={() => setNewFactorModal({
                  formula_slot: FORMULA_SLOT_OPTIONS[1],
                  subcategory: '目的与逻辑',
                  label: '',
                  decision_basis: '单句文本',
                  linked_axes: '沟通方式与态度',
                  example: '',
                  source_status: '外部反哺待审核',
                })}
              >
                <Plus size={13} /> 新增蒸馏因子
              </button>
            )}
          </div>

          <div className="max-h-[420px] overflow-y-auto">
            <table className="data-table text-xs">
              <thead>
                <tr>
                  <th>因子编码</th>
                  <th>状态</th>
                  <th>表达公式槽位</th>
                  <th>子类 / 细粒度因子</th>
                  <th>判定依据</th>
                  <th>典型表达小举例</th>
                  {!readOnly && <th>审阅操作</th>}
                </tr>
              </thead>
              <tbody>
                {filteredFactors.map((f: any) => (
                  <tr key={f.id}>
                    <td className="font-mono font-semibold">{f.id}</td>
                    <td>
                      <span className={`pill ${f.source_status === '外部反哺待审核' ? 'pill-warn' : 'pill-ok'}`}>
                        {f.source_status}
                      </span>
                    </td>
                    <td>{f.formula_slot}</td>
                    <td>
                      <span style={{ color: 'var(--muted)' }}>{f.subcategory} · </span>
                      <strong>{f.label}</strong>
                    </td>
                    <td>{f.decision_basis}</td>
                    <td className="max-w-[280px]">{f.example}</td>
                    {!readOnly && (
                      <td>
                        {f.source_status === '外部反哺待审核' ? (
                          <button
                            className="btn-soft py-0.5 px-2 text-xs"
                            disabled={busy}
                            onClick={() => handlePromoteFactor(f.id, '正式启用')}
                          >
                            <CheckCircle2 size={12} /> 审核转正
                          </button>
                        ) : (
                          <span style={{ color: 'var(--muted)' }}>已生效</span>
                        )}
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {tab === 'sampler' && (
        <div className="space-y-3 text-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <label className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={includePending}
                onChange={(e) => setIncludePending(e.target.checked)}
              />
              <span>预演包含「外部反哺待审核」候选因子</span>
            </label>
            <button className="btn-accent text-xs" disabled={busy} onClick={handlePreviewSampling}>
              <Play size={12} /> 按当前配额重跑采样预演
            </button>
          </div>
          {samplePreview ? (
            <>
              <div className="grid grid-cols-2 md:grid-cols-4 gap-2.5">
                <div className="surface-sub p-2.5">
                  <div style={{ color: 'var(--muted)' }}>实际生成采样卡</div>
                  <div className="text-base font-bold mt-0.5">{samplePreview.actual_total} 张</div>
                </div>
                <div className="surface-sub p-2.5">
                  <div style={{ color: 'var(--muted)' }}>覆盖有效五维组合</div>
                  <div className="text-base font-bold mt-0.5">{samplePreview.valid_combos_covered} / {summary.valid_combinations}</div>
                </div>
                <div className="surface-sub p-2.5">
                  <div style={{ color: 'var(--muted)' }}>覆盖表达单因子</div>
                  <div className="text-base font-bold mt-0.5">{samplePreview.expression_factors_covered} / {samplePreview.expression_factors_total}</div>
                </div>
                <div className="surface-sub p-2.5">
                  <div style={{ color: 'var(--muted)' }}>表达单因子覆盖率</div>
                  <div className="text-base font-bold mt-0.5">{((samplePreview.coverage_ratio || 0) * 100).toFixed(1)}%</div>
                </div>
              </div>
              <table className="data-table text-xs">
                <thead>
                  <tr><th>采样卡号</th><th>五维组合键</th><th>分层</th><th>选中稳定编码</th><th>对应表达特征</th></tr>
                </thead>
                <tbody>
                  {(samplePreview.sample_cards || []).map((card: any) => (
                    <tr key={card.card_id}>
                      <td className="font-mono">{card.card_id}</td>
                      <td className="font-mono">{card.combo_key}</td>
                      <td>{card.tier}</td>
                      <td className="font-mono">{(card.factor_ids || []).join(', ')}</td>
                      <td>{(card.factor_labels || []).join(' · ')}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </>
          ) : (
            <div className="surface-sub p-4 text-center" style={{ color: 'var(--muted)' }}>
              点击上方「两级采样预演」按钮查看 216 格配额与稳定编码素材抽样结果。
            </div>
          )}
        </div>
      )}

      {/* Modal: Add custom distilled factor */}
      {newFactorModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/45 p-4">
          <div className="surface-card w-full max-w-xl overflow-hidden shadow-2xl">
            <div className="flex items-center justify-between px-5 py-3 border-b" style={{ borderColor: 'var(--border)', background: 'var(--sub)' }}>
              <strong>新增自下而上蒸馏因子（自动顺延分配稳定编码）</strong>
              <button className="btn-soft" onClick={() => setNewFactorModal(null)}><X size={14} /></button>
            </div>
            <div className="p-5 space-y-3 text-xs">
              <div className="grid grid-cols-2 gap-3">
                <label className="flex flex-col gap-1">
                  <span>归属表达公式槽位</span>
                  <select
                    className="inp-soft"
                    value={newFactorModal.formula_slot}
                    onChange={(e) => setNewFactorModal((p: any) => ({ ...p, formula_slot: e.target.value }))}
                  >
                    {FORMULA_SLOT_OPTIONS.map((s) => <option key={s} value={s}>{s}</option>)}
                  </select>
                </label>
                <label className="flex flex-col gap-1">
                  <span>判定依据</span>
                  <select
                    className="inp-soft"
                    value={newFactorModal.decision_basis}
                    onChange={(e) => setNewFactorModal((p: any) => ({ ...p, decision_basis: e.target.value }))}
                  >
                    {BASIS_OPTIONS.map((b) => <option key={b} value={b}>{b}</option>)}
                  </select>
                </label>
                <label className="flex flex-col gap-1">
                  <span>中文子类</span>
                  <input
                    className="inp-soft"
                    value={newFactorModal.subcategory}
                    onChange={(e) => setNewFactorModal((p: any) => ({ ...p, subcategory: e.target.value }))}
                  />
                </label>
                <label className="flex flex-col gap-1">
                  <span>初始状态</span>
                  <select
                    className="inp-soft"
                    value={newFactorModal.source_status}
                    onChange={(e) => setNewFactorModal((p: any) => ({ ...p, source_status: e.target.value }))}
                  >
                    <option value="外部反哺待审核">外部反哺待审核</option>
                    <option value="正式启用">正式启用</option>
                  </select>
                </label>
                <label className="flex flex-col gap-1 col-span-2">
                  <span>细粒度表达因子名称</span>
                  <input
                    className="inp-soft"
                    placeholder="如：对比此前承诺与当前实测落差"
                    value={newFactorModal.label}
                    onChange={(e) => setNewFactorModal((p: any) => ({ ...p, label: e.target.value }))}
                  />
                </label>
                <label className="flex flex-col gap-1 col-span-2">
                  <span>典型表达小举例</span>
                  <textarea
                    className="inp-soft min-h-[60px]"
                    placeholder="如：明明显示保障已经开了，怎么画面还是转圈卡顿？"
                    value={newFactorModal.example}
                    onChange={(e) => setNewFactorModal((p: any) => ({ ...p, example: e.target.value }))}
                  />
                </label>
              </div>
            </div>
            <div className="flex justify-end gap-2 px-5 py-3 border-t" style={{ borderColor: 'var(--border)', background: 'var(--sub)' }}>
              <button className="btn-soft" onClick={() => setNewFactorModal(null)}>取消</button>
              <button className="btn-accent" disabled={busy || !newFactorModal.label.trim()} onClick={handleCreateFactor}>
                <Save size={13} /> 保存并分配编码
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
