"""Static CSS and lazy-rendering JS engine for the interactive HTML QA workbench."""

from __future__ import annotations

WORKBENCH_CSS = """
  :root[data-theme="parchment"] {
    --bg: #FBF7F0; --card: #FFFFFF; --sub: #F5EFE4; --code-bg: #F2ECE1;
    --border: #E5DCCB; --text: #2B2620; --muted: #6B6257;
    --accent: #9A4D1F; --accent-soft: #F7E8DC;
    --ok-bg: #EAF6EE; --ok-fg: #1F6B3A; --ok-bd: #BFE2CB;
    --warn-bg: #FFF5E5; --warn-fg: #9A5500; --warn-bd: #F3D19E;
    --err-bg: #FDECEC; --err-fg: #A61C1C; --err-bd: #F5B8B8;
    --blue-bg: #EAF2FC; --blue-fg: #1C4F8C; --blue-bd: #BFD7F5;
    --gray-bg: #F0EFEA; --gray-fg: #4D4942; --gray-bd: #D9D5CC;
  }
  :root[data-theme="github"] {
    --bg: #F6F8FA; --card: #FFFFFF; --sub: #F6F8FA; --code-bg: #F6F8FA;
    --border: #D0D7DE; --text: #1F2328; --muted: #59636E;
    --accent: #0969DA; --accent-soft: #DDF4FF;
    --ok-bg: #DAFBE1; --ok-fg: #1A7F37; --ok-bd: #ACEEBB;
    --warn-bg: #FFF8C5; --warn-fg: #9A6700; --warn-bd: #FAE17D;
    --err-bg: #FFEBE9; --err-fg: #CF222E; --err-bd: #FFCECB;
    --blue-bg: #DDF4FF; --blue-fg: #0969DA; --blue-bd: #B6E3FF;
    --gray-bg: #EFF1F3; --gray-fg: #57606A; --gray-bd: #D0D7DE;
  }
  * { box-sizing: border-box; }
  body { margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif; background: var(--bg); color: var(--text); line-height: 1.55; font-size: 14px; }
  .topbar { position: sticky; top: 0; z-index: 30; background: var(--card); border-bottom: 1px solid var(--border); padding: 10px 20px; display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 10px; }
  .brand { font-weight: 700; font-size: 16px; color: var(--text); }
  .top-actions { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
  .kb-hint { font-size: 11.5px; color: var(--muted); background: var(--sub); border: 1px solid var(--border); padding: 3px 8px; border-radius: 6px; }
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
  .kpi-row { display: grid; grid-template-columns: repeat(auto-fit, minmax(165px, 1fr)); gap: 12px; margin-bottom: 16px; }
  .kpi { background: var(--card); border: 1px solid var(--border); border-radius: 10px; padding: 12px 14px; }
  .kpi .k-lbl { font-size: 12px; color: var(--muted); }
  .kpi .k-val { font-size: 20px; font-weight: 700; margin-top: 2px; }
  .section-card { background: var(--card); border: 1px solid var(--border); border-radius: 10px; padding: 16px 18px; margin-bottom: 16px; max-width: 100%; }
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
  .plan-table th { background: var(--sub); font-weight: 600; color: var(--muted); white-space: nowrap; }
  .compact-table { margin-top: 8px; font-size: 12px; }
  .row-dlg { background: var(--accent-soft); }
  .row-stall { background: var(--warn-bg); }
  .row-err { background: var(--err-bg); }
  .row-noise { color: var(--muted); }
  .stage-a-grid { display: grid; grid-template-columns: minmax(0, 1.15fr) minmax(0, 1fr); gap: 16px; }
  .stage-a-grid > *, .case-grid > *, .e4-compare > *, .logic-grid > *, .dist-grid > *, .mos-grid > * { min-width: 0; }
  @media (max-width: 1080px) { .stage-a-grid, .case-grid, .mos-grid { grid-template-columns: minmax(0, 1fr) !important; } }
  .subtab-bar { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 12px; border-bottom: 1px solid var(--border); padding-bottom: 8px; }
  .subtab-btn { border: 1px solid var(--border); background: var(--sub); color: var(--text); padding: 4px 11px; border-radius: 6px; cursor: pointer; font-size: 12.5px; font-weight: 600; }
  .subtab-btn.active { background: var(--accent); color: #fff; border-color: var(--accent); }
  .subtab-pane { display: none; }
  .subtab-pane.active { display: block; }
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
  .filter-bar { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }
  .flt-btn { border: 1px solid var(--border); background: var(--sub); color: var(--text); padding: 4px 10px; border-radius: 999px; cursor: pointer; font-size: 12px; }
  .flt-btn.active { background: var(--accent); color: #fff; border-color: var(--accent); }
  .search-inp { border: 1px solid var(--border); background: var(--card); color: var(--text); border-radius: 6px; padding: 4px 9px; font-size: 12.5px; width: 210px; }
  .pager { display: flex; align-items: center; justify-content: space-between; gap: 10px; margin: 10px 0; font-size: 12.5px; color: var(--muted); }
  .case-card { border: 1px solid var(--border); border-radius: 10px; margin-bottom: 14px; overflow: hidden; background: var(--card); transition: box-shadow 0.12s; }
  .case-card.sev-red { border-color: var(--err-bd); box-shadow: 0 0 0 1px var(--err-bd); }
  .case-card.sev-yellow { border-color: var(--warn-bd); }
  .case-card.is-active-kbd { outline: 2px solid var(--accent); outline-offset: 2px; }
  .case-head { background: var(--sub); padding: 10px 14px; border-bottom: 1px solid var(--border); display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 8px; }
  .case-title-row { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; }
  .cid { font-family: ui-monospace, SFMono-Regular, Consolas, monospace; font-size: 13.5px; }
  .badge { padding: 2px 9px; border-radius: 999px; font-size: 12px; font-weight: 700; border: 1px solid transparent; }
  .act-fast_path { background: var(--ok-bg); color: var(--ok-fg); border-color: var(--ok-bd); }
  .act-clarify { background: var(--blue-bg); color: var(--blue-fg); border-color: var(--blue-bd); }
  .act-negotiate { background: var(--warn-bg); color: var(--warn-fg); border-color: var(--warn-bd); }
  .act-no_exec { background: var(--gray-bg); color: var(--gray-fg); border-color: var(--gray-bd); }
  .sev-dot { display: inline-block; padding: 1px 7px; border-radius: 999px; font-size: 11px; font-weight: 700; }
  .sev-dot.red { background: var(--err-bg); color: var(--err-fg); border: 1px solid var(--err-bd); }
  .sev-dot.yellow { background: var(--warn-bg); color: var(--warn-fg); border: 1px solid var(--warn-bd); }
  .sev-dot.green { background: var(--ok-bg); color: var(--ok-fg); border: 1px solid var(--ok-bd); }
  .pill { display: inline-block; padding: 1px 7px; border-radius: 999px; font-size: 11px; font-weight: 600; }
  .pill.ok { background: var(--ok-bg); color: var(--ok-fg); }
  .pill.warn { background: var(--warn-bg); color: var(--warn-fg); }
  .pill.err { background: var(--err-bg); color: var(--err-fg); }
  .pill.cross { background: #EFE6FF; color: #5B2B99; }
  .pill.opt1 { background: var(--blue-bg); color: var(--blue-fg); }
  .pill.nl { background: var(--gray-bg); color: var(--gray-fg); }
  .pill.optkqi { background: #E3F6F5; color: #0B6A6A; }
  .pill.typo { background: #FCE8EC; color: #A61C3C; }
  .pill.e4 { background: #EDE7F6; color: #4A2388; border: 1px solid #CBBCE8; }
  .pill.multi { background: #E6F4EA; color: #137333; border: 1px solid #A8DAB5; }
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
  .truth-bar { padding: 7px 14px; background: var(--sub); border-bottom: 1px dashed var(--border); font-size: 12px; display: flex; flex-wrap: wrap; gap: 10px 16px; align-items: center; }
  .lineage-box { margin: 0 14px 10px; border: 1px dashed var(--border); border-radius: 8px; padding: 7px 10px; background: var(--sub); font-size: 12px; }
  .lineage-box summary { cursor: pointer; font-weight: 600; color: var(--accent); }
  .ev-chip { padding: 4px 8px; margin-top: 5px; background: var(--card); border: 1px solid var(--border); border-radius: 6px; overflow-wrap: anywhere; word-break: break-word; }
  .meta-tag { font-size: 11.5px; color: var(--muted); background: var(--card); border: 1px solid var(--border); padding: 1px 6px; border-radius: 4px; }
  .review-ctrl { display: flex; align-items: center; gap: 7px; flex-wrap: wrap; }
  .chk-label { font-size: 12px; cursor: pointer; user-select: none; }
  .qa-tax { border: 1px solid var(--border); background: var(--card); color: var(--text); border-radius: 5px; padding: 3px 6px; font-size: 12px; }
  .qa-note { border: 1px solid var(--border); background: var(--card); color: var(--text); border-radius: 5px; padding: 3px 8px; font-size: 12px; width: 175px; }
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
  .err-box { background: var(--err-bg); color: var(--err-fg); }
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
  .mos-grid { display: grid; grid-template-columns: minmax(0, 1.2fr) minmax(0, 1fr); gap: 16px; }
  .mos-calc { background: var(--sub); border: 1px solid var(--border); border-radius: 9px; padding: 12px 14px; }
  .mos-form { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px 12px; margin-bottom: 10px; font-size: 12.5px; }
  .mos-form label { display: flex; flex-direction: column; gap: 3px; color: var(--muted); font-weight: 600; }
  .mos-form input, .mos-form select { border: 1px solid var(--border); background: var(--card); color: var(--text); border-radius: 5px; padding: 4px 7px; font-size: 12.5px; }
  .mos-out { background: var(--card); border: 1px solid var(--border); border-radius: 8px; padding: 9px 11px; font-size: 12.5px; }
  .mos-score-big { font-size: 22px; font-weight: 800; color: var(--accent); margin-right: 10px; }
  @media print {
    html, body { background: #FFFFFF !important; }
    .topbar, .step-bar, .filter-bar, .review-ctrl, .pager { display: none !important; }
    .tab-panel { display: block !important; }
  }
"""

WORKBENCH_JS_TEMPLATE = r"""
(function() {
  const RUN_ID = '__RUN_ID__';
  const STORAGE_KEY = RUN_ID + '_qa_marks_v2';
  const TAXONOMIES = ['', '对话不自然', '半结构化不合理', '真值计算有误', '记忆载体不一致', '多意图拆解异常', '其他'];

  function safeReadStorage() {
    try { return JSON.parse(localStorage.getItem(STORAGE_KEY) || '{}'); } catch (_) { return {}; }
  }
  function safeWriteStorage(obj) {
    try { localStorage.setItem(STORAGE_KEY, JSON.stringify(obj)); } catch (_) {}
  }
  function esc(v) {
    return String(v == null ? '' : v)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }
  function debounce(fn, ms) {
    let t = null;
    return (...args) => { clearTimeout(t); t = setTimeout(() => fn(...args), ms); };
  }

  let DATA = { users: {}, userOrder: [], triageOrder: [], mosConfig: null };
  let TRIAGE_CASES = [];
  try {
    const el = document.getElementById('wb-data');
    if (el) DATA = JSON.parse(el.textContent || '{}');
    const caseIdx = {};
    Object.values(DATA.users || {}).forEach(u => (u.cases || []).forEach(c => { caseIdx[c.case_id] = c; }));
    TRIAGE_CASES = (DATA.triageOrder || []).map(cid => caseIdx[cid]).filter(Boolean);
    if (!TRIAGE_CASES.length && Array.isArray(DATA.triageCases)) TRIAGE_CASES = DATA.triageCases;
  } catch (err) {
    const main = document.querySelector('main');
    if (main) main.insertAdjacentHTML('afterbegin', `<div class="qa-flag err-box">工作台数据解析失败：${esc(err)}</div>`);
  }

  const marks = safeReadStorage();
  const renderedUsers = {};
  let activeTabId = 'architecture';
  let triageState = { filter: 'all', q: '', page: 1, pageSize: 20 };
  let kbdFocusIdx = -1;

  function renderCaseCard(c, showUserTag) {
    const m = marks[c.case_id] || {};
    const au = c.audit || {};
    const sev = au.severity || 'green';
    const sevLbl = sev === 'red' ? '红 · 硬错' : (sev === 'yellow' ? '黄 · 边界待确认' : '绿 · 常规');
    const u1Html = (c.is_opt1 && c.opt1_obj)
      ? `<table class="kv-table">${Object.entries(c.opt1_obj).map(([k, v]) => `<tr><td class="kv-k">${esc(k)}</td><td class="kv-v">${esc(v)}</td></tr>`).join('')}</table>`
      : `<div class="utterance-box">${esc(c.user_turn1)}</div>`;
    const dlgHtml = (c.ref_dlg || []).map(([sp, tx]) =>
      `<div class="bubble ${sp.startsWith('User') ? 'bubble-user' : 'bubble-agent'}"><div class="bubble-role">${esc(sp)}</div><div>${esc(tx)}</div></div>`
    ).join('');

    const mosHtml = (au.mos_items && au.mos_items.length)
      ? au.mos_items.map(mi => {
          const ok = mi.margin >= -0.05;
          const cls = !ok ? 'err' : (mi.margin < 0.25 ? 'warn' : 'ok');
          return `<span class="pill ${cls}">MOS ${mi.mos} (${mi.formula_group} · Q=${mi.q}/I=${mi.i}/V=${mi.v} · 基线${mi.baseline}, ${mi.margin >= 0 ? '+' : ''}${mi.margin})</span>`;
        }).join(' ')
      : `<span class="pill nl">非关键业务 / 无需 MOS</span>`;

    const cap = au.capability_plan;
    const capHtml = cap
      ? `<span class="pill multi">能力图 ${esc(cap.plan_type)}（${(cap.steps || []).length}步 · ${esc((cap.domains_involved || []).join(','))}）</span>`
      : '';

    const evHtml = (au.evidence_snippets && au.evidence_snippets.length)
      ? au.evidence_snippets.map(ev =>
          `<div class="ev-chip"><code>${esc(ev.node_id)}</code> [${esc(ev.carrier)} · ${esc(ev.role)}] ${esc(ev.snippet)}</div>`
        ).join('')
      : `<div class="ev-chip">本题无历史依赖证据（冷启动 / 纯直述 / 域外）</div>`;

    const warnHtml = (au.hard_errors && au.hard_errors.length)
      ? `<div class="qa-flag err-box"><strong>硬错（${au.hard_errors.length}）</strong><ul>${au.hard_errors.map(x => `<li>${esc(x)}</li>`).join('')}</ul></div>`
      : ((au.soft_warnings && au.soft_warnings.length)
          ? `<div class="qa-flag warn-box"><strong>边界提示（${au.soft_warnings.length}）：</strong>${esc(au.soft_warnings.join(' ｜ '))}</div>`
          : '');

    const pills = [
      c.is_opt1 ? `<span class="pill opt1">半结构化</span>` : `<span class="pill nl">自然语言</span>`,
      c.is_e4 ? `<span class="pill e4">E4 留出对照</span>` : '',
      c.multi_rel === 'independent_non_concurrent' ? `<span class="pill multi">跨时段独立多意图</span>` : (c.multi_rel === 'concurrent_parallel' ? `<span class="pill multi">并发双意图</span>` : ''),
      c.is_cross ? `<span class="pill cross">跨天 +1</span>` : '',
      c.has_opt_kqi ? `<span class="pill optkqi">含可选KQI</span>` : '',
      c.has_typo ? `<span class="pill typo">错别字</span>` : '',
    ].filter(Boolean).join('');

    const taxOpts = TAXONOMIES.map(t => `<option value="${esc(t)}" ${m.tax === t ? 'selected' : ''}>${t || '归因分类...'}</option>`).join('');
    const userJump = showUserTag
      ? `<button class="jump-link" data-lavish-ui="true" data-jump-user="${esc(c.uid)}" data-jump-card="card-${esc(c.case_id)}">${esc(c.uid)}</button>`
      : '';

    return `
      <article class="case-card sev-${sev}" id="card-${esc(c.case_id)}" data-cid="${esc(c.case_id)}" data-action="${esc(c.cat)}" data-sev="${sev}" data-flagged="${(au.hard_errors || []).length ? '1' : '0'}" data-cross="${c.is_cross ? '1' : '0'}" data-opt1="${c.is_opt1 ? '1' : '0'}" data-e4="${c.is_e4 ? '1' : '0'}" data-multi="${c.multi_rel ? '1' : '0'}">
        <header class="case-head">
          <div class="case-title-row">
            <span class="sev-dot ${sev}">${sevLbl}</span>
            <span class="badge act-${esc(c.cat)}">${esc(c.badge)}</span>
            ${userJump}
            <strong class="cid">${esc(c.case_id)}</strong>
            <span class="meta-tag">${esc(c.mode)} ${esc(c.mode_cn)}</span>
            <span class="meta-tag">${esc(c.p_code)} ${esc(c.p_cn)}（${esc(c.pol_cn)}）</span>
            ${pills}
          </div>
          <div class="review-ctrl">
            <label class="chk-label"><input type="checkbox" class="qa-chk" data-cid="${esc(c.case_id)}" data-state="ok" ${m.status === 'ok' ? 'checked' : ''}> 通过(1)</label>
            <label class="chk-label"><input type="checkbox" class="qa-chk" data-cid="${esc(c.case_id)}" data-state="issue" ${m.status === 'issue' ? 'checked' : ''}> 问题(2)</label>
            <select class="qa-tax" data-cid="${esc(c.case_id)}" data-lavish-ui="true">${taxOpts}</select>
            <input type="text" class="qa-note" data-cid="${esc(c.case_id)}" value="${esc(m.note || '')}" placeholder="批注...">
          </div>
        </header>
        ${c.e4_banner ? `<div class="e4-banner">${c.e4_banner}</div>` : ''}
        <div class="truth-bar">
          <span><strong>真值核算：</strong>${mosHtml}</span>
          <span><strong>时间窗：</strong><code>${esc(au.time_summary || '-')}</code></span>
          ${capHtml}
        </div>
        <div class="action-banner">
          <span><strong>参考动作：</strong>${esc(c.action_desc)}</span>
          <span class="ts-meta"><code>${esc(c.query_timestamp)}</code> ｜ <code>${esc(c.checkpoint_anchor)}</code> ｜ <code>${esc(c.frequency_band)}</code></span>
        </div>
        <div class="case-grid">
          <div class="col-left">
            <div class="sub-h">首轮输入</div>${u1Html}
            <div class="sub-h">参考问答 <span class="hint-soft">（视被测 Agent 回复动态变化）</span></div>
            <div class="dialogue-box">${dlgHtml}</div>
          </div>
          <div class="col-right">
            <div class="sub-h">标准答案 <code>gold_intent_template</code></div>
            <pre class="code-box">${esc(c.gt_json)}</pre>
            <div class="sub-h">用户模拟器 <code>user_simulator_spec</code></div>
            <pre class="code-box sim-box">${esc(c.sim_json)}</pre>
          </div>
        </div>
        <details class="lineage-box">
          <summary data-lavish-ui="true">展开三联证据链（Stage A 原始载体 ${(au.evidence_snippets || []).length} 条 + 能力图 DAG） [快捷键 E]</summary>
          ${evHtml}
          ${cap ? `<pre class="code-box" style="margin-top:6px;">${esc(JSON.stringify(cap, null, 2))}</pre>` : ''}
        </details>
        ${warnHtml}
      </article>
    `;
  }

  function bindCardControls(root) {
    root.querySelectorAll('.qa-chk').forEach(chk => {
      chk.addEventListener('change', () => {
        const cid = chk.dataset.cid, st = chk.dataset.state;
        marks[cid] = marks[cid] || {};
        if (chk.checked) {
          marks[cid].status = st;
          document.querySelectorAll(`.qa-chk[data-cid="${cid}"]`).forEach(o => { if (o !== chk) o.checked = false; });
        } else if (marks[cid].status === st) {
          delete marks[cid].status;
        }
        safeWriteStorage(marks);
        updateTriageSummary();
      });
    });
    root.querySelectorAll('.qa-tax').forEach(sel => {
      sel.addEventListener('change', () => {
        const cid = sel.dataset.cid;
        marks[cid] = marks[cid] || {};
        marks[cid].tax = sel.value;
        if (sel.value && !marks[cid].status) {
          marks[cid].status = 'issue';
          document.querySelectorAll(`.qa-chk[data-cid="${cid}"][data-state="issue"]`).forEach(c => { c.checked = true; });
          document.querySelectorAll(`.qa-chk[data-cid="${cid}"][data-state="ok"]`).forEach(c => { c.checked = false; });
        }
        safeWriteStorage(marks);
        updateTriageSummary();
      });
    });
    root.querySelectorAll('.qa-note').forEach(inp => {
      inp.addEventListener('input', debounce(() => {
        const cid = inp.dataset.cid;
        marks[cid] = marks[cid] || {};
        marks[cid].note = inp.value;
        safeWriteStorage(marks);
      }, 180));
    });
    root.querySelectorAll('.jump-link').forEach(btn => {
      btn.addEventListener('click', () => jumpToCase(btn.dataset.jumpUser, btn.dataset.jumpCard));
    });
    root.querySelectorAll('.jump-inline').forEach(btn => {
      btn.addEventListener('click', () => {
        const el = document.getElementById(btn.dataset.jumpCard);
        if (el) el.scrollIntoView({ behavior: 'smooth', block: 'center' });
      });
    });
  }

  function renderUserPanel(uid) {
    if (renderedUsers[uid]) return;
    const panel = document.getElementById('panel-' + uid);
    const u = (DATA.users || {})[uid];
    if (!panel || !u) return;
    try {
      const planRows = u.cases.map(c => {
        const sev = (c.audit || {}).severity || 'green';
        const pillCls = sev === 'red' ? 'err' : (sev === 'yellow' ? 'warn' : 'ok');
        const pillTxt = sev === 'red' ? '红·硬错' : (sev === 'yellow' ? '黄·边界' : '绿·通过');
        return `<tr>
          <td><button class="jump-inline" data-lavish-ui="true" data-jump-card="card-${esc(c.case_id)}">${esc(c.case_id)}</button></td>
          <td><strong>${esc(c.p_code)}</strong> ${esc(c.p_cn)}（${esc(c.pol_cn)}）</td>
          <td>${esc(c.sec_tags)}</td>
          <td><code>${esc(c.mode)}</code> ${esc(c.mode_cn)}</td>
          <td>${c.is_opt1 ? '半结构化' : '自然语言'}</td>
          <td>${esc(c.sim_disp)}</td>
          <td><code>${esc(c.checkpoint_anchor)}</code></td>
          <td><span class="pill ${pillCls}">${pillTxt}</span></td>
        </tr>`;
      }).join('');

      const dlgsHtml = u.stage_a_dlgs.map(d => {
        const cks = (d.checkpoints || []).map(x => `<span class="ck-tag">${esc(x)}</span>`).join('');
        const mb = d.is_opt1 ? `<span class="tag tag-opt1">半结构化</span>` : `<span class="tag tag-nl">自然语言</span>`;
        const turns = d.turns.map(t => t.is_pre
          ? `<div class="mini-turn"><strong>${esc(t.who)}（半结构化）：</strong><pre class="opt1-pre">${esc(t.content)}</pre></div>`
          : `<div class="mini-turn"><strong>${esc(t.who)}：</strong>${esc(t.content)}</div>`
        ).join('');
        return `<div class="stage-a-dlg"><div class="dlg-meta"><code>${esc(d.node_id)}</code>${cks} ${mb} · <strong>${esc(d.role)}</strong> · ${esc(d.timestamp)} · <code>${esc(d.app)}</code> · <strong>${esc(d.venue)}</strong></div>${turns}</div>`;
      }).join('');

      const snapBtns = u.snapshots.map((s, idx) =>
        `<button class="snap-btn ${idx === u.snapshots.length - 1 ? 'active' : ''}" data-lavish-ui="true" data-snap="${esc(s.label)}">${esc(s.label)}${u.e4_enabled && s.label === 'Stage1_Freeze' ? ' · E4基线' : ''}</button>`
      ).join('');
      const snapPanes = u.snapshots.map((s, idx) =>
        `<div class="snap-pane ${idx === u.snapshots.length - 1 ? 'active' : ''}" data-snap-pane="${esc(s.label)}">
          <div class="snap-meta">冻结切点：<code>${esc(s.node_id)}</code>（${esc(s.timestamp)}）｜ 活跃偏好 <strong>${s.prefs_cnt}</strong> ｜ 归档 <strong>${s.sup_cnt}</strong> ｜ 有效经验 <strong>${s.proc_cnt}</strong>${s.inv_cnt ? `（作废 ${s.inv_cnt}）` : ''}${s.conf_cnt ? ` ｜ 冲突裁决 <strong>${s.conf_cnt}</strong>` : ''}</div>
          <pre class="code-box mem-box">${esc(s.compact_json)}</pre>
        </div>`
      ).join('');

      const coopErrCnt = u.coop_rows.filter(r => r.status === 'err').length;
      const coopRowsHtml = u.coop_rows.map(r => {
        const cks = (r.checkpoints || []).map(x => `<span class="ck-tag">${esc(x)}</span>`).join('');
        const rowCls = r.status === 'err' ? 'row-err' : (r.carrier_label.indexOf('单据') < 0 ? 'row-dlg' : (r.role.indexOf('noise') >= 0 || r.role.indexOf('unrelated') >= 0 ? 'row-noise' : ''));
        const stHtml = r.status === 'err' ? `<span class="pill err">异常：${esc(r.issues.join('；'))}</span>` : `<span class="pill ok">一致</span>`;
        return `<tr class="${rowCls}">
          <td><code>${esc(r.node_id)}</code>${cks}<br/><span class="hint-soft">${esc(r.timestamp)}</span></td>
          <td>${esc(r.carrier_label)}</td>
          <td><strong>${esc(r.purpose)}</strong></td>
          <td>${esc(r.pairing)}</td>
          <td>${esc(r.detail)}</td>
          <td>${stHtml}</td>
        </tr>`;
      }).join('');

      const linErrCnt = u.lineage_rows.filter(r => r.status === 'err').length;
      const linRowsHtml = u.lineage_rows.map(r => {
        const stHtml = r.status === 'err' ? `<span class="pill err">异常：${esc(r.issues.join('；'))}</span>` : `<span class="pill ok">一致</span>`;
        return `<tr class="${r.status === 'err' ? 'row-err' : ''}">
          <td><strong>${esc(r.layer)}</strong></td>
          <td>${esc(r.item)}<br/><span class="hint-soft">${esc(r.lifecycle)}</span></td>
          <td><code>${esc((r.evidence_ids || []).join(', '))}</code><br/>${esc(r.carrier_mix)}</td>
          <td style="font-size:11.5px;">${esc(r.snapshot_trace)}</td>
          <td>${stHtml}</td>
        </tr>`;
      }).join('');

      const e4Html = u.e4_card_html || '';
      const casesHtml = u.cases.map(c => renderCaseCard(c, false)).join('');
      const redCnt = u.cases.filter(c => (c.audit || {}).severity === 'red').length;
      const yelCnt = u.cases.filter(c => (c.audit || {}).severity === 'yellow').length;
      const e4Cnt = u.cases.filter(c => c.is_e4).length;

      panel.innerHTML = `
        <div class="section-card">
          <h2>1. 预生成维度配单与画像（${esc(uid)} · ${esc(u.partition)} 分区）</h2>
          <div class="profile-grid">
            <div><strong>真实底库：</strong><code>${esc(u.source_seed_id)}</code>（${esc(u.archetype)} / <strong>${esc(u.package_cn)}</strong> / MOS≥${esc(u.mos_baseline)}）</div>
            <div><strong>基于初步用户画像的基站↔场所映射：</strong><code>${esc(u.loc_map_json)}</code></div>
            <div><strong>个性化表达：</strong><code>${esc(u.aliases_json)}</code></div>
            <div><strong>故事线因子：</strong>${esc(u.factor_summary)}</div>
          </div>
          <div class="table-wrap"><table class="plan-table"><thead><tr><th>题号</th><th>主维度（极性）</th><th>次维度</th><th>交互模式</th><th>输入模态</th><th>用户模拟器</th><th>记忆快照</th><th>核对</th></tr></thead><tbody>${planRows}</tbody></table></div>
        </div>
        <div class="section-card">
          <h2>2. Stage A 历史流（${u.stage_a_total} 条）· 载体配合与记忆三联核对</h2>
          <div class="subtab-bar">
            <button class="subtab-btn active" data-lavish-ui="true" data-subtab="stream">历史交互与 6 节点快照</button>
            <button class="subtab-btn" data-lavish-ui="true" data-subtab="coop">单据↔对话配合核对（${u.coop_rows.length} 条${coopErrCnt ? ' · ⚠' + coopErrCnt : ' · ✓'}）</button>
            <button class="subtab-btn" data-lavish-ui="true" data-subtab="lineage">记忆蓝图→载体→快照三联核对（${u.lineage_rows.length} 条${linErrCnt ? ' · ⚠' + linErrCnt : ' · ✓'}）</button>
          </div>
          <div class="subtab-pane active" data-subpane="stream">
            <div class="stage-a-grid">
              <div><div class="sub-h">${esc(u.stage_a_header)}</div>${dlgsHtml}</div>
              <div class="snap-switcher"><div class="sub-h">各检查点标准记忆快照（点击切换对照）</div><div class="snap-tabs">${snapBtns}</div>${snapPanes}</div>
            </div>
          </div>
          <div class="subtab-pane" data-subpane="coop">
            <div class="table-wrap"><table class="plan-table compact-table"><thead><tr><th>节点 / 切点</th><th>载体</th><th>该事件作用定位</th><th>与前后对话/单据配合方式</th><th>关键指标/摘要</th><th>配合检查</th></tr></thead><tbody>${coopRowsHtml}</tbody></table></div>
          </div>
          <div class="subtab-pane" data-subpane="lineage">
            <div class="table-wrap"><table class="plan-table compact-table"><thead><tr><th>记忆层次</th><th>条目与有效区间</th><th>落盘证据与下发载体构成</th><th>6 检查点切片轨迹</th><th>一致性</th></tr></thead><tbody>${linRowsHtml}</tbody></table></div>
          </div>
        </div>
        ${e4Html}
        <div class="section-card">
          <div class="stage-b-bar">
            <h2>3. Stage B 样本（${u.cases.length} 题 · 红 ${redCnt} / 黄 ${yelCnt}）</h2>
            <div class="filter-bar">
              <button class="flt-btn active" data-lavish-ui="true" data-filter="all">全部</button>
              <button class="flt-btn" data-lavish-ui="true" data-filter="red_yellow">红+黄 (${redCnt + yelCnt})</button>
              ${e4Cnt ? `<button class="flt-btn" data-lavish-ui="true" data-filter="e4">E4对照 (${e4Cnt})</button>` : ''}
              <button class="flt-btn" data-lavish-ui="true" data-filter="multi">多意图</button>
              <button class="flt-btn" data-lavish-ui="true" data-filter="fast_path">快路径</button>
              <button class="flt-btn" data-lavish-ui="true" data-filter="clarify">慢路径澄清</button>
              <button class="flt-btn" data-lavish-ui="true" data-filter="negotiate">协商/改口</button>
              <button class="flt-btn" data-lavish-ui="true" data-filter="no_exec">纯咨询/域外</button>
              <button class="flt-btn" data-lavish-ui="true" data-filter="opt1">半结构化</button>
            </div>
          </div>
          <div class="cases-stack">${casesHtml}</div>
        </div>
      `;

      // Bind Stage A subtabs, snapshot switcher, Stage B filter, and card controls
      panel.querySelectorAll('.subtab-btn').forEach(btn => {
        btn.addEventListener('click', () => {
          const k = btn.dataset.subtab;
          panel.querySelectorAll('.subtab-btn').forEach(b => b.classList.toggle('active', b.dataset.subtab === k));
          panel.querySelectorAll('.subtab-pane').forEach(p => p.classList.toggle('active', p.dataset.subpane === k));
        });
      });
      panel.querySelectorAll('.snap-switcher').forEach(sw => {
        const sbtns = sw.querySelectorAll('.snap-btn');
        const panes = sw.querySelectorAll('.snap-pane');
        sbtns.forEach(btn => btn.addEventListener('click', () => {
          const key = btn.dataset.snap;
          sbtns.forEach(b => b.classList.toggle('active', b.dataset.snap === key));
          panes.forEach(p => p.classList.toggle('active', p.dataset.snapPane === key));
        }));
      });
      panel.querySelectorAll('.flt-btn').forEach(btn => {
        btn.addEventListener('click', () => {
          panel.querySelectorAll('.flt-btn').forEach(b => b.classList.remove('active'));
          btn.classList.add('active');
          const f = btn.dataset.filter;
          panel.querySelectorAll('.case-card').forEach(card => {
            let show = true;
            if (f === 'red_yellow') show = card.dataset.sev === 'red' || card.dataset.sev === 'yellow';
            else if (f === 'e4') show = card.dataset.e4 === '1';
            else if (f === 'multi') show = card.dataset.multi === '1';
            else if (f === 'opt1') show = card.dataset.opt1 === '1';
            else if (f !== 'all') show = card.dataset.action === f;
            card.style.display = show ? '' : 'none';
          });
        });
      });
      bindCardControls(panel);
      renderedUsers[uid] = true;
    } catch (err) {
      panel.innerHTML = `<div class="section-card"><div class="qa-flag err-box">渲染 ${esc(uid)} 时出现异常：${esc(err)}</div></div>`;
    }
  }

  function getFilteredTriage() {
    const q = (triageState.q || '').trim().toLowerCase();
    return TRIAGE_CASES.filter(c => {
      const m = marks[c.case_id] || {};
      const sev = (c.audit || {}).severity || 'green';
      const f = triageState.filter;
      if (f === 'red' && sev !== 'red') return false;
      if (f === 'red_yellow' && sev === 'green') return false;
      if (f === 'unreviewed' && m.status) return false;
      if (f === 'issue' && m.status !== 'issue') return false;
      if (f === 'opt1' && !c.is_opt1) return false;
      if (f === 'multi' && !c.multi_rel) return false;
      if (f === 'e4' && !c.is_e4) return false;
      if (q) {
        const hay = `${c.case_id} ${c.uid} ${c.p_code} ${c.mode} ${c.user_turn1} ${c.gt_json}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }

  function updateTriageSummary() {
    const all = TRIAGE_CASES;
    const rev = all.filter(c => marks[c.case_id] && marks[c.case_id].status).length;
    const iss = all.filter(c => marks[c.case_id] && marks[c.case_id].status === 'issue').length;
    const elRev = document.getElementById('kpi-reviewed');
    const elIss = document.getElementById('kpi-issues');
    if (elRev) elRev.textContent = `${rev} / ${all.length}`;
    if (elIss) elIss.textContent = `${iss} 题`;
  }

  function renderTriageQueue() {
    const listEl = document.getElementById('triage-list');
    const infoEl = document.getElementById('triage-page-info');
    if (!listEl) return;
    try {
      const items = getFilteredTriage();
      const totalPages = Math.max(1, Math.ceil(items.length / triageState.pageSize));
      triageState.page = Math.max(1, Math.min(triageState.page, totalPages));
      const start = (triageState.page - 1) * triageState.pageSize;
      const slice = items.slice(start, start + triageState.pageSize);
      if (!slice.length) {
        listEl.innerHTML = `<div class="section-card" style="color:var(--muted);">当前筛选条件下无匹配样本。</div>`;
      } else {
        listEl.innerHTML = slice.map(c => renderCaseCard(c, true)).join('');
        bindCardControls(listEl);
      }
      if (infoEl) infoEl.textContent = `共 ${items.length} 题 · 第 ${triageState.page} / ${totalPages} 页（每页 ${triageState.pageSize} 题，懒渲染防卡顿）`;
      updateTriageSummary();
      kbdFocusIdx = -1;
    } catch (err) {
      listEl.innerHTML = `<div class="qa-flag err-box">审核队列渲染异常：${esc(err)}</div>`;
    }
  }

  function activateTab(tabId) {
    activeTabId = tabId;
    document.querySelectorAll('.tab-btn').forEach(b => b.classList.toggle('active', b.dataset.tab === tabId));
    document.querySelectorAll('.tab-panel').forEach(p => p.classList.toggle('active', p.id === 'panel-' + tabId));
    if (tabId === 'triage') renderTriageQueue();
    else if ((DATA.users || {})[tabId]) renderUserPanel(tabId);
    window.scrollTo({ top: 0, behavior: 'instant' });
    kbdFocusIdx = -1;
  }

  function jumpToCase(uid, cardId) {
    activateTab(uid);
    setTimeout(() => {
      const el = document.getElementById(cardId);
      if (el) el.scrollIntoView({ behavior: 'smooth', block: 'center' });
    }, 60);
  }

  document.querySelectorAll('.tab-btn').forEach(btn => btn.addEventListener('click', () => activateTab(btn.dataset.tab)));
  document.querySelectorAll('.jump-link').forEach(btn => btn.addEventListener('click', () => jumpToCase(btn.dataset.jumpUser, btn.dataset.jumpCard)));

  // Triage controls
  document.querySelectorAll('.triage-flt').forEach(btn => {
    btn.addEventListener('click', () => {
      document.querySelectorAll('.triage-flt').forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
      triageState.filter = btn.dataset.filter;
      triageState.page = 1;
      renderTriageQueue();
    });
  });
  const srch = document.getElementById('triageSearch');
  if (srch) srch.addEventListener('input', debounce(() => { triageState.q = srch.value; triageState.page = 1; renderTriageQueue(); }, 180));
  const prevBtn = document.getElementById('triagePrev');
  const nextBtn = document.getElementById('triageNext');
  if (prevBtn) prevBtn.addEventListener('click', () => { triageState.page--; renderTriageQueue(); window.scrollTo({ top: 0, behavior: 'smooth' }); });
  if (nextBtn) nextBtn.addEventListener('click', () => { triageState.page++; renderTriageQueue(); window.scrollTo({ top: 0, behavior: 'smooth' }); });

  // Keyboard shortcuts (J/K next/prev card, 1 pass, 2 issue, E toggle lineage)
  document.addEventListener('keydown', e => {
    const tag = (e.target && e.target.tagName) || '';
    if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return;
    const panel = document.querySelector('.tab-panel.active');
    if (!panel) return;
    const cards = Array.from(panel.querySelectorAll('.case-card')).filter(c => c.style.display !== 'none');
    if (!cards.length) return;
    const k = e.key.toLowerCase();
    if (k === 'j' || k === 'k') {
      e.preventDefault();
      cards.forEach(c => c.classList.remove('is-active-kbd'));
      kbdFocusIdx = k === 'j' ? Math.min(cards.length - 1, kbdFocusIdx + 1) : Math.max(0, kbdFocusIdx - 1);
      cards[kbdFocusIdx].classList.add('is-active-kbd');
      cards[kbdFocusIdx].scrollIntoView({ behavior: 'smooth', block: 'center' });
    } else if ((k === '1' || k === '2') && kbdFocusIdx >= 0 && cards[kbdFocusIdx]) {
      const targetState = k === '1' ? 'ok' : 'issue';
      const chk = cards[kbdFocusIdx].querySelector(`.qa-chk[data-state="${targetState}"]`);
      if (chk) { chk.checked = !chk.checked; chk.dispatchEvent(new Event('change')); }
    } else if (k === 'e' && kbdFocusIdx >= 0 && cards[kbdFocusIdx]) {
      const det = cards[kbdFocusIdx].querySelector('.lineage-box');
      if (det) det.open = !det.open;
    }
  });

  // Live offline MOS calculator in Config Tab
  function initMosCalculator() {
    const mc = DATA.mosConfig;
    const bizSel = document.getElementById('mosBiz');
    if (!mc || !bizSel) return;
    const resInp = document.getElementById('mosRes');
    const brInp = document.getElementById('mosBr');
    const rttInp = document.getElementById('mosRtt');
    const lossInp = document.getElementById('mosLoss');
    const stallInp = document.getElementById('mosStall');
    const bufInp = document.getElementById('mosBuf');
    const outEl = document.getElementById('mosCalcOut');

    function calc() {
      const bid = bizSel.value;
      const prof = (mc.mapping || {})[bid];
      if (!prof) {
        outEl.innerHTML = `<strong>${esc(bid)}</strong> 为非关键业务（无 MOS 评分公式）。`;
        return;
      }
      const [w1, w2, g1, g2] = (mc.formula_groups || {})[prof] || [0.25, 0.05, 0.05, 0.25];
      const clip = x => Math.max(1.0, Math.min(5.0, x));
      const br = parseFloat(brInp.value) || 2000;
      const res = parseFloat(resInp.value) || 720;
      const rtt = parseFloat(rttInp.value) || 50;
      const loss = parseFloat(lossInp.value) || 0.001;
      const stall = parseFloat(stallInp.value) || 0.01;
      const buf = parseFloat(bufInp.value) || 1000;

      const brS = 5.0 / (1.0 + Math.exp(-br / 928.984));
      const resS = 5.0 / (1.0 + Math.exp(-res / 410.0));
      const rttS = 4.0 * Math.exp(-0.0035 * rtt) + 1.0;
      const lossS = 4.0 * Math.exp(-180.94 * loss) + 1.0;
      const stallS = 5.0 - 4.0 * stall;
      const bufS = 4.0 * Math.exp(-0.0003 * buf) + 1.0;

      let q = prof === 'P5' ? 4.5 : brS;
      if (prof !== 'P5' && res > 0) q = clip(5.0 - 4.0 * (w1 * (5.0 - q) + w2 * (5.0 - resS)));
      const v = clip(5.0 - 4.0 * (g1 * (5.0 - lossS) + g2 * (5.0 - stallS)));
      const iS = rttS;
      const wts = mc.weights || { quality: 1 / 3, interaction: 1 / 3, view: 1 / 3 };
      const total = clip(wts.quality * q + wts.interaction * iS + wts.view * v);
      const bMap = mc.baseline_by_package || { normal: 2.5, vip: 4.0, super_vip: 4.5 };
      const badges = [['标准档', bMap.normal], ['黄金VIP', bMap.vip], ['钻石SVIP', bMap.super_vip]].map(([n, b]) =>
        `<span class="pill ${total >= b ? 'ok' : 'err'}">${n}(≥${b}) ${total >= b ? '达标' : '不达标'}</span>`
      ).join(' ');
      outEl.innerHTML = `
        <div><span class="mos-score-big">${total.toFixed(3)}</span><code>${esc(prof)}</code>（w1=${w1}, w2=${w2}, g1=${g1}, g2=${g2}）</div>
        <div style="margin:5px 0;">质量分 Q=<strong>${q.toFixed(3)}</strong> ｜ 交互分 I=<strong>${iS.toFixed(3)}</strong>（缓冲参考=${bufS.toFixed(3)}） ｜ 观看分 V=<strong>${v.toFixed(3)}</strong></div>
        <div>${badges}</div>
      `;
    }
    [bizSel, resInp, brInp, rttInp, lossInp, stallInp, bufInp].forEach(el => { if (el) el.addEventListener('input', calc); });
    calc();
  }
  initMosCalculator();

  // Theme toggle & structured taxonomy export
  const themeBtn = document.getElementById('themeBtn');
  if (themeBtn) {
    themeBtn.addEventListener('click', () => {
      const cur = document.documentElement.getAttribute('data-theme');
      const nxt = cur === 'parchment' ? 'github' : 'parchment';
      document.documentElement.setAttribute('data-theme', nxt);
      themeBtn.textContent = nxt === 'parchment' ? '切换 GitHub 主题' : '切换暖阳米纸主题';
    });
  }
  const copyBtn = document.getElementById('copyNotesBtn');
  if (copyBtn) {
    copyBtn.addEventListener('click', () => {
      const grouped = {};
      Object.entries(marks).forEach(([cid, m]) => {
        if (m.status === 'issue' || (m.note && m.note.trim()) || m.tax) {
          const cat = m.tax || '未分类问题';
          grouped[cat] = grouped[cat] || [];
          grouped[cat].push(`- ${cid} [${m.status || 'note'}]: ${m.note || '标为问题'}`);
        }
      });
      const cats = Object.keys(grouped);
      const text = cats.length
        ? `质检问题清单（${RUN_ID}）：\n` + cats.map(c => `\n### ${c} (${grouped[c].length})\n` + grouped[c].join('\n')).join('\n')
        : '暂未标注新问题。';
      navigator.clipboard.writeText(text).then(() => {
        const old = copyBtn.textContent;
        const cnt = cats.reduce((a, c) => a + grouped[c].length, 0);
        copyBtn.textContent = cnt ? `已复制 ${cnt} 条问题` : '暂无批注';
        setTimeout(() => copyBtn.textContent = old, 1800);
      }).catch(() => alert(text));
    });
  }
})();
"""
