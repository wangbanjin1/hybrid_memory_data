"""Static CSS and JavaScript assets for the interactive HTML QA workbench."""

from __future__ import annotations

WORKBENCH_CSS = """
  :root[data-theme="parchment"] {
    --bg: #FBF7F0; --card: #FFFFFF; --sub: #F5EFE4; --code-bg: #F2ECE1;
    --border: #E5DCCB; --text: #2B2620; --muted: #6B6257;
    --accent: #9A4D1F; --accent-soft: #F7E8DC;
    --ok-bg: #EAF6EE; --ok-fg: #1F6B3A; --ok-bd: #BFE2CB;
    --warn-bg: #FFF5E5; --warn-fg: #9A5500; --warn-bd: #F3D19E;
    --blue-bg: #EAF2FC; --blue-fg: #1C4F8C; --blue-bd: #BFD7F5;
    --gray-bg: #F0EFEA; --gray-fg: #4D4942; --gray-bd: #D9D5CC;
  }
  :root[data-theme="github"] {
    --bg: #F6F8FA; --card: #FFFFFF; --sub: #F6F8FA; --code-bg: #F6F8FA;
    --border: #D0D7DE; --text: #1F2328; --muted: #59636E;
    --accent: #0969DA; --accent-soft: #DDF4FF;
    --ok-bg: #DAFBE1; --ok-fg: #1A7F37; --ok-bd: #ACEEBB;
    --warn-bg: #FFF8C5; --warn-fg: #9A6700; --warn-bd: #FAE17D;
    --blue-bg: #DDF4FF; --blue-fg: #0969DA; --blue-bd: #B6E3FF;
    --gray-bg: #EFF1F3; --gray-fg: #57606A; --gray-bd: #D0D7DE;
  }
  * { box-sizing: border-box; }
  body { margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif; background: var(--bg); color: var(--text); line-height: 1.55; font-size: 14px; }
  .topbar { position: sticky; top: 0; z-index: 30; background: var(--card); border-bottom: 1px solid var(--border); padding: 10px 20px; display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 10px; }
  .brand { font-weight: 700; font-size: 16px; color: var(--text); }
  .top-actions { display: flex; gap: 8px; align-items: center; }
  .btn { border: 1px solid var(--border); background: var(--sub); color: var(--text); padding: 5px 11px; border-radius: 6px; cursor: pointer; font-size: 12px; font-weight: 600; }
  .btn:hover { border-color: var(--accent); color: var(--accent); }
  .btn-primary { background: var(--accent); color: #fff; border-color: var(--accent); }
  .btn-primary:hover { color: #fff; opacity: 0.92; }
  .step-bar { position: sticky; top: 49px; z-index: 25; background: var(--sub); border-bottom: 1px solid var(--border); padding: 8px 20px; display: flex; gap: 6px; overflow-x: auto; }
  .tab-btn { border: 1px solid var(--border); background: var(--card); color: var(--text); padding: 6px 12px; border-radius: 7px; cursor: pointer; font-size: 13px; font-weight: 600; white-space: nowrap; }
  .tab-btn.active { background: var(--accent); color: #fff; border-color: var(--accent); }
  .tab-btn.active .tab-cnt { color: rgba(255,255,255,0.9); }
  .tab-cnt { font-weight: 400; font-size: 11px; color: var(--muted); margin-left: 4px; }
  main { max-width: 1480px; margin: 16px auto 60px; padding: 0 20px; }
  .tab-panel { display: none; }
  .tab-panel.active { display: block; }
  .kpi-row { display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 12px; margin-bottom: 16px; }
  .kpi { background: var(--card); border: 1px solid var(--border); border-radius: 10px; padding: 12px 14px; }
  .kpi .k-lbl { font-size: 12px; color: var(--muted); }
  .kpi .k-val { font-size: 20px; font-weight: 700; margin-top: 2px; }
  .section-card { background: var(--card); border: 1px solid var(--border); border-radius: 10px; padding: 16px 18px; margin-bottom: 16px; }
  h2 { margin: 0 0 12px; font-size: 16px; border-left: 4px solid var(--accent); padding-left: 10px; }
  h3 { margin: 0 0 8px; font-size: 14px; color: var(--text); }
  .legend-row { display: flex; gap: 16px; font-size: 12px; color: var(--muted); margin-bottom: 10px; flex-wrap: wrap; }
  .lg-dot { display: inline-block; width: 11px; height: 11px; border-radius: 3px; vertical-align: middle; margin-right: 4px; }
  .bars-wrap { display: flex; flex-direction: column; gap: 8px; }
  .bar-row { display: grid; grid-template-columns: 200px 1fr 195px; gap: 10px; align-items: center; font-size: 12.5px; }
  @media (max-width: 900px) { .bar-row { grid-template-columns: 1fr; gap: 4px; } }
  .bar-track { height: 22px; background: var(--sub); border: 1px solid var(--border); border-radius: 6px; display: flex; overflow: hidden; }
  .bar-seg { display: flex; align-items: center; justify-content: center; font-size: 11px; font-weight: 700; color: #fff; white-space: nowrap; }
  .seg-pos { background: #2D8A56; }
  .seg-neg { background: #C86D2D; }
  .seg-ext { background: #7A6FA8; }
  .seg-blue { background: #2E6DB4; }
  .bar-num { font-size: 12px; color: var(--muted); text-align: right; }
  .mode-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(175px, 1fr)); gap: 8px; }
  .sub-grid { grid-template-columns: repeat(auto-fill, minmax(220px, 1fr)); }
  .sub-grp { font-size: 11px; font-weight: 700; color: var(--muted); }
  .m-ex { margin-top: 5px; font-size: 11px; }
  .sm-jump { font-size: 11px; font-weight: 600; }
  .miss-tag { color: var(--muted); font-size: 11px; }
  .m-chip { border: 1px solid var(--border); border-radius: 8px; padding: 8px 10px; }
  .m-chip.hit { background: var(--ok-bg); border-color: var(--ok-bd); }
  .m-chip.miss { background: var(--gray-bg); opacity: 0.68; }
  .m-top { display: flex; justify-content: space-between; align-items: center; margin-bottom: 3px; }
  .m-cnt { font-size: 12px; font-weight: 700; }
  .m-chip.hit .m-cnt { color: var(--ok-fg); }
  .m-chip.miss .m-cnt { color: var(--muted); }
  .m-name { font-size: 12px; color: var(--text); }
  .gauge-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 12px 18px; }
  .gauge-top { display: flex; justify-content: space-between; font-size: 12.5px; margin-bottom: 4px; }
  .gauge-bar { position: relative; height: 14px; background: var(--sub); border: 1px solid var(--border); border-radius: 999px; overflow: visible; }
  .gauge-fill { height: 100%; background: var(--accent); border-radius: 999px; opacity: 0.85; }
  .gauge-target { position: absolute; top: -3px; bottom: -3px; width: 2px; background: #1F2328; }
  .dist-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(310px, 1fr)); gap: 14px; margin-bottom: 16px; }
  .dist-card { background: var(--card); border: 1px solid var(--border); border-radius: 10px; padding: 14px 16px; }
  .mini-row { display: grid; grid-template-columns: 165px 1fr 32px; gap: 8px; align-items: center; font-size: 12px; margin-bottom: 6px; }
  .mini-k { color: var(--text); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .mini-track { height: 10px; background: var(--sub); border-radius: 999px; overflow: hidden; border: 1px solid var(--border); }
  .mini-fill { height: 100%; border-radius: 999px; }
  .mini-v { text-align: right; font-weight: 700; color: var(--muted); }
  .profile-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 8px 16px; background: var(--sub); padding: 10px 14px; border-radius: 8px; margin-bottom: 12px; font-size: 13px; }
  .profile-grid > div { min-width: 0; overflow-wrap: anywhere; word-break: break-word; }
  .table-wrap { overflow-x: auto; max-width: 100%; }
  .plan-table { width: 100%; border-collapse: collapse; font-size: 12.5px; }
  .plan-table th, .plan-table td { border-bottom: 1px solid var(--border); padding: 7px 8px; text-align: left; vertical-align: top; }
  .plan-table th { background: var(--sub); font-weight: 600; color: var(--muted); }
  .compact-table { margin-top: 8px; font-size: 12px; }
  .row-dlg { background: var(--accent-soft); }
  .row-stall { background: var(--warn-bg); }
  .row-noise { color: var(--muted); }
  .stage-a-grid { display: grid; grid-template-columns: minmax(0, 1.15fr) minmax(0, 1fr); gap: 16px; }
  .stage-a-grid > *, .case-grid > *, .e4-compare > *, .logic-grid > *, .dist-grid > * { min-width: 0; }
  @media (max-width: 1080px) { .stage-a-grid, .case-grid { grid-template-columns: minmax(0, 1fr) !important; } }
  .stage-a-dlg { border: 1px solid var(--border); background: var(--sub); border-radius: 8px; padding: 9px 12px; margin-bottom: 8px; font-size: 12.5px; overflow-wrap: anywhere; word-break: break-word; }
  .dlg-meta { color: var(--muted); margin-bottom: 4px; font-size: 12px; display: flex; flex-wrap: wrap; align-items: center; gap: 4px; }
  .mini-turn { margin-top: 4px; overflow-wrap: anywhere; word-break: break-word; }
  .opt1-pre { margin: 4px 0 0; padding: 7px 9px; font-family: ui-monospace, SFMono-Regular, Consolas, monospace; font-size: 12px; line-height: 1.45; background: var(--code-bg); border: 1px solid var(--border); border-radius: 6px; color: var(--text); white-space: pre-wrap; word-break: break-word; overflow-wrap: anywhere; overflow-x: auto; max-width: 100%; }
  .tag { display: inline-block; padding: 1px 6px; border-radius: 999px; font-size: 11px; font-weight: 600; }
  .tag-opt1 { background: var(--blue-bg); color: var(--blue-fg); }
  .tag-nl { background: var(--gray-bg); color: var(--gray-fg); }
  .fold-box { margin-top: 10px; border: 1px dashed var(--border); border-radius: 8px; padding: 8px 10px; background: var(--card); max-width: 100%; overflow: hidden; }
  .fold-box summary { cursor: pointer; font-weight: 600; color: var(--accent); font-size: 13px; }
  .stage-b-bar { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 10px; margin-bottom: 12px; }
  .stage-b-bar h2 { margin: 0; }
  .filter-bar { display: flex; flex-wrap: wrap; gap: 6px; }
  .flt-btn { border: 1px solid var(--border); background: var(--sub); color: var(--text); padding: 4px 10px; border-radius: 999px; cursor: pointer; font-size: 12px; }
  .flt-btn.active { background: var(--accent); color: #fff; border-color: var(--accent); }
  .case-card { border: 1px solid var(--border); border-radius: 10px; margin-bottom: 14px; overflow: hidden; background: var(--card); }
  .case-card.is-flagged { border-color: var(--warn-bd); box-shadow: 0 0 0 1px var(--warn-bd); }
  .case-head { background: var(--sub); padding: 10px 14px; border-bottom: 1px solid var(--border); display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 8px; }
  .case-title-row { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; }
  .cid { font-family: ui-monospace, SFMono-Regular, Consolas, monospace; font-size: 13.5px; }
  .badge { padding: 2px 9px; border-radius: 999px; font-size: 12px; font-weight: 700; border: 1px solid transparent; }
  .act-fast_path { background: var(--ok-bg); color: var(--ok-fg); border-color: var(--ok-bd); }
  .act-clarify { background: var(--blue-bg); color: var(--blue-fg); border-color: var(--blue-bd); }
  .act-negotiate { background: var(--warn-bg); color: var(--warn-fg); border-color: var(--warn-bd); }
  .act-no_exec { background: var(--gray-bg); color: var(--gray-fg); border-color: var(--gray-bd); }
  .pill { display: inline-block; padding: 1px 7px; border-radius: 999px; font-size: 11px; font-weight: 600; }
  .pill.ok { background: var(--ok-bg); color: var(--ok-fg); }
  .pill.warn { background: var(--warn-bg); color: var(--warn-fg); }
  .pill.cross { background: #EFE6FF; color: #5B2B99; }
  .pill.opt1 { background: var(--blue-bg); color: var(--blue-fg); }
  .pill.nl { background: var(--gray-bg); color: var(--gray-fg); }
  .pill.optkqi { background: #E3F6F5; color: #0B6A6A; }
  .pill.typo { background: #FCE8EC; color: #A61C3C; }
  .pill.e4 { background: #EDE7F6; color: #4A2388; border: 1px solid #CBBCE8; }
  .ck-tag { display: inline-block; margin-left: 5px; padding: 1px 6px; border-radius: 4px; font-size: 10.5px; font-weight: 700; background: #EDE7F6; color: #4A2388; border: 1px solid #CBBCE8; white-space: nowrap; }
  .snap-tabs { display: flex; flex-wrap: wrap; gap: 5px; margin-bottom: 8px; }
  .snap-btn { border: 1px solid var(--border); background: var(--sub); color: var(--text); padding: 3px 9px; border-radius: 6px; cursor: pointer; font-size: 11.5px; font-weight: 600; }
  .snap-btn.active { background: var(--accent); color: #fff; border-color: var(--accent); }
  .snap-meta { font-size: 12px; color: var(--muted); margin-bottom: 6px; }
  .snap-pane { display: none; }
  .snap-pane.active { display: block; }
  .e4-compare { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 12px; margin-bottom: 12px; }
  @media (max-width: 900px) { .e4-compare { grid-template-columns: minmax(0, 1fr); } }
  .e4-col { border: 1px solid var(--border); border-radius: 8px; padding: 10px 12px; background: var(--sub); font-size: 12.5px; overflow-wrap: anywhere; word-break: break-word; }
  .e4-col.after { background: var(--ok-bg); border-color: var(--ok-bd); }
  .e4-col h3 { margin: 0 0 6px; font-size: 13px; color: var(--accent); }
  .e4-col.after h3 { color: var(--ok-fg); }
  .e4-col ul { margin: 4px 0 0 16px; padding: 0; }
  .e4-banner { padding: 7px 14px; background: #F4F0FA; border-bottom: 1px dashed #CBBCE8; font-size: 12px; color: #3D1F73; }
  :root[data-theme="github"] .e4-banner { background: #F5F0FF; color: #4A2388; }
  .meta-tag { font-size: 11.5px; color: var(--muted); background: var(--card); border: 1px solid var(--border); padding: 1px 6px; border-radius: 4px; }
  .review-ctrl { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
  .chk-label { font-size: 12px; cursor: pointer; user-select: none; }
  .qa-note { border: 1px solid var(--border); background: var(--card); color: var(--text); border-radius: 5px; padding: 3px 8px; font-size: 12px; width: 200px; }
  .action-banner { padding: 8px 14px; background: var(--card); border-bottom: 1px dashed var(--border); font-size: 12.5px; display: flex; flex-wrap: wrap; justify-content: space-between; gap: 8px; }
  .ts-meta { color: var(--muted); font-size: 12px; }
  .case-grid { display: grid; grid-template-columns: minmax(0, 1.08fr) minmax(0, 1fr); gap: 14px; padding: 12px 14px; }
  .sub-h { font-size: 12.5px; font-weight: 700; color: var(--muted); margin: 0 0 6px; }
  .hint-soft { font-weight: 400; font-size: 11.5px; }
  .utterance-box { background: var(--accent-soft); border: 1px solid var(--border); border-radius: 8px; padding: 10px 12px; font-size: 14px; font-weight: 500; margin-bottom: 12px; overflow-wrap: anywhere; word-break: break-word; }
  .kv-table { width: 100%; border-collapse: collapse; margin-bottom: 12px; font-size: 12.5px; border: 1px solid var(--border); table-layout: fixed; }
  .kv-table td { border-bottom: 1px solid var(--border); padding: 5px 8px; overflow-wrap: anywhere; word-break: break-word; }
  .kv-k { width: 140px; font-weight: 600; background: var(--sub); color: var(--muted); font-family: ui-monospace, Consolas, monospace; font-size: 11.5px; }
  .dialogue-box { display: flex; flex-direction: column; gap: 6px; }
  .bubble { padding: 7px 10px; border-radius: 8px; font-size: 12.5px; border: 1px solid var(--border); overflow-wrap: anywhere; word-break: break-word; }
  .bubble-user { background: var(--sub); margin-right: 18px; }
  .bubble-agent { background: var(--blue-bg); border-color: var(--blue-bd); margin-left: 18px; }
  .bubble-role { font-size: 11px; font-weight: 700; color: var(--muted); margin-bottom: 2px; }
  .code-box { background: var(--code-bg); border: 1px solid var(--border); border-radius: 8px; padding: 9px 11px; font-family: ui-monospace, SFMono-Regular, Consolas, monospace; font-size: 12px; line-height: 1.45; overflow-x: auto; white-space: pre-wrap; word-break: break-word; overflow-wrap: anywhere; margin: 0 0 10px; color: var(--text); max-width: 100%; }
  .sim-box { max-height: 220px; overflow-y: auto; }
  .mem-box { max-height: 520px; overflow-y: auto; }
  .cfg-box { max-height: 440px; overflow-y: auto; }
  .qa-flag { padding: 8px 14px; font-size: 12.5px; border-top: 1px solid var(--border); }
  .qa-flag ul { margin: 4px 0 0 18px; padding: 0; }
  .warn-box { background: var(--warn-bg); color: var(--warn-fg); }
  .jump-link, .jump-inline { border: none; background: none; color: var(--accent); font-weight: 700; cursor: pointer; text-decoration: underline; font-family: ui-monospace, Consolas, monospace; padding: 0; font-size: 12px; }
  code { font-family: ui-monospace, SFMono-Regular, Consolas, monospace; background: var(--code-bg); padding: 1px 4px; border-radius: 4px; font-size: 12px; overflow-wrap: anywhere; word-break: break-word; }
  .flow-strip { display: grid; grid-template-columns: repeat(7, minmax(150px, 1fr)); gap: 10px; overflow-x: auto; padding-bottom: 4px; }
  .flow-step { background: var(--sub); border: 1px solid var(--border); border-radius: 9px; padding: 10px 11px; }
  .flow-step .st-num { display: inline-block; background: var(--accent); color: #fff; font-size: 11px; font-weight: 700; padding: 1px 7px; border-radius: 999px; margin-bottom: 5px; }
  .flow-step .st-title { font-weight: 700; font-size: 13px; margin-bottom: 4px; color: var(--text); }
  .flow-step .st-desc { font-size: 12px; color: var(--muted); line-height: 1.45; }
  .logic-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(340px, 1fr)); gap: 14px; }
  .logic-card { background: var(--sub); border: 1px solid var(--border); border-radius: 9px; padding: 13px 15px; }
  .logic-card h3 { margin: 0 0 6px; font-size: 14px; color: var(--accent); }
  .logic-card ul { margin: 6px 0 0 18px; padding: 0; font-size: 13px; color: var(--text); }
  .logic-card li { margin-bottom: 5px; }
  @media print {
    html, body { background: #FFFFFF !important; }
    .topbar, .step-bar, .filter-bar, .review-ctrl { display: none !important; }
    .tab-panel { display: block !important; }
  }
"""

WORKBENCH_JS_TEMPLATE = """
(function() {
  const STORAGE_KEY = '__RUN_ID___qa_marks_v1';
  const marks = JSON.parse(localStorage.getItem(STORAGE_KEY) || '{}');

  function activateTab(tabId) {
    document.querySelectorAll('.tab-btn').forEach(b => b.classList.toggle('active', b.dataset.tab === tabId));
    document.querySelectorAll('.tab-panel').forEach(p => p.classList.toggle('active', p.id === 'panel-' + tabId));
    window.scrollTo({ top: 0, behavior: 'instant' });
  }

  document.querySelectorAll('.tab-btn').forEach(btn => {
    btn.addEventListener('click', () => activateTab(btn.dataset.tab));
  });

  document.querySelectorAll('.jump-link').forEach(btn => {
    btn.addEventListener('click', () => {
      activateTab(btn.dataset.jumpUser);
      setTimeout(() => {
        const el = document.getElementById(btn.dataset.jumpCard);
        if (el) el.scrollIntoView({ behavior: 'smooth', block: 'center' });
      }, 50);
    });
  });

  document.querySelectorAll('.jump-inline').forEach(btn => {
    btn.addEventListener('click', () => {
      const el = document.getElementById(btn.dataset.jumpCard);
      if (el) el.scrollIntoView({ behavior: 'smooth', block: 'center' });
    });
  });

  document.querySelectorAll('.tab-panel').forEach(panel => {
    const flts = panel.querySelectorAll('.flt-btn');
    flts.forEach(btn => {
      btn.addEventListener('click', () => {
        flts.forEach(b => b.classList.remove('active'));
        btn.classList.add('active');
        const f = btn.dataset.filter;
        panel.querySelectorAll('.case-card').forEach(card => {
          let show = true;
          if (f === 'flagged') show = card.dataset.flagged === '1';
          else if (f === 'cross') show = card.dataset.cross === '1';
          else if (f === 'opt1') show = card.dataset.opt1 === '1';
          else if (f === 'e4') show = card.dataset.e4 === '1';
          else if (f !== 'all') show = card.dataset.action === f;
          card.style.display = show ? '' : 'none';
        });
      });
    });
    panel.querySelectorAll('.snap-switcher').forEach(sw => {
      const sbtns = sw.querySelectorAll('.snap-btn');
      const panes = sw.querySelectorAll('.snap-pane');
      sbtns.forEach(btn => {
        btn.addEventListener('click', () => {
          const key = btn.dataset.snap;
          sbtns.forEach(b => b.classList.toggle('active', b.dataset.snap === key));
          panes.forEach(p => p.classList.toggle('active', p.dataset.snapPane === key));
        });
      });
    });
  });

  const themeBtn = document.getElementById('themeBtn');
  themeBtn.addEventListener('click', () => {
    const cur = document.documentElement.getAttribute('data-theme');
    const nxt = cur === 'parchment' ? 'github' : 'parchment';
    document.documentElement.setAttribute('data-theme', nxt);
    themeBtn.textContent = nxt === 'parchment' ? '切换 GitHub 主题' : '切换暖阳米纸主题';
  });

  function saveMarks() { localStorage.setItem(STORAGE_KEY, JSON.stringify(marks)); }
  document.querySelectorAll('.qa-chk').forEach(chk => {
    const cid = chk.dataset.cid, st = chk.dataset.state;
    if (marks[cid] && marks[cid].status === st) chk.checked = true;
    chk.addEventListener('change', () => {
      marks[cid] = marks[cid] || {};
      if (chk.checked) {
        marks[cid].status = st;
        document.querySelectorAll(`.qa-chk[data-cid="${cid}"]`).forEach(o => { if (o !== chk) o.checked = false; });
      } else if (marks[cid].status === st) {
        delete marks[cid].status;
      }
      saveMarks();
    });
  });
  document.querySelectorAll('.qa-note').forEach(inp => {
    const cid = inp.dataset.cid;
    if (marks[cid] && marks[cid].note) inp.value = marks[cid].note;
    inp.addEventListener('input', () => {
      marks[cid] = marks[cid] || {};
      marks[cid].note = inp.value;
      saveMarks();
    });
  });

  document.getElementById('copyNotesBtn').addEventListener('click', () => {
    const lines = [];
    Object.entries(marks).forEach(([cid, m]) => {
      if (m.status === 'issue' || (m.note && m.note.trim())) {
        lines.push(`- ${cid} [${m.status || 'note'}]: ${m.note || '标为问题'}`);
      }
    });
    const text = lines.length ? '质检批注（__RUN_ID__）：\\n' + lines.join('\\n') : '暂未标注新问题。';
    navigator.clipboard.writeText(text).then(() => {
      const btn = document.getElementById('copyNotesBtn');
      const old = btn.textContent;
      btn.textContent = lines.length ? `已复制 ${lines.length} 条` : '暂无批注';
      setTimeout(() => btn.textContent = old, 1800);
    });
  });
})();
"""
