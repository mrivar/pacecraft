"""Shared shell for the sports pages: header/nav, styles, chart library.

Every page is a single self-contained HTML file (no CDN, no external JS). Data is
embedded as JSON and drawn client-side as inline SVG by the small `Chart` library
below, so charts resize with the window and get hover tooltips.
"""

import datetime
import html
import json

from config import CFG, MODULES

# Header nav in three groups: now and the plan · training and body · the long view.
# Two groups (agreed 2026-11-14): what you act on, and the pages that look back. Labels show in the phone menu.
# the page footer: where the data comes from (config.json → data_sources)
FOOTER = (f"Data: {CFG['data_sources']}. " if CFG.get("data_sources") else "") + "Definitions: docs/metrics.md; how to refresh: AGENTS.md."

NAV_GROUPS = [
    ("Train", [("index.html", "Overview"), ("plan.html", "Plan"), ("reviews.html", "Reviews")]),
    ("Analyse", [("load.html", "Load"), ("recovery.html", "Recovery"), ("fitness.html", "Fitness"), ("strength.html", "Strength"), ("races.html", "Races"),
                 ("history.html", "History")]),
]
# pages of the optional modules (config.py → MODULES, from config.json → sources): left out when the module is off
MODULE_PAGES = {"strength.html": "strength", "recovery.html": "recovery"}
# pages left out: not built, not in the header. pages/common.py adds those with nothing to show for this athlete (LEFT_OUT_WHY)
LEFT_OUT = {h for h, m in MODULE_PAGES.items() if m not in MODULES}


def nav_groups():
    """NAV_GROUPS without the pages left out."""
    return [(label, [(h, n) for h, n in g if h not in LEFT_OUT]) for label, g in NAV_GROUPS]

# The tab icon's colour per page (icon() below): the overview has the brand colour; the plan is black with a white outline
# (ICON_OUTLINED), so it stays visible on light and dark tabs alike.
ICON_COLOURS = {"load.html": "#2a78d6", "history.html": "#7a4f1d", "recovery.html": "#1baf7a", "plan.html": "#0b0b0b",
                "index.html": "#eb6834", "reviews.html": "#6250d6", "fitness.html": "#e34948", "races.html": "#eda100",
                "strength.html": "#57534e", "run.html": "#0891b2"}
ICON_OUTLINED = {"plan.html"}

CSS = r"""
:root{
  color-scheme:light;
  --bg:#fcfcfb; --card:#ffffff; --ink:#0b0b0b; --ink-2:#52514e; --ink-3:#7b7a75;
  --rule:#e6e5e0; --grid:#ecebe7; --soft:#f3f2ee;
  --s1:#2a78d6; --s2:#eb6834; --s3:#1baf7a; --s4:#eda100; --s5:#6250d6; --s6:#e34948;
  --z1:#86b6ef; --z2:#5598e7; --z3:#2a78d6; --z4:#1c5cab; --z5:#104281;
  --good:#0ca30c; --warn:#fab219; --bad:#d03b3b;
  --note:#2a78d6; --tip:#0ca30c; --caution:#d97706;
}
@media (prefers-color-scheme: dark){
  :root:where(:not([data-theme="light"])){
    color-scheme:dark;
    --bg:#1a1a19; --card:#222220; --ink:#ffffff; --ink-2:#c3c2b7; --ink-3:#8e8d85;
    --rule:#353532; --grid:#2c2c2a; --soft:#2a2a27;
    --s1:#3987e5; --s2:#d95926; --s3:#199e70; --s4:#c98500; --s5:#9085e9; --s6:#e66767;
    --z1:#184f95; --z2:#256abf; --z3:#3987e5; --z4:#6da7ec; --z5:#9ec5f4;
  }
}
:root[data-theme="dark"]{
  color-scheme:dark;
  --bg:#1a1a19; --card:#222220; --ink:#ffffff; --ink-2:#c3c2b7; --ink-3:#8e8d85;
  --rule:#353532; --grid:#2c2c2a; --soft:#2a2a27;
  --s1:#3987e5; --s2:#d95926; --s3:#199e70; --s4:#c98500; --s5:#9085e9; --s6:#e66767;
  --z1:#184f95; --z2:#256abf; --z3:#3987e5; --z4:#6da7ec; --z5:#9ec5f4;
}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.55 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
a{color:var(--s1)}
header.top{position:sticky;top:0;z-index:5;background:var(--bg);border-bottom:1px solid var(--rule)}
header.top .in{max-width:1080px;margin:0 auto;padding:10px 16px;display:flex;gap:14px;align-items:center;flex-wrap:nowrap}
header.top .brand{font-weight:650;letter-spacing:-.01em;display:inline-flex;align-items:center;gap:8px;color:inherit;text-decoration:none;border-radius:7px}
header.top .brand .mark{width:30px;height:30px;flex:none;margin:-4px 0}
header.top .brand,header.top .ptoggle{flex:none;white-space:nowrap}
header.top nav{display:flex;flex:none;gap:4px;align-items:center}
header.top nav .grp{display:contents} header.top nav .gl{display:none}
header.top .sp{flex:1}
header.top .navbtn{all:unset;display:none;cursor:pointer;font-weight:600;padding:5px 8px;border-radius:7px;white-space:nowrap}
header.top .navbtn:hover{background:var(--soft)} header.top .navbtn .chev{display:inline-block;margin-left:4px;font-size:11px;color:var(--ink-3);transition:transform .15s}
header.top.open .navbtn .chev{transform:rotate(180deg)}
/* .compact (NAV_JS, when the links don't fit on one row, e.g. phones): only the logo (still the link to the overview), and › page ▾ opens the links as a panel under the header */
header.top .in{position:relative}
header.top.compact .navbtn{display:inline-block} header.top.compact .brand{margin-right:-10px} header.top.compact .brand .wm{display:none} header.top.compact .in{gap:8px}
/* compact: Seasons / Years shrinks to the chosen one, a tap flips it (PERIOD_JS) */
header.top.compact .ptoggle button:not(.on){display:none} header.top.compact .ptoggle button.on:after{content:" ⇄";font-weight:400;color:var(--ink-3)}
header.top.compact nav{display:none;position:absolute;top:100%;left:0;right:0;flex-direction:column;align-items:stretch;gap:10px;
  padding:10px 16px 14px;background:var(--bg);border-bottom:1px solid var(--rule);box-shadow:0 8px 16px rgba(0,0,0,.08)}
header.top.compact.open nav{display:flex}
header.top.compact nav .grp{display:flex;flex-wrap:wrap;gap:4px} header.top.compact nav .gap{display:none}
header.top.compact nav .gl{display:block;flex-basis:100%;font-size:11.5px;font-weight:650;letter-spacing:.04em;text-transform:uppercase;color:var(--ink-3);margin:0 0 2px 9px}
p.updated{margin:0 0 8px;font-size:12.5px;color:var(--ink-3)}
/* the header is the same 1080 px on every page (agreed 2026-11-14), so it never moves between pages with and without the side index */
header.top nav .gap{flex:none;width:1px;height:18px;background:var(--rule);margin:0 6px}
header.top nav a{flex:none;color:var(--ink-2);text-decoration:none;padding:5px 9px;border-radius:7px;white-space:nowrap}
header.top nav a:hover{background:var(--soft)}
header.top nav a.on{color:var(--ink);background:var(--soft);font-weight:600}
/* every link reserves its bold width, so the links don't shift by a few px from page to page */
header.top nav a{display:inline-grid} header.top nav a::after{content:attr(data-t);font-weight:600;height:0;visibility:hidden;overflow:hidden}
header.top .theme{all:unset;cursor:pointer;width:30px;height:30px;display:grid;place-items:center;border-radius:7px;color:var(--ink-2);flex:none}header.top .theme:hover{background:var(--soft);color:var(--ink)} header.top .theme svg{width:17px;height:17px}
header.top .ptoggle{margin:0}
header.top .help{flex:none;min-width:26px;height:26px;padding:0 6px;border:1.5px solid var(--ink-3);border-radius:999px;display:grid;place-items:center;
  color:var(--ink-2);text-decoration:none;font-weight:650;font-size:13.5px;line-height:1}
header.top .help:hover,header.top .help.on{color:var(--ink);border-color:var(--ink)}
header.top .help.setup{border-color:var(--s1);color:var(--s1);font-size:12.5px;padding:0 9px;white-space:nowrap}
/* server mode (build/serve.py, SERVER_JS): the Refresh button and its panel, only when a page comes from the server */
header.top .srv{all:unset;cursor:pointer;width:30px;height:30px;display:grid;place-items:center;border-radius:7px;color:var(--ink-2);flex:none;position:relative}
header.top .srv:hover,header.top .srv[aria-expanded=true]{background:var(--soft);color:var(--ink)} header.top .srv svg{width:17px;height:17px}
header.top .srv.busy svg{animation:srvspin 1.1s linear infinite} header.top .srv.fail:after{content:"";position:absolute;top:5px;right:5px;width:7px;height:7px;border-radius:50%;background:var(--bad)}
@keyframes srvspin{to{transform:rotate(360deg)}} @media (prefers-reduced-motion:reduce){header.top .srv.busy svg{animation:none;color:var(--s1)}}
.srvp{position:absolute;top:100%;right:16px;width:min(390px,calc(100vw - 32px));background:var(--card);border:1px solid var(--rule);border-radius:10px;
  box-shadow:0 8px 24px rgba(0,0,0,.14);padding:12px 14px;font-size:13.5px;z-index:6}
.srvp[hidden]{display:none} .srvp .h{font-weight:650;margin-bottom:2px} .srvp .sub{color:var(--ink-3);font-size:12.5px}
.srvp .mode{border-top:1px solid var(--rule);margin-top:10px;padding-top:10px}
.srvp button{font:inherit;font-weight:600;cursor:pointer;border:1px solid var(--rule);background:var(--soft);color:var(--ink);border-radius:7px;padding:5px 12px}
.srvp button:hover:not(:disabled){border-color:var(--ink-3)} .srvp button:disabled{opacity:.5;cursor:default}
.srvp .row{display:flex;gap:10px;align-items:center;justify-content:space-between} .srvp .ok{color:var(--good)} .srvp .bad{color:var(--bad)}
.srvp pre{margin:10px 0 0;max-height:220px;overflow:auto;background:var(--bg);border:1px solid var(--rule);border-radius:7px;padding:8px;font-size:11.5px;line-height:1.45;white-space:pre-wrap;word-break:break-word}
main{max-width:1080px;margin:0 auto;padding:22px 16px 60px}
h1{font-size:28px;line-height:1.2;margin:6px 0 6px;letter-spacing:-.02em}
h2{font-size:21px;margin:42px 0 6px;letter-spacing:-.01em;padding-top:8px;border-top:1px solid var(--rule)}
h3{font-size:16px;margin:24px 0 6px}
p.lede{color:var(--ink-2);margin:0 0 18px;max-width:760px}
p.sub,.sub{color:var(--ink-2)}
.small{font-size:13px;color:var(--ink-3)}
.grid{display:grid;gap:12px}
.tiles{grid-template-columns:repeat(auto-fit,minmax(150px,1fr));margin:14px 0}
.tile{background:var(--card);border:1px solid var(--rule);border-radius:10px;padding:12px 14px}
.tile .label{font-size:12.5px;color:var(--ink-2)}
.tile .value{font-size:24px;font-weight:650;letter-spacing:-.01em;margin-top:2px}
.tile .foot{font-size:12px;color:var(--ink-3);margin-top:2px}
.tile.wait{background:none} .tile.wait .label,.tile.wait .value{color:var(--ink-3);font-weight:400} .tile.wait .value{opacity:.6}
.shoes{grid-template-columns:repeat(auto-fill,minmax(230px,1fr));margin:10px 0 6px}
.shoe{position:relative;border:1px solid var(--rule);border-radius:10px;padding:10px 12px 10px 16px;overflow:hidden}
.shoe:before{content:"";position:absolute;left:0;top:0;bottom:0;width:5px;background:var(--edge,var(--c));box-shadow:inset -1px 0 0 var(--ring,transparent)}
.shoe.retired{opacity:.62} .shoe .nm{font-weight:650} .shoe .md{font-size:12.5px;color:var(--ink-2)}
.shoe .km{font-size:22px;font-weight:650;margin-top:4px} .shoe .km small{font-size:12.5px;font-weight:400;color:var(--ink-3)}
.shoe .bar{height:6px;border-radius:3px;background:var(--soft);margin:4px 0 6px;overflow:hidden} .shoe .bar i{display:block;height:100%;background:var(--ink-3)}
.shoe .bar i.good{background:var(--good)} .shoe .bar i.warn{background:var(--warn)} .shoe .bar i.bad{background:var(--bad)}
.shoe .ft{font-size:12px;color:var(--ink-3);line-height:1.45} .shoe .alert{font-size:12.5px;font-weight:600;margin-top:4px}
.shoe .alert.warn{color:color-mix(in srgb,var(--warn) 70%,var(--ink))} .shoe .alert.bad{color:var(--bad)}
.card{background:var(--card);border:1px solid var(--rule);border-radius:12px;padding:14px 14px 10px;margin:14px 0}
.card h3{margin:0 0 2px}
.card .desc{color:var(--ink-2);font-size:13.5px;margin:0 0 8px}
.pill.tag-body{background:color-mix(in srgb,var(--caution) 16%,transparent);border-color:color-mix(in srgb,var(--caution) 45%,transparent);color:var(--ink)}
.pill.tag-signal{background:color-mix(in srgb,var(--s1) 16%,transparent);border-color:color-mix(in srgb,var(--s1) 45%,transparent);color:var(--ink)}
.pill.tag-test{background:color-mix(in srgb,var(--tip) 16%,transparent);border-color:color-mix(in srgb,var(--tip) 45%,transparent);color:var(--ink)}
.pill.tag-trail{background:color-mix(in srgb,var(--s4) 16%,transparent);border-color:color-mix(in srgb,var(--s4) 50%,transparent);color:var(--ink)}
.obs-legend{display:flex;flex-wrap:wrap;gap:6px 10px;margin:0 0 6px} .obs-legend .grp{white-space:nowrap;font:inherit;color:inherit;background:none;border:1px solid var(--rule);border-radius:999px;padding:2px 9px 2px 3px;cursor:pointer} .obs-legend .grp:hover{border-color:var(--ink-3)} .obs-legend .grp[aria-pressed=true]{border-color:var(--ink-3);background:var(--card)}
.obs-in{margin:8px 0 2px;font-size:13px;display:flex;flex-wrap:wrap;gap:4px 12px;align-items:baseline} .obs-in a.obs-jump{color:var(--ink-2);text-decoration:none} .obs-in a.obs-jump:hover{color:var(--ink);text-decoration:underline}
@keyframes obsflash{0%{box-shadow:0 0 0 3px color-mix(in srgb,var(--s1) 55%,transparent)}100%{box-shadow:0 0 0 3px transparent}} .card.flash{animation:obsflash 2.2s ease-out} .card.obs,.card.review{scroll-margin-top:72px}
.card.obs{padding:12px 14px 4px} .card.obs.tag-body{border-left:2px solid color-mix(in srgb,var(--caution) 60%,transparent)} .card.obs.tag-signal{border-left:2px solid color-mix(in srgb,var(--s1) 60%,transparent)} .card.obs.tag-test{border-left:2px solid color-mix(in srgb,var(--tip) 60%,transparent)} .card.obs h3{font-size:15.5px;margin:0 0 2px}
ul.wnote{margin:4px 0;padding:0;list-style:none} ul.wnote>li{margin:3px 0;line-height:1.5} ul.wnote b{color:var(--ink)} ul.wnote ul{margin:2px 0 4px;padding-left:18px;list-style:disc} ul.wnote ul>li{margin:1px 0} .wnote-rv{display:block;margin-top:2px} div.wknote{margin:6px 0} @media (max-width:720px){.wnote-wrap{max-width:calc(100vw - 150px)}}
.card.obs p{margin:6px 0 8px;font-size:14px;line-height:1.5;color:var(--ink-2)} .card.obs p b{color:var(--ink)} .card.obs ul.obs-pts{margin:6px 0 10px;padding-left:18px;font-size:14px;line-height:1.5;color:var(--ink-2)} .card.obs ul.obs-pts>li{margin:3px 0} .card.obs ul.obs-pts ul{margin:2px 0;padding-left:18px} .card.obs ul.obs-pts b{color:var(--ink)}
.chart{width:100%;position:relative}
.chart svg{display:block;width:100%;overflow:visible}
.chart svg text{fill:var(--ink-3);font-size:11.5px}
.chart svg .lbl{fill:var(--ink-2);font-size:12px}
.chart .axis line,.chart .gridl{stroke:var(--grid);stroke-width:1}
.legend{display:flex;flex-wrap:wrap;gap:6px 14px;font-size:12.5px;color:var(--ink-2);margin:2px 0 6px}
.legend span{display:inline-flex;align-items:center;gap:6px}
.legend i{display:inline-block;width:14px;height:3px;border-radius:2px}
.legend i.sq{width:10px;height:10px;border-radius:3px}
.legend i.dot{width:9px;height:9px;border-radius:50%}
.toggle{display:inline-flex;border:1px solid var(--rule);border-radius:8px;overflow:hidden;margin:0 0 8px}
.toggle button{all:unset;cursor:pointer;padding:4px 10px;font-size:12.5px;color:var(--ink-2)}
.toggle button.on{background:var(--soft);color:var(--ink);font-weight:600}
.toggle.tabs{margin:20px 0 4px}.toggle.tabs button{padding:6px 16px;font-size:14px}
/* routines (plan.html → Gym): exercise rows, name + sets on one line and the note under it; three columns on a wide card */
.routine{container-type:inline-size}
.routine h3 .small{font-weight:400}
.routine p.ri{margin:4px 0 6px;font-size:14px;color:var(--ink-2)}
.routine ol.ex{list-style:none;margin:4px 0 6px;padding:0}
.routine ol.ex li{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:2px 12px;padding:8px 0;border-top:1px solid var(--grid)}
.routine .en{font-weight:600}
.routine .sr{white-space:nowrap;text-align:right;font-variant-numeric:tabular-nums}
.routine .nt{grid-column:1/-1;font-size:13.5px;color:var(--ink-2);line-height:1.45}
@container (min-width:720px){.routine ol.ex li{grid-template-columns:minmax(0,15rem) 10.5rem minmax(0,1fr)}.routine .sr{text-align:left}.routine .nt{grid-column:auto;font-size:14px}}
.routine details.rr{margin:6px 0 4px}.routine details.rr summary{font-size:13px;color:var(--ink-2)}.routine details.rr ul{margin:6px 0 4px;padding-left:20px;font-size:14px}
.rpick{margin:12px 0 0}.rpick button{padding:6px 12px;font-size:14px}

.liftpick{margin:0 0 8px}.liftpick .toggle{margin:0 0 4px;align-items:center}.liftpick .lg{width:74px;flex:none;font-size:12px;color:var(--ink-3)}.liftpick button.old{opacity:.6}.liftpick small{color:var(--ink-3);font-weight:400}
.toggle.wrap{display:flex;flex-wrap:wrap;gap:2px;border:0;overflow:visible}.toggle.wrap button{border:1px solid var(--rule);border-radius:6px}
p.where{font-size:15px;margin:16px 0 0}
details.blk>summary{font-size:15px;color:var(--ink)} details.blk>summary .small{margin-left:4px} details.blk[open]>summary{margin-bottom:8px}
details.earlier{margin:0 0 10px} a.nolink{text-decoration:none;color:inherit} table.plan .score{margin-top:4px;cursor:pointer}
#tip{position:fixed;pointer-events:none;z-index:20;background:var(--card);color:var(--ink);border:1px solid var(--rule);
  border-radius:8px;padding:7px 9px;font-size:12.5px;box-shadow:0 4px 18px rgba(0,0,0,.14);display:none;max-width:280px}
#tip .t{color:var(--ink-2);font-size:12px;margin-bottom:3px}
#tip .s{color:var(--ink-3);font-size:11px;margin:-2px 0 4px}
#tip .r{display:flex;align-items:center;gap:7px;white-space:nowrap}
#tip .r i{width:12px;height:3px;border-radius:2px;display:inline-block}
#tip .r b{font-weight:650}
table{border-collapse:collapse;width:100%;font-size:13.5px}
th,td{text-align:left;padding:6px 8px;border-bottom:1px solid var(--rule);vertical-align:top}
th{color:var(--ink-2);font-weight:600;font-size:12.5px}
td:first-child{white-space:nowrap}
td.n,th.n{text-align:right;font-variant-numeric:tabular-nums}
.tablewrap{overflow-x:auto}
.cutguide td:first-child{white-space:normal;width:38%}
details{margin:6px 0 2px}
details summary{cursor:pointer;color:var(--ink-3);font-size:12.5px}
.box{border-left:3px solid var(--note);background:var(--soft);border-radius:0 10px 10px 0;padding:10px 14px;margin:14px 0}
.box.tip{border-left-color:var(--tip)} .box.warn{border-left-color:var(--caution)} .box.abs{border-left-color:var(--ink-3)}
.box .bt{font-weight:650;margin-bottom:2px}
.box p{margin:4px 0} .box ul{margin:4px 0;padding-left:20px}
.pill{display:inline-block;font-size:11.5px;padding:1px 7px;border-radius:20px;background:var(--soft);color:var(--ink-2);border:1px solid var(--rule)}
.st{display:inline-flex;align-items:center;gap:5px}
.st:before{content:"";width:8px;height:8px;border-radius:50%;background:var(--ink-3)}
.st.good:before{background:var(--good)} .st.warn:before{background:var(--warn)} .st.bad:before{background:var(--bad)}
.two{grid-template-columns:repeat(auto-fit,minmax(320px,1fr))}
.goals{display:flex;gap:8px;flex-wrap:wrap;margin:8px 0 4px}
.goal{border:1px solid var(--rule);border-radius:9px;padding:6px 10px;font-size:13px;background:var(--card)}
.goal b{font-weight:650} a.goal{color:inherit;text-decoration:none} a.goal:hover{border-color:var(--ink-3)}
.goal.more{display:none;color:var(--ink-2);text-decoration:none}
@media (max-width:640px){.goal.extra{display:none}.goal.more{display:inline-block}}  /* plan.html: the next races, the rest on races.html */
/* plan.html: the weeks as a table, or one at a time on phones (PHONE_JS in pages/plan.py) */
.on-phone{display:none} @media (max-width:760px){.on-desk{display:none}.on-phone{display:block}}
.howto{margin:0 0 14px} .howto>summary{font-size:14px;color:var(--ink-2)}
.pg{display:flex;align-items:center;justify-content:space-between;gap:10px;margin:0 0 10px}
.pg button{font:inherit;color:var(--ink);background:var(--card);border:1px solid var(--rule);border-radius:10px;cursor:pointer;min-height:44px} .pg .nav{width:44px;font-size:22px;line-height:1} .pg button:disabled{opacity:.3;cursor:default}
.pg .mid{display:flex;align-items:center;gap:10px;font-weight:600} .pg .back{padding:0 12px;font-size:14px;font-weight:500;color:var(--s1)} .pg [hidden],.pw[hidden]{display:none}
.pw{background:var(--card);border:1px solid var(--rule);border-radius:12px;padding:12px 14px} .pw.now{border:2px solid var(--s2)}
.pw .hd{display:flex;gap:6px;align-items:center;flex-wrap:wrap} .pw .km{margin-left:auto;font-size:14px;color:var(--ink-2);white-space:nowrap} .pw .blkn{display:flex;align-items:center;justify-content:space-between;min-height:24px}
.strip{display:grid;grid-template-columns:repeat(7,1fr);gap:4px;margin:8px 0 10px} .strip .c{background:var(--soft);border-radius:7px;padding:4px 2px 6px;text-align:center;min-height:58px}
.strip .c.ok{box-shadow:inset 0 -3px 0 var(--good)} .strip .c.miss{box-shadow:inset 0 -3px 0 var(--bad)} .strip i{display:block;font-style:normal;font-size:11.5px;color:var(--ink-3)} .strip .today i{color:var(--ink);font-weight:700}
.strip span{display:block;font-size:12.5px;font-weight:650;margin:2px 4px 0;border-left:3px solid var(--ink-3)} .strip .easy{border-color:var(--s1)} .strip .long{border-color:var(--s3)} .strip .quality,.strip .team{border-color:var(--s2)} .strip .race{border-color:var(--s4)} .strip .legs,.strip .gym{border-color:var(--s5)}
.pw .row{display:grid;grid-template-columns:40px minmax(0,1fr);gap:8px;padding:8px 0;border-top:1px solid var(--rule);font-size:14px} .pw .dy{font-weight:600} .pw .dy span{display:block;font-weight:400;font-size:13px;color:var(--ink-3)} .pw .row.today .dy{color:var(--s2)}
.pw .chip b{display:inline;font-size:14px;color:var(--ink);margin-right:5px} .pw .done,.pw .miss{padding-left:9px} .pw .nt{border-top:1px solid var(--rule);padding-top:8px} .pw .wnote-wrap{max-width:none}
section[data-tab]>p.lede:first-child{margin-top:16px} details.wnote-fold{margin:0} details.wnote-fold>summary{line-height:1.5}
.wk{display:grid;grid-template-columns:repeat(7,minmax(0,1fr));gap:6px}
.wk .d{background:var(--card);border:1px solid var(--rule);border-radius:9px;padding:7px 8px;min-height:84px;font-size:12.5px}
.wk .d .dn{font-size:11.5px;color:var(--ink-3);font-weight:600;margin-bottom:4px}
.chip{display:block;border-left:3px solid var(--ink-3);padding:1px 0 1px 6px;margin:3px 0;line-height:1.35}
.chip b{font-weight:650;font-size:11.5px;display:block;color:var(--ink-2)}
.chip.easy{border-color:var(--s1)} .chip.long{border-color:var(--s3)} .chip.quality{border-color:var(--s2)}
.chip.race{border-color:var(--s4)} .chip.legs,.chip.gym{border-color:var(--s5)} .chip.team{border-color:var(--s2)} .chip.rest{border-color:var(--rule);color:var(--ink-3)}
tr.now td{background:var(--soft)} tr.now td:first-child{box-shadow:inset 3px 0 var(--s2)}
.plan{table-layout:fixed;min-width:860px} .plan td{font-size:12.5px} .plan th:first-child{width:9%} .plan th:nth-child(3){width:19%}
.plan td:first-child .pill{display:block;width:fit-content;margin:2px 0}  /* under the date: beside it, a long label ran into Monday */
@media (max-width:760px){.wk{grid-template-columns:1fr 1fr}.wk .d{min-height:0}}
.bullets{display:grid;gap:12px;margin:6px 0 8px}
.bullet{display:grid;grid-template-columns:120px 1fr 78px;gap:10px;align-items:center;font-size:13px}
.bullet .nm{color:var(--ink-2)} .bullet .v{white-space:nowrap;font-weight:650;font-variant-numeric:tabular-nums}
.bullet .tr{position:relative;height:22px;background:var(--soft);border-radius:6px}
.bullet .band{position:absolute;top:0;bottom:0;border:1.5px dashed var(--ink-2);border-radius:5px}
.bullet .fine{position:absolute;top:0;bottom:0;background:color-mix(in srgb,var(--ink-2) 16%,transparent)}
.bullet .fine.lo{border-radius:5px 0 0 5px} .bullet .fine.hi{border-radius:0 5px 5px 0}
.bullet .bar{position:absolute;left:0;top:6px;height:10px;border-radius:0 4px 4px 0}
.bullet .tk{position:absolute;top:24px;font-size:11px;color:var(--ink-3);transform:translateX(-50%)}
.bullet .v small{font-size:12px;font-weight:500;color:var(--ink-2);margin-left:2px} .bullet .v small.off{font-weight:650;color:color-mix(in srgb,var(--s2) 78%,var(--ink))}
.bullets .axis{display:grid;grid-template-columns:120px 1fr 78px;gap:10px;font-size:11px;color:var(--ink-3)}
.bullets .axis div{display:flex;justify-content:space-between}
@media (max-width:560px){.bullet,.bullets .axis{grid-template-columns:92px 1fr 72px}}
.bstrip{display:grid;gap:8px;margin:10px 0 4px}
.bs-row{display:grid;grid-template-columns:76px 1fr;gap:10px;align-items:center;font-size:13px}
.bs-row .nm{color:var(--ink-2)}
.bs-row .tr{position:relative;height:22px;background:var(--soft);border-radius:6px;overflow:hidden}
.bs-row .act{position:absolute;top:3px;bottom:3px;border-radius:3px;opacity:.85}
.bs-row .blk{position:absolute;top:2px;bottom:2px;border:1.5px dashed var(--ink-3);border-radius:4px;min-width:3px;box-sizing:border-box;background:var(--card)}
.bs-row .blk i{position:absolute;top:2px;bottom:2px;width:2px;margin-left:-1px}
.bs-row .nod{position:absolute;top:0;bottom:0;background:repeating-linear-gradient(135deg,var(--rule) 0 3px,transparent 3px 7px)}
.bs-axis .tr{height:16px;background:none;overflow:visible;border-left:1px solid var(--rule)}
.bs-axis .tr span{position:absolute;top:0;font-size:11px;color:var(--ink-3);padding-left:4px;border-left:1px solid var(--rule);height:16px;line-height:16px}
.bs-key{font-size:12px;color:var(--ink-3);margin:2px 0 0 86px} .bs-key .k{display:inline-block;width:14px;height:10px;border-radius:2px;vertical-align:-1px;margin:0 3px 0 10px}
.bs-key .k:first-child{margin-left:0} .bs-key .k.act{background:var(--ink-3);opacity:.85} .bs-key .k.blk{border:1.5px dashed var(--ink-3);box-sizing:border-box} .bs-key .k.nod{background:repeating-linear-gradient(135deg,var(--ink-3) 0 2px,transparent 2px 5px)}
.bs-key .k.tick{width:2px;background:var(--ink-3)}
.bsub{font-size:12px;color:var(--ink-3);margin-top:2px;max-width:260px;min-width:170px;white-space:normal}
@media (max-width:560px){.bs-row{grid-template-columns:62px 1fr}.bs-key{margin-left:0}}
.done,.miss{display:block;font-size:12px;color:var(--ink-2);margin-top:3px}
.done:before{content:"✓ ";color:var(--good);font-weight:700} .done i{font-style:normal;white-space:nowrap} .miss:before{content:"✗ ";color:var(--bad);font-weight:700}
.wk .d.today{border-color:var(--ink-3)}
.wkblock{padding:10px 12px;margin:8px -12px 0;border-radius:10px} .wkblock.now{background:var(--soft);box-shadow:inset 3px 0 var(--s2)}
.wkblock h4{margin:0 0 8px;font-size:14px} .wkblock h4 .small{font-weight:400;margin-left:6px} .wkblock > p.small{margin:8px 0 0}
.cal-nav{display:flex;align-items:center;gap:10px;margin:2px 0 8px}.cal-nav b{font-size:15px;min-width:130px;text-align:center}
.cal-nav button{all:unset;cursor:pointer;width:28px;height:28px;text-align:center;line-height:26px;font-size:18px;border:1px solid var(--rule);border-radius:8px;color:var(--ink-2)}
.cal-nav button:disabled{opacity:.3;cursor:default}
.cal-nav .cal-today{width:auto;padding:0 10px;font-size:12.5px;margin-left:4px}
.cal-det .mv{display:block;font-size:12px;color:var(--ink-3);margin-top:3px}.cal-det .mv:before{content:"↷ "}
.cal-g{display:grid;grid-template-columns:repeat(7,minmax(0,1fr)) 92px;gap:4px}
.cal-h{font-size:11.5px;color:var(--ink-3);font-weight:600;padding:0 2px}
.cal-d,.cal-w{all:unset;box-sizing:border-box;background:var(--card);border:1px solid var(--rule);border-radius:8px;padding:4px 5px;min-height:74px;font-size:11.5px;cursor:pointer;display:flex;flex-direction:column;gap:1px;min-width:0;overflow:hidden}
.cal-d:hover,.cal-w:hover{border-color:var(--ink-3)} .cal-d.sel,.cal-w.sel{outline:2px solid var(--ink-3);outline-offset:-1px}
.cal-d .dn{font-size:11.5px;color:var(--ink-3);font-weight:600;display:flex;align-items:center;gap:3px}
.cal-d.today{border-color:var(--ink-2)} .cal-d.today .dn{color:var(--ink)}
.cal-d.out{opacity:.45} .cal-d.ok{background:color-mix(in srgb,var(--good) 7%,var(--card))} .cal-d.part{background:color-mix(in srgb,var(--warn) 9%,var(--card))} .cal-d.no{background:color-mix(in srgb,var(--bad) 8%,var(--card))}
.rd{width:5px;height:5px;border-radius:50%;margin-left:auto;opacity:.6;background:var(--ink-3)} .rd.good{background:var(--good)} .rd.warn{background:var(--warn)} .rd.bad{background:var(--bad)}
.cal-race{font-size:10px}
.ci{display:block;border-left:3px solid var(--ink-3);padding-left:4px;line-height:1.3;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;color:var(--ink-2)}
.ci b{display:none;font-weight:650} .ci i{font-style:normal}
.ci.easy{border-color:var(--s1)} .ci.long{border-color:var(--s3)} .ci.quality,.ci.team{border-color:var(--s2)} .ci.race{border-color:var(--s4)}
.ci.legs,.ci.gym{border-color:var(--s5)} .ci.upper{border-color:var(--s5)} .ci.other{border-color:var(--s4)} .ci.run{border-color:var(--s1)}
.ci.todo{opacity:.55;border-left-style:dashed}
.cal-d .ci.hot{padding-bottom:3px}.cal-d .ci.hot i,.cal-det .done.hot{text-decoration:underline wavy;text-underline-offset:2px;text-decoration-thickness:1px}.cal-d:has(.rd.warn) .ci.hot i,.cal-det .done.hot{text-decoration-color:var(--warn)} .cal-d:has(.rd.bad) .ci.hot i{text-decoration-color:var(--bad)}
@media (max-width:760px){.cal-d .ci.hot b{text-decoration:underline wavy;text-underline-offset:2px;text-decoration-thickness:1px;text-decoration-color:var(--warn)}.cal-d:has(.rd.bad) .ci.hot b{text-decoration-color:var(--bad)}} .ci.moved{color:var(--ink-3)} .ci.done:before{content:"✓";color:var(--good);font-weight:700;margin-right:2px}
.ci.miss{text-decoration:line-through;color:var(--ink-3)} .ci.miss:before{content:"✗";color:var(--bad);font-weight:700;margin-right:2px;display:inline-block;text-decoration:none}
.cal-w{background:var(--soft);justify-content:center;gap:2px} .cal-w.now{box-shadow:inset 3px 0 var(--s2)}
.cal-w .km{font-size:15px;font-weight:650;font-variant-numeric:tabular-nums} .cal-w .km small{font-size:11px;font-weight:400;color:var(--ink-3)} .cal-w .tg{font-size:11px;color:var(--ink-3)}
.cal-det .cal-x{margin-top:10px;padding:8px 12px;border-radius:10px;background:var(--soft)} .cal-det h4{margin:0 0 4px;font-size:14px} .cal-det .wkblock{margin:0;padding:0}
.cal-det .wk1{font-size:12.5px} .cal-det .chip{display:block}
.cal-key{margin:8px 0 0} .cal-key b{font-weight:650} .cal-stale{margin:0 0 8px;color:var(--ink-3)}
@media (max-width:760px){.cal-g{grid-template-columns:repeat(7,minmax(0,1fr));gap:3px}.cal-wh{display:none}
  .cal-w{grid-column:1/-1;min-height:0;flex-direction:row;align-items:baseline;gap:8px;padding:3px 8px;margin-bottom:4px}.cal-w .km{font-size:13px}
  .cal-d{min-height:52px;padding:3px;font-size:10.5px}.ci{padding-left:2px;border-left-width:2px}.ci b{display:inline}.ci i{display:none}
  .ci.done:before,.ci.miss:before{content:none}.ci.done b{color:var(--ink)}.ci.miss b{color:var(--bad)}}
.links{grid-template-columns:repeat(auto-fit,minmax(190px,1fr))} a.tile{text-decoration:none;color:inherit} a.tile:hover{border-color:var(--ink-3)}
.racecards{grid-template-columns:repeat(auto-fit,minmax(210px,1fr));margin:10px 0 6px} .racecards .foot{font-size:12.5px;color:var(--ink-2);margin-top:4px} .racecards .foot b{color:var(--ink)}
.planwrap{display:grid;gap:4px 24px;align-items:start} @media (min-width:900px){.planwrap{grid-template-columns:minmax(0,1fr) minmax(0,400px)}} .planwrap .tablewrap{margin:4px 0}
.tile .value.sm{font-size:17px}
.tile .value .mix{white-space:nowrap;font-size:.85em;font-weight:500} .tile .value .mix b{font-weight:750}
.review h4{font-size:14px;margin:14px 0 4px} .review .grid{align-items:start} .three{grid-template-columns:repeat(auto-fit,minmax(300px,1fr))}
ul.follow{list-style:none;padding-left:0} ul.follow li{margin:6px 0}
.card.review details summary{color:var(--ink-2);font-size:13.5px}
/* page index: sticky sidebar on wide screens, chip bar under the header otherwise */
.layout{max-width:1080px;margin:0 auto}
.layout>main{max-width:none;margin:0}
aside.toc{display:none}
.tocbar{position:sticky;top:var(--hh,56px);z-index:4;background:var(--bg);border-bottom:1px solid var(--rule)}
.tocbar .in{max-width:1080px;margin:0 auto;padding:7px 16px;display:flex;gap:6px;overflow-x:auto;scrollbar-width:none}
.tocbar .in::-webkit-scrollbar{display:none}
.tocbar a{flex:none;font-size:12.5px;padding:3px 10px;border:1px solid var(--rule);border-radius:20px;color:var(--ink-2);text-decoration:none;white-space:nowrap}
.tocbar a.on{color:var(--ink);background:var(--soft);font-weight:600;border-color:var(--ink-3)}
h2,[data-toc],.card[id]{scroll-margin-top:calc(var(--hh,56px) + 56px)}
@media (min-width:1280px){
  .layout.toc{display:grid;grid-template-columns:200px minmax(0,1080px);gap:12px;max-width:1308px;padding-left:16px}
  .tocbar{display:none} h2,[data-toc],.card[id]{scroll-margin-top:calc(var(--hh,56px) + 16px)}
  aside.toc{display:block;position:sticky;top:var(--hh,56px);align-self:start;max-height:calc(100vh - var(--hh,56px));overflow:auto;padding:30px 0 20px;font-size:13px}
}
aside.toc .h{font-size:11.5px;font-weight:650;color:var(--ink-3);letter-spacing:.04em;margin:0 0 6px 10px}
aside.toc a{display:block;color:var(--ink-2);text-decoration:none;padding:4px 10px;border-left:2px solid var(--rule);line-height:1.35}
aside.toc a:hover{color:var(--ink)}
aside.toc a.sub{padding-left:22px;font-size:12.5px}
/* .few: a tab with one section has no chips; .tabbed: the page's tabs have scrolled away, so the bar starts with a menu of them (TAB_JS) */
.tocbar .tabmenu{display:none}
@media (max-width:1279px){.tocbar.few:not(.tabbed){display:none} .tocbar.few .in{visibility:hidden}
  .tocbar.tabbed{display:flex;align-items:center} .tocbar.tabbed .in{flex:1;min-width:0;padding-left:8px}
  .tocbar.tabbed .tabmenu{display:block;flex:none;margin-left:16px;max-width:45vw;font:600 13px/1.4 inherit;font-family:inherit;color:var(--ink);background:var(--soft);border:1px solid var(--ink-3);border-radius:8px;padding:4px 6px}}
aside.toc a[hidden],.tocbar a[hidden]{display:none}  /* entries of a hidden tab (TAB_JS) */
aside.toc a.on{color:var(--ink);border-left-color:var(--s2);font-weight:600}
/* review cards */
.review p.verdict{font-weight:600;font-size:15.5px;margin:8px 0 4px}
.rhead{display:flex;gap:14px;align-items:center;margin:0 0 4px}
.rhead h3{margin:0}
.rhead .sub{font-size:13px;color:var(--ink-2)}
.rhead .parts{font-size:12.5px;color:var(--ink-2);font-variant-numeric:tabular-nums}
.rhead .lost{font-size:12px;color:var(--ink-3)}
svg.ring{flex:none;width:58px;height:58px}
svg.ring .n{font-size:18px;font-weight:700;fill:var(--ink)} svg.ring .n3{font-size:15px}
.rhead+p.verdict{margin-top:12px}
a.hint{color:inherit;text-decoration:none;border-bottom:1px dotted var(--ink-3)}
#runs-legend,#score-legend,#summary-legend{scroll-margin-top:calc(var(--hh,56px) + 56px)}
.reading>div{margin:0 0 14px}.reading p{margin:3px 0}.reading ul{margin:4px 0;padding-left:20px}.reading li{margin:2px 0}
button.score{font-family:inherit;color:inherit;line-height:inherit} button[data-pop].score{cursor:pointer} button[data-pop].score:hover{background:var(--soft)}
.pop{position:absolute;z-index:40;width:350px;max-width:calc(100vw - 20px);background:var(--card);color:var(--ink);border:1px solid var(--rule);border-radius:12px;padding:13px 15px;box-shadow:0 8px 30px rgba(0,0,0,.2)}
.pop.sheet{position:fixed;left:0;right:0;bottom:0;width:auto;max-width:none;max-height:75vh;overflow:auto;border-radius:16px 16px 0 0;padding:16px 18px 24px}
.rt{font-size:14px} .rt ul{margin:6px 0;padding-left:18px} .rt p{margin:9px 0 0} .rp{display:grid;grid-template-columns:78px 1fr 48px;gap:10px;align-items:center;margin:5px 0;max-width:460px} .rp i{display:block;height:8px;border-radius:5px;background:var(--soft);overflow:hidden} .rp u{display:block;height:100%;background:var(--s1)} .rp b{text-align:right}
.rk{margin-top:10px;max-width:460px} .rk>div{display:grid;grid-template-columns:54px 1fr 48px;gap:0 10px;padding:3px 0;border-top:1px solid var(--rule)} .rk>b{display:block;margin-bottom:3px} .rk div b{text-align:right} .rk .ok{color:var(--ink-3);font-weight:400} .rk em{grid-column:2/4;font-style:normal;font-size:12.5px;color:var(--ink-3)}
.rn{display:inline-block;min-width:130px;white-space:normal} .zk{display:inline-flex;gap:2px;vertical-align:0} .zk i{width:14px;height:8px;border-radius:2px} a.runl{color:inherit;text-decoration-color:var(--ink-3);text-underline-offset:2px}
#run .crumb{font-size:13px;color:var(--ink-3);margin:0} #run .lede{margin-bottom:8px} #run details.card>summary{cursor:pointer}
.hero{display:flex;gap:8px 22px;align-items:center;flex-wrap:wrap;margin:6px 0} .hero .big{font-size:50px;font-weight:700;letter-spacing:-.03em;line-height:1.05} .hero .win{font-size:14.5px;color:var(--ink-2)}
.lks{display:flex;flex-wrap:wrap;gap:7px;margin:10px 0} .lk{font-size:13px;text-decoration:none;border:1px solid var(--rule);border-radius:20px;padding:3px 11px;background:var(--card);color:var(--ink)} .lk:hover{background:var(--soft)}
dl.ob{margin:0;display:grid;grid-template-columns:110px 1fr;gap:8px 14px;font-size:14.5px} .ob dt{font-weight:650} .ob dd{margin:0} .ob ul{margin:0;padding-left:17px} @media (max-width:640px){dl.ob{grid-template-columns:1fr;gap:2px} .ob dd{margin-bottom:9px}}
/* run.html: two columns, the map and what follows it */
.duo{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:14px;margin:14px 0} .duo>.card,.stack>.card{margin:0} .duo.w{grid-template-columns:minmax(0,1.15fr) minmax(0,1fr)} .stack{display:grid;gap:14px;align-content:start}
.key{display:grid;grid-template-columns:repeat(auto-fit,minmax(270px,1fr));gap:6px 22px} .key p{margin:3px 0 8px;font-size:14px;color:var(--ink-2)} .key p b{color:var(--ink)} .key details{grid-column:1/-1;border-top:1px solid var(--rule);padding:8px 0 4px} .key summary{cursor:pointer;font-size:13.5px;color:var(--ink-2)} .key dl.ob{margin-top:10px}
.key>div>b::before{content:"";display:inline-block;width:8px;height:8px;border-radius:50%;margin-right:7px;background:var(--s1)} .key .g::before{background:var(--good)} .key .w::before{background:var(--caution)}
.mapc{display:flex;flex-direction:column} .mh{display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap} .seg{display:inline-flex;border:1px solid var(--rule);border-radius:8px;overflow:hidden} .seg button{all:unset;cursor:pointer;font-size:12.5px;padding:3px 9px;color:var(--ink-2)} .seg button[aria-pressed="true"]{background:var(--soft);color:var(--ink);font-weight:600} .seg button:focus-visible,.zoom button:focus-visible,.pick tr:focus-visible{outline:2px solid var(--s1);outline-offset:-2px}
#c-map{--road:#fff;--park:#dcebd3;--water:#c5dcee;position:relative;flex:1;min-height:400px;border-radius:8px;overflow:hidden;background:var(--soft);touch-action:pan-y} #c-map svg{position:absolute;inset:0;width:100%;height:100%;cursor:grab;user-select:none;-webkit-user-select:none} #c-map svg.drag{cursor:grabbing} #c-map path{fill:none;vector-effect:non-scaling-stroke;stroke-linecap:round;stroke-linejoin:round}
:root[data-theme="dark"] #c-map{--road:#45453f;--park:#26352a;--water:#22384a} @media (prefers-color-scheme:dark){:root:where(:not([data-theme="light"])) #c-map{--road:#45453f;--park:#26352a;--water:#22384a}}
#c-map text{font-size:11px;fill:var(--ink-2);paint-order:stroke;stroke:var(--soft);stroke-width:3px;stroke-linejoin:round;pointer-events:none} #c-map .mk{pointer-events:none} #c-map .mk text{stroke:none;font-size:11.5px;fill:var(--ink)}
.zoom{position:absolute;right:8px;top:8px;display:grid;border:1px solid var(--rule);border-radius:8px;overflow:hidden;background:var(--card)} .zoom button{all:unset;cursor:pointer;width:32px;height:32px;text-align:center;font-size:18px;line-height:32px} .zoom button+button{border-top:1px solid var(--rule)} .zoom button:hover{background:var(--soft)}
.mapf{display:flex;justify-content:space-between;gap:2px 10px;flex-wrap:wrap;margin:6px 0 2px} .mapf a{color:inherit}
.kms2{display:grid;grid-template-columns:1fr 1fr;gap:0 28px} .kms2 table{table-layout:fixed} .pick td,.pick th{padding-left:6px;padding-right:6px} .pick tbody tr{cursor:pointer} .pick tbody tr:hover{background:var(--soft)} .pick tbody tr.on{background:color-mix(in srgb,var(--s1) 14%,transparent)}
.linked{position:relative} .linked>.cur,.linked>.sel{position:absolute;pointer-events:none} .linked>.cur{width:0;border-left:1.5px solid var(--ink-2)} .linked>.sel{background:var(--s1);opacity:.12}
@media (max-width:820px){.duo,.duo.w,.kms2{grid-template-columns:minmax(0,1fr)} .kms2>:last-child thead{display:none} #c-map{min-height:0;flex:none;height:clamp(400px,62vw,520px)}} @media (max-width:560px){.pick td,.pick th{padding-left:3px;padding-right:3px}}
.zb{display:flex;gap:2px;height:12px;border-radius:6px;overflow:hidden;margin:6px 0} .two{display:grid;grid-template-columns:1fr 1fr;gap:12px;align-items:start;margin:14px 0} .two>.card{margin:0} @media (max-width:640px){.two{grid-template-columns:1fr}}
.up{color:var(--good)} .dn{color:var(--caution)} .pn{display:flex;justify-content:space-between;gap:14px;font-size:13.5px;margin:26px 0 8px}
.score{font-size:13px;font-weight:650;padding:1px 9px 1px 7px;border:1px solid var(--rule);border-radius:20px;background:var(--card);vertical-align:2px;cursor:help;white-space:nowrap}
.review .tablewrap table{min-width:640px}
span.rough{color:var(--ink-3);border-bottom:1px dotted var(--ink-3);cursor:help}
ul.pts{list-style:none;padding-left:0;margin:4px 0}
ul.pts li{margin:9px 0;padding-left:20px;position:relative}
ul.pts li:before{position:absolute;left:0;top:0;font-weight:700}
ul.pts.good li:before{content:"✓";color:var(--good)} ul.pts.warn li:before{content:"!";color:var(--caution);left:4px}
ul.pts .t{display:block;font-weight:600}
ul.pts .d{display:block;font-size:13px;color:var(--ink-2);line-height:1.45}
ul.pts details.more{margin:2px 0 0;font-size:13px;color:var(--ink-2);line-height:1.45} ul.pts details.more summary{font-size:12px;color:var(--ink-3)}
details.full{margin:12px 0 4px;border-top:1px solid var(--rule);padding-top:8px}
details.full summary{font-size:13.5px;color:var(--ink-2)}
ul.pts.notes li{margin:7px 0;line-height:1.5} ul.pts.notes:not(.good):not(.warn){list-style:disc;padding-left:20px} ul.pts.notes:not(.good):not(.warn) li{padding-left:0}
footer{max-width:1080px;margin:0 auto;padding:0 16px 40px;color:var(--ink-3);font-size:12.5px}
@media (max-width:560px){h1{font-size:23px}.tile .value{font-size:21px}}
"""

JS = r"""
const $=s=>document.querySelector(s);
const NS='http://www.w3.org/2000/svg';
const FMT={
  pace:v=>{if(v==null)return'–';const s=Math.round(v);return Math.floor(s/60)+':'+String(s%60).padStart(2,'0')},
  dur:v=>{if(v==null)return'–';const s=Math.round(v),h=Math.floor(s/3600),m=Math.floor(s%3600/60),x=s%60;
          return h?h+':'+String(m).padStart(2,'0')+':'+String(x).padStart(2,'0'):m+':'+String(x).padStart(2,'0')},
  hr:v=>v==null?'–':Math.round(v)+' bpm',
  bpm:v=>v==null?'–':String(Math.round(v)),
  km:v=>v==null?'–':(v===0?'0':v>=10?Math.round(v):v.toFixed(1))+' km',
  h:v=>v==null?'–':(v<10?v.toFixed(1):Math.round(v))+' h',
  hm:v=>{if(v==null)return'–';const m=Math.round(v*60);return Math.floor(m/60)+'h '+String(m%60).padStart(2,'0')},
  pct:v=>v==null?'–':Math.round(v)+'%',
  pct1:v=>v==null?'–':v.toFixed(1)+'%',
  ms:v=>v==null?'–':Math.round(v)+' ms',
  num:v=>v==null?'–':(Number.isInteger(+v)||Math.abs(v)>=10?String(Math.round(v)):(+v).toFixed(1)),
  dist:v=>v>=42?'42.2K':Math.abs(v-21.0975)<0.2?'21.1K':Math.round(v)+'K',
  int:v=>v==null?'–':String(Math.round(v)),
  date:v=>new Date(v).toLocaleDateString('en-GB',{day:'numeric',month:'short',year:'numeric'}),
  month:v=>new Date(v).toLocaleDateString('en-GB',{month:'short',year:'numeric'}),
  day:v=>new Date(v).toLocaleDateString('en-GB',{day:'numeric',month:'short'}),
};
const INT_FMT=new Set(['int','ms','bpm']);  // formats that print whole numbers: no gridline at 0.25 labelled "0"
const offTick=(fmt,v)=>INT_FMT.has(fmt)&&!Number.isInteger(v);
const css=n=>getComputedStyle(document.documentElement).getPropertyValue(n).trim();
function el(tag,attrs,parent){const e=document.createElementNS(NS,tag);for(const k in attrs){
  if(k==='style')e.setAttribute('style',attrs[k]);else if(k==='text')e.textContent=attrs[k];else e.setAttribute(k,attrs[k]);}
  if(parent)parent.appendChild(e);return e}
const tip=document.createElement('div');tip.id='tip';document.body.appendChild(tip);
function showTip(ev,title,rows,sub){tip.replaceChildren();const t=document.createElement('div');t.className='t';t.textContent=title;tip.appendChild(t);
  if(sub){const u=document.createElement('div');u.className='s';u.textContent=sub;tip.appendChild(u)}
  for(const r of rows){const d=document.createElement('div');d.className='r';if(r.color){const i=document.createElement('i');i.style.background=r.color;d.appendChild(i)}
    const b=document.createElement('b');b.textContent=r.value;d.appendChild(b);if(r.label){const s=document.createElement('span');s.textContent=r.label;d.appendChild(s)}tip.appendChild(d)}
  tip.style.display='block';const w=tip.offsetWidth,h=tip.offsetHeight;let x=ev.clientX+14,y=ev.clientY+14;
  if(x+w>innerWidth-8)x=ev.clientX-w-14;if(y+h>innerHeight-8)y=ev.clientY-h-14;tip.style.left=x+'px';tip.style.top=y+'px'}
function hideTip(){tip.style.display='none'}
function niceTicks(lo,hi,n){const span=hi-lo||1,step0=span/n,mag=Math.pow(10,Math.floor(Math.log10(step0)));
  const step=[1,2,2.5,5,10].map(m=>m*mag).find(s=>s>=step0);const out=[];for(let v=Math.ceil(lo/step)*step;v<=hi+1e-9;v+=step)out.push(+v.toFixed(10));return out}
function timeTicks(lo,hi,px){const d0=new Date(lo),d1=new Date(hi),yrs=d1.getFullYear()-d0.getFullYear();const out=[];
  if(hi-lo<75*864e5){let v=lo-((new Date(lo).getUTCDay()+6)%7)*864e5;v=Date.UTC(new Date(v).getUTCFullYear(),new Date(v).getUTCMonth(),new Date(v).getUTCDate());
    const wk=7*864e5,step=wk*Math.max(1,Math.ceil(56/((px||600)*wk/(hi-lo))));  // weekly ticks, thinned to ≥ 56 px apart
    for(v+=wk;v<=hi;v+=step)out.push({v,t:new Date(v).toLocaleDateString('en-GB',{day:'numeric',month:'short'})});return out}
  if(yrs>=3){for(let y=d0.getFullYear()+1;y<=d1.getFullYear();y++)out.push({v:Date.UTC(y,0,1),t:String(y)});return out}
  const months=(d1.getFullYear()-d0.getFullYear())*12+d1.getMonth()-d0.getMonth();const every=months>18?3:months>8?2:1;
  for(let y=d0.getFullYear(),m=d0.getMonth()+1;;m++){if(m>11){m=0;y++}const v=Date.UTC(y,m,1);if(v>hi)break;
    if(m%every===0)out.push({v,t:new Date(v).toLocaleDateString('en-GB',{month:'short'})+(m===0||out.length===0?' '+y:'')})}
  return out}
function legend(container,items){const l=document.createElement('div');l.className='legend';for(const it of items){const s=document.createElement('span');
  const i=document.createElement('i');i.className=it.kind||'';i.style.background=it.color;if(it.hollow){i.style.background='transparent';i.style.border=`2px solid ${it.color}`;i.style.boxSizing='border-box'}if(it.ring){i.style.boxShadow=`inset 0 0 0 1px ${it.ring}`}if(it.opacity)i.style.opacity=it.opacity;s.appendChild(i);s.appendChild(document.createTextNode(it.name));l.appendChild(s)}
  container.appendChild(l)}

/* Line / scatter chart. opts:
   series:[{name,color,points:[{x,y,label?}],line:true,dots:false,area:false,width:2,label:true,opacity:1,back:false}]  (back: drawn behind the other series, legend order unchanged)
   bands:[{x0,x1,text}] shaded x-ranges; hlines:[{y,text}]; x:{type:'time'|'num'|'log',fmt,ticks?}; y:{fmt,invert,min,max,ticks?,title}
   ranges:[{color,points:[{x,lo,hi}]}] shaded y-range bands; crosshair:true snaps across line series */
function lineChart(root,opts){
  if(!root)return;  // a section left out for now (common.section): its chart call stays in the script
  // nothing to draw (a new athlete, a section without data yet): say so instead of computing an axis from no points
  if(!opts.series.some(s=>(s.points||[]).length)&&!(opts.ranges||[]).some(r=>(r.points||[]).length)){const p=document.createElement('p');p.className='small';p.textContent='Nothing to show yet.';root.replaceChildren(p);return}
  const draw=()=>{
    root.replaceChildren();if(opts.legend!==false&&opts.series.filter(s=>!s.hideLegend).length>1)
      legend(root,opts.series.filter(s=>!s.hideLegend).map(s=>({name:s.name,color:s.color,opacity:s.opacity,hollow:s.hollow,kind:s.line===false?'dot':''})));
    const W=Math.max(root.clientWidth,280),H=opts.height||260,m={l:opts.ml||46,r:opts.mr||18,t:12,b:28};
    const svg=el('svg',{viewBox:`0 0 ${W} ${H}`,role:'img','aria-label':opts.aria||''},root);
    const pts=opts.series.flatMap(s=>s.points);const rp=(opts.ranges||[]).flatMap(r=>r.points);
    const xt=opts.x.type||'num',lx=v=>xt==='log'?Math.log(v):v;
    let x0=opts.x.min??Math.min(...pts.map(p=>p.x)),x1=opts.x.max??Math.max(...pts.map(p=>p.x));const xlo=Math.min(x0,x1),xhi=Math.max(x0,x1);
    let ys=pts.map(p=>p.y).concat(rp.flatMap(p=>[p.lo,p.hi])).concat((opts.hlines||[]).map(h=>h.y)).filter(v=>v!=null);
    let y0=opts.y.min??Math.min(...ys),y1=opts.y.max??Math.max(...ys);const pad=(y1-y0)*0.06||1;if(opts.y.min==null)y0-=pad;if(opts.y.max==null)y1+=pad;
    const X=v=>m.l+(lx(v)-lx(x0))/((lx(x1)-lx(x0))||1)*(W-m.l-m.r);
    const Y=v=>opts.y.invert?m.t+(v-y0)/((y1-y0)||1)*(H-m.t-m.b):H-m.b-(v-y0)/((y1-y0)||1)*(H-m.t-m.b);
    for(const b of opts.bands||[]){const a=X(Math.max(b.x0,xlo)),c=X(Math.min(b.x1,xhi));if(c<=a)continue;
      el('rect',{x:a,y:m.t,width:c-a,height:H-m.t-m.b,style:'fill:var(--soft)'},svg);if(b.text&&c-a>40)el('text',{x:a+4,y:m.t+12,text:b.text},svg)}
    const paceTicks=()=>{const st=(y1-y0)>150?60:30,o=[];for(let v=Math.ceil(y0/st)*st;v<=y1;v+=st)o.push(v);return o};
    const durTicks=()=>{const st=[60,120,300,600,900,1800,3600].find(s=>(y1-y0)/s<=5)||3600,o=[];for(let v=Math.ceil(y0/st)*st;v<=y1;v+=st)o.push(v);return o};
    const yt=opts.y.ticks||(opts.y.fmt==='pace'?paceTicks():opts.y.fmt==='dur'?durTicks():niceTicks(y0,y1,opts.y.n||4));const g=el('g',{class:'axis'},svg);
    for(const v of yt){if(v<y0||v>y1||offTick(opts.y.fmt,v))continue;el('line',{x1:m.l,x2:W-m.r,y1:Y(v),y2:Y(v)},g);
      el('text',{x:m.l-6,y:Y(v)+4,'text-anchor':'end',text:FMT[opts.y.fmt||'num'](v)},g)}
    let xticks;if(xt==='time')xticks=timeTicks(xlo,xhi,W-m.l-m.r);else xticks=(opts.x.ticks||niceTicks(x0,x1,6)).map(v=>({v,t:FMT[opts.x.fmt||'num'](v)}));
    let lastX=-99;for(const t of xticks){const px=X(t.v);if(px<m.l-1||px>W-m.r+1||Math.abs(px-lastX)<34||(xt!=='time'&&offTick(opts.x.fmt,t.v)))continue;lastX=px;
      el('line',{x1:px,x2:px,y1:H-m.b,y2:H-m.b+4},g);el('text',{x:px,y:H-m.b+17,'text-anchor':'middle',text:t.t},g)}
    if(opts.y.title)el('text',{x:m.l,y:m.t-1,text:opts.y.title,class:'lbl'},svg);if(opts.x.title)el('text',{x:W-m.r,y:m.t-1,'text-anchor':'end',text:opts.x.title+' →',class:'lbl'},svg);
    for(const h of opts.hlines||[]){el('line',{x1:m.l,x2:W-m.r,y1:Y(h.y),y2:Y(h.y),style:'stroke:var(--ink-3);stroke-width:1'},svg);
      if(h.text)el('text',{x:W-m.r,y:Y(h.y)-4,'text-anchor':'end',text:h.text,class:'lbl'},svg)}
    for(const r of opts.ranges||[]){const P=r.points.filter(p=>p.lo!=null&&p.hi!=null);if(P.length<2)continue;
      const d='M'+P.map(p=>X(p.x)+','+Y(p.hi)).join('L')+'L'+P.slice().reverse().map(p=>X(p.x)+','+Y(p.lo)).join('L')+'Z';
      el('path',{d,style:`fill:${r.color};opacity:.16`},svg)}
    const hits=[],ends=[];
    for(const s of [...opts.series].sort((a,b)=>!!b.back-!!a.back)){const P=s.points.filter(p=>p.y!=null&&p.x>=xlo&&p.x<=xhi);
      if(s.line!==false&&P.length>1){let d='',pen=false;for(let i=0;i<P.length;i++){const gap=s.gap&&i>0&&P[i].x-P[i-1].x>s.gap;
          d+=(pen&&!gap?'L':'M')+X(P[i].x).toFixed(1)+','+Y(P[i].y).toFixed(1);pen=true}
        el('path',{d,style:`fill:none;stroke:${s.color};stroke-width:${s.width||2};stroke-linejoin:round;stroke-linecap:round;${s.dash?'stroke-dasharray:'+s.dash:''};opacity:${s.opacity||1}`},svg)}
      if(s.dots){for(const p of P)el('circle',{cx:X(p.x),cy:Y(p.y),r:s.r||4,style:(s.hollow||p.hollow)?`fill:var(--card);stroke:${s.color};stroke-width:2`:`fill:${s.color};stroke:var(--card);stroke-width:2;opacity:${s.dotOpacity||1}`},svg)}
      for(const p of P)hits.push({s,p,px:X(p.x),py:Y(p.y)});
      if(s.label&&P.length){const p=P[P.length-1];ends.push({x:X(p.x)+6,y:Y(p.y)+4,text:s.name})}}
    ends.sort((a,b)=>a.y-b.y);for(let i=1;i<ends.length;i++)if(ends[i].y-ends[i-1].y<13)ends[i].y=ends[i-1].y+13;
    for(const e of ends)el('text',{x:e.x,y:e.y,text:e.text,class:'lbl'},svg);
    for(const a of opts.annotations||[]){const px=X(a.x),py=Y(a.y);el('text',{x:px+(a.dx||6),y:py+(a.dy||-6),text:a.text,class:'lbl','text-anchor':a.anchor||'start'},svg)}
    const cross=el('line',{y1:m.t,y2:H-m.b,style:'stroke:var(--ink-3);stroke-width:1;display:none'},svg);
    const ring=el('circle',{r:6,style:'fill:none;stroke:var(--ink);stroke-width:2;display:none'},svg);
    const ov=el('rect',{x:m.l,y:m.t,width:W-m.l-m.r,height:H-m.t-m.b,style:'fill:transparent'},svg);
    ov.addEventListener('mousemove',ev=>{const r=svg.getBoundingClientRect(),k=W/r.width,mx=(ev.clientX-r.left)*k,my=(ev.clientY-r.top)*k;
      if(opts.crosshair){let best=null;for(const h of hits)if(h.s.line!==false&&(!best||Math.abs(h.px-mx)<Math.abs(best.px-mx)))best=h;if(!best){hideTip();return}
        const xv=best.p.x;cross.setAttribute('x1',best.px);cross.setAttribute('x2',best.px);cross.style.display='';ring.style.display='none';
        const rows=opts.series.filter(s=>s.line!==false&&!s.noTip).map(s=>{const q=s.points.find(p=>p.x===xv);return q&&q.y!=null?{color:s.color,value:FMT[opts.y.fmt||'num'](q.y),label:s.name}:null}).filter(Boolean);
        showTip(ev,best.p.title||(xt==='time'?FMT.date(xv):FMT[opts.x.fmt||'num'](xv)),rows.concat(best.p.extra||[]),best.p.sub);return}
      let best=null,bd=1e9;for(const h of hits){if(h.s.noTip)continue;const d=Math.hypot(h.px-mx,h.py-my);if(d<bd){bd=d;best=h}}
      if(!best||bd>28){hideTip();ring.style.display='none';return}
      ring.setAttribute('cx',best.px);ring.setAttribute('cy',best.py);ring.style.display='';
      showTip(ev,best.p.title||(xt==='time'?FMT.date(best.p.x):FMT[opts.x.fmt||'num'](best.p.x)),
        [{color:best.s.color,value:FMT[opts.y.fmt||'num'](best.p.y),label:best.p.label||best.s.name}].concat(best.p.extra||[]),best.p.sub)});
    ov.addEventListener('mouseleave',()=>{hideTip();cross.style.display='none';ring.style.display='none'});
  };
  draw();new ResizeObserver(()=>draw()).observe(root);root._redraw=draw;
}

/* Stacked columns. opts: cats:[{key,label,title?}], series:[{name,color,values:[...]}], y:{fmt,max?,ticks?}, pct:false, hlines:[{y,text}] */
function barChart(root,opts){if(!root)return;  // series[].hollow: drawn as an outline only (e.g. "no data"); series[].ring: outline colour around a fill that matches the surface
  const draw=()=>{root.replaceChildren();legend(root,opts.series.map(s=>({name:s.name,color:s.color,kind:'sq',hollow:s.hollow,ring:s.ring})));
    const W=Math.max(root.clientWidth,280),H=opts.height||240,m={l:opts.ml||42,r:8,t:10,b:28};
    const svg=el('svg',{viewBox:`0 0 ${W} ${H}`,role:'img','aria-label':opts.aria||''},root);
    const n=opts.cats.length,tot=opts.cats.map((_,i)=>opts.series.reduce((a,s)=>a+(s.values[i]||0),0));
    if(!opts.pct&&!opts.y.max&&!tot.some(t=>t>0)){const p=document.createElement('p');p.className='small';p.textContent='Nothing to show yet.';root.replaceChildren(p);return}
    const ymax=opts.pct?100:(opts.y.max||Math.max(...tot)*1.05||1);const Y=v=>H-m.b-v/ymax*(H-m.t-m.b);
    const g=el('g',{class:'axis'},svg);for(const v of (opts.pct?[0,25,50,75,100]:opts.y.ticks||niceTicks(0,ymax,4))){if(!opts.pct&&offTick(opts.y.fmt,v))continue;el('line',{x1:m.l,x2:W-m.r,y1:Y(v),y2:Y(v)},g);
      el('text',{x:m.l-6,y:Y(v)+4,'text-anchor':'end',text:opts.pct?v+'%':FMT[opts.y.fmt||'num'](v)},g)}
    const slot=(W-m.l-m.r)/n,bw=Math.min(24,Math.max(3,slot-4));let lastLab=-99;
    opts.cats.forEach((c,i)=>{const cx=m.l+slot*i+slot/2;let acc=0;const T=tot[i]||1;
      opts.series.forEach((s,k)=>{let v=s.values[i]||0;if(opts.pct)v=v/T*100;if(v<=0)return;const y=Y(acc+v),h=Y(acc)-y;acc+=v;
        const top=opts.series.slice(k+1).every(o=>!(o.values[i]>0));const hh=Math.max(h-(acc<ymax?2:0),0.5);
        const p=top?`M${cx-bw/2},${y+hh}V${y+Math.min(4,hh)}Q${cx-bw/2},${y} ${cx-bw/2+Math.min(4,bw/2)},${y}H${cx+bw/2-Math.min(4,bw/2)}Q${cx+bw/2},${y} ${cx+bw/2},${y+Math.min(4,hh)}V${y+hh}Z`
                   :`M${cx-bw/2},${y+hh}V${y}H${cx+bw/2}V${y+hh}Z`;
        const r=el('path',{d:p,style:s.hollow?`fill:transparent;stroke:${s.color};stroke-width:1.5;stroke-dasharray:3 2`:s.ring?`fill:${s.color};stroke:${s.ring};stroke-width:1`:`fill:${s.color}`},svg);
        const hit=el('rect',{x:cx-slot/2,y:y,width:slot,height:Math.max(h,6),style:'fill:transparent'},svg);
        const tf=FMT[opts.tipFmt||opts.y.fmt||'num'];  // tipFmt: tooltip format when it differs from the axis; c.total/c.totalLabel: a total that isn't the sum of the bars
        hit.addEventListener('mousemove',ev=>showTip(ev,c.title||c.label,opts.series.map(o=>{const raw=o.values[i]||0;
          return{color:o.color,value:opts.pct?FMT.pct(raw/T*100):tf(raw),label:o.name+(opts.pct?' · '+tf(raw):'')}}).reverse()
          .concat(opts.total||c.total!=null?[{value:tf(c.total??T),label:c.totalLabel||'total'}]:[])));
        hit.addEventListener('mouseleave',hideTip)});
      if(cx-lastLab>=38&&c.label){lastLab=cx;el('text',{x:cx,y:H-m.b+17,'text-anchor':'middle',text:c.label},svg)}});
    for(const h of opts.hlines||[]){el('line',{x1:m.l,x2:W-m.r,y1:Y(h.y),y2:Y(h.y),style:'stroke:var(--ink);stroke-width:1.5;stroke-dasharray:5 4;pointer-events:none'},svg);
      if(h.text){const t=el('text',{x:W-m.r-4,y:Y(h.y)-6,'text-anchor':'end',text:h.text,class:'lbl',style:'paint-order:stroke;stroke:var(--card);stroke-width:4px;pointer-events:none'},svg)}}
  };draw();new ResizeObserver(()=>draw()).observe(root);
}

/* Calendar heatmap of weekly km: rows = years, columns = ISO-ish week index. opts:{weeks:[{y,w,km,start}],max} */
function calendar(root,opts){if(!root)return;
  const draw=()=>{root.replaceChildren();const years=[...new Set(opts.weeks.map(w=>w.y))].sort();
    const W=Math.max(root.clientWidth,300),lab=opts.lab||36,cell=Math.max(3,Math.min(14,(W-lab)/53-2)),gap=2,rh=Math.max(cell+gap,13),H=years.length*rh+22;
    const svg=el('svg',{viewBox:`0 0 ${W} ${H}`,role:'img','aria-label':'Weekly running distance by year'},root);
    const steps=['var(--z1)','var(--z2)','var(--z3)','var(--z4)','var(--z5)'];const th=opts.thresholds;
    years.forEach((y,r)=>{el('text',{x:0,y:r*rh+Math.max(cell,10)-1,text:String(y)},svg);
      for(let w=0;w<53;w++)el('rect',{x:lab+w*(cell+gap),y:r*rh,width:cell,height:cell,rx:2,style:'fill:var(--soft)'},svg)});
    for(const wk of opts.weeks){if(!wk.km)continue;const r=years.indexOf(wk.y);const k=th.filter(t=>wk.km>=t).length-1;
      const c=el('rect',{x:lab+wk.w*(cell+gap),y:r*rh,width:cell,height:cell,rx:2,style:`fill:${steps[Math.max(0,k)]}`},svg);
      c.addEventListener('mousemove',ev=>showTip(ev,'Week of '+FMT.date(wk.start),[{value:FMT.km(wk.km),label:wk.runs+' run'+(wk.runs>1?'s':'')}]));c.addEventListener('mouseleave',hideTip)}
    const ly=years.length*rh+14;let lx=lab;el('text',{x:lx,y:ly,text:'km/week'},svg);lx+=58;
    th.forEach((t,i)=>{el('rect',{x:lx,y:ly-9,width:10,height:10,rx:2,style:`fill:${steps[i]}`},svg);el('text',{x:lx+14,y:ly,text:(i===th.length-1?'≥':'')+t},svg);lx+=44});
  };draw();new ResizeObserver(()=>draw()).observe(root);
}
const PERIOD_CB=[];function onPeriod(fn){PERIOD_CB.push(fn)}
function fresh(root,draw){const h=document.createElement('div');root.replaceChildren(h);draw(h)}
function toggle(root,options,onPick){const t=document.createElement('div');t.className='toggle';const d=Math.max(0,options.findIndex(o=>o.on));
  options.forEach((o,i)=>{const b=document.createElement('button');b.textContent=o.label;if(i===d)b.className='on';
    b.onclick=()=>{t.querySelectorAll('button').forEach(x=>x.className='');b.className='on';onPick(o.value)};t.appendChild(b)});root.before(t)}
function winToggle(g,options){const show=v=>document.querySelectorAll(`[data-wg="${g}"]`).forEach(e=>e.hidden=e.dataset.win!==v);
  toggle(document.getElementById('w-'+g),options,show)}
"""


# Seasons / Years switch: [data-period] blocks show for the chosen grouping; onPeriod(fn) charts redraw. Remembered per browser.
# One row when everything fits; otherwise .compact: the wordmark hides (the logo stays) and the links fold into a panel opened from '› <page> ▾' (phones, narrow windows).
NAV_JS = r"""
(function(){const h=document.querySelector('header.top'),i=h&&h.querySelector('.in');if(!i)return;
  const f=()=>{h.classList.remove('compact','open');if(i.scrollWidth>i.clientWidth+1)h.classList.add('compact')};
  f();addEventListener('resize',f);if(document.fonts)document.fonts.ready.then(f);
  const b=h.querySelector('.navbtn');b.onclick=e=>{e.stopPropagation();h.classList.toggle('open');b.setAttribute('aria-expanded',h.classList.contains('open'))};
  document.addEventListener('click',e=>{if(!h.contains(e.target))h.classList.remove('open')})})();
"""

PERIOD_JS = r"""
(function(){let p='season';try{p=localStorage.getItem('period')||'season'}catch(e){}
  const apply=v=>{p=v;try{localStorage.setItem('period',v)}catch(e){}
    document.querySelectorAll('[data-period]').forEach(e=>e.hidden=e.dataset.period!==v);
    document.querySelectorAll('.ptoggle button').forEach(b=>b.classList.toggle('on',b.dataset.p===v));
    PERIOD_CB.forEach(f=>f(v))};
  // compact header: only the chosen button shows, so tapping it flips to the other
  document.querySelectorAll('.ptoggle button').forEach(b=>b.onclick=()=>apply(b.closest('header.compact')&&b.classList.contains('on')?(b.dataset.p==='season'?'year':'season'):b.dataset.p));apply(p)})();
"""

TOC_JS = r"""
(function(){const hd=document.querySelector('header.top');
  const setH=()=>document.documentElement.style.setProperty('--hh',(getComputedStyle(hd).position==='sticky'?hd.offsetHeight:0)+'px');
  setH();addEventListener('resize',setH);
  const L=document.querySelector('.layout.toc');if(!L)return;
  const side=L.querySelector('aside.toc'),bar=document.querySelector('.tocbar .in');
  // a sub entry that is (or holds, or sits in) a closed <details> opens it when picked, e.g. a finished block or a block's earlier weeks on plan.html
  const unfold=e=>{if(e.tagName==='DETAILS')e.open=true;e.querySelectorAll('details').forEach(d=>d.open=true);for(let p=e.parentElement.closest('details');p;p=p.parentElement.closest('details'))p.open=true};
  const slug=t=>t.toLowerCase().replace(/[^a-z0-9]+/g,'-').replace(/^-|-$/g,'');
  // [data-toc-first] entries are listed right under their h2 whatever their place on the page (e.g. this week on plan.html)
  const els=[...document.querySelectorAll('main h2, main [data-toc]')];
  els.filter(e=>'tocFirst' in e.dataset).forEach(e=>{els.splice(els.indexOf(e),1);let h=els.length;
    for(let i=els.length-1;i>=0;i--)if(els[i].tagName==='H2'&&els[i].compareDocumentPosition(e)&Node.DOCUMENT_POSITION_FOLLOWING){h=i;break}
    els.splice(h+1,0,e)});
  const items=els.map(e=>{
    const label=e.dataset.toc||e.textContent.split(':')[0].trim();if(!e.id)e.id=slug(label);
    const mk=c=>{const a=document.createElement('a');a.href='#'+e.id;a.textContent=label;if(c)a.className=c;if(e.dataset.toc)a.addEventListener('click',()=>unfold(e));return a};
    const sub=e.tagName!=='H2',a1=mk(sub?'sub':'');side.appendChild(a1);let a2=null;if(!sub){a2=mk('');bar.appendChild(a2)}
    return {e,sub,a1,a2}});
  if(!items.length){side.remove();bar.parentNode.remove();return}
  {const t=items.find(it=>it.e.id===decodeURIComponent(location.hash.slice(1))&&it.sub);if(t){unfold(t.e);t.e.scrollIntoView()}}
  // entries inside a hidden tab (TAB_JS) are hidden and skipped by the scroll spy
  const vis=()=>{items.forEach(it=>{it.off=!!it.e.closest('[data-tab][hidden]');it.a1.hidden=it.off;if(it.a2)it.a2.hidden=it.off});
    bar.parentNode.classList.toggle('few',items.filter(it=>!it.sub&&!it.off).length<2)};vis();  // no chip row for a tab with one section
  let last=-1;const spy=()=>{const y=(parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--hh'))||0)+90;let cur=items.findIndex(it=>!it.off);
    let best=-Infinity;
    items.forEach((it,i)=>{const t=it.e.getBoundingClientRect().top;if(!it.off&&t<y&&t>=best){best=t;cur=i}});if(cur===last||cur<0)return;last=cur;
    items.forEach((it,i)=>it.a1.classList.toggle('on',i===cur));
    let top=cur;while(top>0&&items[top].sub)top--;
    items.forEach((it,i)=>{if(it.a2)it.a2.classList.toggle('on',i===top)});
    const c=items[top].a2;if(c&&bar.scrollWidth>bar.clientWidth)bar.scrollTo({left:c.offsetLeft-bar.offsetLeft-bar.clientWidth/2+c.offsetWidth/2,behavior:'smooth'})};
  addEventListener('scroll',()=>requestAnimationFrame(spy),{passive:true});spy();
  window.tocRefresh=()=>{vis();last=-1;spy()}})();
"""

# Tabs: a .tabs toggle of buttons[data-tab] switches <section data-tab> blocks (first one open). A link to an element in a hidden tab opens that tab; #<tab> opens the tab itself.
# The chosen tab is remembered per page and browser (localStorage, keyed by the page's tab names, since inside Obsidian the
# page has no URL path); a #hash naming a tab or an element inside one wins over it (agreed 2026-11-17).
# A tab click also puts #<tab> in the address (replaceState: no history entry, no jump, no hashchange), so the URL can be
# copied and a stale #section from an earlier link doesn't pull a reload back to its tab.
TAB_JS = r"""
(function(){const bs=[...document.querySelectorAll('.tabs button[data-tab]')];if(!bs.length)return;
  const key='tab:'+bs.map(b=>b.dataset.tab).join(',');
  const show=t=>{bs.forEach(b=>b.classList.toggle('on',b.dataset.tab===t));
    document.querySelectorAll('section[data-tab]').forEach(s=>s.hidden=s.dataset.tab!==t);
    if(window.tocRefresh)tocRefresh();dispatchEvent(new Event('resize'))};
  bs.forEach(b=>b.onclick=()=>{show(b.dataset.tab);try{localStorage.setItem(key,b.dataset.tab)}catch(e){}
    try{history.replaceState(history.state,'','#'+b.dataset.tab)}catch(e){}});
  const go=()=>{const id=decodeURIComponent(location.hash.slice(1));if(bs.some(b=>b.dataset.tab===id)){show(id);return}
    const e=id&&document.getElementById(id);if(!e)return;
    const s=e.closest('section[data-tab]');if(s&&s.hidden){show(s.dataset.tab);e.scrollIntoView()}};
  addEventListener('hashchange',go);
  // once the tabs have scrolled under the sticky bar (narrow screens), the bar starts with a menu of them; picking one opens it at its start
  const row=bs[0].closest('.tabs'),bar=document.querySelector('.tocbar');
  if(bar){const m=document.createElement('select');m.className='tabmenu';m.setAttribute('aria-label','Tab');
    bs.forEach(b=>m.add(new Option(b.textContent,b.dataset.tab)));bar.prepend(m);
    const hh=()=>parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--hh'))||0;
    const sync=()=>{const on=bs.find(b=>b.classList.contains('on'));if(on)m.value=on.dataset.tab;
      bar.classList.toggle('tabbed',row.getBoundingClientRect().bottom<hh()+8)};
    m.onchange=()=>{bs.find(b=>b.dataset.tab===m.value).click();scrollTo({top:row.getBoundingClientRect().top+scrollY-hh()-60})};
    addEventListener('scroll',()=>requestAnimationFrame(sync),{passive:true});addEventListener('resize',sync);sync()}
  let saved=null;try{saved=localStorage.getItem(key)}catch(e){}
  if(saved&&bs.some(b=>b.dataset.tab===saved))show(saved);go()})();
"""


# Inside Obsidian (HTML Reader plugin, Unrestricted mode) a page lives in a srcdoc iframe that shares the app's origin.
# A plain link to another page navigates that iframe away from the plugin: on the phone the charts then don't draw and
# Obsidian's header disappears. So links to vault .html files are handed to Obsidian, which opens the file in the same
# tab the way it did the first one (Obsidian's back button works too). The #hash goes via sessionStorage, since the
# plugin's srcdoc has no URL to carry it. Outside Obsidian (a browser), parent.app is missing or cross-origin: links act normally.
# Light / dark switch in the header: overrides the system theme, remembered per browser (the <head> applies it before paint).
# A button with data-pop (HTML) opens it as a small card under the button, or as a sheet from the bottom on a phone.
POP_JS = r"""
(function(){let d=null,b=null;const shut=f=>{if(!d)return;d.remove();d=null;b.setAttribute('aria-expanded','false');if(f)b.focus()};
  document.addEventListener('click',e=>{const t=e.target.closest('[data-pop]');if(d&&d.contains(e.target)&&!e.target.closest('a'))return;const was=b;const open=!!d;shut();
    if(!t||(open&&was===t))return;e.preventDefault();b=t;d=document.createElement('div');d.className='pop';d.setAttribute('role','dialog');d.innerHTML=t.dataset.pop;document.body.appendChild(d);
    t.setAttribute('aria-expanded','true');if(innerWidth<560){d.classList.add('sheet');return}
    const r=t.getBoundingClientRect(),h=d.offsetHeight,up=r.bottom+h+8>innerHeight&&r.top>h+8;
    d.style.left=Math.max(8,Math.min(r.left,document.documentElement.clientWidth-d.offsetWidth-12))+scrollX+'px';d.style.top=(up?r.top-h-6:r.bottom+6)+scrollY+'px'});
  document.addEventListener('keydown',e=>{if(e.key==='Escape')shut(true)})})();
"""

THEME_JS = r"""
(function(){const b=document.querySelector('header.top .theme');if(!b)return;const de=document.documentElement,mq=matchMedia('(prefers-color-scheme: dark)');
  const sun='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg>';
  const moon='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/></svg>';
  const dark=()=>de.dataset.theme?de.dataset.theme==='dark':mq.matches;
  const icon=()=>{b.innerHTML=dark()?sun:moon;b.title=dark()?'Switch to light theme':'Switch to dark theme'};
  b.onclick=()=>{const t=dark()?'light':'dark';de.dataset.theme=t;try{localStorage.setItem('theme',t)}catch(e){}icon()};
  mq.addEventListener('change',icon);icon()})();
"""


OBSIDIAN_JS = r"""
(function(){let app=null;try{if(parent!==window&&parent.app&&parent.app.workspace&&parent.app.vault)app=parent.app}catch(e){}
  if(!app)return;const cur=app.workspace.getActiveFile();if(!cur)return;
  try{const k='sportsHash',s=JSON.parse(sessionStorage.getItem(k)||'null');sessionStorage.removeItem(k);
    if(s&&s.path===cur.path&&s.hash){location.hash=s.hash;
      setTimeout(()=>{const e=document.getElementById(s.hash);if(e)e.scrollIntoView()},0)}}catch(e){}
  document.addEventListener('click',ev=>{const a=ev.target.closest&&ev.target.closest('a[href]');if(!a||ev.defaultPrevented)return;
    const h=a.getAttribute('href');if(!h||/^[a-z][a-z0-9+.-]*:/i.test(h))return;
    if(h[0]==='#'){if(h.length<2)return;ev.preventDefault();const id=h.slice(1);if(location.hash.slice(1)!==id)location.hash=id;
      setTimeout(()=>{const e=document.getElementById(decodeURIComponent(id));if(e)e.scrollIntoView()},0);return}
    const u=new URL(h,'http://v/'+cur.path.split('/').map(encodeURIComponent).join('/'));
    const path=decodeURIComponent(u.pathname.slice(1));if(!/\.html?$/i.test(path))return;
    const f=app.vault.getAbstractFileByPath(path);if(!f)return;ev.preventDefault();ev.stopPropagation();
    try{if(u.hash.length>1)sessionStorage.setItem('sportsHash',JSON.stringify({path,hash:u.hash.slice(1)}))}catch(e){}
    app.workspace.getLeaf(false).openFile(f)},true)})();
"""


# Server mode (build/serve.py, docs/server.md): served over http(s) by serve.py, the header gets a Refresh button whose
# panel starts a refresh (scripts, or the agent when configured), follows its log and reloads the page when it's done,
# and a Settings button (unless config.json → server.settings is false) that loads the dialog from the server the first
# time it's pressed (api/settings.js and .css: build/settings_ui.*), so pages opened as files carry none of it.
# Opened as a file or inside Obsidian there is no api/status to answer, and nothing is added.
SERVER_JS = r"""
(function(){if(!/^https?:$/.test(location.protocol))return;const h=document.querySelector('header.top');if(!h)return;
  const api=p=>new URL('api/'+p,location.href).href,esc=s=>String(s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
  const ago=t=>{if(!t)return'never';const m=Math.round((Date.now()-new Date(t))/6e4);return m<1?'just now':m<60?m+' min ago':m<2880?Math.round(m/60)+' h ago':Math.round(m/1440)+' days ago'};
  const NAMES={scripts:['Refresh','Pulls the apps with a key (no agent), then rebuilds the pages'],agent:['Refresh with the agent','Runs the agent for every source, then rebuilds: takes minutes and costs what the agent costs']};
  let st=null,b=null,p=null,timer=null,seen=null;const bad=l=>l.exit!==0||!!(l.git&&!l.git.ok);
  const icon='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12a9 9 0 1 1-2.6-6.4"/><path d="M21 3v6h-6"/></svg>';
  function draw(log){const r=st.running,last=st.last||{};
    const lastAll=Object.entries(last).sort((a,c)=>(c[1].finished||'').localeCompare(a[1].finished||''))[0];
    b.classList.toggle('busy',!!r);b.classList.toggle('fail',!r&&!!lastAll&&bad(lastAll[1]));
    b.title=r?'Refreshing…':'Refresh the data (pages built '+ago(st.built)+')';
    let x='<div class="h">Data refresh</div><div class="sub">Pages built '+ago(st.built)+'</div>';
    for(const [m,info] of Object.entries(st.modes)){const l=last[m],[name,what]=NAMES[m]||[m,''];
      const res=l?(l.exit===0?'<span class="ok">✓</span> '+ago(l.finished):'<span class="bad">✗ failed</span> '+ago(l.finished))
        +(l.git?(l.git.ok?' · git ✓':' · <span class="bad">not pushed</span>'):''):'not run yet';
      x+='<div class="mode"><div class="row"><button data-m="'+m+'"'+(r?' disabled':'')+'>'+(r&&r.mode===m?'Refreshing…':name)+'</button><span class="sub">Last: '+res+'</span></div>'
        +'<div class="sub" style="margin-top:6px">'+what+'.'+(info.pulls.length?' Pulls: '+esc(info.pulls.join(', '))+'.':'')
        +(info.leaves.length?' Keeps the last pull of: '+esc(info.leaves.join(', '))+' (they need the agent).':'')+'</div></div>'}
    const lm=r?r.mode:lastAll&&bad(lastAll[1])?lastAll[0]:null;
    if(lm&&log!=null)x+='<pre>'+esc(log)+'</pre>';
    p.innerHTML=x;const pre=p.querySelector('pre');if(pre)pre.scrollTop=pre.scrollHeight;
    p.querySelectorAll('button[data-m]').forEach(e=>e.onclick=()=>start(e.dataset.m))}
  async function poll(){try{const r=await fetch(api('status'),{cache:'no-store'});if(!r.ok)return;st=await r.json()}catch(e){return}
    const run=st.running;let log=null;const lastAll=Object.entries(st.last||{}).sort((a,c)=>(c[1].finished||'').localeCompare(a[1].finished||''))[0];
    const lm=run?run.mode:lastAll&&bad(lastAll[1])?lastAll[0]:null;
    if(lm&&!p.hidden){try{const r=await fetch(api('log?mode='+lm),{cache:'no-store'});if(r.ok)log=await r.text()}catch(e){}}
    if(seen&&!run){const l=st.last[seen.mode];seen=null;if(l&&!bad(l)){location.reload();return}p.hidden=false;b.setAttribute('aria-expanded','true');return poll()}
    if(run)seen=run;draw(log);clearTimeout(timer);if(run)timer=setTimeout(poll,2500)}
  async function start(m){try{const r=await fetch(api('refresh?mode='+m),{method:'POST',headers:{'X-Pacecraft':'1'}});
      if(!r.ok&&r.status!==409){const j=await r.json().catch(()=>({}));alertBox(j.error||('error '+r.status));return}}catch(e){alertBox('the server didn\'t answer');return}poll()}
  function alertBox(t){p.insertAdjacentHTML('beforeend','<div class="sub bad" style="margin-top:8px">'+esc(t)+'</div>')}
  fetch(api('status'),{cache:'no-store'}).then(r=>r.ok?r.json():null).then(j=>{if(!j||!j.modes)return;st=j;
    const i=h.firstElementChild,th=i.querySelector('.theme');b=document.createElement('button');b.type='button';b.className='srv';b.innerHTML=icon;
    b.setAttribute('aria-label','Refresh the data');b.setAttribute('aria-expanded','false');i.insertBefore(b,th);
    p=document.createElement('div');p.className='srvp';p.hidden=true;i.appendChild(p);
    if(j.settings){const g=document.createElement('button');g.type='button';g.className='srv set';g.title='Settings';
      g.setAttribute('aria-label','Settings');g.setAttribute('aria-expanded','false');
      g.innerHTML='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06A1.65 1.65 0 0 0 4.68 15a1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06A1.65 1.65 0 0 0 9 4.68a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06A1.65 1.65 0 0 0 19.4 9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/></svg>';
      i.insertBefore(g,b);
      g.onclick=()=>{p.hidden=true;b.setAttribute('aria-expanded','false');g.setAttribute('aria-expanded','true');const go=()=>PacecraftSettings.open(api);
        if(window.PacecraftSettings)return go();const l=document.createElement('link');l.rel='stylesheet';l.href=api('settings.css');document.head.appendChild(l);
        const s=document.createElement('script');s.src=api('settings.js');s.onload=go;s.onerror=()=>g.setAttribute('aria-expanded','false');document.head.appendChild(s)}
      if(/^#settings\b/.test(location.hash))g.click()}
    if(i.scrollWidth>i.clientWidth+1)h.classList.add('compact');
    b.onclick=e=>{e.stopPropagation();p.hidden=!p.hidden;b.setAttribute('aria-expanded',String(!p.hidden));if(!p.hidden)poll()};
    document.addEventListener('click',e=>{if(!p.hidden&&!p.contains(e.target)&&e.target!==b){p.hidden=true;b.setAttribute('aria-expanded','false')}});
    if(j.running){seen=j.running;poll()}else draw(null)}).catch(()=>{})})();
"""


BRAND = "#eb6834"
# The mark (docs/img/icon.svg): a running shoe drawn as a rocket, climbing at 35° with a dashed trail, inside a dashed lane
# ring, in the brand colour on no background. The porthole is cut out (a mask), so the page shows through in light and dark.
# docs/img/icon-app.svg is the same on an orange disc, for an app icon.
MARK_SVG = (
    '<circle cx="24" cy="24" r="22" fill="none" stroke="#eb6834" stroke-width="2.2" pathLength="96" stroke-dasharray="2.4 1.6"/>'
    '<defs>'
    '<mask id="pc-porthole">'
    '<g transform="translate(24 24) scale(0.531) translate(-19.59 -33.48)">'
    '<g transform="rotate(-35 24 26)">'
    '<rect x="-40" y="-40" width="140" height="140" fill="white"/>'
    '<circle cx="29.5" cy="28.4" r="2.5" fill="black"/>'
    '</g>'
    '</g>'
    '</mask>'
    '</defs>'
    '<g mask="url(#pc-porthole)">'
    '<g transform="translate(24 24) scale(0.531) translate(-19.59 -33.48)">'
    '<g transform="rotate(-35 24 26)">'
    '<path d="M-13 22.3H-1M-13 38.6H-1" stroke="#eb6834" stroke-width="3" stroke-dasharray="4.5 3"/>'
    '<path fill="#eb6834" d="M8.2 21.5L3 18v8.5l5.2 2zM7.2 33.2L2.2 36v5.2l5-1.9z"/>'
    '<path fill="#eb6834" d="M8 33V21.5c0-1.4 1.1-2.5 2.5-2.5H16l4.5 4 4-3.2 3.8 3.2c3.2 2.6 8 3.6 11.2 5.6 2.4 1.5 4.4 3.1 5.7 4.9z"/>'
    '<path fill="#eb6834" d="M7 35h38c-1 2.3-3 4-5.8 4H9.5C8.1 39 7 37.9 7 36.5z"/>'
    '</g>'
    '</g>'
    '</g>'
)


def mark_svg(attrs: str = "") -> str:
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48"{attrs}>' + MARK_SVG + "</svg>"


# The tab icon, drawn on the 16 × 16 pixel grid so it stays sharp at the size tabs show it (a scaled-down drawing blurs):
# the shoe alone, level (a tilt turns into stairs at 16 px), in the page's colour, with its porthole and sole band.
TAB_PIXELS = """
................
...###..........
...###.##.......
...###.###......
...#########....
...###########..
..#############.
..#########.###.
..##############
..##############
................
..##############
...############.
................
"""


def icon(page: str) -> str:
    """The tab icon: the pixel shoe in the page's colour, so open tabs stay told apart. An outlined one (ICON_OUTLINED)
    moves a pixel left so its 1-pixel white outline fits in the 16 × 16 square."""
    c = ICON_COLOURS.get(page, "#57534e")
    outlined = page in ICON_OUTLINED
    shoe = {(x - outlined, y) for y, row in enumerate(TAB_PIXELS.strip("\n").split("\n"), start=1)
            for x, ch in enumerate(row) if ch == "#"}
    line = {(x + dx, y + dy) for x, y in shoe for dx in (-1, 0, 1) for dy in (-1, 0, 1)} - shoe if outlined else set()

    def rects(pixels: set) -> str:  # one rect per run of pixels in a row
        out = []
        for y in sorted({y for _, y in pixels}):
            xs = sorted(x for x, yy in pixels if yy == y and 0 <= x < 16)
            while xs:
                end = 0
                while end + 1 < len(xs) and xs[end + 1] == xs[end] + 1:
                    end += 1
                out.append(f"<rect x='{xs[0]}' y='{y}' width='{end + 1}' height='1'/>")
                xs = xs[end + 1:]
        return "".join(out)
    svg = (f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 16 16' shape-rendering='crispEdges'>"
           + (f"<g fill='white'>{rects(line)}</g>" if line else "") + f"<g fill='{c}'>{rects(shoe)}</g></svg>")
    return "data:image/svg+xml," + svg.replace("#", "%23").replace("<", "%3C").replace(">", "%3E")


# Shared by every page, written once next to them by write_assets(): a CSS change touches one file, not all pages.
# lib.js (chart library, helpers) loads before the page's own script; page.js (nav, Seasons / Years, page index) after it.
# Imperial units (config.json → units): data stays in km and sec/km; the chart formatters convert, and ticks are chosen in
# the displayed unit (so a gridline sits at 10 mi, not at 16 km). Metric leaves lib.js exactly as written above.
K = 1.609344
IMPERIAL_JS = [
    ("  pace:v=>{if(v==null)return'–';const s=Math.round(v);return", f"  pace:v=>{{if(v==null)return'–';const s=Math.round(v*{K});return"),
    ("  km:v=>v==null?'–':(v===0?'0':v>=10?Math.round(v):v.toFixed(1))+' km',",
     f"  km:v=>{{if(v==null)return'–';v=v/{K};return(v===0?'0':v>=10?Math.round(v):v.toFixed(1))+' mi'}},"),
    ("    const paceTicks=()=>{const st=(y1-y0)>150?60:30,o=[];for(let v=Math.ceil(y0/st)*st;v<=y1;v+=st)o.push(v);return o};",
     f"    const paceTicks=(a=y0,b=y1)=>{{const k={K},lo=Math.min(a,b)*k,hi=Math.max(a,b)*k,st=(hi-lo)>150?60:30,o=[];"
     "for(let v=Math.ceil(lo/st)*st;v<=hi;v+=st)o.push(v/k);return o};"),
    ("opts.y.fmt==='dur'?durTicks():niceTicks(y0,y1,opts.y.n||4));",
     f"opts.y.fmt==='dur'?durTicks():opts.y.fmt==='km'?niceTicks(y0/{K},y1/{K},opts.y.n||4).map(v=>v*{K}):niceTicks(y0,y1,opts.y.n||4));"),
    ("else xticks=(opts.x.ticks||niceTicks(x0,x1,6)).map(", "else xticks=(opts.x.fmt==='pace'?paceTicks(x0,x1):opts.x.ticks||niceTicks(x0,x1,6)).map("),
    ("opts.y.ticks||niceTicks(0,ymax,4))){", f"opts.y.ticks||(opts.y.fmt==='km'?niceTicks(0,ymax/{K},4).map(v=>v*{K}):niceTicks(0,ymax,4)))){{"),
]


def lib_js():
    js = JS.strip() + "\n"
    if CFG.get("units") == "imperial":
        for old, new in IMPERIAL_JS:
            js = js.replace(old, new)
    return js


def assets():
    return {"assets/style.css": CSS.strip() + "\n", "assets/lib.js": lib_js(),
            "assets/page.js": "\n".join(x.strip() for x in (OBSIDIAN_JS, POP_JS, THEME_JS, NAV_JS, PERIOD_JS, TOC_JS, TAB_JS, SERVER_JS)) + "\n"}


def write_assets(root):
    for path, text in assets().items():
        (root / path).parent.mkdir(exist_ok=True)
        (root / path).write_text(text)


def help_link(filename: str) -> str:
    """The header's link to guide.html (build/guide.py): "Setup n/6" while setting up, else "?"."""
    import guide
    prog = guide.setup_progress()
    on = " on" if filename == "guide.html" else ""
    if prog:
        return f'<a class="help setup{on}" href="guide.html" title="Where setup stands, and what you can ask the agent">Setup {prog}</a>'
    return f'<a class="help{on}" href="guide.html" title="Guide: what you can ask the agent" aria-label="Guide">?</a>'


def page(filename: str, title: str, description: str, body: str, data: dict, script: str, updated: str, toc: bool = True,
         periods: bool = False) -> str:
    """toc: build the page index (sidebar / chip bar) from the page's h2s and [data-toc] blocks, in TOC_JS.
    periods: show the Seasons / Years switch in the header (PERIOD_JS); the page has [data-period] blocks or onPeriod charts."""
    nav = '<span class="gap"></span>'.join(f'<div class="grp"><span class="gl">{label}</span>'
                                           + "".join(f'<a href="{href}" data-t="{name}"{" class=on" if href == filename else ""}>{name}</a>' for href, name in g) + "</div>"
                                           for label, g in nav_groups())
    current = next((name for _, g in NAV_GROUPS for href, name in g if href == filename), title)
    # the data date sits under the page title, not in the header (2026-11-14)
    try:
        when = datetime.date.fromisoformat(updated).strftime("%-d %b %Y")
    except ValueError:
        when = updated
    if filename not in ("index.html", "guide.html"):  # the overview's lede already says it; the guide isn't data
        body = body.replace("</h1>", f'</h1>\n<p class="updated" title="generated by build/build.py">Data to {when}</p>', 1)
    return f"""<!doctype html>
<!-- Generated by build/build.py: edits to this file are lost at the next build. Change config.json, data/ or a
     plugin instead (docs/customising.md). -->
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)}</title>
<meta name="description" content="{html.escape(description)}">
<link rel="icon" href="{icon(filename)}">
<script>try{{const t=localStorage.getItem("theme");if(t==="dark"||t==="light")document.documentElement.dataset.theme=t}}catch(e){{}}</script>
<link rel="stylesheet" href="assets/style.css">
</head>
<body>
<header class="top"><div class="in">
  <a class="brand" href="index.html" title="Overview" aria-label="pacecraft: overview">{mark_svg(' class="mark" aria-hidden="true"')}<span class="wm">pacecraft</span></a>
  <button type="button" class="navbtn" aria-expanded="false" aria-label="Pages">› {html.escape(current)}<span class="chev">▾</span></button>
  <nav>{nav}</nav>
  <span class="sp"></span>
  {'<div class="toggle ptoggle" title="Group the per-year analyses by running season (1 Sep → 31 Aug) or calendar year"><button data-p="season">Seasons</button><button data-p="year">Years</button></div>' if periods else ""}
  {help_link(filename)}
  <button type="button" class="theme" aria-label="Switch between light and dark theme" title="Light / dark theme"></button>
</div></header>
<script>(function(){{const h=document.querySelector('header.top'),i=h.firstElementChild;if(i.scrollWidth>i.clientWidth+1)h.classList.add('compact')}})()</script>
{'<div class="tocbar"><div class="in"></div></div>' if toc else ""}
<div class="layout{' toc' if toc else ''}">
{'<aside class="toc"><div class="h">ON THIS PAGE</div></aside>' if toc else ""}
<main>
{body}
</main>
</div>
<footer>{html.escape(FOOTER)}</footer>
<script>const DATA={json.dumps(data, ensure_ascii=False, separators=(",", ":"))};</script>
<script src="assets/lib.js"></script>
<script>{script}</script>
<script src="assets/page.js"></script>
</body>
</html>
"""
