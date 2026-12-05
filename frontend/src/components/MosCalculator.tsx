import { useMemo, useState } from 'react';

interface Props {
  mosConfig: Record<string, any>;
  businesses: Record<string, any>;
}

export function MosCalculator({ mosConfig, businesses }: Props) {
  const mapping: Record<string, string> = mosConfig?.mapping || {};
  const formulaGroups: Record<string, number[]> = mosConfig?.formula_groups || {};
  const bizKeys = Object.keys(mapping);

  const [biz, setBiz] = useState(bizKeys[0] || 'meeting');
  const [res, setRes] = useState(1080);
  const [br, setBr] = useState(4000);
  const [rtt, setRtt] = useState(50);
  const [loss, setLoss] = useState(0.001);
  const [stall, setStall] = useState(0.01);
  const [buf, setBuf] = useState(1000);

  const calc = useMemo(() => {
    const prof = mapping[biz];
    if (!prof) return null;
    const [w1, w2, g1, g2] = formulaGroups[prof] || [0.25, 0.05, 0.05, 0.25];
    const clip = (x: number) => Math.max(1.0, Math.min(5.0, x));
    const brS = 5.0 / (1.0 + Math.exp(-br / 928.984));
    const resS = 5.0 / (1.0 + Math.exp(-res / 410.0));
    const rttS = 4.0 * Math.exp(-0.0035 * rtt) + 1.0;
    const lossS = 4.0 * Math.exp(-180.94 * loss) + 1.0;
    const stallS = 5.0 - 4.0 * stall;
    const bufS = 4.0 * Math.exp(-0.0003 * buf) + 1.0;

    let q = prof === 'P5' ? 4.5 : brS;
    if (prof !== 'P5' && res > 0) q = clip(5.0 - 4.0 * (w1 * (5.0 - q) + w2 * (5.0 - resS)));
    const v = clip(5.0 - 4.0 * (g1 * (5.0 - lossS) + g2 * (5.0 - stallS)));
    const wts = mosConfig?.weights || { quality: 1 / 3, interaction: 1 / 3, view: 1 / 3 };
    const total = clip(wts.quality * q + wts.interaction * rttS + wts.view * v);
    const base = mosConfig?.baseline_by_package || { normal: 2.5, vip: 4.0, super_vip: 4.5 };
    return { prof, w1, w2, g1, g2, q, i: rttS, v, bufS, total, base };
  }, [biz, res, br, rtt, loss, stall, buf, mapping, formulaGroups, mosConfig]);

  return (
    <div className="surface-sub p-4">
      <div className="text-xs font-bold mb-3" style={{ color: 'var(--muted)' }}>
        实时 MOS 试算器（对齐 game_solving P1–P5）
      </div>
      <div className="grid grid-cols-2 gap-2.5 text-xs mb-3">
        <label className="flex flex-col gap-1">
          <span style={{ color: 'var(--muted)' }}>业务类型</span>
          <select className="inp-soft" value={biz} onChange={(e) => setBiz(e.target.value)}>
            {bizKeys.map((k) => (
              <option key={k} value={k}>
                {k} · {businesses?.[k]?.cn || k} ({mapping[k]})
              </option>
            ))}
          </select>
        </label>
        <label className="flex flex-col gap-1">
          <span style={{ color: 'var(--muted)' }}>分辨率 (P)</span>
          <input className="inp-soft" type="number" step={180} min={0} value={res} onChange={(e) => setRes(Number(e.target.value))} />
        </label>
        <label className="flex flex-col gap-1">
          <span style={{ color: 'var(--muted)' }}>码率 (kbps)</span>
          <input className="inp-soft" type="number" step={200} min={100} value={br} onChange={(e) => setBr(Number(e.target.value))} />
        </label>
        <label className="flex flex-col gap-1">
          <span style={{ color: 'var(--muted)' }}>时延 RTT (ms)</span>
          <input className="inp-soft" type="number" step={5} min={1} value={rtt} onChange={(e) => setRtt(Number(e.target.value))} />
        </label>
        <label className="flex flex-col gap-1">
          <span style={{ color: 'var(--muted)' }}>丢包率 (0-1)</span>
          <input className="inp-soft" type="number" step={0.001} min={0} max={1} value={loss} onChange={(e) => setLoss(Number(e.target.value))} />
        </label>
        <label className="flex flex-col gap-1">
          <span style={{ color: 'var(--muted)' }}>卡顿占比 (0-1)</span>
          <input className="inp-soft" type="number" step={0.01} min={0} max={1} value={stall} onChange={(e) => setStall(Number(e.target.value))} />
        </label>
        <label className="flex flex-col gap-1 col-span-2">
          <span style={{ color: 'var(--muted)' }}>起播缓冲 (ms · 仅参考)</span>
          <input className="inp-soft" type="number" step={100} min={0} value={buf} onChange={(e) => setBuf(Number(e.target.value))} />
        </label>
      </div>
      {calc && (
        <div className="surface-card p-3 text-xs">
          <div className="flex items-baseline gap-2.5 flex-wrap">
            <span className="text-2xl font-extrabold" style={{ color: 'var(--accent)' }}>
              {calc.total.toFixed(3)}
            </span>
            <code className="px-1.5 py-0.5 rounded" style={{ background: 'var(--code-bg)' }}>
              {calc.prof} (w1={calc.w1}, w2={calc.w2}, g1={calc.g1}, g2={calc.g2})
            </code>
          </div>
          <div className="my-2">
            质量分 Q=<strong>{calc.q.toFixed(3)}</strong> ｜ 交互分 I=<strong>{calc.i.toFixed(3)}</strong>（缓冲参考 {calc.bufS.toFixed(3)}） ｜ 观看分 V=<strong>{calc.v.toFixed(3)}</strong>
          </div>
          <div className="flex flex-wrap gap-1.5">
            {[
              ['标准档', calc.base.normal],
              ['黄金VIP', calc.base.vip],
              ['钻石SVIP', calc.base.super_vip],
            ].map(([lbl, b]) => (
              <span key={String(lbl)} className={`pill ${calc.total >= Number(b) ? 'pill-ok' : 'pill-err'}`}>
                {lbl}(≥{b}) {calc.total >= Number(b) ? '达标' : '不达标'}
              </span>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
