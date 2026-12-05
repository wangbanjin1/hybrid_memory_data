import { useCallback, useEffect, useState } from 'react';
import { BarChart3, BookOpen, Database, SunMoon, User, Wrench } from 'lucide-react';
import { api, RunListItem } from './api';
import { CoverageAndDimensionsPage } from './pages/CoverageAndDimensionsPage';
import { DatasetHubPage } from './pages/DatasetHubPage';
import { ParadigmStudioPage } from './pages/ParadigmStudioPage';
import { QaWorkbenchPage } from './pages/QaWorkbenchPage';

type NavTab = 'qa' | 'coverage' | 'hub' | 'paradigm';

const RELEASE_CN: Record<string, string> = {
  Draft: '草稿',
  Verified: '已核验',
  Released: '正式发布',
};

export function App() {
  const [tab, setTab] = useState<NavTab>('qa');
  const [theme, setTheme] = useState<'parchment' | 'github'>('github');
  const [reviewer, setReviewer] = useState(() => localStorage.getItem('evalbench_reviewer') || '');
  const [runs, setRuns] = useState<RunListItem[]>([]);
  const [activeRunId, setActiveRunId] = useState('');
  const [qaJumpQuery, setQaJumpQuery] = useState('');

  const loadRuns = useCallback(async () => {
    const res = await api.listRuns();
    setRuns(res.items);
    setActiveRunId((prev) => {
      if (prev && res.items.some((r) => r.run_id === prev)) return prev;
      const pref = res.items.find((r) => r.run_id === 'batch_01_minimal_6u') || res.items[0];
      return pref?.run_id || '';
    });
  }, []);

  useEffect(() => {
    void loadRuns();
  }, [loadRuns]);

  useEffect(() => {
    document.documentElement.setAttribute('data-theme', theme);
  }, [theme]);

  function updateReviewer(val: string) {
    setReviewer(val);
    localStorage.setItem('evalbench_reviewer', val);
  }

  return (
    <div className="min-h-screen flex flex-col">
      <header
        className="sticky top-0 z-30 border-b px-5 py-2.5 flex flex-wrap items-center justify-between gap-3"
        style={{ background: 'var(--card)', borderColor: 'var(--border)' }}
      >
        <div className="flex items-center gap-3 flex-wrap">
          <div className="font-extrabold text-base tracking-tight" style={{ color: 'var(--accent)' }}>
            混合记忆与意图评测工作台
          </div>
          <select
            className="inp-soft font-mono text-xs"
            value={activeRunId}
            onChange={(e) => setActiveRunId(e.target.value)}
            title="切换当前查看的数据批次"
          >
            {runs.map((r) => (
              <option key={r.run_id} value={r.run_id}>
                {r.run_id}（{r.total_users}人/{r.total_sessions}题 · {RELEASE_CN[r.release_status] || r.release_status}）
              </option>
            ))}
          </select>
        </div>

        <div className="flex items-center gap-2 flex-wrap">
          <div className="flex items-center gap-1.5 text-xs">
            <User size={13} style={{ color: 'var(--muted)' }} />
            <input
              className="inp-soft w-28 py-1 text-xs"
              placeholder="审阅人姓名..."
              value={reviewer}
              onChange={(e) => updateReviewer(e.target.value)}
            />
          </div>
          <button
            className="btn-soft py-1 text-xs"
            onClick={() => setTheme((t) => (t === 'parchment' ? 'github' : 'parchment'))}
          >
            <SunMoon size={13} /> {theme === 'parchment' ? '切换简洁主题' : '切换暖阳米纸'}
          </button>
        </div>
      </header>

      <nav
        className="sticky top-[49px] z-20 border-b px-5 py-2 flex items-center gap-2 overflow-x-auto"
        style={{ background: 'var(--sub)', borderColor: 'var(--border)' }}
      >
        {(
          [
            ['qa', '质检与在线编辑', Wrench],
            ['coverage', '当前批次覆盖与维度维护', BarChart3],
            ['hub', `数据批次管理与生成 (${runs.length})`, Database],
            ['paradigm', '范式与业务规则', BookOpen],
          ] as const
        ).map(([id, label, Icon]) => (
          <button
            key={id}
            className={tab === id ? 'btn-accent' : 'btn-soft'}
            onClick={() => setTab(id)}
          >
            <Icon size={14} /> {label}
          </button>
        ))}
      </nav>

      <main className="flex-1 w-full max-w-[1780px] mx-auto px-5 py-5">
        {tab === 'qa' && (
          <QaWorkbenchPage
            runId={activeRunId}
            reviewer={reviewer}
            initialQuery={qaJumpQuery}
            onDataMutated={loadRuns}
          />
        )}
        {tab === 'coverage' && (
          <CoverageAndDimensionsPage
            runId={activeRunId}
            onJumpQaQuery={(query) => {
              setQaJumpQuery(query);
              setTab('qa');
            }}
          />
        )}
        {tab === 'hub' && (
          <DatasetHubPage
            runs={runs}
            reviewer={reviewer}
            onRefresh={loadRuns}
            onOpenQa={(rid) => {
              setActiveRunId(rid);
              setQaJumpQuery('');
              setTab('qa');
            }}
            onOpenCoverage={(rid) => {
              setActiveRunId(rid);
              setTab('coverage');
            }}
          />
        )}
        {tab === 'paradigm' && <ParadigmStudioPage />}
      </main>
    </div>
  );
}
export default App;
