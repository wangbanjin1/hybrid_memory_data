import { useEffect, useRef, useState } from 'react';
import { Check, Edit3, AlertTriangle, ChevronDown, ChevronLeft, ChevronRight, Clock } from 'lucide-react';
import { api, QaReview, StageBCaseRecord, TAXONOMIES } from '../api';

interface Props {
  runId: string;
  item: StageBCaseRecord;
  reviewer: string;
  reviewerId?: string;
  canEdit?: boolean;
  focused?: boolean;
  hideInlineActions?: boolean;
  readOnlyReview?: boolean;
  showUserJump?: boolean;
  hasPrev?: boolean;
  hasNext?: boolean;
  onPrevCase?: () => void;
  onNextCase?: () => void;
  onJumpUser?: (uid: string) => void;
  onJumpTriage?: (caseId: string) => void;
  onReviewUpdated: (caseId: string, review: QaReview) => void;
  onOpenEditor: (item: StageBCaseRecord) => void;
  onRequestReviewer?: () => void;
}

const HIDDEN_KEY_CN: Record<string, string> = {
  user_facing_kqi: '期望体验指标',
  confirmed_app: '确认应用',
  confirmed_sub_service: '确认子业务',
  venue: '隐含场所',
  selected_session_time: '目标场次时段',
  duration_min: '目标时长(分)',
  accepted_downgrade_experience: '可接受降档',
  accepted_alternative_experience: '合法平替方案',
  normal_baseline_resolution: '常规画质基线',
  midturn_revised_time: '改口后时段',
  midturn_revised_experience: '改口后规格',
  midturn_rule_question: '中途规则反问',
  final_confirmed_experience: '最终确认规格',
  contradictory_revision_path: '改口收敛路径',
  final_confirmed_kqi: '最终确认指标',
  convergence_instruction: '收敛要点',
};

function formatHiddenVal(val: any): string {
  if (val && typeof val === 'object' && !Array.isArray(val)) {
    return Object.entries(val)
      .map(([k, v]) => `${k.replace(/^(必选|可选)_/, '')}:${String(v)}`)
      .join(' · ');
  }
  if (Array.isArray(val)) return val.join('、');
  return String(val ?? '');
}

const FREQ_CN: Record<string, string> = {
  high_freq_fastpath: '高频习惯',
  weak_confirm: '弱频次(1–2次)',
  cold_start: '冷启动(0历史)',
};

const CKPT_CN: Record<string, string> = {
  Stage1_Freeze: '前半程冻结基线',
  During_TTL: '短期临时偏好生效期',
  After_TTL: '短期偏好到期回归原习惯后',
  Migration_Mid: '习惯迁移中期',
  Migration_Promoted: '习惯迁移完成后',
  StageA_End: '历史流结束快照',
};

export function CaseCard({
  runId,
  item,
  reviewer,
  reviewerId = '',
  canEdit = true,
  focused,
  hideInlineActions = false,
  readOnlyReview = false,
  showUserJump,
  hasPrev,
  hasNext,
  onPrevCase,
  onNextCase,
  onJumpUser,
  onJumpTriage,
  onReviewUpdated,
  onOpenEditor,
  onRequestReviewer,
}: Props) {
  const [review, setReview] = useState<QaReview>(item.review);
  const [evOpen, setEvOpen] = useState(false);
  const [ruleOpen, setRuleOpen] = useState(false);
  const [rawJsonOpen, setRawJsonOpen] = useState(false);
  const [saving, setSaving] = useState(false);
  const timerRef = useRef<number | null>(null);

  useEffect(() => {
    setReview(item.review);
  }, [item.review, item.case_id]);

  function persist(next: QaReview, debounceMs = 0) {
    if (!reviewerId && onRequestReviewer) {
      onRequestReviewer();
      return;
    }
    setReview(next);
    if (timerRef.current) window.clearTimeout(timerRef.current);
    const runSave = async () => {
      setSaving(true);
      try {
        const res = await api.upsertReview(runId, item.case_id, {
          ...next,
          reviewer,
          reviewer_id: reviewerId,
        });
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
  const hasIssueHistory = Array.isArray(review.annotations) && review.annotations.some((ann) => ann.status === 'issue');
  const isEditedPendingPass = item.edit_count > 0 && review.status !== 'ok';
  const isPassedWithTrace = review.status === 'ok' && (item.edit_count > 0 || hasIssueHistory);
  const hasNoteOrTax = Boolean((review.note || '').trim()) || Boolean(review.taxonomy);
  const reviewBadge =
    review.status === 'ok'
      ? { cls: 'pill-ok', label: '✓ 已通过' }
      : review.status === 'issue'
      ? { cls: 'pill-err', label: '⚠ 已标问题' }
      : hasNoteOrTax
      ? { cls: 'pill-warn', label: '💬 有批注(待定)' }
      : { cls: 'pill-gray', label: '待审' };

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
          {readOnlyReview && (
            <>
              <span className={`pill ${reviewBadge.cls}`}>{reviewBadge.label}</span>
              {review.taxonomy && <span className="pill pill-warn">{review.taxonomy}</span>}
            </>
          )}
          {showUserJump && (
            <button
              className="text-xs font-mono font-bold underline cursor-pointer bg-transparent border-0"
              style={{ color: 'var(--accent)' }}
              onClick={() => onJumpUser?.(item.persona_id)}
              title={`切换到 ${item.persona_id} 的用户粒度视图`}
            >
              {item.persona_id}
            </button>
          )}
          {onJumpTriage && (
            <button
              type="button"
              className="btn-accent py-0.5 px-2.5 text-[11px]"
              onClick={() => onJumpTriage(item.case_id)}
              title="跳回到「问题会话列表审阅」定位本题，在左侧审核台批注、标通过或编辑"
            >
              去列表质检批注 / 修改 →
            </button>
          )}
          <strong className="font-mono text-xs" style={{ color: 'var(--muted)' }}>{item.case_id}</strong>
          <span className="pill pill-blue">
            {item.primary_cn}
            {item.subtype_cn ? ` · ${item.subtype_cn}` : ''}（{item.polarity_cn}）
            {crossNames.length > 0 ? ` ＋ ${crossNames.join('、')}` : ''}
          </span>
          {item.mode_cn && <span className="pill pill-gray">{item.mode_cn}</span>}
          {item.edit_count > 0 && <span className="pill pill-warn">已修订 ×{item.edit_count}</span>}
          {review.reviewer && (
            <span className="pill pill-gray" title={review.updated_at ? `更新于 ${review.updated_at}` : ''}>
              审阅：{review.reviewer}
            </span>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          {(onPrevCase || onNextCase) && (
            <div className="flex items-center gap-1 mr-1">
              <button
                type="button"
                className="btn-soft py-1 px-1.5 text-xs"
                disabled={!hasPrev}
                onClick={onPrevCase}
                title="上一题 (快捷键 K)"
              >
                <ChevronLeft size={13} />
              </button>
              <button
                type="button"
                className="btn-soft py-1 px-1.5 text-xs"
                disabled={!hasNext}
                onClick={onNextCase}
                title="下一题 (快捷键 J)"
              >
                <ChevronRight size={13} />
              </button>
            </div>
          )}
          {!hideInlineActions && !readOnlyReview && (
            <>
              <button
                className={`px-2 py-1 rounded text-xs font-semibold border cursor-pointer flex items-center gap-1 ${review.status === 'ok' ? 'pill-ok' : ''}`}
                style={review.status === 'ok' ? {} : { background: 'var(--card)', borderColor: 'var(--border)' }}
                onClick={() => persist({ ...review, status: review.status === 'ok' ? '' : 'ok' })}
                title={sev === 'yellow' ? '确认无问题并立即转为绿色放行 [快捷键 1]' : '标记为复核通过 [快捷键 1]'}
              >
                <Check size={13} /> {sev === 'yellow' ? '通过转绿' : isManualCleared ? '已放行' : '通过'}
              </button>
              <button
                className={`px-2 py-1 rounded text-xs font-semibold border cursor-pointer flex items-center gap-1 ${review.status === 'issue' ? 'pill-err' : ''}`}
                style={review.status === 'issue' ? {} : { background: 'var(--card)', borderColor: 'var(--border)' }}
                onClick={() => persist({ ...review, status: review.status === 'issue' ? '' : 'issue' })}
                title="标记本题打回待修并纳入 GitHub Issue 问题清单 [快捷键 2]"
              >
                <AlertTriangle size={13} /> {review.status === 'issue' ? '已标打回' : '标为打回'}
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
              {canEdit && (
                <button className="btn-accent py-1 text-xs" onClick={() => onOpenEditor(item)}>
                  <Edit3 size={13} /> 编辑
                </button>
              )}
            </>
          )}
          {saving && <span className="text-[11px]" style={{ color: 'var(--muted)' }}>保存中...</span>}
        </div>
      </div>

      {/* 1.5 批注区：列表模式提供放大输入框；用户粒度视图纯展示状态与批注，引导跳到列表审阅修改 */}
      {readOnlyReview ? (
        ((review.note || '').trim() || isEditedPendingPass || isPassedWithTrace) && (
          <div className="px-4 py-2 border-b space-y-1.5 text-xs" style={{ background: 'var(--card)', borderColor: 'var(--border)' }}>
            {(review.note || '').trim() && (
              <div className="flex flex-wrap items-start justify-between gap-2 px-3 py-2 rounded-lg border" style={{ background: 'var(--sub)', borderColor: 'var(--border)' }}>
                <div className="space-x-2">
                  <span className="text-[11px] font-bold" style={{ color: 'var(--muted)' }}>当前质检批注：</span>
                  <span>{review.note}</span>
                </div>
                {onJumpTriage && (
                  <button
                    type="button"
                    className="text-[11px] font-semibold underline cursor-pointer bg-transparent border-0 p-0 shrink-0"
                    style={{ color: 'var(--accent)' }}
                    onClick={() => onJumpTriage(item.case_id)}
                  >
                    去列表修改 →
                  </button>
                )}
              </div>
            )}
            {isEditedPendingPass && (
              <div
                className="px-3 py-1.5 rounded-lg border text-xs flex flex-wrap items-center justify-between gap-2"
                style={{ background: 'var(--warn-bg)', color: 'var(--warn-fg)', borderColor: 'var(--warn-bd)' }}
              >
                <span>✎ 本题已手工修订 ×{item.edit_count}（状态尚未标为通过）。</span>
                {onJumpTriage && (
                  <button
                    type="button"
                    className="pill pill-blue cursor-pointer border font-bold"
                    onClick={() => onJumpTriage(item.case_id)}
                  >
                    去列表核对并标通过 →
                  </button>
                )}
              </div>
            )}
            {isPassedWithTrace && (
              <div
                className="px-3 py-1.5 rounded-lg border text-xs"
                style={{ background: 'var(--ok-bg)', color: 'var(--ok-fg)', borderColor: 'var(--ok-bd)' }}
              >
                ✓ 本题当前复核状态：<strong>已通过</strong>
                {item.edit_count > 0 ? `（含 ×${item.edit_count} 次手工修订）` : ''}；下方历史「问题」批注仅作修改留痕。
              </div>
            )}
          </div>
        )
      ) : (
        <div className="px-4 py-2.5 border-b space-y-2" style={{ background: 'var(--card)', borderColor: 'var(--border)' }}>
          <div className="flex items-start gap-2.5">
            <div className="shrink-0 pt-1.5 space-y-1">
              <div className="text-[11px] font-bold" style={{ color: 'var(--muted)' }}>
                质检批注
              </div>
              {onJumpTriage && (
                <button
                  type="button"
                  className="text-[11px] underline cursor-pointer bg-transparent border-0 p-0 block"
                  style={{ color: 'var(--accent)' }}
                  onClick={() => onJumpTriage(item.case_id)}
                >
                  列表批注 →
                </button>
              )}
            </div>
            <textarea
              rows={hideInlineActions ? 4 : 3}
              className={`inp-soft text-xs py-2 px-3 flex-1 resize-y leading-relaxed ${hideInlineActions ? 'min-h-[96px]' : 'min-h-[72px]'}`}
              placeholder="填写该题的具体问题描述、根因定位或修改建议（填写批注或选归因将自动标为打回；停顿 300ms 自动保存）..."
              value={review.note}
              onChange={(e) => {
                const note = e.target.value;
                persist({ ...review, note, status: note.trim() && !review.status ? 'issue' : review.status }, 300);
              }}
            />
          </div>

          {isEditedPendingPass && (
            <div
              className="px-3 py-1.5 rounded-lg border text-xs flex flex-wrap items-center justify-between gap-2"
              style={{ background: 'var(--warn-bg)', color: 'var(--warn-fg)', borderColor: 'var(--warn-bd)' }}
            >
              <span>
                ✎ 本题已手工修订 ×{item.edit_count}（历史批注仍作留痕保留）。确认内容已修复无误后，请将状态更新为「已通过」。
              </span>
              <button
                type="button"
                className="pill pill-ok cursor-pointer border font-bold"
                onClick={() => persist({ ...review, status: 'ok' })}
              >
                ✓ 确认已修复并标为通过
              </button>
            </div>
          )}

          {isPassedWithTrace && (
            <div
              className="px-3 py-1.5 rounded-lg border text-xs flex flex-wrap items-center justify-between gap-2"
              style={{ background: 'var(--ok-bg)', color: 'var(--ok-fg)', borderColor: 'var(--ok-bd)' }}
            >
              <span>
                ✓ 本题当前复核状态：<strong>已通过</strong>
                {item.edit_count > 0 ? `（含 ×${item.edit_count} 次手工修订）` : ''}；下方历史「问题」批注仅作修改留痕。
              </span>
            </div>
          )}
        </div>
      )}

      {/* 2. 聚焦核对摘要行：时间对照 + 体验分 + 记忆定位（去冗余公式噪音） */}
      <div className="px-4 py-2 border-b text-xs flex flex-wrap items-center justify-between gap-2" style={{ background: 'var(--card)', borderColor: 'var(--border)' }}>
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
          <span className="inline-flex items-center gap-1.5">
            <Clock size={13} style={{ color: 'var(--accent)' }} />
            <code className="font-semibold">{queryTimeShort || '-'}</code>
            <span>→</span>
            <code className="font-semibold">{item.audit.time_summary}</code>
            {item.is_cross && <span className="pill pill-purple">跨天+1</span>}
          </span>
          {item.audit.mos_items.length > 0 && item.audit.mos_items.map((m, i) => (
            <span
              key={i}
              className={`pill ${m.margin < -0.05 ? 'pill-err' : m.margin < 0.25 ? 'pill-warn' : 'pill-ok'}`}
              title={`${m.formula_group} · Q=${m.q}/I=${m.i}/V=${m.v} · 基线 ${m.baseline}`}
            >
              MOS {m.mos}（基线 {m.margin >= 0 ? '+' : ''}{m.margin}）
            </span>
          ))}
          {item.audit.capability_plan && (
            <span className="pill pill-gray">
              {item.audit.capability_plan.plan_type === 'concurrent_parallel'
                ? '同时间并发 (2单)'
                : item.audit.capability_plan.plan_type === 'independent_non_concurrent'
                ? '跨时段独立 (2单)'
                : '单任务'}
            </span>
          )}
          {(() => {
            const gMode = item.memory_guard_mode || (item.requires_memory ? 'use_memory' : 'independent_no_memory');
            const srcCnt = (item.gold_evidence_node_ids || []).length;
            if (gMode === 'use_memory') {
              return <span className="pill pill-blue">引用历史记录（{srcCnt} 条）</span>;
            }
            if (gMode === 'guard_no_overapply') {
              return <span className="pill pill-purple">反例拦截（防误用/误写）</span>;
            }
            if (gMode === 'cold_start_guard') {
              return <span className="pill pill-gray">冷启动（0历史防盲猜）</span>;
            }
            return <span className="pill pill-gray">独立意图（免记忆）</span>;
          })()}
        </div>
        <span className="text-[11px]" style={{ color: 'var(--muted)' }}>
          {item.is_opt1 ? '半结构化' : '自然语言'} · {CKPT_CN[item.checkpoint_anchor] || item.checkpoint_anchor} · {FREQ_CN[item.frequency_band] || item.frequency_band}
          {item.time_expr_style_cn ? ` · 时间：${item.time_expr_style_cn}` : ''}
          {item.speech_act_style_cn ? ` · 话术：${item.speech_act_style_cn}` : ''}
          {item.kqi_expr_style_cn ? ` · 指标：${item.kqi_expr_style_cn}` : ''}
        </span>
      </div>

      {/* 3. 核心 1:1 审阅对照区：左＝用户怎么问，右＝标准答案是什么 */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 p-4">
        <div className="min-w-0 space-y-2.5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold" style={{ color: 'var(--muted)' }}>首轮输入（{queryTimeShort || '未知时间'}）</span>
            <span className="text-[11px] truncate max-w-[65%]" style={{ color: 'var(--muted)' }} title={item.action_desc}>
              {item.action_desc}
            </span>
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
            <div className="p-3.5 rounded-lg text-[14px] leading-relaxed font-medium border" style={{ background: 'var(--accent-soft)', borderColor: 'var(--border)' }}>
              {item.user_turn1}
            </div>
          )}

          {(() => {
            const followUps = item.ref_dlg.filter(([sp], idx) => !(idx === 0 && sp.startsWith('User')));
            if (!followUps.length) return null;
            return (
              <div>
                <div className="text-[11px] font-bold mb-1" style={{ color: 'var(--muted)' }}>
                  后续轮次参考交互（跳过重复的首轮原文）
                </div>
                <div className="space-y-1.5">
                  {followUps.map(([sp, tx], idx) => (
                    <div
                      key={idx}
                      className="px-2.5 py-2 rounded-lg text-xs border"
                      style={
                        sp.startsWith('User')
                          ? { background: 'var(--sub)', borderColor: 'var(--border)' }
                          : { background: 'var(--blue-bg)', borderColor: 'var(--blue-bd)' }
                      }
                    >
                      <span className="font-bold text-[11px] mr-1.5" style={{ color: 'var(--muted)' }}>{sp}：</span>
                      <span>{tx}</span>
                    </div>
                  ))}
                </div>
              </div>
            );
          })()}
        </div>

        <div className="min-w-0 space-y-2.5">
          <div className="flex items-center justify-between">
            <div className="text-xs font-bold" style={{ color: 'var(--muted)' }}>
              标准答案核对表
            </div>
            <div className="flex items-center gap-3 text-[11px]">
              {item.user_simulator_spec?.reply_rule && (
                <button
                  type="button"
                  className="font-semibold underline cursor-pointer bg-transparent border-0 p-0"
                  style={{ color: 'var(--muted)' }}
                  onClick={() => setRuleOpen((v) => !v)}
                >
                  {ruleOpen ? '收起模拟指引' : '查看模拟指引'}
                </button>
              )}
              <button
                type="button"
                className="font-semibold underline cursor-pointer bg-transparent border-0 p-0"
                style={{ color: 'var(--accent)' }}
                onClick={() => setRawJsonOpen((v) => !v)}
              >
                {rawJsonOpen ? '收起原始 JSON' : '查看原始 JSON'}
              </button>
            </div>
          </div>

          {(() => {
            const gt = item.gold_intent_template;
            const sim = item.user_simulator_spec || {};
            const hidden = sim.hidden_slots || {};
            const intents: Record<string, any>[] = gt
              ? Array.isArray(gt.multi_intents)
                ? gt.multi_intents
                : [gt]
              : [];
            const incOpt = Boolean(gt?.optional_kqi_included ?? item.has_opt_kqi);
            const fmtKqi = (sub: Record<string, any>) => {
              const kqi = sub.kqi;
              if (!kqi) return '-';
              const reqSet = Array.isArray(sub.required_kqi_keys) ? new Set<string>(sub.required_kqi_keys) : null;
              const bizId = String(sub.business_id || '');
              const allow = (key: string, fallbackReq: boolean) =>
                incOpt || (reqSet ? reqSet.has(key) : fallbackReq);
              const parts: string[] = [];
              if (kqi.resolution != null && allow('resolution', true)) parts.push(`${kqi.resolution}P`);
              if (kqi.rtt_ms != null && allow('rtt_ms', true)) parts.push(`时延≤${kqi.rtt_ms}ms`);
              if (kqi.jitter_ms != null && allow('jitter_ms', bizId === 'game')) parts.push(`抖动≤${kqi.jitter_ms}ms`);
              if (kqi.buffer_ms != null && allow('buffer_ms', bizId === 'short_video')) parts.push(`起播≤${Number(kqi.buffer_ms) / 1000}s`);
              if (kqi.bitrate_kbps != null && allow('bitrate_kbps', bizId === 'download' || bizId === 'browsing')) {
                parts.push(`${bizId === 'download' || bizId === 'browsing' ? '速率' : '码率'}≥${Math.round(Number(kqi.bitrate_kbps) / 100) / 10}Mbps`);
              }
              return parts.join(' · ') || '默认规格';
            };
            return (
              <div className="surface-sub p-3 text-xs space-y-2.5">
                {intents.length === 0 ? (
                  <div className="font-semibold px-2.5 py-2 rounded border" style={{ background: 'var(--card)', borderColor: 'var(--border)', color: 'var(--accent)' }}>
                    标准结果：不输出可执行保障模板（仅咨询 / 拒识 / 止损拦截）
                  </div>
                ) : (
                  <table className="data-table border" style={{ background: 'var(--card)', borderColor: 'var(--border)' }}>
                    <tbody>
                      {intents.map((sub, i) => {
                        const durVal = sub.duration_min ?? gt?.duration_min;
                        const appLabel = sub.app_cn || sub.app;
                        return (
                          <tr key={i}>
                            <td className="font-bold whitespace-nowrap" title={sub.app && sub.app !== appLabel ? `白名单ID: ${sub.app}` : undefined}>
                              {intents.length > 1 ? `子单${i + 1}：` : ''}{appLabel}
                              {sub.sub_service ? ` · ${sub.sub_service}` : ''}
                              {sub.venue ? ` @ ${sub.venue}` : ''}
                            </td>
                            <td className="font-mono text-[11px] whitespace-nowrap">
                              {sub.target_date || gt?.target_date || ''} ｜ 开始 {sub.start_time || gt?.start_time} · 结束 {sub.end_time || gt?.end_time}
                              {durVal != null ? ` · 持续 ${durVal}分钟` : ''}
                            </td>
                            <td>
                              <span className="pill pill-blue">{fmtKqi(sub)}</span>
                              {sub.direction && <div className="mt-1 text-xs">
                                <strong>{sub.direction.scorable ? sub.direction.effective_policy : '传输方向待定'}</strong>
                                <span style={{ color: 'var(--muted)' }}> · {sub.direction.scorable
                                  ? sub.direction.source + (sub.direction.evidence ? '「' + sub.direction.evidence + '」' : '')
                                  : '未说明上传或下载，方向不计分'}</span>
                              </div>}
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                )}

                <div className="flex flex-wrap items-center gap-1.5">
                  <span className="pill pill-gray">模拟器：{sim.simulator_persona_cn || item.sim_disp}</span>
                  {intents.length > 0 && (
                    <span className={`pill ${incOpt ? 'pill-blue' : 'pill-gray'}`}>
                      {incOpt ? '含可选 KQI 参数' : '仅必选参数（未指定可选项按默认）'}
                    </span>
                  )}
                  {gt?.expected_strategy_applied && (
                    <span className="pill pill-ok">触发程序经验：{gt.expected_strategy_applied}</span>
                  )}
                  {Array.isArray(gt?.protected_untouched_apps) && gt.protected_untouched_apps.length > 0 && (
                    <span className="pill pill-purple">保护不动：{gt.protected_untouched_apps.join('、')}</span>
                  )}
                </div>

                {Object.keys(hidden).length > 0 && (
                  <div className="text-xs leading-relaxed px-2.5 py-2 rounded border space-y-1" style={{ background: 'var(--card)', borderColor: 'var(--border)' }}>
                    <div className="text-[11px] font-bold" style={{ color: 'var(--muted)' }}>多轮隐藏约束（仅后续追问时提供）：</div>
                    {Object.entries(hidden).map(([k, v]) => (
                      <div key={k}>
                        <strong>{HIDDEN_KEY_CN[k] || k}：</strong>
                        <span>{formatHiddenVal(v)}</span>
                      </div>
                    ))}
                  </div>
                )}

                {ruleOpen && sim.reply_rule && (
                  <div className="text-[11px] leading-relaxed px-2.5 py-1.5 rounded border" style={{ background: 'var(--card)', borderColor: 'var(--border)', color: 'var(--muted)' }}>
                    <strong>模拟指引：</strong>{sim.reply_rule}
                  </div>
                )}
              </div>
            );
          })()}

          {rawJsonOpen && (
            <div className="space-y-2 pt-1">
              <div>
                <div className="text-[11px] font-bold mb-1" style={{ color: 'var(--muted)' }}>原始 gold_intent_template</div>
                <pre className="code-panel p-2 max-h-52 overflow-auto">
                  {item.gold_intent_template ? JSON.stringify(item.gold_intent_template, null, 2) : 'null'}
                </pre>
              </div>
              <div>
                <div className="text-[11px] font-bold mb-1" style={{ color: 'var(--muted)' }}>原始 user_simulator_spec</div>
                <pre className="code-panel p-2 max-h-40 overflow-auto">
                  {item.user_simulator_spec ? JSON.stringify(item.user_simulator_spec, null, 2) : 'null'}
                </pre>
              </div>
            </div>
          )}

          {Array.isArray(review.annotations) && review.annotations.length > 0 && (
            <div className="surface-sub px-2.5 py-1.5 text-[11px] space-y-1">
              <div className="flex flex-wrap items-center justify-between gap-1.5">
                <span className="font-bold" style={{ color: 'var(--muted)' }}>批注留痕（{review.annotations.length} 人）</span>
                {review.status === 'ok' ? (
                  <span className="pill pill-ok">✓ 当前最新结论：已通过</span>
                ) : item.edit_count > 0 ? (
                  <span className="pill pill-warn">✎ 已修订 ×{item.edit_count} · 待点通过</span>
                ) : null}
              </div>
              {review.annotations.map((ann) => {
                const resolvedHist = ann.status === 'issue' && review.status === 'ok';
                return (
                  <div key={ann.employee_id} className="flex flex-wrap items-center gap-1.5">
                    <code className="font-bold">{ann.label}</code>
                    {ann.status && (
                      <span className={`pill ${ann.status === 'issue' ? (resolvedHist ? 'pill-gray' : 'pill-err') : 'pill-ok'}`}>
                        {ann.status === 'issue' ? (resolvedHist ? '历史问题(已通过)' : '问题') : '通过'}
                      </span>
                    )}
                    {ann.taxonomy && <span className="pill pill-warn">{ann.taxonomy}</span>}
                    {ann.note && <span style={resolvedHist ? { color: 'var(--muted)' } : undefined}>{ann.note}</span>}
                  </div>
                );
              })}
            </div>
          )}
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
