export function profileLabel(value: string) {
  const labels: Record<string, string> = {
    '应用命中': '使用过该应用', '仅类别命中': '只使用过同类应用',
    '时段命中': '时段相符', '时段命中，周规律另设': '时段相符，每周规律需补充',
    '众数一致': '与常用画质一致', '中位数在范围内': '历史时延中位数符合要求',
    '历史未支持': '历史记录不支持该要求',
  };
  return labels[value] ?? value;
}

export interface MatchTrace {
  原表序号: number | null;
  扫描: number;
  主业务召回: number;
  全部应用命中: number;
  同时覆盖时段: number;
  部分覆盖时段: number;
  时延符合数: number | null;
  时延上限: number | null;
  原始应用: string[];
  子线证据: Array<{
    子线: string;
    应用: string;
    路径: string[];
    六维对照: Array<{维度:string; 需求:string; 观测:string; 判断:string}>;
  }>;
}

export interface ProfileBase {
  archetype?: string;
  package_cn?: string;
  match_mode?: string;
  dominant_apps?: string[];
  six_dim_demand?: Record<string, string[] | number[] | boolean | string | null>;
  six_dim_support?: Record<string, number | string>;
}

export function ProfileEvidence({trace, base, selected, select}: {
  trace?: MatchTrace | null;
  base: ProfileBase;
  selected: string;
  select: (line: string) => void;
}) {
  const lines = trace?.子线证据.filter(l => !selected || selected === l.子线) || [];
  return <div className="min-w-0 space-y-3 text-xs">
    <section className="surface-card p-3 space-y-2">
      <strong>当前因子组合对应的画像维度</strong>
      {trace ? <>
        <div className="flex gap-1.5 flex-wrap">
          {[{子线:'', 应用:'全部故事线'}, ...trace.子线证据].map(l =>
            <button type="button" key={l.子线} aria-pressed={selected === l.子线}
              className={selected === l.子线 ? 'btn-accent' : 'btn-soft'}
              onClick={() => select(l.子线)}>{l.子线} {l.应用}</button>)}
        </div>
        {lines.map(l => <div key={l.子线} className="space-y-1">
          <div className="font-semibold pt-1">{l.子线} · {l.应用}</div>
          <table className="w-full text-left text-[11px]" style={{tableLayout:'fixed'}}>
            <thead><tr>{['画像维度','样本要求','原始记录','匹配情况'].map(h =>
              <th className="py-1.5 px-1" key={h}>{h}</th>)}</tr></thead>
            <tbody>{l.六维对照.filter(r => r.判断 !== '未限定').map(r => <tr key={r.维度} className="border-t" style={{borderColor:'var(--border)'}}>
              {[r.维度,r.需求,r.观测,r.判断].map((v,i) =>
                <td className="py-1.5 px-1" key={i} style={{whiteSpace:'normal',overflowWrap:'anywhere',
                  color:i!==3 ? undefined : r.判断==='未限定' ? 'var(--muted)' :
                    /未|补充|仅/.test(r.判断) ? 'var(--warn-fg)' : 'var(--ok-fg)'}}>{i === 3 ? profileLabel(v) : v}</td>)}
            </tr>)}</tbody>
          </table>
        </div>)}
        <p style={{color:'var(--muted)'}}>原始记录反映用户整体情况。样本中的具体时间和保障参数由因子组合指定。</p>
      </> : <>
        <p>这个批次只保留了整体需求，没有分别记录主线和支线的匹配情况。</p>
        {Object.entries(base.six_dim_demand || {}).map(([dim,val]) =>
          <div key={dim}>{dim} · {Array.isArray(val) ? val.join('、') || '不限' : val===true ? '需要移动' : val || '不限'}</div>)}
      </>}
    </section>
  </div>;
}
