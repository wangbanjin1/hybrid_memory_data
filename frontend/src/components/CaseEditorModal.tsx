import { useEffect, useState } from 'react';
import { History, RotateCcw, Save, ShieldCheck, X } from 'lucide-react';
import { api, EditRecord, StageBAudit, StageBCaseRecord } from '../api';

interface Props {
  runId: string;
  item: StageBCaseRecord;
  reviewer: string;
  onClose: () => void;
  onSaved: () => void;
}

export function CaseEditorModal({ runId, item, reviewer, onClose, onSaved }: Props) {
  const [tab, setTab] = useState<'edit' | 'history'>('edit');
  const [userTurn1, setUserTurn1] = useState(item.user_turn1);
  const [opt1Fields, setOpt1Fields] = useState<Record<string, string>>(() => {
    const out: Record<string, string> = {};
    if (item.user_turn1_structured_opt1) {
      Object.entries(item.user_turn1_structured_opt1).forEach(([k, v]) => {
        out[k] = typeof v === 'string' ? v : JSON.stringify(v);
      });
    }
    return out;
  });
  const [gtText, setGtText] = useState(item.gold_intent_template ? JSON.stringify(item.gold_intent_template, null, 2) : '');
  const [simText, setSimText] = useState(item.user_simulator_spec ? JSON.stringify(item.user_simulator_spec, null, 2) : '');
  const [reason, setReason] = useState('');
  const [previewAudit, setPreviewAudit] = useState<StageBAudit | null>(item.audit);
  const [errorMsg, setErrorMsg] = useState('');
  const [busy, setBusy] = useState(false);
  const [edits, setEdits] = useState<EditRecord[]>([]);

  useEffect(() => {
    api.listEdits(runId, item.case_id).then((r) => setEdits(r.items)).catch(() => {});
  }, [runId, item.case_id]);

  function buildPayload(dryValidateOnly: boolean): Record<string, any> | null {
    setErrorMsg('');
    const payload: Record<string, any> = {
      editor: reviewer || 'web_editor',
      reason: reason || '在线质检修订',
      dry_validate_only: dryValidateOnly,
    };
    if (item.is_opt1 && Object.keys(opt1Fields).length === 8) {
      payload.user_turn1_structured_opt1 = opt1Fields;
    } else {
      payload.user_turn1 = userTurn1;
    }
    if (!gtText.trim() || gtText.trim() === 'null') {
      payload.clear_gold_intent = true;
    } else {
      try {
        payload.gold_intent_template = JSON.parse(gtText);
      } catch (e: any) {
        setErrorMsg(`gold_intent_template JSON 格式错误：${e.message}`);
        return null;
      }
    }
    if (!simText.trim() || simText.trim() === 'null') {
      payload.clear_user_simulator = true;
    } else {
      try {
        payload.user_simulator_spec = JSON.parse(simText);
      } catch (e: any) {
        setErrorMsg(`user_simulator_spec JSON 格式错误：${e.message}`);
        return null;
      }
    }
    return payload;
  }

  async function handleValidateOrSave(dryOnly: boolean) {
    const payload = buildPayload(dryOnly);
    if (!payload) return;
    setBusy(true);
    try {
      const res = await api.editCase(runId, item.case_id, payload);
      setPreviewAudit(res.audit);
      if (!dryOnly) {
        onSaved();
        onClose();
      }
    } catch (e: any) {
      setErrorMsg(e.message || '操作失败');
    } finally {
      setBusy(false);
    }
  }

  async function handleRollback(editId: number) {
    setBusy(true);
    try {
      await api.rollbackEdit(runId, editId, reviewer || 'web_editor');
      onSaved();
      onClose();
    } catch (e: any) {
      setErrorMsg(e.message || '回滚失败');
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/45 p-4">
      <div className="surface-card w-full max-w-5xl max-h-[90vh] flex flex-col overflow-hidden shadow-2xl">
        <div className="flex items-center justify-between px-5 py-3 border-b" style={{ borderColor: 'var(--border)', background: 'var(--sub)' }}>
          <div className="flex items-center gap-2.5">
            <strong className="text-base">编辑样本并核对参考答案：{item.case_id}</strong>
            <span className="pill pill-gray">{item.persona_id} · {item.partition}</span>
            <span className="pill pill-blue">{item.mode} {item.mode_cn}</span>
          </div>
          <div className="flex items-center gap-2">
            <button className={tab === 'edit' ? 'btn-accent' : 'btn-soft'} onClick={() => setTab('edit')}>在线修订</button>
            <button className={tab === 'history' ? 'btn-accent' : 'btn-soft'} onClick={() => setTab('history')}>
              <History size={14} /> 修订历史 ({edits.length})
            </button>
            <button className="btn-soft" onClick={onClose}><X size={15} /></button>
          </div>
        </div>

        <div className="flex-1 overflow-y-auto p-5 space-y-4">
          {errorMsg && <div className="p-3 rounded-lg text-xs font-semibold" style={{ background: 'var(--err-bg)', color: 'var(--err-fg)' }}>{errorMsg}</div>}

          {tab === 'edit' ? (
            <>
              {previewAudit && (
                <div className="surface-sub p-3 text-xs space-y-1.5">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className={`pill ${previewAudit.severity === 'red' ? 'pill-err' : previewAudit.severity === 'yellow' ? 'pill-warn' : 'pill-ok'}`}>
                      预检分级：{previewAudit.severity === 'red' ? '红·硬错' : previewAudit.severity === 'yellow' ? '黄·边界' : '绿·常规'}
                    </span>
                    <span>时间窗：<code>{previewAudit.time_summary}</code></span>
                    {previewAudit.mos_items.map((m, idx) => (
                      <span key={idx} className={`pill ${m.margin < -0.05 ? 'pill-err' : m.margin < 0.25 ? 'pill-warn' : 'pill-ok'}`}>
                        {m.app} MOS {m.mos} (Q={m.q}/I={m.i}/V={m.v}, 余量 {m.margin >= 0 ? '+' : ''}{m.margin})
                      </span>
                    ))}
                  </div>
                  {previewAudit.hard_errors.length > 0 && (
                    <div style={{ color: 'var(--err-fg)' }}>硬错：{previewAudit.hard_errors.join('；')}</div>
                  )}
                  {previewAudit.soft_warnings.length > 0 && (
                    <div style={{ color: 'var(--warn-fg)' }}>提示：{previewAudit.soft_warnings.join(' ｜ ')}</div>
                  )}
                </div>
              )}

              <div>
                <div className="text-xs font-bold mb-1.5" style={{ color: 'var(--muted)' }}>
                  {item.is_opt1 ? '首轮输入（3GPP 8 键半结构化）' : '首轮输入（自然语言 user_turn1）'}
                </div>
                {item.is_opt1 && Object.keys(opt1Fields).length === 8 ? (
                  <div className="grid grid-cols-2 gap-2">
                    {Object.entries(opt1Fields).map(([k, v]) => (
                      <label key={k} className="flex flex-col gap-1 text-xs">
                        <span className="font-mono" style={{ color: 'var(--muted)' }}>{k}</span>
                        <input
                          className="inp-soft"
                          value={v}
                          onChange={(e) => setOpt1Fields((prev) => ({ ...prev, [k]: e.target.value }))}
                        />
                      </label>
                    ))}
                  </div>
                ) : (
                  <textarea
                    className="inp-soft w-full min-h-[82px]"
                    value={userTurn1}
                    onChange={(e) => setUserTurn1(e.target.value)}
                  />
                )}
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div>
                  <div className="text-xs font-bold mb-1.5" style={{ color: 'var(--muted)' }}>
                    标准答案 gold_intent_template（保存时自动重算 gold_3gpp_intent 与 capability_plan）
                  </div>
                  <textarea
                    className="code-panel w-full min-h-[260px] p-2.5"
                    value={gtText}
                    onChange={(e) => setGtText(e.target.value)}
                    placeholder="null（纯咨询/域外不执行题可留空）"
                  />
                </div>
                <div>
                  <div className="text-xs font-bold mb-1.5" style={{ color: 'var(--muted)' }}>
                    用户模拟器 user_simulator_spec（单轮可留空）
                  </div>
                  <textarea
                    className="code-panel w-full min-h-[260px] p-2.5"
                    value={simText}
                    onChange={(e) => setSimText(e.target.value)}
                    placeholder="null"
                  />
                </div>
              </div>

              <div>
                <div className="text-xs font-bold mb-1" style={{ color: 'var(--muted)' }}>修订说明（记入审计日志，支持一键回滚）</div>
                <input
                  className="inp-soft w-full"
                  placeholder="例如：修正口语指代歧义 / 调整目标时延满足 MOS 基线..."
                  value={reason}
                  onChange={(e) => setReason(e.target.value)}
                />
              </div>
            </>
          ) : (
            <div className="space-y-3">
              {edits.length === 0 ? (
                <div className="text-sm" style={{ color: 'var(--muted)' }}>该题暂无在线修订记录。</div>
              ) : (
                edits.map((ed) => (
                  <div key={ed.edit_id} className="surface-sub p-3 text-xs space-y-2">
                    <div className="flex items-center justify-between flex-wrap gap-2">
                      <div>
                        <strong>#{ed.edit_id}</strong> · {ed.editor || 'anonymous'} · {ed.created_at} · <span style={{ color: 'var(--accent)' }}>{ed.reason}</span>
                      </div>
                      <button className="btn-soft" disabled={busy} onClick={() => handleRollback(ed.edit_id)}>
                        <RotateCcw size={13} /> 回滚到此修订前
                      </button>
                    </div>
                    <div className="grid grid-cols-2 gap-2">
                      <div>
                        <div className="font-semibold mb-1" style={{ color: 'var(--muted)' }}>修改前 user_turn1</div>
                        <pre className="code-panel p-2 max-h-36 overflow-auto">{String(ed.before?.user_turn1 ?? '')}</pre>
                      </div>
                      <div>
                        <div className="font-semibold mb-1" style={{ color: 'var(--muted)' }}>修改后 user_turn1</div>
                        <pre className="code-panel p-2 max-h-36 overflow-auto">{String(ed.after?.user_turn1 ?? '')}</pre>
                      </div>
                    </div>
                  </div>
                ))
              )}
            </div>
          )}
        </div>

        {tab === 'edit' && (
          <div className="flex items-center justify-between px-5 py-3 border-t" style={{ borderColor: 'var(--border)', background: 'var(--sub)' }}>
            <span className="text-xs" style={{ color: 'var(--muted)' }}>
              保存将原子同步写回 eval_ground_truth 与 agent_inputs，并执行零泄露重载校验。
            </span>
            <div className="flex items-center gap-2">
              <button className="btn-soft" disabled={busy} onClick={() => handleValidateOrSave(true)}>
                <ShieldCheck size={14} /> 预览检查结果（不保存）
              </button>
              <button className="btn-accent" disabled={busy} onClick={() => handleValidateOrSave(false)}>
                <Save size={14} /> 保存并双视角同步
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
