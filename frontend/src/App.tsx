import { useCallback, useEffect, useState } from 'react';
import { BookOpen, Database, LogOut, ShieldCheck, SunMoon, TrendingUp, UserCheck, Wrench } from 'lucide-react';
import { api, AuthUser, RunListItem, SessionCapabilities, setAdminToken } from './api';
import { LoginGate } from './components/LoginGate';
import { RollingValuePanel } from './components/RollingValuePanel';
import { prefetchRollingWorkspace } from './utils/rollingPrefetch';
import { CoverageAndDimensionsPage } from './pages/CoverageAndDimensionsPage';
import { DatasetHubPage } from './pages/DatasetHubPage';
import { ParadigmStudioPage } from './pages/ParadigmStudioPage';
import { QaWorkbenchPage } from './pages/QaWorkbenchPage';
import { IntentTrainingPage } from './pages/IntentTrainingPage';
import { Tags } from 'lucide-react';

const previousBatchIds: Record<string,string> = {
  'rebuilt_01_03': 'batch_01_03_20261228_071344',
  'rebuilt_04': 'batch_04_20261228_071347',
  'rebuilt_05': 'batch_05_20261228_071349',
  'rebuilt_06': 'batch_06_20261228_071350',
  'rebuilt_07': 'batch_07_20261228_071353',
};

type NavTab = 'value' | 'qa' | 'coverage' | 'hub' | 'paradigm' | 'training';

const RELEASE_CN: Record<string, string> = {
  Draft: '草稿',
  Verified: '已核验',
  Released: '正式发布',
};

const AUTH_STORAGE_KEY = 'evalbench_auth_session_v2';

function readInitialUrlParams(): { run: string; tab: NavTab; caseId: string } {
  try {
    const sp = new URLSearchParams(window.location.search);
    const rawTab = sp.get('tab');
    const validTab: NavTab =
      rawTab === 'training' || rawTab === 'value' || rawTab === 'qa' || rawTab === 'coverage' || rawTab === 'hub' || rawTab === 'paradigm'
        ? rawTab
        : 'hub';
    const caseId = sp.get('case') || '';
    return {
      run: previousBatchIds[sp.get('run') || ''] || sp.get('run') || '',
      tab: caseId ? 'qa' : validTab,
      caseId,
    };
  } catch {
    return { run: '', tab: 'hub', caseId: '' };
  }
}

export function App() {
  const initialParams = readInitialUrlParams();
  const [tab, setTab] = useState<NavTab>(initialParams.tab);
  const [trainingPage, setTrainingPage] = useState<'routing' | 'understanding'>(() => {
    const page = new URLSearchParams(window.location.search).get('training');
    return page === 'understanding' ? page : 'routing';
  });
  const [theme, setTheme] = useState<'parchment' | 'github'>('github');
  const [authUser, setAuthUser] = useState<AuthUser | null>(() => {
    try {
      const raw = sessionStorage.getItem(AUTH_STORAGE_KEY);
      if (raw) {
        const parsed = JSON.parse(raw);
        if (parsed && parsed.employee_id) return parsed as AuthUser;
      }
    } catch {
      // ignore corrupted storage
    }
    return null;
  });
  const [session, setSession] = useState<SessionCapabilities>({
    admin_required: false,
    is_admin: false,
    github: { configured: false, repo: '', repo_url: '' },
    public_base_url: '',
  });
  const [sessionLoaded, setSessionLoaded] = useState(false);

  const [runs, setRuns] = useState<RunListItem[]>([]);
  const [activeRunId, setActiveRunId] = useState(initialParams.run);
  const [qaJumpQuery, setQaJumpQuery] = useState('');
  const [pendingDeepLinkCase, setPendingDeepLinkCase] = useState(initialParams.caseId);
  const [urlCaseId, setUrlCaseId] = useState(initialParams.caseId);
  const [headerActionsEl, setHeaderActionsEl] = useState<HTMLDivElement | null>(null);

  const loadSession = useCallback(async () => {
    try {
      const s = await api.getSession();
      setSession(s);
      if (s.admin_required && !s.is_admin) {
        setAdminToken(null);
        setAuthUser((prev) => {
          if (prev && prev.display_name === '管理员') {
            sessionStorage.removeItem(AUTH_STORAGE_KEY);
            return null;
          }
          return prev;
        });
      }
      return s;
    } catch {
      return null;
    } finally {
      setSessionLoaded(true);
    }
  }, []);

  const loadRuns = useCallback(async () => {
    const res = await api.listRuns();
    setRuns(res.items);
    setActiveRunId((prev) => {
      if (prev && res.items.some((r) => r.run_id === prev)) return prev;
      return res.items[0]?.run_id || '';
    });
  }, []);

  useEffect(() => {
    void loadSession();
  }, [loadSession]);

  useEffect(() => {
    if (sessionLoaded && authUser) {
      void loadRuns();
    }
  }, [sessionLoaded, authUser, loadRuns]);

  useEffect(() => {
    if (sessionLoaded && authUser && (tab === 'value' || tab === 'qa')) {
      prefetchRollingWorkspace();
    }
  }, [sessionLoaded, authUser, tab]);

  useEffect(() => {
    document.documentElement.setAttribute('data-theme', theme);
  }, [theme]);

  useEffect(() => {
    if (!authUser) return;
    try {
      const sp = new URLSearchParams();
      if (activeRunId) sp.set('run', activeRunId);
      if (tab) sp.set('tab', tab);
      if (tab === 'qa' && urlCaseId) sp.set('case', urlCaseId);
      if (tab === 'training') sp.set('training', trainingPage);
      const next = `${window.location.pathname}?${sp.toString()}`;
      window.history.replaceState(null, '', next);
    } catch {
      // ignore history errors
    }
  }, [authUser, activeRunId, tab, urlCaseId, trainingPage]);

  async function handleLoginSuccess(user: AuthUser, isAdminLogin: boolean) {
    if (!isAdminLogin) {
      setAdminToken(null);
    }
    setAuthUser(user);
    sessionStorage.setItem(AUTH_STORAGE_KEY, JSON.stringify(user));
    sessionStorage.setItem('evalbench_reviewer', user.label);
    await loadSession();
    await loadRuns();
  }

  function handleLogout() {
    setAdminToken(null);
    setAuthUser(null);
    setRuns([]);
    sessionStorage.removeItem(AUTH_STORAGE_KEY);
    void loadSession();
  }

  if (!authUser) {
    return (
      <LoginGate
        theme={theme}
        onToggleTheme={() => setTheme((t) => (t === 'parchment' ? 'github' : 'parchment'))}
        onLoginSuccess={(u, isAdm) => void handleLoginSuccess(u, isAdm)}
      />
    );
  }

  const isAdmin = sessionLoaded && (!session.admin_required || session.is_admin);
  const reviewerLabel = authUser.label || authUser.employee_id;
  const reviewerId = authUser.employee_id;
  const activeRun = runs.find((r) => r.run_id === activeRunId);

  const navItems = [
    ['hub', `批次下载与管理 (${runs.length})`, Database],
    ['qa', isAdmin ? '质检与编辑' : '数据浏览与反馈', Wrench],
    ['value', '因子组合新增与能力拓展', TrendingUp],
    ['training', '训练集', Tags],
    ['paradigm', '范式与规则', BookOpen],
  ] as const;

  return (
    <div className="min-h-screen flex flex-col md:flex-row">
      {/* 左侧主导航栏 */}
      <aside
        className="w-full md:w-[196px] shrink-0 border-b md:border-b-0 md:border-r flex flex-col justify-between md:sticky md:top-0 md:h-screen z-30"
        style={{ background: 'var(--card)', borderColor: 'var(--border)' }}
      >
        <div className="p-3.5 space-y-4">
          <div className="px-1.5">
            <div className="font-extrabold text-[13.5px] leading-snug tracking-tight" style={{ color: 'var(--accent)' }}>
              记忆意图数据集构建
            </div>
            <div className="text-[11px] mt-0.5 flex items-center gap-1.5" style={{ color: 'var(--muted)' }}>
              <span>EvalBench Studio</span>
              <span className={`pill text-[10px] py-0 px-1.5 ${isAdmin ? 'pill-ok' : 'pill-gray'}`}>
                {isAdmin ? '管理员' : '普通用户'}
              </span>
            </div>
          </div>

          <nav className="flex md:flex-col gap-1 overflow-x-auto md:overflow-x-visible">
            {navItems.map(([id, label, Icon]) => {
              const active = tab === id;
              return (
                <button
                  key={id}
                  type="button"
                  onClick={() => setTab(id)}
                  className="flex items-center gap-2.5 px-3 py-2 rounded-lg text-xs font-semibold transition-colors cursor-pointer text-left shrink-0 border-0"
                  style={
                    active
                      ? { background: 'var(--accent-soft)', color: 'var(--accent)' }
                      : { background: 'transparent', color: 'var(--text)' }
                  }
                >
                  <Icon size={15} />
                  <span>{label}</span>
                </button>
              );
            })}
          </nav>
        </div>

        {/* 左下角：当前账号身份与角色切换 */}
        <div className="hidden md:block p-3 border-t space-y-2" style={{ borderColor: 'var(--border)', background: 'var(--sub)' }}>
          <div className="flex items-center gap-1.5 text-xs font-mono font-bold truncate" title={`当前账号：${reviewerLabel}`}>
            {isAdmin ? (
              <ShieldCheck size={13} style={{ color: 'var(--ok-fg)' }} />
            ) : (
              <UserCheck size={13} style={{ color: 'var(--accent)' }} />
            )}
            <span className="truncate">{reviewerLabel}</span>
          </div>
          <div className="flex items-center gap-1.5">
            <button
              type="button"
              className="btn-soft py-1 px-2 text-[11px] flex-1 justify-center"
              onClick={handleLogout}
              title="退出并切换普通用户或管理员账号"
            >
              <LogOut size={12} /> 切换账号
            </button>
            <button
              type="button"
              className="btn-soft py-1 px-2 text-[11px]"
              onClick={() => setTheme((t) => (t === 'parchment' ? 'github' : 'parchment'))}
              title={theme === 'parchment' ? '切换简洁主题' : '切换暖阳米纸'}
            >
              <SunMoon size={13} />
            </button>
          </div>
        </div>
      </aside>

      {/* 右侧主区域：顶部纯批次上下文条 + 主内容 */}
      <div className="flex-1 min-w-0 flex flex-col">
        {tab !== 'training' && <header
          className="sticky top-0 z-20 border-b px-4 h-12 flex items-center justify-between gap-3"
          style={{ background: 'var(--card)', borderColor: 'var(--border)' }}
        >
          <div className="flex items-center gap-2.5 min-w-0">
            <span className="text-xs font-semibold shrink-0" style={{ color: 'var(--muted)' }}>
              当前批次
            </span>
            <select
              className="inp-soft font-mono text-xs py-1 min-w-[210px]"
              value={activeRunId}
              onChange={(e) => {
                setActiveRunId(e.target.value);
                setPendingDeepLinkCase('');
                setUrlCaseId('');
              }}
              title="切换当前查看的数据批次"
            >
              {runs.length === 0 ? (
                <option value="">暂无可访问批次</option>
              ) : (
                runs.map((r) => (
                  <option key={r.run_id} value={r.run_id}>
                    {r.run_id}
                  </option>
                ))
              )}
            </select>
            {activeRun && (
              <div className="hidden sm:flex items-center gap-1.5 shrink-0">
                <span className="pill pill-gray">
                  {activeRun.total_users} 人 · {activeRun.total_sessions} 题
                </span>
                <span
                  className={`pill ${
                    activeRun.release_status === 'Released'
                      ? 'pill-ok'
                      : activeRun.release_status === 'Verified'
                      ? 'pill-blue'
                      : 'pill-gray'
                  }`}
                >
                  {RELEASE_CN[activeRun.release_status] || activeRun.release_status}
                </span>
              </div>
            )}
          </div>

          <div className="flex items-center gap-2 shrink-0">
            <div ref={setHeaderActionsEl} className="hidden md:flex items-center gap-2 shrink-0" />
            <div className="flex md:hidden items-center gap-1.5">
              <span className={`pill text-[11px] font-mono ${isAdmin ? 'pill-ok' : 'pill-blue'}`}>
                {isAdmin ? '管理员' : reviewerLabel}
              </span>
              <button type="button" className="btn-soft py-1 px-2 text-xs" onClick={handleLogout}>
                切换
              </button>
              <button
                type="button"
                className="btn-soft py-1 px-2 text-xs"
                onClick={() => setTheme((t) => (t === 'parchment' ? 'github' : 'parchment'))}
              >
                <SunMoon size={13} />
              </button>
            </div>
          </div>
        </header>}

        <main className="flex-1 w-full px-4 py-3">
          {tab === 'training' && <IntentTrainingPage page={trainingPage} onChange={setTrainingPage} />}
          {tab === 'qa' && (
            <QaWorkbenchPage
              runId={activeRunId}
              reviewer={reviewerLabel}
              reviewerId={reviewerId}
              canEdit={isAdmin}
              githubConfigured={session.github.configured}
              headerActionsEl={headerActionsEl}
              initialQuery={qaJumpQuery}
              initialCaseId={pendingDeepLinkCase}
              onRequestReviewer={handleLogout}
              onSelectCaseChange={setUrlCaseId}
              onDataMutated={loadRuns}
            />
          )}
          {tab === 'coverage' && (
            <CoverageAndDimensionsPage
              runId={activeRunId}
              onJumpQaQuery={(query) => {
                setQaJumpQuery(query);
                setPendingDeepLinkCase('');
                setUrlCaseId('');
                setTab('qa');
              }}
            />
          )}
          {tab === 'hub' && (
            <DatasetHubPage
              runs={runs}
              reviewer={reviewerLabel}
              reviewerId={reviewerId}
              isAdmin={isAdmin}
              adminRequired={session.admin_required}
              githubConfigured={session.github.configured}
              onRefresh={loadRuns}
              onOpenQa={(rid) => {
                setActiveRunId(rid);
                setQaJumpQuery('');
                setPendingDeepLinkCase('');
                setUrlCaseId('');
                setTab('qa');
              }}
              onOpenCoverage={(rid) => {
                setActiveRunId(rid);
                setTab('coverage');
              }}
              onOpenTraining={() => {
                setTrainingPage('routing');
                setTab('training');
              }}
              onRequestReviewer={handleLogout}
              onOpenAdminUnlock={handleLogout}
            />
          )}
          {tab === 'value' && (
            <section className="space-y-4 text-sm">
              <div
                className="surface-card px-5 py-4 flex flex-wrap items-center justify-between gap-3"
                style={{ borderLeftWidth: '3px', borderLeftColor: 'var(--accent)' }}
              >
                <div>
                  <h1 className="text-base font-bold m-0 tracking-tight">Agent 能力覆盖与因子组合</h1>
                  <p className="text-xs text-[var(--muted)] mt-1 mb-0">
                    按分级意图路由、分级意图理解、多轮会话交互和记忆能力查看 65 项任务的覆盖情况
                  </p>
                </div>
              </div>
              <RollingValuePanel
                refreshKey="standalone"
                runId={activeRunId}
                onJumpQaCase={(targetRunId, query) => {
                  if (targetRunId) setActiveRunId(targetRunId);
                  setQaJumpQuery(query);
                  setPendingDeepLinkCase(query);
                  setUrlCaseId('');
                  setTab('qa');
                }}
              />
            </section>
          )}
          {tab === 'paradigm' && <ParadigmStudioPage readOnly={!isAdmin} />}
        </main>
      </div>
    </div>
  );
}
export default App;
