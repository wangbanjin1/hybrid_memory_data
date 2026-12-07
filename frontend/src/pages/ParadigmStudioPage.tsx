import { useCallback, useEffect, useState } from 'react';
import katex from 'katex';
import { Edit3, History, Plus, Save, X } from 'lucide-react';
import { api } from '../api';
import { ConfigCatalogManagers } from '../components/ConfigCatalogManagers';
import { MosCalculator } from '../components/MosCalculator';

function TexBlock({ tex }: { tex: string }) {
  const html = katex.renderToString(tex, { displayMode: true, throwOnError: false });
  return <div className="overflow-x-auto py-0.5" dangerouslySetInnerHTML={{ __html: html }} />;
}

const KQI_CN: Record<string, string> = {
  resolution: '分辨率',
  rtt_ms: '时延',
  jitter_ms: '抖动',
  buffer_ms: '起播缓冲',
  bitrate_kbps: '码率/速率',
  loss_ratio: '丢包率',
  stall_ratio: '卡顿率',
};

const EXEC_MODE_CN: Record<string, string> = {
  single: '单任务执行',
  parallel: '同时间并发',
  independent: '跨时段独立',
  sequential: '顺序串联',
  conditional: '条件分支',
};

const BIZ_CN: Record<string, string> = {
  voip: '语音通话',
  cloudgame: '云游戏',
  openlive: '直播推流',
  video: '视频点播',
  short_video: '短视频',
  meeting: '视频会议',
  game: '手游竞技',
  download: '大文件下载',
};

export function ParadigmStudioPage({ readOnly = false }: { readOnly?: boolean } = {}) {
  const [paradigms, setParadigms] = useState<Array<Record<string, any>>>([]);
  const [selectedPid, setSelectedPid] = useState('network_assurance');
  const [detail, setDetail] = useState<Record<string, any> | null>(null);

  const [editParadigmModal, setEditParadigmModal] = useState<Record<string, any> | null>(null);
  const [newParadigmModal, setNewParadigmModal] = useState<Record<string, any> | null>(null);
  const [scenarioModal, setScenarioModal] = useState<Record<string, any> | null>(null);
  const [saving, setSaving] = useState(false);
  const [err, setErr] = useState('');

  const loadAll = useCallback(async (pid?: string) => {
    const res = await api.listParadigms();
    setParadigms(res.items);
    const target = pid || selectedPid || res.items[0]?.paradigm_id || 'network_assurance';
    setSelectedPid(target);
    const det = await api.getParadigm(target);
    setDetail(det);
  }, [selectedPid]);

  useEffect(() => {
    void loadAll();
  }, []);

  async function selectParadigm(pid: string) {
    setSelectedPid(pid);
    const det = await api.getParadigm(pid);
    setDetail(det);
  }

  async function saveParadigmUpgrade() {
    if (!editParadigmModal || !detail) return;
    setSaving(true);
    setErr('');
    try {
      const stages = (editParadigmModal.five_stage_contract || []).map((s: any, idx: number) => ({
        step: idx + 1,
        title: s.title,
        artifact: s.artifact,
        description: s.description,
      }));
      const checklist = String(editParadigmModal.checklist_text || '')
        .split('\n')
        .map((x) => x.trim())
        .filter(Boolean);
      const updated = await api.updateParadigm(detail.paradigm_id, {
        name: editParadigmModal.name,
        version: editParadigmModal.version,
        status: editParadigmModal.status,
        owner: editParadigmModal.owner,
        summary: editParadigmModal.summary,
        five_stage_contract: stages,
        onboarding_checklist: checklist,
        upgrade_note: editParadigmModal.upgrade_note || '迭代升级范式定义',
      });
      setDetail(updated);
      setEditParadigmModal(null);
      const res = await api.listParadigms();
      setParadigms(res.items);
    } catch (e: any) {
      setErr(e.message || '升级范式失败');
    } finally {
      setSaving(false);
    }
  }

  async function createNewParadigm() {
    if (!newParadigmModal) return;
    setSaving(true);
    setErr('');
    try {
      const created = await api.createParadigm(newParadigmModal);
      setNewParadigmModal(null);
      await loadAll(created.paradigm_id);
    } catch (e: any) {
      setErr(e.message || '创建范式失败');
    } finally {
      setSaving(false);
    }
  }

  async function saveScenario() {
    if (!scenarioModal) return;
    setSaving(true);
    setErr('');
    try {
      await api.upsertScenario({
        domain_id: scenarioModal.domain_id,
        cn: scenarioModal.cn,
        status: scenarioModal.status,
        capability_id: scenarioModal.capability_id,
        capability_cn: scenarioModal.capability_cn,
        supported_modes: scenarioModal.supported_modes,
      });
      setScenarioModal(null);
      await loadAll(selectedPid);
    } catch (e: any) {
      setErr(e.message || '保存场景注册失败');
    } finally {
      setSaving(false);
    }
  }

  if (!detail) {
    return <div className="surface-card p-6 text-sm">正在加载范式与业务计算规则...</div>;
  }

  const businesses = detail.business_rules?.businesses || {};
  const packages = detail.business_rules?.packages || {};
  const mos = detail.business_rules?.mos || {};
  const capDomains = detail.capability_registry?.domains || {};

  return (
    <div className="space-y-4">
      {/* 1. 可迭代升级的范式管理区 */}
      <div className="surface-card p-5">
        <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
          <div className="flex items-center gap-2 flex-wrap">
            <h2 className="text-base font-bold m-0 pl-2.5 border-l-4" style={{ borderColor: 'var(--accent)' }}>
              {detail.name}
            </h2>
            <span className="pill pill-ok">版本 v{detail.version}</span>
            <select
              className="inp-soft text-xs py-1"
              value={selectedPid}
              onChange={(e) => selectParadigm(e.target.value)}
            >
              {paradigms.map((p) => (
                <option key={p.paradigm_id} value={p.paradigm_id}>
                  切换范式：{p.name} (v{p.version})
                </option>
              ))}
            </select>
          </div>
          {!readOnly && (
            <div className="flex items-center gap-2">
              <button
                className="btn-soft text-xs"
                onClick={() => {
                  setErr('');
                  setEditParadigmModal({
                    ...detail,
                    checklist_text: (detail.onboarding_checklist || []).join('\n'),
                    upgrade_note: '',
                  });
                }}
              >
                <Edit3 size={13} /> 编辑 / 升级范式版本
              </button>
              <button
                className="btn-accent text-xs"
                onClick={() => {
                  setErr('');
                  setNewParadigmModal({
                    paradigm_id: '',
                    name: '',
                    version: '1.0',
                    owner: '',
                    summary: '',
                    clone_from: detail.paradigm_id,
                  });
                }}
              >
                <Plus size={13} /> 新建场景范式
              </button>
            </div>
          )}
        </div>

        <p className="text-xs m-0 mb-4" style={{ color: 'var(--muted)' }}>
          维护方：{detail.owner || '未填写'} ｜ {detail.summary}
        </p>

        <div className="grid grid-cols-1 md:grid-cols-5 gap-2.5 mb-4">
          {(detail.five_stage_contract || []).map((st: any) => (
            <div key={st.step} className="surface-sub p-3 text-xs">
              <span className="pill pill-blue mb-1.5">阶段 {st.step}</span>
              <div className="font-bold mb-1">{st.title}</div>
              <div className="mb-1.5" style={{ color: 'var(--muted)' }}>{st.description}</div>
              <code className="text-[11px]">{st.artifact}</code>
            </div>
          ))}
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-2 gap-3 text-xs">
          <details className="surface-sub p-3">
            <summary className="cursor-pointer font-bold" style={{ color: 'var(--accent)' }}>
              新场景同事接入检查清单（共 {(detail.onboarding_checklist || []).length} 步）
            </summary>
            <ol className="mt-2 mb-0 pl-5 space-y-1">
              {(detail.onboarding_checklist || []).map((item: string, idx: number) => (
                <li key={idx}>{item}</li>
              ))}
            </ol>
          </details>
          <details className="surface-sub p-3">
            <summary className="cursor-pointer font-bold flex items-center gap-1" style={{ color: 'var(--muted)' }}>
              <History size={13} /> 范式迭代升级记录（{(detail.version_history || []).length} 条）
            </summary>
            <div className="mt-2 space-y-1">
              {(detail.version_history || []).length === 0 ? (
                <div style={{ color: 'var(--muted)' }}>暂无历史升级记录，点击上方「编辑 / 升级范式版本」可迭代维护。</div>
              ) : (
                detail.version_history.map((h: any, idx: number) => (
                  <div key={idx}>
                    <code>v{h.from_version} → v{h.to_version}</code> · {h.note}（{h.updated_at}）
                  </div>
                ))
              )}
            </div>
          </details>
        </div>
      </div>

      {/* 2. 保障大类的业务计算规则 */}
      <div className="surface-card p-5">
        <h3 className="text-sm font-bold m-0 mb-3 pl-2.5 border-l-4" style={{ borderColor: 'var(--accent)' }}>
          保障大类的业务计算规则与在线试算器
        </h3>
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <div className="space-y-3">
            <div className="surface-sub p-3.5 space-y-1 text-xs">
              <div className="font-bold mb-1" style={{ color: 'var(--muted)' }}>6 项单因子打分函数与综合体验分公式（结果截断至 [1.0, 5.0]）</div>
              <TexBlock tex={String.raw`\begin{aligned}
S_{\text{br}} &= \frac{5}{1 + e^{-\text{bitrate\_kbps} / 928.984}}, \quad
S_{\text{res}} = \frac{5}{1 + e^{-\text{resolution} / 410.0}} \\[4pt]
S_{\text{rtt}} &= 4\,e^{-0.0035 \cdot \text{rtt\_ms}} + 1, \quad
S_{\text{loss}} = 4\,e^{-180.94 \cdot \text{loss\_ratio}} + 1 \\[4pt]
S_{\text{stall}} &= 5 - 4 \cdot \text{stall\_ratio}, \quad
S_{\text{buf}} = 4\,e^{-0.0003 \cdot \text{buffer\_ms}} + 1
\end{aligned}`} />
              <div className="border-t pt-2 mt-2" style={{ borderColor: 'var(--border)' }}>
                <TexBlock tex={String.raw`\begin{aligned}
Q &= \begin{cases} 4.5, & \text{手游类 } (P_5) \\ \operatorname{clip}\!\left(5 - 4\bigl[w_1(5 - S_{\text{br}}) + w_2(5 - S_{\text{res}})\bigr]\right), & \text{其他分组} \end{cases} \\[4pt]
I &= S_{\text{rtt}}, \qquad
V = \operatorname{clip}\!\left(5 - 4\bigl[g_1(5 - S_{\text{loss}}) + g_2(5 - S_{\text{stall}})\bigr]\right) \\[4pt]
\text{MOS} &= \operatorname{clip}\!\left(\frac{Q + I + V}{3},\; 1.0,\; 5.0\right)
\end{aligned}`} />
              </div>
            </div>
            <table className="data-table">
              <thead>
                <tr><th>计算分组</th><th>质量权重 (w1, w2)</th><th>观看权重 (g1, g2)</th><th>对应保障业务</th></tr>
              </thead>
              <tbody>
                {Object.entries(mos.formula_groups || {}).map(([grp, coeff]: [string, any]) => {
                  const mapped = Object.entries(mos.mapping || {})
                    .filter(([, p]) => p === grp)
                    .map(([b]) => BIZ_CN[b] || b)
                    .join('、');
                  return (
                    <tr key={grp}>
                      <td><code>{grp}</code></td>
                      <td><code>{coeff[0]}, {coeff[1]}</code></td>
                      <td><code>{coeff[2]}, {coeff[3]}</code></td>
                      <td>{mapped}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <MosCalculator mosConfig={mos} businesses={businesses} />
        </div>
      </div>

      {/* 3. 业务大类物理规则目录 */}
      <div className="surface-card p-5">
        <h3 className="text-sm font-bold m-0 mb-3 pl-2.5 border-l-4" style={{ borderColor: 'var(--accent)' }}>
          保障业务大类参数目录（套餐上限折叠为次要参考）
        </h3>
        <div className="overflow-x-auto">
          <table className="data-table">
            <thead>
              <tr><th>业务名称</th><th>必选考核参数</th><th>可选扩展参数</th><th>支持分辨率</th><th>时延区间（优/中/上限）</th><th>码率上限</th></tr>
            </thead>
            <tbody>
              {Object.entries(businesses).map(([bid, b]: [string, any]) => (
                <tr key={bid}>
                  <td><strong>{b.cn || BIZ_CN[bid] || bid}</strong></td>
                  <td><strong>{(b.required_kqi || []).map((k: string) => KQI_CN[k] || k).join('、') || '-'}</strong></td>
                  <td>{(b.optional_kqi || []).map((k: string) => KQI_CN[k] || k).join('、') || '-'}</td>
                  <td>{(b.resolutions || []).map((r: number) => `${r}P`).join(' / ') || '不适用'}</td>
                  <td>{b.latency_ms_bounds?.length === 4 ? `优≤${b.latency_ms_bounds[1]} / 中≤${b.latency_ms_bounds[2]} / 上限${b.latency_ms_bounds[3]}ms` : '-'}</td>
                  <td>{b.bitrate_max_kbps ? `${b.bitrate_max_kbps} kbps` : '-'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <details className="surface-sub p-3 mt-3 text-xs">
          <summary className="cursor-pointer font-bold" style={{ color: 'var(--muted)' }}>
            展开次要参考：套餐档位与基线要求（{Object.keys(packages).length} 档）
          </summary>
          <table className="data-table mt-2">
            <thead>
              <tr><th>套餐名称</th><th>体验分基线</th><th>低时延加速</th><th>各业务最高分辨率</th></tr>
            </thead>
            <tbody>
              {Object.entries(packages).map(([pid, p]: [string, any]) => (
                <tr key={pid}>
                  <td><strong>{p.cn}</strong></td>
                  <td>≥ {p.mos_baseline ?? mos.baseline_by_package?.[pid]}</td>
                  <td>{p.allow_low_latency_boost ? '支持' : '不支持'}</td>
                  <td>
                    {Object.entries(p.max_resolution_by_business || {})
                      .map(([bk, rv]) => `${BIZ_CN[bk] || bk}:${rv}P`)
                      .join('；')}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </details>
      </div>

      {/* 4. 红/黄/绿质检规则配置 + 可扩展用户画像/标签/个性化表达配置库 */}
      <ConfigCatalogManagers readOnly={readOnly} />

      {/* 5. 其他场景注册情况（全中文 + 可增改） */}
      <div className="surface-card p-5">
        <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
          <div>
            <h3 className="text-sm font-bold m-0 pl-2.5 border-l-4" style={{ borderColor: 'var(--accent)' }}>
              其他场景与能力注册情况
            </h3>
            <div className="text-xs mt-0.5" style={{ color: 'var(--muted)' }}>
              记录当前已启用的保障场景与后续规划接入的其他电信场景（通感、边缘算力、物联切片等），支持在线新增或切换启用状态。
            </div>
          </div>
          {!readOnly && (
            <button
              className="btn-accent text-xs"
              onClick={() => {
                setErr('');
                setScenarioModal({
                  domain_id: '',
                  cn: '',
                  status: 'reserved',
                  capability_id: '',
                  capability_cn: '',
                  supported_modes: ['single', 'parallel'],
                });
              }}
            >
              <Plus size={13} /> 注册新场景
            </button>
          )}
        </div>
        <table className="data-table">
          <thead>
            <tr><th>场景名称</th><th>接入状态</th><th>已注册能力与编排方式</th>{!readOnly && <th>操作</th>}</tr>
          </thead>
          <tbody>
            {Object.entries(capDomains).map(([domId, dom]: [string, any]) => {
              const firstCap = Object.entries(dom.capabilities || {})[0] as [string, any] | undefined;
              return (
                <tr key={domId}>
                  <td>
                    <strong>{dom.cn}</strong>
                  </td>
                  <td>
                    <span className={`pill ${dom.status === 'active' ? 'pill-ok' : 'pill-gray'}`}>
                      {dom.status === 'active' ? '当前已启用' : '预埋待接入'}
                    </span>
                  </td>
                  <td className="text-xs space-y-1">
                    {Object.entries(dom.capabilities || {}).map(([cid, c]: [string, any]) => (
                      <div key={cid}>
                        <strong>{c.cn}</strong>
                        <span className="ml-2" style={{ color: 'var(--muted)' }}>
                          支持方式：{(c.supported_modes || []).map((m: string) => EXEC_MODE_CN[m] || m).join(' / ')}
                        </span>
                      </div>
                    ))}
                  </td>
                  {!readOnly && (
                    <td>
                      <button
                        className="btn-soft py-1 px-2 text-xs"
                        onClick={() => {
                          setErr('');
                          setScenarioModal({
                            domain_id: domId,
                            cn: dom.cn,
                            status: dom.status,
                            capability_id: firstCap ? firstCap[0] : `${domId}.main`,
                            capability_cn: firstCap ? firstCap[1].cn : '',
                            supported_modes: firstCap ? firstCap[1].supported_modes || ['single'] : ['single'],
                          });
                        }}
                      >
                        <Edit3 size={12} /> 编辑
                      </button>
                    </td>
                  )}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      {/* 升级/编辑范式弹窗 */}
      {editParadigmModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/45 p-4">
          <div className="surface-card w-full max-w-3xl max-h-[88vh] flex flex-col overflow-hidden shadow-2xl">
            <div className="flex items-center justify-between px-5 py-3 border-b" style={{ borderColor: 'var(--border)', background: 'var(--sub)' }}>
              <strong>编辑与迭代升级范式：{editParadigmModal.paradigm_id}</strong>
              <button className="btn-soft" onClick={() => setEditParadigmModal(null)}><X size={14} /></button>
            </div>
            <div className="p-5 overflow-y-auto space-y-3 text-xs">
              {err && <div className="p-2 rounded" style={{ background: 'var(--err-bg)', color: 'var(--err-fg)' }}>{err}</div>}
              <div className="grid grid-cols-2 gap-3">
                <label className="flex flex-col gap-1">
                  <span>范式名称</span>
                  <input className="inp-soft" value={editParadigmModal.name} onChange={(e) => setEditParadigmModal((p: any) => ({ ...p, name: e.target.value }))} />
                </label>
                <label className="flex flex-col gap-1">
                  <span>新版本号（如 4.2）</span>
                  <input className="inp-soft" value={editParadigmModal.version} onChange={(e) => setEditParadigmModal((p: any) => ({ ...p, version: e.target.value }))} />
                </label>
                <label className="flex flex-col gap-1">
                  <span>维护团队/负责人</span>
                  <input className="inp-soft" value={editParadigmModal.owner} onChange={(e) => setEditParadigmModal((p: any) => ({ ...p, owner: e.target.value }))} />
                </label>
                <label className="flex flex-col gap-1">
                  <span>本次升级说明</span>
                  <input className="inp-soft" placeholder="说明本次范式变更点..." value={editParadigmModal.upgrade_note} onChange={(e) => setEditParadigmModal((p: any) => ({ ...p, upgrade_note: e.target.value }))} />
                </label>
                <label className="flex flex-col gap-1 col-span-2">
                  <span>范式简介</span>
                  <textarea className="inp-soft min-h-[60px]" value={editParadigmModal.summary} onChange={(e) => setEditParadigmModal((p: any) => ({ ...p, summary: e.target.value }))} />
                </label>
              </div>
              <div className="space-y-2">
                <strong>五段式流程定义</strong>
                {(editParadigmModal.five_stage_contract || []).map((st: any, idx: number) => (
                  <div key={idx} className="surface-sub p-2.5 grid grid-cols-2 gap-2">
                    <input
                      className="inp-soft"
                      value={st.title}
                      onChange={(e) =>
                        setEditParadigmModal((p: any) => ({
                          ...p,
                          five_stage_contract: p.five_stage_contract.map((x: any, i: number) => (i === idx ? { ...x, title: e.target.value } : x)),
                        }))
                      }
                    />
                    <input
                      className="inp-soft font-mono"
                      value={st.artifact}
                      onChange={(e) =>
                        setEditParadigmModal((p: any) => ({
                          ...p,
                          five_stage_contract: p.five_stage_contract.map((x: any, i: number) => (i === idx ? { ...x, artifact: e.target.value } : x)),
                        }))
                      }
                    />
                    <textarea
                      className="inp-soft col-span-2 min-h-[46px]"
                      value={st.description}
                      onChange={(e) =>
                        setEditParadigmModal((p: any) => ({
                          ...p,
                          five_stage_contract: p.five_stage_contract.map((x: any, i: number) => (i === idx ? { ...x, description: e.target.value } : x)),
                        }))
                      }
                    />
                  </div>
                ))}
              </div>
              <label className="flex flex-col gap-1">
                <span>同事接入检查清单（每行一条）</span>
                <textarea className="inp-soft min-h-[84px]" value={editParadigmModal.checklist_text} onChange={(e) => setEditParadigmModal((p: any) => ({ ...p, checklist_text: e.target.value }))} />
              </label>
            </div>
            <div className="flex justify-end gap-2 px-5 py-3 border-t" style={{ borderColor: 'var(--border)', background: 'var(--sub)' }}>
              <button className="btn-soft" onClick={() => setEditParadigmModal(null)}>取消</button>
              <button className="btn-accent" disabled={saving} onClick={saveParadigmUpgrade}><Save size={14} /> 保存并记录版本升级</button>
            </div>
          </div>
        </div>
      )}

      {/* 新建场景范式弹窗 */}
      {newParadigmModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/45 p-4">
          <div className="surface-card w-full max-w-lg p-5 space-y-3 shadow-2xl text-xs">
            <div className="flex items-center justify-between">
              <strong>新建场景范式（从当前范式克隆五段式结构）</strong>
              <button className="btn-soft" onClick={() => setNewParadigmModal(null)}><X size={14} /></button>
            </div>
            {err && <div className="p-2 rounded" style={{ background: 'var(--err-bg)', color: 'var(--err-fg)' }}>{err}</div>}
            <label className="flex flex-col gap-1">
              <span>范式目录标识（英文短名，如 network_sensing）</span>
              <input className="inp-soft font-mono" value={newParadigmModal.paradigm_id} onChange={(e) => setNewParadigmModal((p: any) => ({ ...p, paradigm_id: e.target.value }))} />
            </label>
            <label className="flex flex-col gap-1">
              <span>中文名称</span>
              <input className="inp-soft" placeholder="如：无线通感与小区感知评测范式" value={newParadigmModal.name} onChange={(e) => setNewParadigmModal((p: any) => ({ ...p, name: e.target.value }))} />
            </label>
            <div className="grid grid-cols-2 gap-2">
              <label className="flex flex-col gap-1">
                <span>初始版本</span>
                <input className="inp-soft" value={newParadigmModal.version} onChange={(e) => setNewParadigmModal((p: any) => ({ ...p, version: e.target.value }))} />
              </label>
              <label className="flex flex-col gap-1">
                <span>维护负责人</span>
                <input className="inp-soft" value={newParadigmModal.owner} onChange={(e) => setNewParadigmModal((p: any) => ({ ...p, owner: e.target.value }))} />
              </label>
            </div>
            <label className="flex flex-col gap-1">
              <span>范式简介</span>
              <textarea className="inp-soft min-h-[64px]" value={newParadigmModal.summary} onChange={(e) => setNewParadigmModal((p: any) => ({ ...p, summary: e.target.value }))} />
            </label>
            <div className="flex justify-end gap-2">
              <button className="btn-soft" onClick={() => setNewParadigmModal(null)}>取消</button>
              <button className="btn-accent" disabled={saving} onClick={createNewParadigm}><Plus size={14} /> 创建范式</button>
            </div>
          </div>
        </div>
      )}

      {/* 注册/编辑场景弹窗 */}
      {scenarioModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/45 p-4">
          <div className="surface-card w-full max-w-lg p-5 space-y-3 shadow-2xl text-xs">
            <div className="flex items-center justify-between">
              <strong>注册 / 编辑场景与能力</strong>
              <button className="btn-soft" onClick={() => setScenarioModal(null)}><X size={14} /></button>
            </div>
            {err && <div className="p-2 rounded" style={{ background: 'var(--err-bg)', color: 'var(--err-fg)' }}>{err}</div>}
            <div className="grid grid-cols-2 gap-3">
              <label className="flex flex-col gap-1">
                <span>场景标识（英文短名）</span>
                <input className="inp-soft font-mono" value={scenarioModal.domain_id} onChange={(e) => setScenarioModal((p: any) => ({ ...p, domain_id: e.target.value }))} />
              </label>
              <label className="flex flex-col gap-1">
                <span>接入状态</span>
                <select className="inp-soft" value={scenarioModal.status} onChange={(e) => setScenarioModal((p: any) => ({ ...p, status: e.target.value }))}>
                  <option value="active">当前已启用</option>
                  <option value="reserved">预埋待接入</option>
                </select>
              </label>
              <label className="flex flex-col gap-1 col-span-2">
                <span>场景中文名称</span>
                <input className="inp-soft" placeholder="如：低空无人机通信切片" value={scenarioModal.cn} onChange={(e) => setScenarioModal((p: any) => ({ ...p, cn: e.target.value }))} />
              </label>
              <label className="flex flex-col gap-1 col-span-2">
                <span>核心能力标识（如 low_altitude.slice_setup）</span>
                <input className="inp-soft font-mono" value={scenarioModal.capability_id} onChange={(e) => setScenarioModal((p: any) => ({ ...p, capability_id: e.target.value }))} />
              </label>
              <label className="flex flex-col gap-1 col-span-2">
                <span>能力中文说明</span>
                <input className="inp-soft" value={scenarioModal.capability_cn} onChange={(e) => setScenarioModal((p: any) => ({ ...p, capability_cn: e.target.value }))} />
              </label>
            </div>
            <div>
              <div className="mb-1.5 font-semibold">支持编排方式：</div>
              <div className="flex flex-wrap gap-2">
                {Object.entries(EXEC_MODE_CN).map(([mk, mlbl]) => {
                  const checked = (scenarioModal.supported_modes || []).includes(mk);
                  return (
                    <label key={mk} className="flex items-center gap-1 cursor-pointer">
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={(e) =>
                          setScenarioModal((p: any) => ({
                            ...p,
                            supported_modes: e.target.checked
                              ? [...(p.supported_modes || []), mk]
                              : (p.supported_modes || []).filter((x: string) => x !== mk),
                          }))
                        }
                      />
                      {mlbl}
                    </label>
                  );
                })}
              </div>
            </div>
            <div className="flex justify-end gap-2">
              <button className="btn-soft" onClick={() => setScenarioModal(null)}>取消</button>
              <button className="btn-accent" disabled={saving} onClick={saveScenario}><Save size={14} /> 保存场景注册</button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
