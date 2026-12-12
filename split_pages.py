#!/usr/bin/env python3
"""
DineFlow single-file -> multi-page splitter.

Usage:   python split_pages.py index.html site
Result:  site/index.html (customer QR menu), pos.html, kot.html, menu.html, ...
         site/assets/style.css, app.js, nav.js
"""
import re, sys, pathlib

src_path = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else 'index.html')
out = pathlib.Path(sys.argv[2] if len(sys.argv) > 2 else 'site')
src = src_path.read_text(encoding='utf-8')
(out / 'assets').mkdir(parents=True, exist_ok=True)

# tab id, file name, title
PAGES = [
    ('dashboard', 'dashboard', 'Dashboard'),
    ('pos', 'pos', 'POS Counter'),
    ('kot', 'kot', 'Kitchen Display (KOT)'),
    ('menu', 'menu', 'Menu Items'),
    ('categories', 'categories', 'Menu Categories'),
    ('tables', 'tables', 'Table Setup'),
    ('reports', 'reports', 'Sales & Order History'),
    ('customers', 'customers', 'Customers'),
    ('finance', 'finance', 'Profit & Loss'),
    ('expenses', 'expenses', 'Daily Expenses'),
    ('suppliers', 'suppliers', 'Suppliers'),
    ('rc', 'report-center', 'Report Center'),
]
FILE = {t: f + '.html' for t, f, _ in PAGES}

# ---------- 1. pull out <style> and inline <script> ----------
styles = re.findall(r'<style>(.*?)</style>', src, re.S)
src = re.sub(r'<style>.*?</style>', '', src, flags=re.S)
scripts = re.findall(r'<script>(.*?)</script>', src, re.S)
src = re.sub(r'<script>.*?</script>', '', src, flags=re.S)

early = [s for s in scripts if 'Early loading screen' in s]
rest = [s for s in scripts if 'Early loading screen' not in s]

js = []
for s in rest:
    if 'const K_MENU' in s:      # main engine: must stay unwrapped (top-level const/function)
        js.append(s)
    else:                        # addons: isolate errors, like separate <script> tags did
        js.append('try {\n' + s + '\n} catch (e) { console.error(e); }')

# ---------- 2. head / body ----------
head = re.search(r'<head>(.*?)</head>', src, re.S).group(1)
head = re.sub(r'<title>.*?</title>', '', head, flags=re.S)
head = re.sub(r'<!--.*?-->', '', head, flags=re.S)
bm = re.search(r'<body([^>]*)>(.*?)</body>', src, re.S)
body_attrs, body = bm.group(1), bm.group(2)
body = re.sub(r'<!--.*?-->', '', body, flags=re.S)
body = re.sub(r'<link[^>]*Urbanist[^>]*>', '', body)

# sidebar buttons -> real <a href> links
def to_link(m):
    cls, on, tab, inner = m.group(1), m.group(2) or '', m.group(3), m.group(4)
    return f'<a href="{FILE.get(tab, "dashboard.html")}" class="{cls}{on}" data-t="{tab}">{inner}</a>'
body = re.sub(
    r'<button type="button" class="(pb-it|pb-kid)( on)?" data-t="(\w+)" onclick="switchTab\(\'\w+\'\)">(.*?)</button>',
    to_link, body, flags=re.S)

# the original has no Customers view (renderCustomersView had nothing to draw into)
if 'id="view-customers"' not in body:
    cust = '''
      <div id="view-customers" class="hidden max-w-5xl mx-auto p-4 sm:p-6 space-y-5">
        <div class="rd-card p-5"><h2 class="text-xl font-bold text-slate-900">Customers</h2>
          <p class="text-xs text-slate-500">Everyone who has ordered, with total spent and pending due.</p></div>
        <div class="rd-card overflow-hidden"><div class="overflow-x-auto">
          <table class="w-full text-left text-xs sm:text-sm">
            <thead class="bg-slate-50 font-semibold border-b border-slate-200"><tr>
              <th class="py-3 px-4">#</th><th class="py-3 px-3">Name</th><th class="py-3 px-3">Phone</th>
              <th class="py-3 px-3 text-center">Orders</th><th class="py-3 px-3 text-right">Total Spent</th>
              <th class="py-3 px-3 text-right">Due</th></tr></thead>
            <tbody id="customers-tbody" class="divide-y divide-slate-100"></tbody>
          </table></div></div>
      </div>
'''
    body = body.replace('</main>', cust + '    </main>', 1)

# ---------- 3. shared assets ----------
extra_css = '''
a.pb-it, a.pb-kid { text-decoration: none; }
a.pb-kid { display: block; }
'''
(out / 'assets' / 'style.css').write_text('\n'.join(styles) + extra_css, encoding='utf-8')
(out / 'assets' / 'app.js').write_text('\n;\n'.join(js), encoding='utf-8')

NAV_JS = '''/* Page navigation layer: every tab = its own page/link */
(function () {
  const PAGE = document.body.dataset.page;
  if (!PAGE || PAGE === 'index') return;               // index.html = customer QR menu only
  const FILES = %s;
  const TITLES = %s;
  const go = t => { location.href = FILES[t] || 'dashboard.html'; };

  const realSwitch = window.switchTab;
  window.switchTab = function (tab) { if (tab !== PAGE) { go(tab); return; } realSwitch(tab); };

  // "Settle & Bill" from another page: open POS first, then load that KOT there
  const realLoad = window.loadKotToCart;
  window.loadKotToCart = function (id) {
    if (PAGE !== 'pos') { sessionStorage.setItem('rp_load_kot', id); go('pos'); return; }
    realLoad(id);
  };

  // table QR must always point to index.html (customer page), not the current page
  window.tqBase = function () {
    return (shopConfig.menuBaseUrl || '').trim() || new URL('index.html', location.href).href;
  };

  window.addEventListener('DOMContentLoaded', () => {
    try { document.title = TITLES[PAGE] + ' - ' + shopConfig.name; } catch (e) {}
    realSwitch(PAGE);
    const k = sessionStorage.getItem('rp_load_kot');
    if (k && PAGE === 'pos') {
      sessionStorage.removeItem('rp_load_kot');
      if (activeKots.some(x => x.id === k)) realLoad(k);
    }
  });
})();
''' % (
    '{' + ','.join(f"'{t}':'{FILE[t]}'" for t in FILE) + '}',
    '{' + ','.join(f"'{t}':'{ti}'" for t, _, ti in PAGES) + '}',
)
(out / 'assets' / 'nav.js').write_text(NAV_JS, encoding='utf-8')

# ---------- 4. pages ----------
URBANIST = '<link href="https://fonts.googleapis.com/css2?family=Urbanist:wght@400;500;600;700;800&display=swap" rel="stylesheet">'

def set_views(html, own):
    def fix(m):
        vid, cls = m.group(2), m.group(3).split()
        cls = [c for c in cls if c != 'hidden']
        if vid != own:
            cls.insert(0, 'hidden')
        return f'{m.group(1)}{" ".join(cls)}">'
    return re.sub(r'(<div id="view-(\w+)" class=")([^"]*)">', fix, html)

def build(fname, pid, title):
    h = head
    if pid == 'index':
        pre = ("<script>if(new URLSearchParams(location.search).get('table')===null)"
               "location.replace('pos.html');</script>\n" + '\n'.join(f'<script>{e}</script>' for e in early) + '\n')
        marker = '<link id="app-favicon"'
        h = h.replace(marker, pre + marker, 1) if marker in h else pre + h
    html = f'''<!DOCTYPE html>
<html lang="en" class="h-full bg-slate-100">
<head>
{h}
  {URBANIST}
  <title>{title}</title>
  <link rel="stylesheet" href="assets/style.css">
</head>
<body data-page="{pid}"{body_attrs}>
{set_views(body, pid)}
<script src="assets/app.js"></script>
<script src="assets/nav.js"></script>
</body>
</html>
'''
    (out / fname).write_text(html, encoding='utf-8')

build('index.html', 'index', 'Menu')
for tab, f, title in PAGES:
    build(f + '.html', tab, title)

print('Done ->', out.resolve())
for p in sorted(out.rglob('*.*')):
    print('  ', p.relative_to(out), f'{p.stat().st_size // 1024} KB')
