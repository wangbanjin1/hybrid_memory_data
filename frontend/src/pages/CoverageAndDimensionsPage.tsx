import { useCallback, useEffect, useState } from 'react';
import { Edit3, ExternalLink, Plus, Save, Trash2, X } from 'lucide-react';
import { api } from '../api';

interface Props {
  runId: string;
  onJumpQaQuery: (query: string) => void;
  /** 精简模式：仅保留当前批次基本评测点覆盖矩阵与比例核对（隐藏重型维护表） */
  compact?: boolean;
}

const RATIO_CN: Record<string, string> = {
  natural_language_ratio: '自然语言输入占比',
  semi_structured_3gpp_opt1_ratio: '半结构化输入占比',
  requires_memory_ratio: '需要记忆的题目占比',
  positive_ratio: '正向样例占比',
  composite_ratio: '一题多考占比',
};

function splitBullets(raw: string): string[] {
  return String(raw || '')
    .split(/[•◦]+/)
    .map((s) => s.trim())
    .filter(Boolean);
}

export function CoverageAndDimensionsPage({ runId, onJumpQaQuery, compact = false }: Props) {
  const [ov, setOv] = useState<Record<string, any> | null>(null);
  const [turnFilter, setTurnFilter] = useState<'all' | '1' | '2' | '3'>('all');
  const [taskFilter, setTaskFilter] = useState<'all' | 'covered' | 'missing'>('all');
  const [dimModal, setDimModal] = useState<Record<string, any> | null>(null);
  const [modeModal, setModeModal] = useState<Record<string, any> | null>(null);
  const [saving, setSaving] = useState(false);
  const [err, setErr] = useState('');

  const load = useCallback(async () => {
    if (!runId) return;
    const data = await api.getRunOverview(runId);
    setOv(data);
  }, [runId]);

  useEffect(() => {
    void load();
  }, [load]);

  if (!runId) return <div className="surface-card p-6 text-sm">请先在顶部选择一个数据批次。</div>;
  if (!ov) return <div className="surface-card p-6 text-sm">正在加载当前批次覆盖分析...</div>;

  const dims: Array<Record<string, any>> = ov.dimension_matrix || [];
  const modes: Array<Record<string, any>> = ov.interaction_modes || [];
  const tc65: Record<string, any> = ov.task_coverage_65 || {};
  const tc65Levels: Array<Record<string, any>> = tc65.levels || [];
  const tc65Total = Number(tc65.total_tasks || 65);
  const tc65Covered = Number(tc65.covered_tasks || 0);
  const tc65RegTotal = Number(tc65.regular_total || 53);
  const tc65RegCov = Number(tc65.regular_covered || 0);
  const tc65HoldTotal = Number(tc65.holdout_total || 12);
  const tc65HoldCov = Number(tc65.holdout_covered || 0);
  const enabledDims = dims.filter((d) => d.enabled);
  const coveredModes = modes.filter((m) => m.count > 0).length;
  const maxDimTotal = Math.max(...dims.filter((d) => !d.cross_cutting).map((d) => d.expanded_total || 1), 1);

  const filteredModes = modes.filter((m) => {
    if (turnFilter === 'all') return true;
    return String(m.code || '').startsWith(`I${turnFilter}`);
  });

  const actRatios = ov.session_metrics?.actual_ratios || {};
  const tgtRatios = ov.session_metrics?.target_ratios || {};

  async function saveDimension() {
    if (!dimModal) return;
    setSaving(true);
    setErr('');
    try {
      await api.upsertDimension({
        code: String(dimModal.code || '').trim(),
        module: String(dimModal.module || '自定义评测维度').trim(),
        name: String(dimModal.name || '').trim(),
        scenarios: String(dimModal.scenarios || '').trim(),
        metrics: String(dimModal.metrics || '').trim(),
        quota_weight: Number(dimModal.quota_weight ?? 1.0),
        enabled: Boolean(dimModal.enabled),
        interaction_modes_pos: String(dimModal.modes_pos_str || '')
          .split(/[,，\s]+/)
          .filter(Boolean),
        interaction_modes_neg: String(dimModal.modes_neg_str || '')
          .split(/[,，\s]+/)
          .filter(Boolean),
      });
      setDimModal(null);
      await load();
    } catch (e: any) {
      setErr(e.message || '保存维度失败');
    } finally {
      setSaving(false);
    }
  }

  async function removeCustomDim(code: string) {
    await api.deleteDimension(code);
    await load();
  }

  async function saveMode() {
    if (!modeModal) return;
    setSaving(true);
    setErr('');
    try {
      await api.upsertMode({
        code: String(modeModal.code || '').trim(),
        turn_group: String(modeModal.turn_group || '').trim(),
        name: String(modeModal.name || '').trim(),
        transaction: String(modeModal.transaction || '').trim(),
        flow: String(modeModal.flow || '').trim(),
        eval_role: String(modeModal.eval_role || '').trim(),
        simulator_rule: String(modeModal.simulator_rule || '').trim(),
      });
      setModeModal(null);
      await load();
    } catch (e: any) {
      setErr(e.message || '保存交互模式失败');
    } finally {
      setSaving(false);
    }
  }

  const customAdded: string[] = ov.override_applied?.custom_added || [];

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        <div className="surface-card p-3.5">
          <div className="text-xs" style={{ color: 'var(--muted)' }}>当前分析批次</div>
          <div className="font-mono font-bold text-sm mt-1 truncate">{ov.run_id}</div>
          <div className="text-xs mt-0.5" style={{ color: 'var(--muted)' }}>
            {ov.summary?.total_users} 人 / {ov.summary?.total_sessions} 题
          </div>
        </div>
        <div className="surface-card p-3.5">
          <div className="text-xs" style={{ color: 'var(--muted)' }}>评测点覆盖（65 项）</div>
          <div className="text-2xl font-bold mt-0.5" style={{ color: tc65Covered > 0 ? 'var(--ok-fg)' : 'var(--warn-fg)' }}>
            {tc65Covered} / {tc65Total}
          </div>
          <div className="text-[11px] mt-0.5" style={{ color: 'var(--muted)' }}>
            常规池 {tc65RegCov}/{tc65RegTotal} · 留出池 {tc65HoldCov}/{tc65HoldTotal}
          </div>
        </div>
        <div className="surface-card p-3.5">
          <div className="text-xs" style={{ color: 'var(--muted)' }}>交互模式覆盖</div>
          <div className="text-2xl font-bold mt-0.5" style={{ color: 'var(--accent)' }}>
            {coveredModes} / {modes.length}
          </div>
          <div className="text-[11px] mt-0.5" style={{ color: 'var(--muted)' }}>
            单轮处理与多轮确认
          </div>
        </div>
        <div className="surface-card p-3.5">
          <div className="text-xs" style={{ color: 'var(--muted)' }}>自动校验与人工复核</div>
          <div className="text-base font-bold mt-1" style={{ color: ov.summary?.deterministic_errors ? 'var(--err-fg)' : 'var(--ok-fg)' }}>
            校验错误 {ov.summary?.deterministic_errors ?? 0} 条
          </div>
          <div className="text-[11px] mt-0.5" style={{ color: 'var(--muted)' }}>
            已审 {ov.review_counts?.reviewed}/{ov.review_counts?.total} · 红{ov.severity_counts?.red}/黄{ov.severity_counts?.yellow}
          </div>
        </div>
      </div>

      {/* 0. 65 项评测点覆盖矩阵（对齐评测任务树，消除旧版代号） */}
      <div className="surface-card p-4 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-base font-bold m-0 pl-2.5 border-l-4" style={{ borderColor: 'var(--accent)' }}>
            当前批次 65 项评测点覆盖矩阵（绿色＝已覆盖 · 灰色＝未覆盖）
          </h2>
          <div className="flex flex-wrap items-center gap-1.5 text-xs">
            {([
              ['all', `全部 (${tc65Total})`],
              ['covered', `已覆盖 (${tc65Covered})`],
              ['missing', `未覆盖 (${Math.max(0, tc65Total - tc65Covered)})`],
            ] as const).map(([k, lbl]) => (
              <button
                key={k}
                type="button"
                className={taskFilter === k ? 'btn-accent py-1 px-2.5 text-xs' : 'btn-soft py-1 px-2.5 text-xs'}
                onClick={() => setTaskFilter(k)}
              >
                {lbl}
              </button>
            ))}
          </div>
        </div>

        <div className="space-y-4">
          {tc65Levels.map((lv, lvIdx) => {
            const visibleBranches = (lv.branches || [])
              .map((br: any) => ({
                ...br,
                filteredTasks: (br.tasks || []).filter((t: any) =>
                  taskFilter === 'all' ? true : taskFilter === 'covered' ? t.covered : !t.covered,
                ),
              }))
              .filter((br: any) => br.filteredTasks.length > 0);
            if (visibleBranches.length === 0) return null;
            return (
              <div key={lvIdx} className="space-y-2.5">
                <div className="flex items-center justify-between border-b pb-1.5" style={{ borderColor: 'var(--border)' }}>
                  <div className="text-xs font-bold" style={{ color: 'var(--text)' }}>
                    {['一', '二', '三', '四'][lvIdx] || lvIdx + 1}、{lv.name}
                  </div>
                  <span className={`pill text-[11px] ${lv.covered > 0 ? 'pill-ok' : 'pill-gray'}`}>
                    已覆盖 {lv.covered} / {lv.total}
                  </span>
                </div>
                <div className="space-y-2.5">
                  {visibleBranches.map((br: any, brIdx: number) => (
                    <div key={brIdx} className="space-y-1.5">
                      <div className="flex items-center gap-2 text-xs">
                        <span className="font-semibold" style={{ color: 'var(--muted)' }}>{br.name}</span>
                        <span className="text-[11px]" style={{ color: 'var(--muted)' }}>
                          （{br.covered} / {br.total}）
                        </span>
                      </div>
                      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-2">
                        {br.filteredTasks.map((t: any) => (
                          <div
                            key={t.id}
                            className="rounded-lg border p-2.5 text-xs flex flex-col justify-between gap-1.5"
                            style={
                              t.covered
                                ? { background: 'var(--ok-bg)', borderColor: 'var(--ok-bd)' }
                                : { background: 'var(--gray-bg)', borderColor: 'var(--border)', opacity: 0.72 }
                            }
                          >
                            <div className="flex items-center justify-between gap-1">
                              <span className={`pill text-[10px] py-0 px-1.5 ${t.polarity === '负向' ? 'pill-warn' : 'pill-blue'}`}>
                                {t.polarity}
                              </span>
                              <span className="font-bold" style={{ color: t.covered ? 'var(--ok-fg)' : 'var(--muted)' }}>
                                {t.history_checks?.length && !t.count ? t.history_checks.length + ' 个历史核查' : t.count + ' 题'}
                              </span>
                            </div>
                            <div className="font-medium leading-snug">{t.title}</div>
                            <div className="text-[11px]">
                              {t.covered ? (
                                <button
                                  type="button"
                                  className="font-mono underline bg-transparent border-0 cursor-pointer p-0"
                                  style={{ color: 'var(--accent)' }}
                                  onClick={() => onJumpQaQuery(t.example_cid || t.example_uid)}
                                >
                                  查看样例 ({t.example_uid || t.example_cid})
                                </button>
                              ) : (
                                <span style={{ color: 'var(--muted)' }}>未覆盖</span>
                              )}
                            </div>
                          </div>
                        ))}
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            );
          })}
        </div>

        <div className="pt-2 border-t" style={{ borderColor: 'var(--border)' }}>
          <div className="text-xs font-bold mb-2" style={{ color: 'var(--muted)' }}>
            交互模式覆盖快览（{coveredModes} / {modes.length}）
          </div>
          <div className="grid grid-cols-3 sm:grid-cols-4 md:grid-cols-7 gap-2">
            {modes.map((m) => (
              <div
                key={m.code}
                className="rounded-lg border p-2 text-xs cursor-pointer"
                style={
                  m.count > 0
                    ? { background: 'var(--ok-bg)', borderColor: 'var(--ok-bd)' }
                    : { background: 'var(--gray-bg)', borderColor: 'var(--border)', opacity: 0.7 }
                }
                onClick={() => m.count > 0 && onJumpQaQuery(m.code)}
              >
                <div className="flex items-center justify-between gap-1">
                  <span className="font-medium truncate" title={m.name}>{m.name}</span>
                  <span className="font-bold shrink-0" style={{ color: m.count > 0 ? 'var(--ok-fg)' : 'var(--muted)' }}>{m.count}</span>
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* 1. 评测维度覆盖与维护 */}
      {!compact && (
      <div className="surface-card p-4">
        <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
          <div>
            <h2 className="text-base font-bold m-0 pl-2.5 border-l-4" style={{ borderColor: 'var(--accent)' }}>
              当前批次评测维度覆盖与维护（共维护 {dims.length} 个维度 · 启用 {enabledDims.length} 个）
            </h2>
            <div className="text-xs mt-1" style={{ color: 'var(--muted)' }}>
              在此新增、停用或修改评测维度会持久化写入本地覆盖配置，立即联动当前批次覆盖核对并在下次生成时生效。
            </div>
          </div>
          <button
            className="btn-accent"
            onClick={() => {
              setErr('');
              setDimModal({
                isNew: true,
                code: '',
                module: '自定义评测维度',
                name: '',
                scenarios: '',
                metrics: '',
                quota_weight: 1.0,
                enabled: true,
                modes_pos_str: 'I1.3',
                modes_neg_str: 'I2.1',
              });
            }}
          >
            <Plus size={14} /> 新增评测维度
          </button>
        </div>

        <div className="overflow-x-auto">
          <table className="data-table">
            <thead>
              <tr>
                <th>编码 / 名称 / 模块</th>
                <th>维护状态</th>
                <th>当前批次覆盖（主考正/反 · 兼考）</th>
                <th>考察场景与指标说明</th>
                <th>操作</th>
              </tr>
            </thead>
            <tbody>
              {dims.map((d) => {
                const extra = Math.max(0, (d.expanded_total || 0) - (d.primary_total || 0));
                const posW = Math.round(((d.primary_pos || 0) / maxDimTotal) * 100);
                const negW = Math.round(((d.primary_neg || 0) / maxDimTotal) * 100);
                const extW = Math.round((extra / maxDimTotal) * 100);
                const isCustom = customAdded.includes(d.code);
                const covered = d.primary_total > 0 || d.expanded_total > 0;
                const scenSegs = splitBullets(d.scenarios);
                const metricSegs = splitBullets(d.metrics);
                return (
                  <tr key={d.code} style={!d.enabled ? { opacity: 0.55 } : undefined}>
                    <td className="min-w-[175px]">
                      <div className="flex items-center gap-1.5 flex-wrap">
                        <strong className="font-mono">{d.code}</strong>
                        <strong>{d.name}</strong>
                        {d.cross_cutting && <span className="pill pill-blue">随用记忆题自动考核</span>}
                        {isCustom && <span className="pill pill-purple">自定义</span>}
                      </div>
                      <div className="text-[11px] mt-0.5" style={{ color: 'var(--muted)' }}>
                        {d.module || '未分组'} · {d.cross_cutting ? '不单独出题（用到记忆的题自然会考到）' : `权重 ${d.quota_weight}`}
                      </div>
                    </td>
                    <td className="whitespace-nowrap">
                      <span className={`pill ${d.enabled ? 'pill-ok' : 'pill-gray'}`}>{d.enabled ? '已启用' : '已停用'}</span>
                      <div className="mt-1">
                        {d.enabled && (
                          <span className={`pill ${covered ? 'pill-blue' : 'pill-err'}`}>
                            {d.cross_cutting ? '随用记忆题覆盖' : covered ? '本批已覆盖' : '本批缺口 (0题)'}
                          </span>
                        )}
                      </div>
                    </td>
                    <td className="min-w-[210px]">
                      {d.cross_cutting ? (
                        <>
                          {(() => {
                            const rPos = d.retrieval_pos_count || 0;
                            const rNeg = d.retrieval_neg_count || 0;
                            const rTot = Math.max(rPos + rNeg, 1);
                            const rPosW = Math.round((rPos / rTot) * 100);
                            const rNegW = 100 - rPosW;
                            return (
                              <>
                                <div className="h-5 rounded overflow-hidden flex border mb-1" style={{ background: 'var(--sub)', borderColor: 'var(--border)' }}>
                                  {rPos > 0 && <div className="text-[10px] font-bold text-white flex items-center justify-center" style={{ width: `${rPosW}%`, background: '#2D8A56' }}>用记忆题 {rPos}</div>}
                                  {rNeg > 0 && <div className="text-[10px] font-bold text-white flex items-center justify-center" style={{ width: `${rNegW}%`, background: '#8E98A8' }}>免记忆 {rNeg}</div>}
                                </div>
                                <div className="text-[11px]" style={{ color: 'var(--muted)' }}>
                                  {rPos} 道用记忆题自动覆盖检索排序；{rNeg} 道免记忆题可顺带核查防误引
                                </div>
                              </>
                            );
                          })()}
                        </>
                      ) : (
                        <>
                          <div className="h-5 rounded overflow-hidden flex border mb-1" style={{ background: 'var(--sub)', borderColor: 'var(--border)' }}>
                            {posW > 0 && <div className="text-[10px] font-bold text-white flex items-center justify-center" style={{ width: `${posW}%`, background: '#2D8A56' }}>{d.primary_pos}</div>}
                            {negW > 0 && <div className="text-[10px] font-bold text-white flex items-center justify-center" style={{ width: `${negW}%`, background: '#C86D2D' }}>{d.primary_neg}</div>}
                            {extW > 0 && <div className="text-[10px] font-bold text-white flex items-center justify-center" style={{ width: `${extW}%`, background: '#7A6FA8' }}>+{extra}</div>}
                          </div>
                          <div className="text-[11px]" style={{ color: 'var(--muted)' }}>
                            主考 {d.primary_total}（{d.primary_pos}正 / {d.primary_neg}反）· 兼考 +{extra}
                          </div>
                          {Array.isArray(d.subtypes) && d.subtypes.length > 0 && (
                            <div className="mt-1.5 flex flex-wrap gap-1">
                              {d.subtypes.map((st: any) => (
                                <span
                                  key={st.subtype_id}
                                  className={`pill text-[10px] py-0 px-1.5 ${st.count > 0 ? 'pill-ok' : 'pill-gray'}`}
                                  title={st.subtype_id}
                                >
                                  {st.subtype_cn} · {st.count}
                                </span>
                              ))}
                            </div>
                          )}
                        </>
                      )}
                    </td>
                    <td className="text-xs min-w-[360px] max-w-[540px] space-y-1.5 leading-relaxed">
                      {scenSegs.length > 0 ? (
                        <div className="space-y-1">
                          {scenSegs.map((seg, idx) => {
                            const isNeg = seg.startsWith('负向');
                            const isPos = seg.startsWith('正向');
                            return (
                              <div key={idx} className="flex items-start gap-1.5">
                                <span className={`pill shrink-0 mt-0.5 ${isNeg ? 'pill-warn' : isPos ? 'pill-ok' : 'pill-gray'}`}>
                                  {isNeg ? '负向' : isPos ? '正向' : '要点'}
                                </span>
                                <span>{seg.replace(/^(正向|负向难例|负向)[：:]?\s*/, '')}</span>
                              </div>
                            );
                          })}
                        </div>
                      ) : (
                        <div style={{ color: 'var(--muted)' }}>未填写场景说明</div>
                      )}
                      {metricSegs.length > 0 && (
                        <div className="pt-1 border-t flex flex-wrap items-center gap-1" style={{ borderColor: 'var(--border)' }}>
                          <span className="font-semibold mr-0.5" style={{ color: 'var(--muted)' }}>指标：</span>
                          {metricSegs.map((m, i) => (
                            <span key={i} className="pill pill-gray">{m}</span>
                          ))}
                        </div>
                      )}
                    </td>
                    <td className="whitespace-nowrap">
                      <div className="flex flex-wrap gap-1.5">
                        <button
                          className="btn-soft py-1 px-2 text-xs"
                          onClick={() => {
                            setErr('');
                            setDimModal({
                              isNew: false,
                              ...d,
                              modes_pos_str: (d.interaction_modes_pos || []).join(', '),
                              modes_neg_str: (d.interaction_modes_neg || []).join(', '),
                            });
                          }}
                        >
                          <Edit3 size={12} /> 编辑
                        </button>
                        {covered && (
                          <button className="btn-soft py-1 px-2 text-xs" onClick={() => onJumpQaQuery(d.code)}>
                            <ExternalLink size={12} /> 看题
                          </button>
                        )}
                        {isCustom && (
                          <button className="btn-soft py-1 px-2 text-xs" onClick={() => removeCustomDim(d.code)}>
                            <Trash2 size={12} /> 删除
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>
      )}

      {/* 2. 交互模式实际内容与当前批次覆盖 */}
      {!compact && (
      <div className="surface-card p-4">
        <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
          <div>
            <h2 className="text-base font-bold m-0 pl-2.5 border-l-4" style={{ borderColor: 'var(--accent)' }}>
              交互模式实际内容与覆盖明细（已覆盖 {coveredModes} / {modes.length} 种）
            </h2>
            <div className="text-xs mt-1" style={{ color: 'var(--muted)' }}>
              完整呈现每种交互模式的业务含义、对话流程与考核作用，点击「看题」可直接查看本批次对应样例。
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-1.5">
            {([
              ['all', '全部轮次'],
              ['1', '1 轮直通'],
              ['2', '2 轮澄清协商'],
              ['3', '3 轮复合收敛'],
            ] as const).map(([k, lbl]) => (
              <button key={k} className={turnFilter === k ? 'btn-accent py-1 text-xs' : 'btn-soft py-1 text-xs'} onClick={() => setTurnFilter(k)}>
                {lbl}
              </button>
            ))}
            <button
              className="btn-accent py-1 text-xs"
              onClick={() => {
                setErr('');
                setModeModal({
                  isNew: true,
                  code: '',
                  turn_group: '2 轮（标准澄清与协商）',
                  name: '',
                  transaction: '意图创建',
                  flow: '',
                  eval_role: '',
                  simulator_rule: '',
                });
              }}
            >
              <Plus size={13} /> 新增模式
            </button>
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="data-table">
            <thead>
              <tr>
                <th>模式编码与名称</th>
                <th>本批题数</th>
                <th>交互流程（实际内容）</th>
                <th>评测作用与判定要点</th>
                <th>操作</th>
              </tr>
            </thead>
            <tbody>
              {filteredModes.map((m) => (
                <tr key={m.code} style={m.count === 0 ? { background: 'var(--warn-bg)' } : undefined}>
                  <td className="min-w-[180px]">
                    <div className="font-bold">
                      <code className="mr-1.5">{m.code}</code>
                      {m.name}
                    </div>
                    <div className="text-[11px] mt-1 flex flex-wrap gap-1">
                      <span className="pill pill-gray">{m.turn_group}</span>
                      {m.transaction && <span className="pill pill-blue">{m.transaction}</span>}
                    </div>
                  </td>
                  <td className="whitespace-nowrap">
                    <span className={`pill ${m.count > 0 ? 'pill-ok' : 'pill-err'}`}>
                      {m.count > 0 ? `${m.count} 题` : '未覆盖 (0)'}
                    </span>
                  </td>
                  <td className="text-xs min-w-[280px] max-w-[380px] leading-relaxed">
                    <div className="surface-sub px-2.5 py-1.5">{m.flow || '-'}</div>
                  </td>
                  <td className="text-xs min-w-[320px] max-w-[440px] space-y-1.5 leading-relaxed">
                    <div className="flex items-start gap-1.5">
                      <span className="pill pill-ok shrink-0 mt-0.5">评测作用</span>
                      <span>{String(m.eval_role || '-').replace(/^作用[：:]\s*/, '')}</span>
                    </div>
                    {m.simulator_rule && (
                      <div className="flex items-start gap-1.5 pt-1 border-t" style={{ borderColor: 'var(--border)' }}>
                        <span className="pill pill-gray shrink-0 mt-0.5">模拟规则</span>
                        <span style={{ color: 'var(--muted)' }}>{m.simulator_rule}</span>
                      </div>
                    )}
                  </td>
                  <td className="whitespace-nowrap">
                    <div className="flex flex-wrap gap-1.5">
                      <button className="btn-soft py-1 px-2 text-xs" onClick={() => { setErr(''); setModeModal({ isNew: false, ...m }); }}>
                        <Edit3 size={12} /> 编辑
                      </button>
                      {m.count > 0 && (
                        <button className="btn-soft py-1 px-2 text-xs" onClick={() => onJumpQaQuery(m.code)}>
                          <ExternalLink size={12} /> 看题
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
      )}

      {/* 3. 比例达成核对 */}
      <div className="surface-card p-4">
        <h2 className="text-base font-bold m-0 mb-3 pl-2.5 border-l-4" style={{ borderColor: 'var(--accent)' }}>
          当前批次比例核对（实测对比目标）
        </h2>
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
          {Object.keys(actRatios).map((k) => {
            const av = Number(actRatios[k] || 0) * 100;
            const tv = Number(tgtRatios[k] || 0) * 100;
            return (
              <div key={k} className="surface-sub p-3 text-xs">
                <div className="flex justify-between mb-1.5">
                  <strong>{RATIO_CN[k] || k}</strong>
                  <span>实测 <strong>{av.toFixed(1)}%</strong>（目标 {tv.toFixed(0)}%）</span>
                </div>
                <div className="relative h-3 rounded-full border overflow-visible" style={{ background: 'var(--card)', borderColor: 'var(--border)' }}>
                  <div className="h-full rounded-full" style={{ width: `${Math.min(100, av)}%`, background: 'var(--accent)' }} />
                  <div className="absolute -top-0.5 -bottom-0.5 w-0.5 bg-black/70" style={{ left: `${Math.min(100, tv)}%` }} />
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {/* 维度编辑弹窗 */}
      {dimModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/45 p-4">
          <div className="surface-card w-full max-w-2xl p-5 space-y-3 shadow-2xl">
            <div className="flex items-center justify-between">
              <strong>{dimModal.isNew ? '新增评测维度' : `编辑评测维度：${dimModal.code}`}</strong>
              <button className="btn-soft" onClick={() => setDimModal(null)}><X size={14} /></button>
            </div>
            {err && <div className="p-2 rounded text-xs" style={{ background: 'var(--err-bg)', color: 'var(--err-fg)' }}>{err}</div>}
            <div className="grid grid-cols-2 gap-3 text-xs">
              <label className="flex flex-col gap-1">
                <span>维度编码（如 M1、F4、S1）</span>
                <input
                  className="inp-soft font-mono"
                  disabled={!dimModal.isNew}
                  value={dimModal.code}
                  onChange={(e) => setDimModal((p: any) => ({ ...p, code: e.target.value }))}
                />
              </label>
              <label className="flex flex-col gap-1">
                <span>中文名称</span>
                <input className="inp-soft" value={dimModal.name} onChange={(e) => setDimModal((p: any) => ({ ...p, name: e.target.value }))} />
              </label>
              <label className="flex flex-col gap-1">
                <span>所属模块</span>
                <input className="inp-soft" value={dimModal.module} onChange={(e) => setDimModal((p: any) => ({ ...p, module: e.target.value }))} />
              </label>
              <div className="grid grid-cols-2 gap-2">
                <label className="flex flex-col gap-1">
                  <span>配额权重</span>
                  <input className="inp-soft" type="number" step={0.1} min={0} max={10} value={dimModal.quota_weight} onChange={(e) => setDimModal((p: any) => ({ ...p, quota_weight: e.target.value }))} />
                </label>
                <label className="flex flex-col gap-1">
                  <span>启用状态</span>
                  <select className="inp-soft" value={dimModal.enabled ? '1' : '0'} onChange={(e) => setDimModal((p: any) => ({ ...p, enabled: e.target.value === '1' }))}>
                    <option value="1">启用</option>
                    <option value="0">停用</option>
                  </select>
                </label>
              </div>
              <label className="flex flex-col gap-1">
                <span>正向关联交互模式（逗号分隔）</span>
                <input className="inp-soft font-mono" value={dimModal.modes_pos_str} onChange={(e) => setDimModal((p: any) => ({ ...p, modes_pos_str: e.target.value }))} />
              </label>
              <label className="flex flex-col gap-1">
                <span>反例关联交互模式（逗号分隔）</span>
                <input className="inp-soft font-mono" value={dimModal.modes_neg_str} onChange={(e) => setDimModal((p: any) => ({ ...p, modes_neg_str: e.target.value }))} />
              </label>
              <label className="flex flex-col gap-1 col-span-2">
                <span>考核场景说明</span>
                <textarea className="inp-soft min-h-[76px]" value={dimModal.scenarios} onChange={(e) => setDimModal((p: any) => ({ ...p, scenarios: e.target.value }))} />
              </label>
              <label className="flex flex-col gap-1 col-span-2">
                <span>核心评测指标</span>
                <textarea className="inp-soft min-h-[56px]" value={dimModal.metrics} onChange={(e) => setDimModal((p: any) => ({ ...p, metrics: e.target.value }))} />
              </label>
            </div>
            <div className="flex justify-end gap-2">
              <button className="btn-soft" onClick={() => setDimModal(null)}>取消</button>
              <button className="btn-accent" disabled={saving} onClick={saveDimension}><Save size={14} /> 保存维度配置</button>
            </div>
          </div>
        </div>
      )}

      {/* 交互模式编辑弹窗 */}
      {modeModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/45 p-4">
          <div className="surface-card w-full max-w-2xl p-5 space-y-3 shadow-2xl">
            <div className="flex items-center justify-between">
              <strong>{modeModal.isNew ? '新增交互模式' : `编辑交互模式：${modeModal.code}`}</strong>
              <button className="btn-soft" onClick={() => setModeModal(null)}><X size={14} /></button>
            </div>
            {err && <div className="p-2 rounded text-xs" style={{ background: 'var(--err-bg)', color: 'var(--err-fg)' }}>{err}</div>}
            <div className="grid grid-cols-2 gap-3 text-xs">
              <label className="flex flex-col gap-1">
                <span>模式编码（如 I2.12）</span>
                <input className="inp-soft font-mono" disabled={!modeModal.isNew} value={modeModal.code} onChange={(e) => setModeModal((p: any) => ({ ...p, code: e.target.value }))} />
              </label>
              <label className="flex flex-col gap-1">
                <span>中文名称</span>
                <input className="inp-soft" value={modeModal.name} onChange={(e) => setModeModal((p: any) => ({ ...p, name: e.target.value }))} />
              </label>
              <label className="flex flex-col gap-1">
                <span>轮次分组</span>
                <input className="inp-soft" value={modeModal.turn_group} onChange={(e) => setModeModal((p: any) => ({ ...p, turn_group: e.target.value }))} />
              </label>
              <label className="flex flex-col gap-1">
                <span>业务动作</span>
                <input className="inp-soft" value={modeModal.transaction} onChange={(e) => setModeModal((p: any) => ({ ...p, transaction: e.target.value }))} />
              </label>
              <label className="flex flex-col gap-1 col-span-2">
                <span>交互流程（实际内容）</span>
                <textarea className="inp-soft min-h-[70px]" value={modeModal.flow} onChange={(e) => setModeModal((p: any) => ({ ...p, flow: e.target.value }))} />
              </label>
              <label className="flex flex-col gap-1 col-span-2">
                <span>评测作用说明</span>
                <textarea className="inp-soft min-h-[60px]" value={modeModal.eval_role} onChange={(e) => setModeModal((p: any) => ({ ...p, eval_role: e.target.value }))} />
              </label>
              <label className="flex flex-col gap-1 col-span-2">
                <span>用户模拟规则</span>
                <textarea className="inp-soft min-h-[54px]" value={modeModal.simulator_rule} onChange={(e) => setModeModal((p: any) => ({ ...p, simulator_rule: e.target.value }))} />
              </label>
            </div>
            <div className="flex justify-end gap-2">
              <button className="btn-soft" onClick={() => setModeModal(null)}>取消</button>
              <button className="btn-accent" disabled={saving} onClick={saveMode}><Save size={14} /> 保存模式配置</button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
