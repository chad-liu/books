#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""依 Plan2.md 規劃，用 D:\\Books\\html\\ 底下的資料夾重建根目錄 index.html。

規則：
  * html\\ 的每個子資料夾是一張卡片，依資料夾名稱升冪排序
  * 卡片內的條目順序依同資料夾內 order.md 的順序，用 <ol> 顯示流水序號
  * order.md 每行若為「標籤(https://...)」格式視為外部連結；
    否則視為本機檔名（不含 .html），連到同資料夾的 <檔名>.html
  * 沒有 order.md 的資料夾略過，不產生卡片（沒有依據可以排序內容）

用法：
    python tools/build_html_index.py
"""

import re
import sys
from html import escape
from pathlib import Path
from urllib.parse import quote

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

BOOKS_ROOT = Path(__file__).resolve().parent.parent
HTML_ROOT = BOOKS_ROOT / 'html'
OUT = BOOKS_ROOT / 'index.html'

URL_RE = re.compile(r'^(?P<label>.*?)\((?P<url>https?://[^\s()]+)\)\s*$')
# 本機條目若整行不是實際檔名，但去掉結尾的「(附註)」後是，就把整行當顯示用標籤、
# 附註前的部分當檔名去連結——例如 order.md 寫「蒙田(1533~1592)」，檔案仍是 蒙田.html。
# 若整行本身就是實際檔名（如「伊利亞德(荷馬).html」這種檔名本身帶括號的情況）優先採用，
# 不會被這條規則覆蓋，見 parse_order() 裡的比對順序。
LOCAL_LABEL_RE = re.compile(r'^(?P<name>.+?)\((?P<note>[^()]+)\)\s*$')

CSS = """:root{color-scheme:dark;
--bg:#1a1a2e;--text:#e8d5b7;--gold:#c9a94f;--panel:#16213e;--line:#24365c;--line2:#2d4a7a;
--muted:#9ba4b4;--faint:#8794a8;--link:#b8c5d6;--hov:#1e3a5f;--grp:#8fa3c4;--dash:#21304f;
--hd1:#0f3460;--hd2:#16213e;--hdh1:#c9a94f;--hdsub:#9ba4b4}
:root[data-theme="light"]{color-scheme:light;
--bg:#f2f5f7;--text:#22303a;--gold:#7a5a12;--panel:#ffffff;--line:#d5dfe5;--line2:#b7c5ce;
--muted:#4f6573;--faint:#4f6573;--link:#2c4a5e;--hov:#e8eef2;--grp:#3f5f78;--dash:#e1e8ed;
--hd1:#17324d;--hd2:#285b78;--hdh1:#f0d27a;--hdsub:#cfe0ec}
*{box-sizing:border-box;margin:0;padding:0}
body{background:var(--bg);color:var(--text);font-family:"Noto Serif TC","Microsoft JhengHei",serif;
line-height:1.7;padding-bottom:60px}
header{background:linear-gradient(135deg,var(--hd1),var(--hd2));padding:28px 32px 22px;
border-bottom:2px solid #c9a94f;position:sticky;top:0;z-index:50}
h1{color:var(--hdh1);font-size:1.7rem;letter-spacing:.08em}
.sub{color:var(--hdsub);font-size:.9rem;margin-top:6px}
.tools{margin-top:16px;display:flex;gap:10px;flex-wrap:wrap;align-items:center}
#cat{background:var(--panel);border:1px solid var(--line2);border-radius:6px;color:var(--gold);
padding:9px 13px;font-size:.95rem;font-family:inherit;cursor:pointer;min-width:190px}
#cat:focus{outline:none;border-color:#c9a94f}
#cat option{background:var(--panel);color:var(--text)}
#q{flex:1;min-width:220px;max-width:420px;background:var(--panel);border:1px solid var(--line2);
border-radius:6px;color:var(--text);padding:9px 13px;font-size:.95rem;font-family:inherit}
#q:focus{outline:none;border-color:#c9a94f}
#q::placeholder{color:var(--faint)}
.hint{color:var(--hdsub);font-size:.82rem}
.tree-link,#theme{background:var(--panel);border:1px solid var(--line2);border-radius:6px;color:var(--gold);
padding:9px 13px;font-size:.9rem;font-family:inherit;text-decoration:none;white-space:nowrap;
cursor:pointer;transition:border-color .15s}
.tree-link:hover,#theme:hover{border-color:#c9a94f;background:var(--hov)}
.empty{color:var(--faint);text-align:center;padding:50px;display:none}
main{padding:8px 32px}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(290px,1fr));gap:16px;margin-top:24px}
.card{background:var(--panel);border:1px solid var(--line);border-radius:9px;padding:15px 17px;
display:flex;flex-direction:column;transition:border-color .15s,transform .15s}
.card:hover{border-color:#c9a94f;transform:translateY(-2px)}
.card h3{font-size:1.1rem;margin-bottom:9px;color:var(--gold)}
.card h3 .cnt{color:var(--muted);font-size:.78rem;font-weight:400;margin-left:7px}
ol{list-style-position:inside;font-size:.9rem;padding-left:.2rem}
li{padding:3px 0;border-bottom:1px dashed var(--dash)}
li.grp{list-style:none;border-bottom:none;padding:9px 0 0}
li.grp>b{color:var(--grp);font-size:.84rem;font-weight:600;letter-spacing:.04em}
li.grp>.cnt{color:var(--faint);font-size:.72rem;margin-left:6px}
li.grp>ol{margin-top:3px;padding-left:.9rem;border-left:1px solid var(--line)}
li:last-child{border-bottom:none}
li::marker{color:var(--faint)}
li a{color:var(--link);text-decoration:none;display:inline;padding:2px 4px;border-radius:4px}
li a:hover{background:var(--hov);color:var(--gold)}
li a.ext::after{content:" ↗";color:var(--faint);font-size:.75rem}
footer{color:var(--faint);font-size:.8rem;padding:34px 32px 0;text-align:center}
@media(max-width:600px){header{padding:20px}main{padding:8px 16px}}
"""


def local_href(folder_name, rel):
    """rel 是相對分類資料夾的路徑（不含 .html），可含子資料夾，例如
    「佛學總論/佛學學習藍圖」。每一段各自 quote，斜線保留成路徑分隔。"""
    parts = [quote(folder_name)] + [quote(s) for s in rel.split('/')]
    return 'html/' + '/'.join(parts) + '.html'


def display_label(rel):
    """條目顯示名只取最後一段檔名，不把子資料夾名字也印出來。"""
    return rel.rsplit('/', 1)[-1]


def group_of(rel):
    """條目所屬的子資料夾（卡片裡的分組小標）；直接放在分類資料夾下就沒有分組。"""
    return rel.rsplit('/', 1)[0] if '/' in rel else None


def parse_order(folder):
    order_file = folder / 'order.md'
    if not order_file.exists():
        return None

    # 連子資料夾一起收：分類資料夾底下再分子資料夾時（如 2-7.佛教 分成
    # 佛學總論、印度佛教…），order.md 以「子資料夾/檔名」引用。資料夾本身
    # 是平的時候鍵就等於檔名，與原本行為相同。
    # 「XXX_files」是瀏覽器另存網頁的資源資料夾，裡面的 .html 不是獨立頁面
    html_files = {p.relative_to(folder).with_suffix('').as_posix()
                  for p in folder.rglob('*.html')
                  if not any(s.endswith('_files')
                             for s in p.relative_to(folder).parts[:-1])}
    items = []
    for raw in order_file.read_text(encoding='utf-8').splitlines():
        line = raw.strip()
        if not line:
            continue
        if re.fullmatch(r'[-=—_]{3,}', line):
            continue  # 純分隔線，用來把 order.md 排版成幾個小節，不是條目
        m = URL_RE.match(line)
        if m:
            label = m.group('label').strip() or m.group('url')
            items.append({'label': label, 'href': m.group('url'),
                          'external': True, 'group': None})
            continue
        if line in html_files:
            items.append({'label': display_label(line),
                          'href': local_href(folder.name, line),
                          'external': False, 'group': group_of(line)})
            continue
        m2 = LOCAL_LABEL_RE.match(line)
        name = m2.group('name').strip() if m2 else None
        if name and name in html_files:
            items.append({'label': display_label(line),
                          'href': local_href(folder.name, name),
                          'external': False, 'group': group_of(name)})
            continue
        print('[警告] %s/order.md 列了「%s」但資料夾內找不到對應的 .html 檔，已略過'
              % (folder.name, line))
    return items


PREFIX_RE = re.compile(r'^(\d+(?:-\d+)*)\.')


def folder_sort_key(p):
    """資料夾排序：名稱開頭的編號（如 1-6、1-6-1）依數字分段比較，讓 1-6 排在
    1-6-1 前面（純字串排序時 '-' 比 '.' 小，會讓 1-6-1 跑到 1-6 前面）；
    沒有編號前綴的資料夾排在有編號的後面，彼此依名稱排序。"""
    m = PREFIX_RE.match(p.name)
    if m:
        return (0, tuple(int(x) for x in m.group(1).split('-')), p.name)
    return (1, (), p.name)


def build():
    cards = []
    for folder in sorted((p for p in HTML_ROOT.iterdir() if p.is_dir()), key=folder_sort_key):
        items = parse_order(folder)
        if items is None:
            print('[略過] %s 沒有 order.md' % folder.name)
            continue
        cards.append((folder.name, items))

    total_items = sum(len(items) for _, items in cards)

    out = ['<!DOCTYPE html>', '<html lang="zh-TW">', '<head>', '<meta charset="UTF-8">',
           '<meta name="viewport" content="width=device-width,initial-scale=1.0">',
           '<title>Liu的知識圖譜</title>',
           # 繪製前先套用已儲存的主題，避免載入時閃一下預設色；與 treeview.html 共用 books.theme
           "<script>try{var t=localStorage.getItem('books.theme');"
           "if(t==='light'||t==='dark')document.documentElement.setAttribute('data-theme',t)}catch(e){}</script>",
           '<style>', CSS, '</style>',
           '</head>', '<body>', '<header>', '<h1>Liu的知識圖譜</h1>',
           '<div class="sub">%d 個分類 · %d 個項目</div>' % (len(cards), total_items),
           '<div class="tools">']

    out.append('<select id="cat"><option value="">📂 跳到分類…</option>')
    for i, (name, items) in enumerate(cards):
        out.append('<option value="cat-%d">%s（%d 項）</option>' % (i, escape(name), len(items)))
    out.append('</select>')

    out += ['<input id="q" type="search" placeholder="搜尋條目或分類…（按 / 快速聚焦）" autocomplete="off">',
            '<span class="hint">Esc 清除</span>',
            '<a class="tree-link" href="treeview.html" target="_blank" rel="noopener">🌳 檔案樹</a>',
            '<button id="theme" type="button"></button>',
            '</div>', '</header>',
            '<main>', '<div class="grid">']

    def entry_li(it):
        cls = ' ext' if it['external'] else ''
        return ('<li data-t="%s"><a class="%s" href="%s" target="_blank" '
                'rel="noopener">%s</a></li>'
                % (escape(it['label']), cls.strip(), escape(it['href']),
                   escape(it['label'])))

    for i, (name, items) in enumerate(cards):
        out.append('<article class="card" id="cat-%d" data-name="%s">' % (i, escape(name)))
        out.append('<h3>%s<span class="cnt">%d 項</span></h3>' % (escape(name), len(items)))
        out.append('<ol>')
        # 有子資料夾的分類：同一個子資料夾的條目收進一個分組小標底下，
        # 順序完全照 order.md（子資料夾第一次出現的位置就是它的位置）。
        # 沒有子資料夾的分類維持原本的平列。
        cur = None
        for it in items:
            g = it.get('group')
            if g != cur:
                if cur is not None:
                    out.append('</ol></li>')
                if g is not None:
                    n = sum(1 for x in items if x.get('group') == g)
                    out.append('<li class="grp" data-g="%s"><b>%s</b>'
                               '<span class="cnt">%d</span><ol>'
                               % (escape(g), escape(g), n))
                cur = g
            out.append(entry_li(it))
        if cur is not None:
            out.append('</ol></li>')
        out.append('</ol></article>')

    out += ['</div>', '<div class="empty">找不到符合的項目</div>', '</main>',
            '<footer>檔案位置：%s\\　·　依 html\\ 各資料夾的 order.md 排序</footer>'
            % escape(str(BOOKS_ROOT)),
            """<script>
var cat = document.getElementById('cat');
var q = document.getElementById('q');

function run() {
  var t = q.value.trim().toLowerCase();
  var shown = 0;
  document.querySelectorAll('.card').forEach(function (c) {
    var hitCard = c.dataset.name.toLowerCase().indexOf(t) >= 0;
    var any = hitCard;
    // 分組（子資料夾）小標：組名本身命中就整組顯示，否則看組內條目，
    // 整組都沒命中時連小標一起收起來。
    c.querySelectorAll('li.grp').forEach(function (g) {
      var hitGrp = hitCard || (!!t && g.dataset.g.toLowerCase().indexOf(t) >= 0);
      var anyKid = false;
      g.querySelectorAll('li[data-t]').forEach(function (li) {
        var hit = !t || hitGrp || li.dataset.t.toLowerCase().indexOf(t) >= 0;
        li.style.display = hit ? '' : 'none';
        if (hit) anyKid = true;
      });
      g.style.display = (!t || anyKid) ? '' : 'none';
      if (anyKid) any = true;
    });
    // 不屬於任何分組的條目（沒有子資料夾的分類）
    c.querySelectorAll('li[data-t]').forEach(function (li) {
      if (li.closest('li.grp')) return;
      var hit = !t || hitCard || li.dataset.t.toLowerCase().indexOf(t) >= 0;
      li.style.display = hit ? '' : 'none';
      if (hit) any = true;
    });
    c.style.display = (!t || any) ? '' : 'none';
    if (!t || any) shown++;
  });
  document.querySelector('.empty').style.display = shown ? 'none' : 'block';
}
q.addEventListener('input', run);
document.addEventListener('keydown', function (e) {
  if (e.key === '/' && document.activeElement !== q) { e.preventDefault(); q.focus(); }
  if (e.key === 'Escape') { q.value = ''; run(); q.blur(); }
});

cat.addEventListener('change', function () {
  var card = document.getElementById(cat.value);
  if (!card) return;
  // 搜尋條件可能正把該分類整張卡片藏起來，先清掉才跳得過去
  if (q.value.trim()) { q.value = ''; run(); }
  var top = card.getBoundingClientRect().top + window.pageYOffset
            - document.querySelector('header').offsetHeight - 8;
  window.scrollTo(0, Math.max(0, top));
  cat.selectedIndex = 0;
});

// 深色／淺色：預設深色（沿用原本外觀），按鈕切換後記在 localStorage（books.theme，與檔案樹共用）
var themeBtn = document.getElementById('theme');
function curTheme() {
  return document.documentElement.getAttribute('data-theme') === 'light' ? 'light' : 'dark';
}
function paintThemeBtn() {
  var dark = curTheme() === 'dark';
  themeBtn.textContent = dark ? '☀️ 淺色' : '🌙 深色';
  themeBtn.title = dark ? '切換成淺色模式' : '切換成深色模式';
}
themeBtn.addEventListener('click', function () {
  var next = curTheme() === 'dark' ? 'light' : 'dark';
  document.documentElement.setAttribute('data-theme', next);
  try { localStorage.setItem('books.theme', next); } catch (e) {}
  paintThemeBtn();
});
paintThemeBtn();
</script>""",
            '</body>', '</html>']

    OUT.write_text('\n'.join(out), encoding='utf-8')
    print('\n已產生 %s（%d 個分類、%d 個項目）' % (OUT, len(cards), total_items))


if __name__ == '__main__':
    build()
