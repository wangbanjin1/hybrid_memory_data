import { useEffect, useRef, useState } from 'react';
import { Check, Edit3, AlertTriangle, ChevronDown, ChevronRight, Clock } from 'lucide-react';
import { api, QaReview, StageBCaseRecord, TAXONOMIES } from '../api';

interface Props {
  runId: string;
  item: StageBCaseRecord;
  reviewer: string;
  focused?: boolean;
  showUserJump?: boolean;
  onJumpUser?: (uid: string) => void;
  onReviewUpdated: (caseId: string, review: QaReview) => void;
  onOpenEditor: (item: StageBCaseRecord) => void;
}

const FREQ_CN: Record<string, string> = {
  high_freq_fastpath: '高频习惯',
  weak_confirm: '弱频次(1–2次)',
  cold_start: '冷启动(0历史)',
};

const CKPT_CN: Record<string, string> = {
  Stage1_Freeze: '前半程冻结基线',
  During_TTL: '临时支线生效期',
  After_TTL: '临时支线到期后',
  Migration_Mid: '习惯迁移中期',
  Migration_Promoted: '习惯迁移完成后',
  StageA_End: '历史流结束快照',
};

export function CaseCard({
  runId,
  item,
  reviewer,
  focused,
  showUserJump,
  onJumpUser,
  onReviewUpdated,
  onOpenEditor,
}: Props) {
  const [review, setReview] = useState<QaReview>(item.review);
  const [evOpen, setEvOpen] = useState(false);
  const [saving, setSaving] = useState(false);
  const timerRef = useRef<number | null>(null);

  useEffect(() => {
    setReview(item.review);
  }, [item.review, item.case_id]);

  function persist(next: QaReview, debounceMs = 0) {
    setReview(next);
    if (timerRef.current) window.clearTimeout(timerRef.current);
    const runSave = async () => {
      setSaving(true);
      try {
        const res = await api.upsertReview(runId, item.case_id, { ...next, reviewer });
        onReviewUpdated(item.case_id, res.review);
      } finally {
        setSaving(false);
      }
    };
    if (debounceMs > 0) {
      timerRef.current = window.setTimeout(runSave, debounceMs);
    } else {
      void runSave();
    }
  }

  const sev = item.audit.severity;
  const isManualCleared = Boolean(item.audit.manual_cleared);
  const sevCls = sev === 'red' ? 'pill-err' : sev === 'yellow' ? 'pill-warn' : 'pill-ok';
  const sevLbl = sev === 'red' ? '红 · 硬错' : sev === 'yellow' ? '黄 · 待确认' : isManualCleared ? '绿 · 人工已放行' : '绿 · 常规';
  const borderCol = sev === 'red' ? 'var(--err-bd)' : sev === 'yellow' ? 'var(--warn-bd)' : isManualCleared ? 'var(--ok-bd)' : 'var(--border)';

  const crossNames = (item.secondary_cn && item.secondary_cn.length ? item.secondary_cn : item.secondary_tags || []).filter(Boolean);
  const queryTimeShort = (item.query_timestamp || '').slice(0, 16);

  return (
    <article
      id={`case-${item.case_id}`}
      data-cid={item.case_id}
      className="surface-card overflow-hidden transition-shadow"
      style={{
        borderColor: borderCol,
        outline: focused ? '2px solid var(--accent)' : undefined,
        outlineOffset: focused ? '2px' : undefined,
      }}
    >
      {/* 1. 精简标题行：仅留状态、用户/题号、考察角度与人工审核操作 */}
      <div className="px-4 py-2.5 border-b flex flex-wrap items-center justify-between gap-2" style={{ background: 'var(--sub)', borderColor: 'var(--border)' }}>
        <div className="flex flex-wrap items-center gap-2">
          <span className={`pill ${sevCls}`}>{sevLbl}</span>
          {showUserJump && (
            <button
              className="text-xs font-mono font-bold underline cursor-pointer bg-transparent border-0"
              style={{ color: 'var(--accent)' }}
              onClick={() => onJumpUser?.(item.persona_id)}
            >
              {item.persona_id}
            </button>
          )}
          <strong className="font-mono text-xs" style={{ color: 'var(--muted)' }}>{item.case_id}</strong>
          <span className="pill pill-blue">
            考察：{item.primary_cn}（{item.polarity_cn}）
            {crossNames.length > 0 ? ` ＋ 交叉：${crossNames.join('、')}` : ''}
          </span>
          {item.mode_cn && <span className="pill pill-gray">{item.mode_cn}</span>}
          {item.edit_count > 0 && <span className="pill pill-warn">已修订 ×{item.edit_count}</span>}
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          <button
            className={`px-2 py-1 rounded text-xs font-semibold border cursor-pointer flex items-center gap-1 ${review.status === 'ok' ? 'pill-ok' : ''}`}
            style={review.status === 'ok' ? {} : { background: 'var(--card)', borderColor: 'var(--border)' }}
            onClick={() => persist({ ...review, status: review.status === 'ok' ? '' : 'ok' })}
            title={sev === 'yellow' ? '确认无问题并立即转为绿色放行' : '标记为复核通过'}
          >
            <Check size={13} /> {sev === 'yellow' ? '通过转绿(1)' : isManualCleared ? '已放行(撤销)' : '通过(1)'}
          </button>
          <button
            className={`px-2 py-1 rounded text-xs font-semibold border cursor-pointer flex items-center gap-1 ${review.status === 'issue' ? 'pill-err' : ''}`}
            style={review.status === 'issue' ? {} : { background: 'var(--card)', borderColor: 'var(--border)' }}
            onClick={() => persist({ ...review, status: review.status === 'issue' ? '' : 'issue' })}
          >
            <AlertTriangle size={13} /> 问题(2)
          </button>
          <select
            className="inp-soft text-xs py-1"
            value={review.taxonomy}
            onChange={(e) => {
              const tax = e.target.value;
              persist({ ...review, taxonomy: tax, status: tax && !review.status ? 'issue' : review.status });
            }}
          >
            {TAXONOMIES.map((t) => (
              <option key={t} value={t}>{t || '归因分类...'}</option>
            ))}
          </select>
          <input
            className="inp-soft text-xs py-1 w-40"
            placeholder="批注（自动保存）..."
            value={review.note}
            onChange={(e) => persist({ ...review, note: e.target.value }, 300)}
          />
          <button className="btn-accent py-1 text-xs" onClick={() => onOpenEditor(item)}>
            <Edit3 size={13} /> 在线编辑
          </button>
          {saving && <span className="text-[11px]" style={{ color: 'var(--muted)' }}>保存中...</span>}
        </div>
      </div>

      {/* 2. 时间对照 + 真值核算栏（发生时间与目标时间窗并排，一眼判跨天） */}
      <div className="px-4 py-2 border-b text-xs flex flex-wrap items-center gap-x-4 gap-y-1.5" style={{ background: 'var(--card)', borderColor: 'var(--border)' }}>
        <div className="flex flex-wrap items-center gap-1.5">
          <Clock size={13} style={{ color: 'var(--accent)' }} />
          <span><strong>提问发生时间：</strong><code className="font-bold">{queryTimeShort || '-'}</code></span>
          <span>→</span>
          <span><strong>目标保障时间窗：</strong><code>{item.audit.time_summary}</code></span>
          {item.is_cross && <span className="pill pill-purple">跨天顺延 (+1天)</span>}
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          <strong>体验分核算：</strong>
          {item.audit.mos_items.length > 0 ? (
            item.audit.mos_items.map((m, i) => (
              <span key={i} className={`pill ${m.margin < -0.05 ? 'pill-err' : m.margin < 0.25 ? 'pill-warn' : 'pill-ok'}`}>
                {m.app} MOS {m.mos} ({m.formula_group} · Q={m.q}/I={m.i}/V={m.v} · 基线{m.baseline}, {m.margin >= 0 ? '+' : ''}{m.margin})
              </span>
            ))
          ) : (
            <span className="pill pill-gray">非关键业务 / 无需 MOS</span>
          )}
        </div>

        {item.audit.capability_plan && (
          <span className="pill pill-ok">
            网络保障 ·{' '}
            {item.audit.capability_plan.plan_type === 'concurrent_parallel'
              ? '同时间并发'
              : item.audit.capability_plan.plan_type === 'independent_non_concurrent'
              ? '跨时段独立'
              : '单任务'}
            （{(item.audit.capability_plan.steps || []).length}条）
          </span>
        )}

        {(() => {
          const gMode = item.memory_guard_mode || (item.requires_memory ? 'use_memory' : 'independent_no_memory');
          const tItems = item.target_memory_items || [];
          const srcCnt = (item.gold_evidence_node_ids || []).length;
          if (gMode === 'use_memory') {
            return (
              <span
                className="pill pill-blue"
                title={`目标记忆：${tItems.join('、') || '目标记忆条目'}；底层溯源历史记录 ${srcCnt} 条`}
              >
                随题考核检索：目标记忆 {tItems.length || 1} 条（溯源 {srcCnt} 条记录）
              </span>
            );
          }
          if (gMode === 'guard_no_overapply') {
            return (
              <span className="pill pill-purple" title="检验历史噪声未误写入、历史经验在禁用边界下不误套用">
                记忆反例：校验防误用 / 防误写
              </span>
            );
          }
          if (gMode === 'cold_start_guard') {
            return <span className="pill pill-gray">冷启动反例：0 历史防盲猜</span>;
          }
          return <span className="pill pill-gray">独立意图题（不依赖历史记忆）</span>;
        })()}
      </div>

      {/* 3. 预期动作说明 */}
      <div className="px-4 py-1.5 border-b text-xs flex flex-wrap justify-between gap-2" style={{ background: 'var(--sub)', borderColor: 'var(--border)' }}>
        <span><strong>预期行为：</strong>{item.action_desc}</span>
        <span style={{ color: 'var(--muted)' }}>
          {item.is_opt1 ? '半结构化输入' : '自然语言输入'} ｜ {CKPT_CN[item.checkpoint_anchor] || item.checkpoint_anchor} ｜ {FREQ_CN[item.frequency_band] || item.frequency_band}
        </span>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 p-4">
        <div className="min-w-0 space-y-3">
          <div>
            <div className="text-xs font-bold mb-1.5" style={{ color: 'var(--muted)' }}>
              首轮输入（发生于 {queryTimeShort || '未知时间'}）
            </div>
            {item.is_opt1 && item.user_turn1_structured_opt1 ? (
              <table className="data-table border" style={{ borderColor: 'var(--border)' }}>
                <tbody>
                  {Object.entries(item.user_turn1_structured_opt1).map(([k, v]) => (
                    <tr key={k}>
                      <td className="font-mono w-32 font-semibold" style={{ background: 'var(--sub)', color: 'var(--muted)' }}>{k}</td>
                      <td className="break-all">{String(v)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : (
              <div className="p-3 rounded-lg text-sm font-medium border" style={{ background: 'var(--accent-soft)', borderColor: 'var(--border)' }}>
                {item.user_turn1}
              </div>
            )}
          </div>
          <div>
            <div className="text-xs font-bold mb-1.5" style={{ color: 'var(--muted)' }}>参考问答（视被测系统回复动态变化）</div>
            <div className="space-y-1.5">
              {item.ref_dlg.map(([sp, tx], idx) => (
                <div
                  key={idx}
                  className="p-2.5 rounded-lg text-xs border"
                  style={
                    sp.startsWith('User')
                      ? { background: 'var(--sub)', borderColor: 'var(--border)', marginRight: '14px' }
                      : { background: 'var(--blue-bg)', borderColor: 'var(--blue-bd)', marginLeft: '14px' }
                  }
                >
                  <div className="font-bold text-[11px] mb-0.5" style={{ color: 'var(--muted)' }}>{sp}</div>
                  <div>{tx}</div>
                </div>
              ))}
            </div>
          </div>
        </div>

        <div className="min-w-0 space-y-3">
          <div>
            <div className="text-xs font-bold mb-1.5" style={{ color: 'var(--muted)' }}>标准答案（gold_intent_template）</div>
            <pre className="code-panel p-2.5 max-h-64 overflow-auto">
              {item.gold_intent_template ? JSON.stringify(item.gold_intent_template, null, 2) : 'null'}
            </pre>
          </div>
          <div>
            <div className="text-xs font-bold mb-1.5" style={{ color: 'var(--muted)' }}>用户模拟器配置（user_simulator_spec）</div>
            <pre className="code-panel p-2.5 max-h-48 overflow-auto">
              {item.user_simulator_spec ? JSON.stringify(item.user_simulator_spec, null, 2) : 'null'}
            </pre>
          </div>
        </div>
      </div>

      <div className="px-4 pb-3">
        <button
          className="text-xs font-semibold flex items-center gap-1 cursor-pointer bg-transparent border-0 p-0"
          style={{ color: 'var(--accent)' }}
          onClick={() => setEvOpen((v) => !v)}
        >
          {evOpen ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
          三联证据链（历史原始载体 {item.audit.evidence_snippets.length} 条 + 能力编排图）
        </button>
        {evOpen && (
          <div className="mt-2 surface-sub p-3 text-xs space-y-1.5">
            {item.audit.evidence_snippets.length === 0 ? (
              <div style={{ color: 'var(--muted)' }}>本题无历史依赖证据（冷启动 / 纯直述 / 域外）</div>
            ) : (
              item.audit.evidence_snippets.map((ev) => (
                <div key={ev.node_id} className="surface-card px-2.5 py-1.5">
                  <code>{ev.node_id}</code> [{ev.carrier} · {ev.role}] {ev.snippet}
                </div>
              ))
            )}
            {item.audit.capability_plan && (
              <pre className="code-panel p-2 max-h-56 overflow-auto">{JSON.stringify(item.audit.capability_plan, null, 2)}</pre>
            )}
          </div>
        )}
      </div>

      {item.audit.hard_errors.length > 0 && (
        <div className="px-4 py-2 text-xs border-t" style={{ background: 'var(--err-bg)', color: 'var(--err-fg)', borderColor: 'var(--err-bd)' }}>
          <strong>硬错（{item.audit.hard_errors.length}）：</strong>{item.audit.hard_errors.join('；')}
        </div>
      )}
      {item.audit.hard_errors.length === 0 && item.audit.soft_warnings.length > 0 && (
        <div className="px-4 py-2 text-xs border-t" style={{ background: 'var(--warn-bg)', color: 'var(--warn-fg)', borderColor: 'var(--warn-bd)' }}>
          <strong>边界提示（{item.audit.soft_warnings.length}）：</strong>{item.audit.soft_warnings.join(' ｜ ')}
        </div>
      )}
    </article>
  );
}
