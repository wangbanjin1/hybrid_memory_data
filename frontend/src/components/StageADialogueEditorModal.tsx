import { useState } from 'react';
import { Save, X } from 'lucide-react';
import { api } from '../api';

interface Props {
  runId: string;
  personaId: string;
  event: Record<string, any>;
  reviewer: string;
  onClose: () => void;
  onSaved: () => void;
}

export function StageADialogueEditorModal({ runId, personaId, event, reviewer, onClose, onSaved }: Props) {
  const [turns, setTurns] = useState<Array<{ role: string; content: string }>>(() =>
    (event.dialogue_turns || []).map((t: any) => ({ role: String(t.role), content: String(t.content) }))
  );
  const [reason, setReason] = useState('');
  const [err, setErr] = useState('');
  const [busy, setBusy] = useState(false);

  async function handleSave() {
    setBusy(true);
    setErr('');
    try {
      await api.editStageADialogue(runId, personaId, event.node_id, {
        dialogue_turns: turns,
        editor: reviewer || 'web_editor',
        reason: reason || '修订 Stage A 历史对话',
      });
      onSaved();
      onClose();
    } catch (e: any) {
      setErr(e.message || '保存失败');
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/45 p-4">
      <div className="surface-card w-full max-w-3xl max-h-[88vh] flex flex-col overflow-hidden shadow-2xl">
        <div className="flex items-center justify-between px-5 py-3 border-b" style={{ borderColor: 'var(--border)', background: 'var(--sub)' }}>
          <div>
            <strong>编辑 Stage A 历史对话：{event.node_id}</strong>
            <span className="ml-2 pill pill-gray">{event.role} · {event.timestamp}</span>
          </div>
          <button className="btn-soft" onClick={onClose}><X size={15} /></button>
        </div>
        <div className="flex-1 overflow-y-auto p-5 space-y-3">
          {err && <div className="p-2.5 rounded text-xs" style={{ background: 'var(--err-bg)', color: 'var(--err-fg)' }}>{err}</div>}
          {turns.map((t, idx) => (
            <div key={idx} className="surface-sub p-3 space-y-1.5">
              <div className="text-xs font-bold" style={{ color: 'var(--muted)' }}>
                第 {Math.floor(idx / 2) + 1} 轮 · {t.role === 'user' ? '用户 (user)' : '助手 (assistant)'}
              </div>
              <textarea
                className="inp-soft w-full min-h-[76px] font-mono text-xs"
                value={t.content}
                onChange={(e) =>
                  setTurns((prev) => prev.map((row, i) => (i === idx ? { ...row, content: e.target.value } : row)))
                }
              />
            </div>
          ))}
          <div>
            <div className="text-xs font-bold mb-1" style={{ color: 'var(--muted)' }}>修订说明</div>
            <input className="inp-soft w-full" value={reason} onChange={(e) => setReason(e.target.value)} placeholder="说明修订原因..." />
          </div>
        </div>
        <div className="flex items-center justify-end gap-2 px-5 py-3 border-t" style={{ borderColor: 'var(--border)', background: 'var(--sub)' }}>
          <button className="btn-soft" onClick={onClose}>取消</button>
          <button className="btn-accent" disabled={busy} onClick={handleSave}><Save size={14} /> 保存并双视角同步</button>
        </div>
      </div>
    </div>
  );
}
