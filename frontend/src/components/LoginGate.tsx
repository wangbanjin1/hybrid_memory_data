import { FormEvent, useEffect, useState } from 'react';
import { ArrowRight, Lock, ShieldCheck, SunMoon, UserCheck, X } from 'lucide-react';
import { api, AuthUser, ReviewerSummary, setAdminToken } from '../api';

interface Props {
  theme?: 'parchment' | 'github';
  onToggleTheme?: () => void;
  onLoginSuccess: (user: AuthUser, isAdminLogin: boolean) => void;
  asModal?: boolean;
  promptReason?: string;
  onClose?: () => void;
}

export function LoginGate({
  theme = 'github',
  onToggleTheme,
  onLoginSuccess,
  asModal = false,
  promptReason = '',
  onClose,
}: Props) {
  const [roleTab, setRoleTab] = useState<'user' | 'admin'>('user');
  const [employeeId, setEmployeeId] = useState('');
  const [displayName, setDisplayName] = useState('');
  const [adminUserInput, setAdminUserInput] = useState('');
  const [adminPassword, setAdminPassword] = useState('');
  const [recentUsers, setRecentUsers] = useState<ReviewerSummary[]>([]);
  const [submitting, setSubmitting] = useState(false);
  const [err, setErr] = useState('');

  useEffect(() => {
    api.listReviewers().then((res) => setRecentUsers(res.items || [])).catch(() => {});
  }, []);

  async function doRegularLogin(eid: string, dname: string) {
    setErr('');
    const cleaned = eid.replace(/\s+/g, '').trim();
    if (!cleaned || cleaned.length < 2) {
      setErr('请输入有效工号或标识（至少 2 位字母/数字，如 w00123456）');
      return;
    }
    setSubmitting(true);
    try {
      setAdminToken(null);
      const res = await api.loginEmployee(cleaned, dname.trim());
      onLoginSuccess(res.user, false);
    } catch (e: any) {
      setErr(e?.message || '登录失败，请检查工号格式');
    } finally {
      setSubmitting(false);
    }
  }

  async function doAdminLogin() {
    setErr('');
    const uname = adminUserInput.trim();
    if (!uname) {
      setErr('请输入管理员账号名称');
      return;
    }
    if (!adminPassword.trim()) {
      setErr('请输入管理员密码');
      return;
    }
    setSubmitting(true);
    try {
      const res = await api.adminLogin(adminPassword, uname);
      setAdminToken(res.admin_token);
      onLoginSuccess(res.user, true);
    } catch (e: any) {
      setErr(e?.message || '管理员账号或密码不正确');
    } finally {
      setSubmitting(false);
    }
  }

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (roleTab === 'admin') {
      void doAdminLogin();
    } else {
      void doRegularLogin(employeeId, displayName);
    }
  }

  const regularRecent = recentUsers.filter((u) => u.display_name !== '管理员');

  const card = (
    <div className="surface-card w-full max-w-md p-6 shadow-2xl space-y-4">
      <div className="flex items-start justify-between gap-2">
        <div className="space-y-1">
          <div className="inline-flex items-center gap-1.5 text-xs font-semibold px-2.5 py-0.5 rounded-full pill-blue">
            <ShieldCheck size={13} /> 登录工作台
          </div>
          <h2 className="text-lg font-extrabold tracking-tight m-0" style={{ color: 'var(--text)' }}>
            记忆意图数据集构建
          </h2>
          <p className="text-xs m-0" style={{ color: 'var(--muted)' }}>
            {promptReason || '普通用户只需填写工号即可进入浏览、下载、批注与发送 GitHub Issue；如需在线编辑与管理，请切换到管理员登录。'}
          </p>
        </div>
        {asModal && onClose && (
          <button type="button" className="btn-soft py-1 px-1.5" onClick={onClose}>
            <X size={14} />
          </button>
        )}
      </div>

      {/* 角色选择：普通用户（免密） vs 管理员（账号+密码） */}
      <div className="grid grid-cols-2 gap-1.5 p-1 rounded-lg border" style={{ background: 'var(--sub)', borderColor: 'var(--border)' }}>
        <button
          type="button"
          className={`py-1.5 px-2 rounded-md text-xs font-bold border-0 cursor-pointer transition-colors ${
            roleTab === 'user' ? 'btn-accent justify-center' : 'bg-transparent'
          }`}
          style={roleTab === 'user' ? {} : { color: 'var(--muted)' }}
          onClick={() => { setRoleTab('user'); setErr(''); }}
        >
          普通用户（工号登录）
        </button>
        <button
          type="button"
          className={`py-1.5 px-2 rounded-md text-xs font-bold border-0 cursor-pointer transition-colors flex items-center justify-center gap-1 ${
            roleTab === 'admin' ? 'btn-accent justify-center' : 'bg-transparent'
          }`}
          style={roleTab === 'admin' ? {} : { color: 'var(--muted)' }}
          onClick={() => { setRoleTab('admin'); setErr(''); }}
        >
          <Lock size={12} /> 管理员登录
        </button>
      </div>

      <form onSubmit={handleSubmit} className="space-y-3">
        {roleTab === 'user' ? (
          <>
            <div>
              <label className="block text-xs font-bold mb-1" style={{ color: 'var(--text)' }}>
                工号 / 用户名 <span style={{ color: 'var(--err-fg)' }}>*</span>
              </label>
              <input
                autoFocus
                className="inp-soft w-full py-2 px-3 text-sm font-mono"
                placeholder="例如：w00123456（免密码直接进入）"
                value={employeeId}
                onChange={(e) => setEmployeeId(e.target.value)}
              />
            </div>
            <div>
              <label className="block text-xs font-bold mb-1" style={{ color: 'var(--text)' }}>
                姓名或昵称（选填）
              </label>
              <input
                className="inp-soft w-full py-2 px-3 text-sm"
                placeholder="例如：张工（用于批注与 GitHub Issue 署名）"
                value={displayName}
                onChange={(e) => setDisplayName(e.target.value)}
              />
            </div>
          </>
        ) : (
          <>
            <div>
              <label className="block text-xs font-bold mb-1" style={{ color: 'var(--text)' }}>
                管理员账号名称 <span style={{ color: 'var(--err-fg)' }}>*</span>
              </label>
              <input
                autoFocus
                className="inp-soft w-full py-2 px-3 text-sm font-mono"
                placeholder="请输入管理员账号名称"
                value={adminUserInput}
                onChange={(e) => setAdminUserInput(e.target.value)}
              />
            </div>
            <div>
              <label className="block text-xs font-bold mb-1" style={{ color: 'var(--text)' }}>
                管理员密码 <span style={{ color: 'var(--err-fg)' }}>*</span>
              </label>
              <input
                type="password"
                className="inp-soft w-full py-2 px-3 text-sm"
                placeholder="请输入管理员密码"
                value={adminPassword}
                onChange={(e) => setAdminPassword(e.target.value)}
              />
            </div>
          </>
        )}

        {err && (
          <div className="text-xs px-3 py-2 rounded-lg border" style={{ background: 'var(--err-bg)', color: 'var(--err-fg)', borderColor: 'var(--err-bd)' }}>
            {err}
          </div>
        )}

        <button
          type="submit"
          disabled={submitting}
          className="btn-accent w-full justify-center py-2 text-sm font-bold"
        >
          {submitting ? '正在验证...' : roleTab === 'admin' ? '验证账号密码并登录' : '直接进入工作台'}
          <ArrowRight size={15} />
        </button>
      </form>

      {roleTab === 'user' && regularRecent.length > 0 && (
        <div className="pt-3 border-t space-y-2" style={{ borderColor: 'var(--border)' }}>
          <div className="text-[11px] font-semibold flex items-center gap-1" style={{ color: 'var(--muted)' }}>
            <UserCheck size={12} /> 近期已登记用户（点击快速登录）
          </div>
          <div className="flex flex-wrap gap-1.5">
            {regularRecent.slice(0, 8).map((u) => (
              <button
                key={u.employee_id}
                type="button"
                className="btn-soft py-1 px-2.5 text-xs font-mono"
                onClick={() => void doRegularLogin(u.employee_id, u.display_name)}
              >
                {u.label}
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  );

  if (asModal) {
    return (
      <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/45 p-4">
        {card}
      </div>
    );
  }

  return (
    <div className="min-h-screen flex items-center justify-center p-6 relative" style={{ background: 'var(--bg)' }}>
      {onToggleTheme && (
        <button type="button" className="btn-soft absolute top-5 right-5 text-xs" onClick={onToggleTheme}>
          <SunMoon size={14} /> {theme === 'parchment' ? '切换简洁主题' : '切换暖阳米纸'}
        </button>
      )}
      {card}
    </div>
  );
}
