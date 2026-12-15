from markupsafe import Markup

FAVICON = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAABAAAAAQCAMAAAAoLQ9TAAABCFBMVEUAAAA+uf4Ah/2p3PxyvPqNzPkSmP6b0/qTz/mIyPeGx/eIyPeZ0vonpv1qu/ii2fx1wviGx/cFjP0erf+p3PyAxfeAxPcWof6q3PyHyPeKyfgJi/2HzfxCuv4Lk/6p3Pyd2PyGx/cBh/0cqP+Hx/ep3PyGx/dTrvmp3PyGx/cRm/6p3Pya1vyGx/eJyPcGjf0brf+Y0vqp3PwXov6ExvcMlf6p3Pyi2vwap/+FzP2IyPeHyPcPmf4Jkv4Di/16w/gerf8VoP6Ex/hErftft/o8t/4vrv4Ljv2h2Pwsn/xStvtZuvpZtPpNsPpvwvlVsfl0wPh/xPcdrP8Un/40pfwjnPw8qfuLyvgsmPXHAAAANnRSTlMA/sR/BxT+/v7CpjQr/v729fX06ufn59nZ2c/HxMDAp6Wcj46Eg4B8cG9tW1JRUE1FRTYkHRKiySDqAAAAsklEQVQY003P1RqCQBQE4KNid3d3N+quugrYUub7v4ko8sFczfx3A2o8xZoV9FibSYScPeo/qa4TS9czF3C5f9vtCsrs88Wz+3O0MgGoxxASD1eM8GUv4NQQ0icf4g48kRlCsONoAfPaxkri6cExmLHT9BdWS++FEOZtX8w0uM93gmNG67Cd30zKMMJGgyqUQkaItIHq52wa+PMjUDJtxVXIdLQ343J4d0w0jH8H2YJHbR8fvSVyLKSviQAAAABJRU5ErkJggg=="

LOGO_SVG = """<svg class="cn-logo" aria-hidden="true" viewBox="368 0 266 264" xmlns="http://www.w3.org/2000/svg">
                    <path d="M501 263.003L369.331 189.647L369 73.1022L500.602 146.459L500.934 263.003H501Z" fill="url(#conan-logo-gradient)"/>
                    <path d="M500.67 146.458L369.068 73.1021L501.067 0L632.67 73.3562L500.67 146.458Z" fill="#86C7F7"/>
                    <path fill-rule="evenodd" clip-rule="evenodd" d="M503.717 39.7583L496.101 40.584L494.975 41.0286H493.782L492.723 41.4733L486.762 42.807L485.901 43.188H485.106L484.377 43.7596L473.383 47.6973L472.853 48.1419C467.886 49.9838 463.846 52.5878 459.541 54.7472L459.077 55.2552C455.169 57.3511 453.845 58.431 451.129 60.9715L450.467 61.4159L447.751 64.9092L447.221 65.3538L446.294 67.1321L445.831 67.6401C442.718 74.4359 442.784 75.5156 443.446 83.4545L443.976 84.2802V85.1059L444.374 85.8045L445.367 88.2815L445.831 88.8531L446.294 90.1234L446.824 90.5678C448.414 93.2989 450.334 95.4584 452.255 97.4272C453.315 98.5705 457.819 102.064 459.607 102.953L460.07 103.461C463.713 105.112 466.362 107.208 470.932 108.732L471.528 109.113L480.404 111.781L481.397 112.225C484.444 112.543 487.689 113.432 491.067 113.813C494.776 114.258 496.763 112.543 499.809 111.273L500.406 110.828H500.803L501.399 110.384L515.506 104.159L516.103 103.715H516.5L517.096 103.27L525.242 99.5866L524.514 99.2691C519.745 99.0786 514.116 99.7772 508.949 99.6502C503.783 99.5232 498.948 98.6339 494.246 98.3799L493.253 97.9352C489.808 97.6177 486.364 96.2205 483.45 95.2679L482.788 94.8868C478.019 93.2355 473.648 89.6153 471.528 85.9316C468.283 79.9615 470.27 75.5791 472.787 70.5616L473.317 70.1172L473.78 69.2915L474.31 68.8469C476.893 65.3537 483.119 60.5267 489.345 58.6214L490.007 58.2403L496.564 56.462L497.491 56.0175H498.485L499.478 55.5729L503.85 55.1919C504.909 54.5567 505.439 54.6203 506.963 54.6203H517.096C518.686 54.6203 520.076 54.6202 521.202 55.1919L527.097 55.954L527.825 56.462C531.402 56.9701 534.383 58.8755 537.429 59.9553L537.959 60.3997L539.813 61.2254L540.277 61.7336C543.456 63.3214 549.086 68.2753 550.278 72.213L550.676 72.8482C552 77.294 551.669 78.7547 550.676 83.1371L550.278 83.9627L548.622 87.3922L551.073 86.4396L551.603 85.9952L571.141 76.3412L571.671 75.8966L576.307 73.6738L576.837 73.2292L581.473 71.0063L582.003 70.4983C582.202 69.5456 576.175 64.782 574.85 63.5753L574.386 62.9403C572.797 61.6701 570.545 59.7646 568.69 58.6849L568.227 58.1769C566.372 57.1607 564.783 55.5729 562.995 54.7472L562.531 54.2392L557.828 51.6352L557.365 51.127L551.205 48.0786L550.609 47.6339L542.728 44.5217L542.065 44.1407L537.297 42.8705L536.568 42.3623H535.707L534.78 41.9813H533.919L533.058 41.4733C529.15 41.0922 524.911 39.8855 520.54 39.5044C515.308 39.0598 510.208 39.6314 505.505 39.2503L503.651 39.6949L503.717 39.7583Z" fill="url(#conan-logo-gradient)"/>
                    <path d="M500.669 146.459L501 263.004L564.383 227.945V111.147L500.669 146.459Z" fill="#A9DCFC"/>
                    <path d="M633 189.964L632.669 73.3563L569.285 108.478V225.213L633 189.964Z" fill="#A9DCFC"/>
                    <path d="M569.285 108.479L564.384 111.146V227.944L569.285 225.213V108.479Z" fill="url(#conan-logo-gradient)"/>
                    <defs><linearGradient id="conan-logo-gradient"><stop stop-color="#0086FD"/><stop offset="1" stop-color="#21AFFF"/></linearGradient></defs>
                </svg>"""

THEME_CSS = r"""
:root {
  color-scheme: light;
  --cn-sans: "Inter", system-ui, -apple-system, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
  --cn-mono: "JetBrains Mono", ui-monospace, SFMono-Regular, "SF Mono", Menlo, Consolas, monospace;
  --cn-bg: #f4f7fc;
  --cn-surface: #ffffff;
  --cn-surface-2: #f3f7fe;
  --cn-border: #e6eaf2;
  --cn-border-strong: #d7deec;
  --cn-text: #0b1220;
  --cn-text-2: #2a3346;
  --cn-muted: #5b657a;
  --cn-heading: #082b6b;
  --cn-accent: #1a73e8;
  --cn-accent-solid: #1a73e8;
  --cn-accent-strong: #0e4fb8;
  --cn-accent-soft: #e6f0fe;
  --cn-ring: rgba(26, 115, 232, .22);
  --cn-link: #1a73e8;
  --cn-shadow: 0 1px 2px rgba(10, 30, 70, .06);
  --cn-shadow-lg: 0 16px 32px -22px rgba(10, 30, 70, .35);
  --cn-radius: 12px;
  --cn-ok: #0e5a35;      --cn-ok-bg: #dbf4e5;      --cn-ok-line: #a6d9bb;
  --cn-info: #0e4fb8;    --cn-info-bg: #e6f0fe;    --cn-info-line: #b7d2fa;
  --cn-warn: #7a4b00;    --cn-warn-bg: #fdf0d2;    --cn-warn-line: #efd085;
  --cn-bad: #b42318;     --cn-bad-bg: #fde8e6;     --cn-bad-line: #f3b3ac;
  --cn-violet: #5b2fc9;  --cn-violet-bg: #efe9fd;  --cn-violet-line: #d1c2f5;
  --cn-bad-solid: #d9363e;
  --cn-ok-solid: #2f9e44;
  --cn-warn-solid: #f0a30a;
  --cn-violet-solid: #7048e8;
  --cn-sev-critical: #c62828;
  --cn-sev-high: #e8590c;
  --cn-sev-medium: #f0a30a;
  --cn-sev-low: #1a73e8;
  --cn-st-cache: #8cc4ff;
  --cn-st-download: #a6d58a;
  --cn-st-build: #f5cf6b;
  --cn-st-missing: #f59e6c;
  --cn-st-update: #6fd3b5;
  --cn-st-skip: #ffffff;
  --cn-st-editable: #bfeaf2;
  --cn-st-editable-build: #4cc9dd;
  --cn-st-invalid: #f08a85;
  --cn-st-platform: #d3a9f5;
  --cn-st-text: #0b1220;
}
html[data-theme="dark"] {
  color-scheme: dark;
  --cn-bg: #0b1220;
  --cn-surface: #0e1525;
  --cn-surface-2: #131c30;
  --cn-border: #1c2840;
  --cn-border-strong: #2a3752;
  --cn-text: #e6eaf2;
  --cn-text-2: #c9d3e6;
  --cn-muted: #8fa0c0;
  --cn-heading: #e6f0fe;
  --cn-accent: #5ea2ff;
  --cn-accent-solid: #2b78e4;
  --cn-accent-strong: #8ab8ff;
  --cn-accent-soft: rgba(94, 162, 255, .14);
  --cn-ring: rgba(94, 162, 255, .32);
  --cn-link: #7db4ff;
  --cn-shadow: 0 1px 2px rgba(0, 0, 0, .4);
  --cn-shadow-lg: 0 16px 32px -20px rgba(0, 0, 0, .7);
  --cn-ok: #9bdc84;      --cn-ok-bg: rgba(111, 183, 82, .16);   --cn-ok-line: rgba(111, 183, 82, .45);
  --cn-info: #8ab8ff;    --cn-info-bg: rgba(94, 162, 255, .15); --cn-info-line: rgba(94, 162, 255, .45);
  --cn-warn: #f2c66d;    --cn-warn-bg: rgba(240, 190, 90, .14); --cn-warn-line: rgba(240, 190, 90, .42);
  --cn-bad: #ff9d94;     --cn-bad-bg: rgba(255, 120, 110, .15); --cn-bad-line: rgba(255, 120, 110, .45);
  --cn-violet: #c4a8ff;  --cn-violet-bg: rgba(160, 120, 240, .16); --cn-violet-line: rgba(160, 120, 240, .45);
  --cn-bad-solid: #f2555a;
  --cn-ok-solid: #4cc46a;
  --cn-warn-solid: #f0b429;
  --cn-violet-solid: #9b7bf0;
  --cn-sev-critical: #e5484d;
  --cn-sev-high: #f0792e;
  --cn-sev-medium: #f0b429;
  --cn-sev-low: #3b8cf0;
  --cn-st-skip: #1b2740;
  --cn-st-text: #0b1220;
}
*, *::before, *::after { box-sizing: border-box; }
html { -webkit-text-size-adjust: 100%; }
body { margin: 0; background: var(--cn-bg); color: var(--cn-text); font: 14px/1.55 var(--cn-sans);
       -webkit-font-smoothing: antialiased; text-rendering: optimizeLegibility; }
a { color: var(--cn-link); text-decoration: none; }
a:hover { text-decoration: underline; }
code, pre, kbd { font-family: var(--cn-mono); }
[hidden] { display: none !important; }
::selection { background: var(--cn-ring); }

.cn-header { position: sticky; top: 0; z-index: 50; display: flex; align-items: center; gap: 14px;
             min-height: 56px; padding: 0 20px; background: var(--cn-surface); border-bottom: 1px solid var(--cn-border); }
.cn-brand { display: inline-flex; align-items: center; gap: 10px; color: var(--cn-heading); font-size: 18px;
            font-weight: 800; letter-spacing: -.03em; }
.cn-brand:hover { text-decoration: none; }
.cn-logo { height: 28px; width: auto; flex: none; }
.cn-sep { width: 1px; height: 22px; background: var(--cn-border-strong); flex: none; }
.cn-title { margin: 0; font-size: 15px; font-weight: 600; letter-spacing: -.01em; color: var(--cn-text-2); white-space: nowrap; }
.cn-header-meta { flex: 1; min-width: 0; display: flex; align-items: center; justify-content: flex-end; flex-wrap: wrap; gap: 6px 8px; }
.cn-theme { display: inline-grid; place-items: center; width: 34px; height: 34px; padding: 0; flex: none; cursor: pointer;
            border: 1px solid var(--cn-border-strong); border-radius: 8px; background: var(--cn-surface); color: var(--cn-muted); }
.cn-theme:hover { border-color: var(--cn-accent); color: var(--cn-accent); }
.cn-theme svg { width: 16px; height: 16px; fill: none; stroke: currentColor; stroke-width: 2; stroke-linecap: round; stroke-linejoin: round; }
.cn-theme .cn-moon { display: none; }
html[data-theme="dark"] .cn-theme .cn-moon { display: block; }
html[data-theme="dark"] .cn-theme .cn-sun { display: none; }
.cn-subbar { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; padding: 10px 20px;
             background: var(--cn-surface-2); border-bottom: 1px solid var(--cn-border); }
.cn-sep-v { width: 1px; height: 18px; margin: 0 4px; background: var(--cn-border-strong); }
.cn-container { max-width: 1400px; margin: 0 auto; padding: 28px 24px 8px; }
.cn-h1 { margin: 0; font-size: 26px; font-weight: 750; letter-spacing: -.025em; color: var(--cn-heading); }
.cn-lead { margin: 4px 0 0; color: var(--cn-muted); }
.cn-eyebrow { font: 600 11px/1.4 var(--cn-mono); letter-spacing: .08em; text-transform: uppercase; color: var(--cn-muted); }
.cn-label { font-size: 11px; font-weight: 600; letter-spacing: .06em; text-transform: uppercase; color: var(--cn-muted); }
.cn-muted { color: var(--cn-muted); }

.cn-card { background: var(--cn-surface); border: 1px solid var(--cn-border); border-radius: var(--cn-radius); box-shadow: var(--cn-shadow); }
.cn-stats { display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 12px; margin: 22px 0 16px; }
.cn-stat { padding: 14px 16px; }
.cn-stat-value { display: block; font-size: 28px; font-weight: 750; line-height: 1.15; letter-spacing: -.025em; color: var(--cn-heading); }
.cn-stat-label { display: flex; align-items: center; gap: 7px; margin-top: 2px; }
.cn-stat-label::before { content: ""; width: 8px; height: 8px; border-radius: 50%; background: var(--cn-stat-color, var(--cn-accent)); flex: none; }
.cn-toolbar { display: flex; flex-wrap: wrap; align-items: center; gap: 10px 20px; padding: 10px 14px; margin-bottom: 16px;
              background: var(--cn-surface); border: 1px solid var(--cn-border); border-radius: var(--cn-radius); }

.cn-pill { display: inline-flex; align-items: center; gap: 6px; padding: 2px 10px; border-radius: 999px; white-space: nowrap;
           border: 1px solid var(--cn-border-strong); background: var(--cn-surface); color: var(--cn-text-2);
           font: 500 12px/1.6 var(--cn-mono); }
.cn-pill b { font-weight: 700; color: var(--cn-text); }
.cn-pill--accent { background: var(--cn-info-bg); border-color: var(--cn-info-line); color: var(--cn-info); }
.cn-pill--accent b { color: inherit; }
.cn-pill--ok { background: var(--cn-ok-bg); border-color: var(--cn-ok-line); color: var(--cn-ok); }
.cn-pill--warn { background: var(--cn-warn-bg); border-color: var(--cn-warn-line); color: var(--cn-warn); }
.cn-pill--bad { background: var(--cn-bad-bg); border-color: var(--cn-bad-line); color: var(--cn-bad); }
.cn-pill--violet { background: var(--cn-violet-bg); border-color: var(--cn-violet-line); color: var(--cn-violet); }
.cn-pill--ok b, .cn-pill--warn b, .cn-pill--bad b, .cn-pill--violet b { color: inherit; }
.cn-dot { width: 8px; height: 8px; border-radius: 50%; background: var(--cn-dot, currentColor); flex: none; }
.cn-sev { display: inline-block; padding: 1px 10px; border-radius: 999px; color: #fff; font: 650 12px/1.6 var(--cn-sans); white-space: nowrap; }
.cn-sev--critical { background: var(--cn-sev-critical); }
.cn-sev--high { background: var(--cn-sev-high); }
.cn-sev--medium { background: var(--cn-sev-medium); color: #2b1d00; }
.cn-sev--low { background: var(--cn-sev-low); }
.cn-chip { display: inline-block; padding: 1px 8px; border: 1px solid var(--cn-border-strong); border-radius: 6px;
           background: var(--cn-surface); color: var(--cn-text); font: 12px/1.6 var(--cn-mono); white-space: nowrap; }

.cn-btn { display: inline-flex; align-items: center; justify-content: center; gap: 6px; padding: 7px 14px; cursor: pointer;
          border: 1px solid var(--cn-border-strong); border-radius: 8px; background: var(--cn-surface); color: var(--cn-text);
          font: 600 13px/1.2 var(--cn-sans); transition: border-color .15s, color .15s, background .15s; }
.cn-btn:hover { border-color: var(--cn-accent); color: var(--cn-accent); text-decoration: none; }
.cn-btn--primary { background: var(--cn-accent-solid); border-color: transparent; color: #fff; }
.cn-btn--primary:hover { background: var(--cn-accent-strong); border-color: transparent; color: #fff; }
.cn-btn--sm { padding: 3px 10px; font-size: 12px; border-radius: 6px; }

.cn-switch { display: inline-flex; align-items: center; gap: 10px; cursor: pointer; user-select: none; }
.cn-switch input { appearance: none; -webkit-appearance: none; position: relative; flex: none; width: 34px; height: 20px; margin: 0;
                   border-radius: 10px; background: var(--cn-border-strong); cursor: pointer; transition: background .15s; }
.cn-switch input::after { content: ""; position: absolute; top: 2px; left: 2px; width: 16px; height: 16px; border-radius: 50%;
                          background: #fff; box-shadow: 0 1px 2px rgba(0, 0, 0, .35); transition: transform .15s; }
.cn-switch input:checked { background: var(--cn-accent-solid); }
.cn-switch input:checked::after { transform: translateX(14px); }
.cn-switch input:focus-visible { outline: 2px solid var(--cn-accent); outline-offset: 2px; }
.cn-input { width: 100%; padding: 8px 12px; border: 1px solid var(--cn-border-strong); border-radius: 8px;
            background: var(--cn-surface); color: var(--cn-text); font: inherit; outline: none; transition: border-color .15s, box-shadow .15s; }
.cn-input::placeholder { color: var(--cn-muted); opacity: .85; }
.cn-input:focus { border-color: var(--cn-accent); box-shadow: 0 0 0 3px var(--cn-ring); }

.cn-table { width: 100%; border-collapse: collapse; }
.cn-table th { padding: 11px 14px; text-align: left; background: var(--cn-surface-2); color: var(--cn-muted); border-bottom: 1px solid var(--cn-border);
               font-size: 11px; font-weight: 600; letter-spacing: .06em; text-transform: uppercase; }
.cn-table td { padding: 14px; vertical-align: top; border-top: 1px solid var(--cn-border); }
.cn-table tbody tr:first-child td { border-top: 0; }
.cn-table tbody tr:hover td { background: var(--cn-surface-2); }
.cn-pkg { font: 13px/1.45 var(--cn-mono); overflow-wrap: anywhere; }
.cn-pkg b { font-weight: 650; color: var(--cn-text); }
.cn-pkg span { color: var(--cn-muted); }
.cn-footer { padding: 22px 20px 28px; text-align: center; color: var(--cn-muted); font-size: 12px; }
.cn-footer p { margin: 4px 0; }
.cn-kbd { padding: 1px 6px; border: 1px solid var(--cn-border-strong); border-bottom-width: 2px; border-radius: 5px; background: var(--cn-surface-2); font: 11px var(--cn-mono); }

::-webkit-scrollbar { width: 10px; height: 10px; }
::-webkit-scrollbar-track { background: transparent; }
::-webkit-scrollbar-thumb { background: var(--cn-border-strong); border-radius: 999px; border: 2px solid transparent; background-clip: content-box; }
::-webkit-scrollbar-thumb:hover { background: var(--cn-muted); background-clip: content-box; border: 2px solid transparent; }
@media (max-width: 640px) {
    .cn-header { position: static; flex-wrap: wrap; gap: 8px 12px; padding: 8px 14px; }
    .cn-header-meta { order: 3; flex: 1 0 100%; justify-content: flex-start; }
    .cn-theme { margin-left: auto; }
}
@media print { .cn-noprint { display: none !important; } .cn-header { position: static; } }
"""

THEME_JS = r"""
(function () {
    var KEY = "conan-report-theme", root = document.documentElement;
    var query = window.matchMedia ? window.matchMedia("(prefers-color-scheme: dark)") : null;
    function stored() { try { return localStorage.getItem(KEY); } catch (e) { return null; } }
    function apply(theme, persist) {
        root.setAttribute("data-theme", theme);
        if (persist) { try { localStorage.setItem(KEY, theme); } catch (e) {} }
        document.dispatchEvent(new CustomEvent("conan-theme", {detail: theme}));
    }
    apply(stored() || (query && query.matches ? "dark" : "light"));
    if (query && query.addEventListener) {
        query.addEventListener("change", function (e) { if (!stored()) apply(e.matches ? "dark" : "light"); });
    }
    document.addEventListener("click", function (e) {
        if (e.target.closest && e.target.closest(".cn-theme")) {
            apply(root.getAttribute("data-theme") === "dark" ? "light" : "dark", true);
        }
    });
    var printed = null;
    window.addEventListener("beforeprint", function () { printed = root.getAttribute("data-theme"); apply("light"); });
    window.addEventListener("afterprint", function () { if (printed) apply(printed); });
    window.conanColor = function (name) { return getComputedStyle(root).getPropertyValue(name).trim(); };
})();
"""

_THEME_TOGGLE = (
    '<button type="button" class="cn-theme cn-noprint" title="Switch between light and dark theme" '
    'aria-label="Switch between light and dark theme">'
    '<svg class="cn-sun" viewBox="0 0 24 24"><circle cx="12" cy="12" r="4"/>'
    '<path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg>'
    '<svg class="cn-moon" viewBox="0 0 24 24"><path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/></svg>'
    '</button>'
)


def theme_context():
    def footer(version):
        return Markup('<footer class="cn-footer cn-noprint">Generated by <a href="https://conan.io">Conan</a> '
                      '<b>%s</b> &middot; JFrog</footer>') % str(version)

    return {
        "conan_head": Markup('<link rel="icon" type="image/png" href="%s">\n<style>\n%s\n</style>\n'
                             '<script>\n%s\n</script>') % (FAVICON, Markup(THEME_CSS), Markup(THEME_JS)),
        "conan_brand": Markup('<a class="cn-brand" href="https://conan.io" target="_blank" rel="noopener">%s'
                              '<span>Conan</span></a>') % Markup(LOGO_SVG),
        "conan_theme_toggle": Markup(_THEME_TOGGLE),
        "conan_footer": footer,
    }
