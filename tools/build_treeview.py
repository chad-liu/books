#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""依 plan_treeview.md 規劃，掃描 D:\\Books\\html\\ 產生根目錄的 treeview.html。

跟 build_html_index.py 的差別：
  * index.html 是給讀者看的策展入口，只列 order.md 挑選過的條目
  * treeview.html 是給自己用的維護工具，列出資料夾裡的「全部」html 檔

規則：
  * 資料夾依名稱升冪排序（資料夾名已用數字前綴人工排好順序）
  * 檔案先依該資料夾 order.md 的順序，order.md 未列到的接在後面依檔名排序
  * 未列入 order.md 的檔案標記 o=false，前端會加淡色標記（順便當漏列偵測）
  * 同一人物第二頁以後（如「蒙田時間軸」緊接在「蒙田(1533~1592)」後面）在側欄樹狀
    選單裡顯示在主頁底下一層，純顯示層面的分組，實體檔案仍留在同一層，不搬動；
    規則見 order_structure()，只支援一層，不會產生孫層
  * 檔案樹在建置時烘進 treeview.html，因為 GitHub Pages 沒有目錄列表 API、
    file:// 又會被 CORS 擋掉，執行時抓不到目錄內容
  * 沒有 dark/light 切換：被瀏覽的頁面在 SVG 內寫死了上萬處顏色（不吃 CSS 變數），
    從外部無法正確改成深色，詳見 plan_treeview.md 第五節

用法：
    python tools/build_treeview.py
"""

import json
import re
import sys
from pathlib import Path

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

BOOKS_ROOT = Path(__file__).resolve().parent.parent
HTML_ROOT = BOOKS_ROOT / 'html'
OUT = BOOKS_ROOT / 'treeview.html'

URL_RE = re.compile(r'^(?P<label>.*?)\((?P<url>https?://[^\s()]+)\)\s*$')
SEP_RE = re.compile(r'^[-=_]{3,}$')
# 跟 build_html_index.py 同一套規則：整行不是實際檔名、但去掉結尾「(附註)」後是，
# 就把整行當顯示用標籤（如「蒙田(1533~1592)」），檔名仍對應 蒙田.html。
LOCAL_LABEL_RE = re.compile(r'^(?P<name>.+?)\((?P<note>[^()]+)\)\s*$')


def order_structure(folder, stems):
    """讀 order.md，依序回傳條目清單，每項為
    {'name': 對應到的本機檔名（不含 .html），找不到檔案時為 None,
     'label': 顯示用標籤,
     'parent': 這個條目該掛在哪個「主頁」（本機檔名）底下，沒有則 None}。

    只支援一層，兩種觸發方式都只巢狀一層深、彼此獨立：
    (1) 形如「名字(附註)」的條目（如「蒙田(1533~1592)」）視為某人物的主頁；
        緊接在它後面、直接以檔名比對成功的條目（如「蒙田時間軸」），依序掛在
        這個主頁底下，直到下一個「名字(附註)」格式條目或書架條目出現為止。
    (2) 檔名以「書架」結尾的條目（如「PISA_2025_書架」）視為書架主頁，一律掛在
        頂層（不會被前一個主頁收編），緊接在它後面的條目依序掛在它底下，直到
        下一個主頁或書架條目出現為止——用來讓檔案樹側欄把同一書架衍生出的頁面
        （如原始數據附錄）顯示在書架底下一層，不搬動任何實體檔案。
    空行不影響分組（見「4-1.哲學家」用空行分隔仍要維持巢狀的哲學家小傳＋時間軸）；
    分隔線（如 ---）會把 current_primary 重置為 None，用來明確結束目前的分組——
    例如書架不是排在 order.md 最後一段時，用分隔線把它的子項目和後面不相干的條目
    隔開，避免後面的條目被誤收編。外部連結一律視為獨立條目，不參與分組也不重置分組。"""
    f = folder / 'order.md'
    if not f.exists():
        return []
    items = []
    current_primary = None
    for line in f.read_text(encoding='utf-8').splitlines():
        s = line.strip()
        if not s:
            continue
        if SEP_RE.match(s):
            current_primary = None
            continue
        if URL_RE.match(s):
            items.append({'name': None, 'label': s, 'parent': None})
            continue
        if s in stems:
            is_shelf = s.endswith('書架')
            items.append({'name': s, 'label': s, 'parent': None if is_shelf else current_primary})
            if is_shelf:
                current_primary = s
            continue
        m = LOCAL_LABEL_RE.match(s)
        name = m.group('name').strip() if m else None
        if name and name in stems:
            items.append({'name': name, 'label': s, 'parent': None})
            current_primary = name
            continue
        items.append({'name': None, 'label': s, 'parent': None})  # 找不到對應檔案，原樣留著給排序用
    return items


PREFIX_RE = re.compile(r'^(\d+(?:-\d+)*)\.(.+)$')   # 資料夾編號階層，如 1、1-6、1-6-1


def is_saved_asset(path, folder):
    """瀏覽器「另存網頁」會把資源丟進與主檔同名的「XXX_files」資料夾，裡面的
    .html 是附屬資源（如 saved_resource.html）而不是獨立頁面，不列入檔案樹。"""
    return any(part.endswith('_files')
               for part in path.relative_to(folder).parts[:-1])


def build_folder_node(folder):
    """組出單一資料夾在檔案樹裡的節點：{'files': [...], 'total': N, 'orphans': N}。
    資料夾內沒有任何 .html 檔時回傳 None（沿用舊行為：空資料夾不產生節點）。"""
    # 連子資料夾一起收：分類資料夾底下再分子資料夾時（如 2-7.佛教 分成
    # 佛學總論、印度佛教…），以「子資料夾/檔名」當鍵，order.md 也用同樣寫法
    # 引用。資料夾本身是平的時候鍵就等於檔名，與原本行為相同。
    def key_of(p):
        return p.relative_to(folder).with_suffix('').as_posix()

    files = sorted((p for p in folder.rglob('*.html')
                    if p.is_file() and not is_saved_asset(p, folder)),
                   key=key_of)
    if not files:
        return None

    stems = {key_of(p) for p in files}
    structure = order_structure(folder, stems)
    labels = {it['name']: it['label'] for it in structure if it['name']}
    parent_of = {it['name']: it['parent'] for it in structure if it['name']}
    rank = {it['name']: i for i, it in enumerate(structure) if it['name']}
    # order.md 有列的排前面並照其順序，沒列的接在後面依檔名排
    files.sort(key=lambda p: (rank.get(key_of(p), len(rank)), key_of(p)))

    # 未列入 order.md 的「孤兒檔」也比照書架巢狀：檔名字首跟某個書架檔名
    # （去掉結尾「書架」二字）相同的話，自動掛在該書架底下——書架本身通常
    # 只在 order.md 列一行，但它衍生/收錄的原始頁面常常沒有各自列出。
    # 不影響「未列入 order.md」的標記，純粹是檔案樹側欄的顯示分組。
    shelf_prefixes = [(stem[:-2], stem) for stem in stems if stem.endswith('書架')]

    def resolve_parent(stem):
        if stem in parent_of:
            return parent_of[stem]
        for prefix, shelf in shelf_prefixes:
            if stem != shelf and stem.startswith(prefix):
                return shelf
        return None

    by_stem = {}
    top = []          # [(所屬子資料夾 or None, item)]
    orphans = 0
    for p in files:
        key = key_of(p)
        in_order = key in rank
        if not in_order:
            orphans += 1
        item = {
            # 顯示名只取最後一段檔名，路徑則保留子資料夾
            'n': labels.get(key, key).rsplit('/', 1)[-1] + '.html',
            'p': 'html/%s/%s' % (folder.name, key + '.html'),
            's': p.stat().st_size,
            'o': in_order,
            'children': [],
        }
        by_stem[key] = item
        parent = resolve_parent(key)
        if parent and parent in by_stem:
            by_stem[parent]['children'].append(item)
        else:
            sub = key.rsplit('/', 1)[0] if '/' in key else None
            top.append((sub, item))

    # 子資料夾在檔案樹裡自成一層（收合式的 group 節點），檔案縮排到它底下。
    # 子資料夾的先後＝它在 order.md 第一次出現的位置；order.md 沒提到的
    # 接在最後。資料夾本身是平的時候完全不會產生 group 節點。
    files_out, groups, seen = [], {}, []
    for sub, item in top:
        if sub is None:
            files_out.append(item)
            continue
        if sub not in groups:
            groups[sub] = []
            seen.append(sub)
        groups[sub].append(item)
    sub_rank = {}
    for key, i in rank.items():
        s = key.rsplit('/', 1)[0] if '/' in key else None
        if s is not None and s not in sub_rank:
            sub_rank[s] = i
    for sub in sorted(seen, key=lambda s: (sub_rank.get(s, len(rank)), s)):
        kids = groups[sub]
        files_out.append({'n': sub, 'group': True,
                          'total': len(kids), 'children': kids})
    return {'files': files_out, 'total': len(files), 'orphans': orphans}


def collect():
    all_folders = sorted(p for p in HTML_ROOT.iterdir() if p.is_dir())
    nodes = {folder.name: build_folder_node(folder) for folder in all_folders}

    # 資料夾層級的巢狀分組：資料夾名稱以「編號.標籤」開頭，編號由連字號分段。
    # 只看第一段：第一段相同、且前面還有連字號分段的（如 1-6.世界發展史、
    # 1-6-1.大航海時代），都是第一段編號對應資料夾（如 1.歷史）的子資料夾，
    # 彼此同一層，不論後面接幾段編號；在檔案樹側欄收合顯示在父資料夾底下一層，
    # 依完整編號的數字排序（1-6 排在 1-6-1 前面，再來才是 1-7）。父資料夾
    # 自己的檔案排在前面、子資料夾的 group 節點接在後面。實體檔案不搬動，跟
    # 書架的巢狀是同一種「純顯示分組」精神，只是分組對象是整個資料夾。
    # 找不到父資料夾時（如 3-0/3-1 這類純排序用的連字號資料夾）維持攤平的
    # 頂層顯示；同一個編號對應到多個資料夾時視為有歧義，不分組。
    by_prefix = {}
    for folder in all_folders:
        m = PREFIX_RE.match(folder.name)
        if m:
            by_prefix.setdefault(m.group(1), []).append(folder.name)

    def parent_of(name):
        m = PREFIX_RE.match(name)
        if not m:
            return None
        parts = m.group(1).split('-')
        if len(parts) < 2:                          # 單純「N.標籤」是群組本身，沒有父層
            return None
        cands = by_prefix.get(parts[0], [])         # 只看第一段編號
        return cands[0] if len(cands) == 1 else None

    def sort_key(name):
        return tuple(int(x) for x in PREFIX_RE.match(name).group(1).split('-'))

    children_of, roots = {}, []
    for folder in all_folders:
        par = parent_of(folder.name)
        if par and par != folder.name:
            children_of.setdefault(par, []).append(folder.name)
        else:
            roots.append(folder.name)
    for kids in children_of.values():
        kids.sort(key=sort_key)

    def build(name):
        node = nodes[name]
        files = list(node['files']) if node else []
        total = node['total'] if node else 0
        orphans = node['orphans'] if node else 0
        for child in children_of.get(name, []):
            sub = build(child)
            if sub is None:
                continue
            total += sub['total']
            orphans += sub['orphans']
            files.append({'n': child, 'group': True,
                          'total': sub['total'], 'children': sub['files']})
        if node is None and not files:
            return None
        return {'files': files, 'total': total, 'orphans': orphans}

    tree = []
    orphans = 0
    for name in roots:
        sub = build(name)
        if sub is None:
            continue
        orphans += sub['orphans']
        tree.append({'name': name, 'files': sub['files'], 'total': sub['total']})
    return tree, orphans


CSS = """
:root{
  --bg:#f2f5f7;--panel:#ffffff;--ink:#22303a;--muted:#506a78;--line:#d5dfe5;
  --accent:#285b78;--accent2:#17324d;--hot:#b8442a;--ok:#3d7a55;
  --side:#f7f9fb;--hover:#e8eef2;--sel:#dce8f0;--priink:#fff;
  color-scheme:light;
}
/* 深色主題：數值與首頁（index.html）的深色風格相近；預設淺色，按鈕切換後存在 books.theme */
:root[data-theme="dark"]{
  --bg:#15181d;--panel:#1c2128;--ink:#e3e8ec;--muted:#9aa8b3;--line:#303a45;
  --accent:#6fb3d9;--accent2:#9cc9e3;--hot:#f0937a;--ok:#6fcf97;
  --side:#181c22;--hover:#262d36;--sel:#2b3a48;--priink:#0f1a22;
  color-scheme:dark;
}
*{box-sizing:border-box}
html,body{height:100%}
body{margin:0;background:var(--bg);color:var(--ink);
  font-family:"Noto Sans TC","Microsoft JhengHei",system-ui,sans-serif;
  display:flex;flex-direction:column;overflow:hidden}

/* ---- 頂部列 ---- */
#top{display:flex;align-items:center;gap:12px;padding:8px 14px;background:var(--panel);
  border-bottom:1px solid var(--line);flex:0 0 auto;flex-wrap:wrap}
#top h1{font-size:15px;margin:0;letter-spacing:.06em;color:var(--accent2);white-space:nowrap}
#q{flex:1;min-width:150px;max-width:340px;padding:6px 10px;border:1px solid var(--line);
  border-radius:6px;background:var(--bg);color:var(--ink);font:inherit;font-size:13px}
#q:focus{outline:none;border-color:var(--accent)}
.btn{border:1px solid var(--line);background:var(--bg);color:var(--ink);border-radius:6px;
  padding:5px 10px;font:inherit;font-size:12.5px;cursor:pointer;white-space:nowrap}
.btn:hover{background:var(--hover)}
.btn:disabled{opacity:.4;cursor:not-allowed}
.btn.pri{background:var(--accent);color:var(--priink);border-color:var(--accent)}
.btn.pri:hover{filter:brightness(1.1)}
#zl{font-size:11.5px;color:var(--muted);min-width:38px;text-align:center}

/* ---- 主體 ---- */
#main{flex:1;display:flex;min-height:0}
#side{width:280px;flex:0 0 auto;background:var(--side);border-right:1px solid var(--line);
  overflow:auto;padding:6px 0 20px}
#side.hide{display:none}
#gutter{width:5px;flex:0 0 auto;cursor:col-resize;background:transparent}
#gutter:hover{background:var(--accent)}
#work{flex:1;display:flex;flex-direction:column;min-width:0}

/* ---- 樹狀選單 ---- */
.fold{user-select:none}
.fold>.hd{display:flex;align-items:center;gap:6px;padding:5px 10px;cursor:pointer;
  font-weight:600;color:var(--accent2);font-size:13px}
.fold>.hd:hover{background:var(--hover)}
.fold>.hd .cnt{margin-left:auto;font-weight:400;font-size:11px;color:var(--muted)}
.fold>.hd .ar{width:10px;text-align:center;font-size:10px;color:var(--muted)}
.fold.closed>ul{display:none}
.fold ul{list-style:none;margin:0;padding:0}
.fold li{padding:4px 10px 4px 28px;cursor:pointer;font-size:13px;
  color:var(--ink);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.fold li:hover{background:var(--hover)}
.fold li.on{background:var(--sel);font-weight:600}
.fold li .no{color:var(--muted);font-size:10px;margin-left:5px}
.fold li.hid,.fold.hid{display:none}
/* 同一人物第二頁以後：巢狀顯示在主頁底下一層，不是實體子資料夾。
   預設收合，點主頁列前面的 ▼/▶ 才展開，跟子項目本身的點擊（開檔）分開 */
.fold ul.children{list-style:none;margin:0;padding:0}
.fold li.has-children{padding-left:12px}
.fold li .tgl{display:inline-block;width:16px;text-align:center;font-size:9px;
  color:var(--muted);cursor:pointer}
.fold li.closed>ul.children{display:none}
.fold li ul.children li{padding-left:46px;font-size:12px;color:var(--muted)}
.fold li ul.children li:hover{color:var(--ink)}
.fold li ul.children li.on{color:var(--ink)}
#noHit{display:none;padding:14px;color:var(--muted);font-size:12.5px}

/* ---- 分頁 ---- */
#tabs{display:flex;gap:2px;padding:6px 8px 0;background:var(--panel);
  border-bottom:1px solid var(--line);overflow-x:auto;flex:0 0 auto}
.tab{display:flex;align-items:center;gap:7px;padding:6px 9px;border:1px solid var(--line);
  border-bottom:0;border-radius:6px 6px 0 0;background:var(--bg);cursor:pointer;
  font-size:12.5px;white-space:nowrap;max-width:230px}
.tab.on{background:var(--panel);border-color:var(--accent);color:var(--accent2);font-weight:600}
.tab .nm{overflow:hidden;text-overflow:ellipsis}
.tab .x{color:var(--muted);font-size:14px;line-height:1}
.tab .x:hover{color:var(--hot)}
.tab.add{color:var(--muted);font-weight:700;padding:6px 12px;background:transparent;border-style:dashed}
.tab.add:hover{background:var(--hover);color:var(--accent2);border-color:var(--accent)}

/* ---- 工具列 ---- */
#bar{display:flex;align-items:center;gap:8px;padding:7px 12px;background:var(--panel);
  border-bottom:1px solid var(--line);flex:0 0 auto;flex-wrap:wrap}
#bar .path{font-size:11.5px;color:var(--muted);
  overflow:hidden;text-overflow:ellipsis;white-space:nowrap}

/* ---- 內容區 ---- */
#panes{flex:1;min-height:0;display:flex}
#viewWrap{flex:1;min-width:0;display:flex}
iframe{border:0;width:100%;height:100%;background:#fff}
#empty{flex:1;display:flex;align-items:center;justify-content:center;
  color:var(--muted);font-size:13.5px;text-align:center;line-height:2;padding:20px}
"""

JS = r"""
var TREE = __TREE__;

var tabs = [], active = -1;
var $ = function(s){ return document.querySelector(s); };

/* ---------- localStorage 小工具 ---------- */
function LS(k, v){
  try{
    if (v === undefined) { var r = localStorage.getItem('tv.'+k); return r===null?null:JSON.parse(r); }
    localStorage.setItem('tv.'+k, JSON.stringify(v));
  }catch(e){}
}

/* ---------- 預覽欄縮放 ---------- */
/* 縮放的是右邊預覽欄的內容，不是左邊檔案樹。
   不能只改 font-size：這些頁面的字級多是絕對 px，且 SVG 內的 font-size 屬於 SVG 使用者單位，
   不會跟著 CSS 字級走——只改字級會變成內文放大但圖表不動。用 zoom 才能整頁等比縮放。 */
var zoom = LS('zoom') || 1, zoomOK = true;
function applyZoom(){
  try{
    var d = $('#view').contentDocument;
    if (d && d.documentElement) d.documentElement.style.zoom = zoom;
  }catch(e){ zoomOK = false; }        // file:// 之下取不到 iframe 內容
  $('#zl').textContent = Math.round(zoom*100) + '%';
  $('#fsUp').disabled = $('#fsDn').disabled = !zoomOK;
  if (!zoomOK) $('#zl').title = 'file:// 之下無法存取預覽內容，縮放已停用';
}
function setZoom(z){
  zoom = Math.max(0.5, Math.min(2.5, Math.round(z*10)/10));
  LS('zoom', zoom); applyZoom();
}

/* ---------- 深色模式下的預覽內容 ----------
   這一千多個頁面都是各自寫死顏色的獨立頁面，沒辦法換一組變數就變深色，所以用「整頁反色」：
   html 套 invert + hue-rotate(180deg)（亮暗反轉、色相轉回來），圖片／影片再反一次還原。
   本來就是深色設計的頁面（底色或字色判斷為深色）不處理，免得反成淺色。
   做法跟縮放一樣是載入後對同源 iframe 注入樣式；file:// 之下取不到內容就不處理。 */
var invOn = LS('invert') !== false;
var INV = 'invert(1) hue-rotate(180deg)';
var INV_CSS = 'html{filter:' + INV + '}' +
  'img,video,picture,canvas,svg image,iframe,embed,object{filter:' + INV + '}' +
  '#lb{filter:' + INV + '}#lb img{filter:none}';      // 孟子版型的點圖放大層：遮罩要維持暗、圖片只反一次
function rgbLum(c){
  var m = (c || '').match(/[\d.]+/g) || [];
  if (m.length > 3 && +m[3] === 0) return null;      // 全透明
  var f = function(v){ v = (+v)/255; return v <= 0.03928 ? v/12.92 : Math.pow((v+0.055)/1.055, 2.4); };
  return 0.2126*f(m[0]) + 0.7152*f(m[1]) + 0.0722*f(m[2]);
}
function isDarkPage(d){
  var w = d.defaultView, b = d.body || d.documentElement;
  var L = rgbLum(w.getComputedStyle(b).backgroundColor);
  if (L === null) L = rgbLum(w.getComputedStyle(d.documentElement).backgroundColor);
  if (L !== null) return L < 0.25;
  var T = rgbLum(w.getComputedStyle(b).color);        // 底色沒寫（漸層或預設白）：看字色，字很亮代表是深色設計
  return T !== null && T > 0.6;
}
function applyPageTheme(){
  var dark = document.documentElement.getAttribute('data-theme') === 'dark';
  var btn = $('#pgInv');
  btn.style.display = (dark && zoomOK) ? '' : 'none';
  btn.textContent = '預覽反色：' + (invOn ? '開' : '關');
  try{
    var d = $('#view').contentDocument;
    if (!d || !d.documentElement) return;
    var st = d.getElementById('tv-dark');
    var want = dark && invOn && !isDarkPage(d);
    if (want && !st) {
      st = d.createElement('style'); st.id = 'tv-dark'; st.textContent = INV_CSS;
      (d.head || d.documentElement).appendChild(st);
    } else if (!want && st) { st.remove(); }
  }catch(e){}
}

/* ---------- 樹狀選單 ---------- */
function buildItem(it){
  var li = document.createElement('li');

  // 資料夾層級的分組節點（如「1.歷史」底下的「1-1.西方歷史」）：純粹用來
  // 收合/展開子資料夾的內容，沒有對應檔案可開，點擊只切換展開狀態。
  if (it.group) {
    li.classList.add('has-children', 'closed', 'group');
    li.innerHTML = '<span class="tgl">▶</span><b>' + esc(it.n) +
      '</b><span class="no" style="margin-left:6px">' + it.total + ' 項</span>';
    var gcu = document.createElement('ul');
    gcu.className = 'children';
    it.children.forEach(function(c){ gcu.appendChild(buildItem(c)); });
    li.appendChild(gcu);
    var gtgl = function(e){
      e.stopPropagation();
      li.classList.toggle('closed');
      li.querySelector('.tgl').textContent = li.classList.contains('closed') ? '▶' : '▼';
    };
    li.onclick = gtgl;
    return li;
  }

  li.dataset.path = it.p;
  li.title = it.p + '　(' + fmt(it.s) + ')';
  var label = esc(it.n.replace(/\.html$/,'')) +
    (it.o ? '' : '<span class="no" title="未列入 order.md">未列</span>');
  var hasChildren = it.children && it.children.length > 0;
  if (hasChildren) {
    li.classList.add('has-children', 'closed');   // 主頁預設收合，子項目先不展開
    li.innerHTML = '<span class="tgl">▶</span>' + label;
  } else {
    li.innerHTML = label;
  }
  li.onclick = function(e){ e.stopPropagation(); openTab(it); };
  if (hasChildren) {
    var cu = document.createElement('ul');
    cu.className = 'children';
    it.children.forEach(function(c){ cu.appendChild(buildItem(c)); });
    li.appendChild(cu);
    var tgl = li.querySelector('.tgl');
    tgl.onclick = function(e){
      e.stopPropagation();               // 點▼只切換展開/收合，不觸發開檔
      li.classList.toggle('closed');
      tgl.textContent = li.classList.contains('closed') ? '▶' : '▼';
    };
  }
  return li;
}
function buildTree(){
  var side = $('#side'), open = LS('open') || {};   // 預設全部收合，只有存過 true 的才展開
  TREE.forEach(function(f, i){
    var d = document.createElement('div');
    d.className = 'fold' + (open[f.name] === true ? '' : ' closed');
    d.dataset.name = f.name;
    var hd = document.createElement('div');
    hd.className = 'hd';
    hd.innerHTML = '<span class="ar">▼</span><span>'+esc(f.name)+
                   '</span><span class="cnt">'+f.total+'</span>';
    hd.onclick = function(){
      d.classList.toggle('closed');
      var o = LS('open')||{}; o[f.name] = !d.classList.contains('closed'); LS('open',o);
      syncArrow(d);
    };
    d.appendChild(hd);
    syncArrow(d);            // 要等 hd 掛進 d 之後才找得到 .ar
    var ul = document.createElement('ul');
    f.files.forEach(function(it){
      ul.appendChild(buildItem(it));
    });
    d.appendChild(ul);
    side.appendChild(d);
  });
}
function syncArrow(d){
  d.querySelector('.ar').textContent = d.classList.contains('closed') ? '▶' : '▼';
}
function esc(s){ return s.replace(/[&<>"]/g, function(c){
  return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]; }); }
function fmt(n){ return n>=1048576 ? (n/1048576).toFixed(1)+' MB'
                : n>=1024 ? Math.round(n/1024)+' KB' : n+' B'; }

/* ---------- 搜尋 ---------- */
function search(){
  var t = $('#q').value.trim().toLowerCase(), hit = 0;
  var open = LS('open') || {};
  document.querySelectorAll('.fold').forEach(function(d){
    var fname = d.dataset.name.toLowerCase();
    var folderHit = t && fname.indexOf(t) >= 0, any = folderHit;
    d.querySelectorAll('li').forEach(function(li){
      var ok = !t || folderHit || li.textContent.toLowerCase().indexOf(t) >= 0;
      li.classList.toggle('hid', !ok);
      if (ok) any = true;
    });
    if (t) {
      // 主頁預設收合，子項目命中搜尋時得先展開才看得到
      d.querySelectorAll('li.has-children').forEach(function(pli){
        var cu = pli.querySelector(':scope > ul.children');
        var childHit = cu && Array.from(cu.children).some(function(cli){
          return !cli.classList.contains('hid'); });
        if (childHit) pli.classList.remove('closed');
      });
    }
    d.classList.toggle('hid', !!t && !any);
    if (!t || any) hit++;
    if (t && any) d.classList.remove('closed');                        // 命中就自動展開
    else if (!t) d.classList.toggle('closed', open[d.dataset.name] !== true);  // 清空搜尋後還原
    syncArrow(d);
  });
  $('#noHit').style.display = (t && !hit) ? 'block' : 'none';
}

/* ---------- 分頁 ---------- */
function blankTab(){
  return { p:null, n:'新分頁', s:0 };
}
function newTab(){
  tabs.push(blankTab());
  activate(tabs.length - 1);
  renderTabs(); saveTabs();
}
/* 單擊左欄＝取代目前分頁（類似 VS Code 的預覽分頁），要另開請按「＋」。
   已開啟的檔案直接切過去。 */
function openTab(it){
  var i = tabs.findIndex(function(t){ return t.p === it.p; });
  if (i >= 0) { activate(i); return; }
  var cur = tabs[active];
  if (cur){ cur.p=it.p; cur.n=it.n; cur.s=it.s; activate(active); }
  else { tabs.push({ p:it.p, n:it.n, s:it.s }); activate(tabs.length - 1); }
  renderTabs(); saveTabs();
}
function closeTab(i, ev){
  if (ev) ev.stopPropagation();
  tabs.splice(i,1);
  if (!tabs.length) tabs.push(blankTab());
  if (active >= tabs.length) active = tabs.length - 1;
  activate(active);
  renderTabs(); saveTabs();
}
function renderTabs(){
  var el = $('#tabs'); el.innerHTML = '';
  tabs.forEach(function(t,i){
    var d = document.createElement('div');
    d.className = 'tab' + (i===active ? ' on' : '');
    d.innerHTML = '<span class="nm">'+esc(t.n.replace(/\.html$/,''))+'</span><span class="x">×</span>';
    d.onclick = function(){ activate(i); };
    d.onauxclick = function(e){ if (e.button===1) closeTab(i,e); };
    d.querySelector('.x').onclick = function(e){ closeTab(i,e); };
    el.appendChild(d);
  });
  var add = document.createElement('div');
  add.className = 'tab add'; add.title = '新增分頁（Ctrl+T）';
  add.textContent = '＋';
  add.onclick = newTab;
  el.appendChild(add);
  // 分頁列會橫向捲動，新分頁常落在視野外，看起來像「沒有新增」
  var on = el.querySelector('.tab.on');
  if (on && on.scrollIntoView) on.scrollIntoView({block:'nearest', inline:'nearest'});
}
function activate(i){
  active = i; var t = tabs[i]; if (!t) return showEmpty();
  if (!t.p){                       // 空白分頁：等使用者從左欄挑檔案
    $('#empty').style.display='flex'; $('#panes').style.display='none';
    $('#bar').style.display='none';
    document.querySelectorAll('#side li').forEach(function(li){ li.classList.remove('on'); });
    renderTabs(); saveTabs(); return;
  }
  $('#empty').style.display='none'; $('#panes').style.display='flex';
  $('#bar').style.display='flex';
  $('#bar .path').textContent = t.p + '　·　' + fmt(t.s);
  document.querySelectorAll('#side li').forEach(function(li){
    li.classList.toggle('on', li.dataset.path === t.p); });
  renderTabs();
  var want = url(t.p);
  if ($('#view').getAttribute('src') !== want) $('#view').setAttribute('src', want);
  saveTabs();
  // 網址列同步成 #f=<路徑>，複製網址就能分享或從別的網站深連結到這個檔案
  history.replaceState(null, '', '#f=' + encodeURIComponent(t.p));
}
function showEmpty(){
  active=-1; $('#empty').style.display='flex'; $('#panes').style.display='none';
  $('#bar').style.display='none';
  document.querySelectorAll('#side li').forEach(function(li){ li.classList.remove('on'); });
}
function url(p){ return p.split('/').map(encodeURIComponent).join('/'); }
function saveTabs(){ LS('tabs', tabs.map(function(t){ return {p:t.p,n:t.n,s:t.s}; }));
  LS('active', active); }

/* ---------- 深連結 #f=<路徑> ---------- */
/* 例：treeview.html#f=html/2-2.哲學家/康德.html（路徑同檔案樹的 p，可 URL 編碼）。
   在樹裡找到該檔就開成新分頁（已開啟則切過去），並展開它所在的資料夾。 */
function findItem(p){
  var hit = null;
  function walk(items){
    items.forEach(function(it){
      if (hit) return;
      if (it.p === p) hit = it;
      else if (it.children) walk(it.children);
    });
  }
  TREE.forEach(function(f){ walk(f.files); });
  return hit;
}
function openFromHash(){
  var m = location.hash.match(/^#f=(.+)$/);
  if (!m) return false;
  var p; try { p = decodeURIComponent(m[1]); } catch(e){ return false; }
  var it = findItem(p);
  if (!it) return false;
  var i = tabs.findIndex(function(t){ return t.p === it.p; });
  if (i < 0){ tabs.push({ p:it.p, n:it.n, s:it.s }); i = tabs.length - 1; }
  activate(i); renderTabs(); saveTabs();
  var li = document.querySelector('#side li[data-path="'+CSS.escape(it.p)+'"]');
  if (li){
    for (var el = li.parentElement; el && el.id !== 'side'; el = el.parentElement){
      if (el.classList.contains('closed')) el.classList.remove('closed');
      if (el.classList.contains('fold')) syncArrow(el);
      var tg = el.tagName === 'LI' && el.querySelector(':scope > .tgl');
      if (tg) tg.textContent = '▼';
    }
    li.scrollIntoView({block:'center'});
  }
  return true;
}

/* ---------- 啟動 ---------- */
function init(){
  applyZoom();
  buildTree();

  $('#q').oninput = search;
  $('#fsUp').onclick = function(){ setZoom(zoom + 0.1); };
  $('#fsDn').onclick = function(){ setZoom(zoom - 0.1); };
  $('#view').onload = function(){ applyZoom(); applyPageTheme(); };   // 換檔／換分頁後要重新套用
  $('#pgInv').onclick = function(){ invOn = !invOn; LS('invert', invOn); applyPageTheme(); };
  applyPageTheme();
  $('#tog').onclick = function(){ $('#side').classList.toggle('hide'); };

  // 左欄寬度可拖曳
  var drag=false;
  $('#gutter').onmousedown = function(){ drag=true; document.body.style.userSelect='none'; };
  document.onmousemove = function(e){ if(!drag) return;
    var w=Math.max(160,Math.min(560,e.clientX)); $('#side').style.width=w+'px'; LS('sw',w); };
  document.onmouseup = function(){ if(drag){ drag=false; document.body.style.userSelect=''; } };
  var sw = LS('sw'); if (sw) $('#side').style.width = sw+'px';

  document.addEventListener('keydown', function(e){
    if ((e.ctrlKey||e.metaKey) && e.key==='t'){ e.preventDefault(); newTab(); }
    else if ((e.ctrlKey||e.metaKey) && e.key==='w'){ if(active>=0){ e.preventDefault(); closeTab(active); } }
    else if ((e.ctrlKey||e.metaKey) && e.key==='f'){ e.preventDefault(); $('#q').focus(); $('#q').select(); }
    else if (e.key==='Escape' && document.activeElement===$('#q')){ $('#q').value=''; search(); $('#q').blur(); }
  });
  // 編輯功能移除後，清掉舊版本留在瀏覽器裡的草稿，免得一直占空間
  try{
    Object.keys(localStorage).filter(function(k){ return k.indexOf('tv.draft.')===0; })
      .forEach(function(k){ localStorage.removeItem(k); });
  }catch(e){}

  // 還原上次開啟的分頁
  var saved = LS('tabs') || [];
  saved.forEach(function(s){ tabs.push({p:s.p,n:s.n,s:s.s}); });
  if (openFromHash()) { /* 網址指定的檔案優先 */ }
  else if (tabs.length){ renderTabs(); activate(Math.min(LS('active')||0, tabs.length-1)); }
  else showEmpty();
  window.addEventListener('hashchange', openFromHash);
}
document.addEventListener('DOMContentLoaded', init);

/* ---------- 深色／淺色（與首頁共用 books.theme；預設淺色） ---------- */
(function(){
  var btn = document.getElementById('theme');
  function cur(){ return document.documentElement.getAttribute('data-theme') === 'dark' ? 'dark' : 'light'; }
  function paint(){
    var dark = cur() === 'dark';
    btn.textContent = dark ? '☀️ 淺色' : '🌙 深色';
    btn.title = dark ? '切換成淺色模式' : '切換成深色模式';
  }
  btn.addEventListener('click', function(){
    var next = cur() === 'dark' ? 'light' : 'dark';
    document.documentElement.setAttribute('data-theme', next);
    try { localStorage.setItem('books.theme', next); } catch(e){}
    paint();
    applyPageTheme();        // 右邊預覽內容也跟著切換
  });
  paint();
})();
"""

BODY = """<div id="top">
  <h1>Liu的檔案樹</h1>
  <button class="btn" id="tog" title="收合／展開左欄">☰</button>
  <input id="q" type="search" placeholder="搜尋檔名或資料夾…（Ctrl+F）" autocomplete="off">
  <button class="btn" id="fsDn" title="縮小右邊預覽欄">A−</button>
  <span id="zl">100%</span>
  <button class="btn" id="fsUp" title="放大右邊預覽欄">A+</button>
  <button class="btn" id="theme" title="切換深色／淺色模式"></button>
  <button class="btn" id="pgInv" style="display:none" title="深色模式下，把淺色的預覽頁面反色（本來就是深色的頁面不會處理）"></button>
</div>

<div id="main">
  <aside id="side"><div id="noHit">找不到符合的檔案</div></aside>
  <div id="gutter"></div>
  <section id="work">
    <div id="tabs"></div>
    <div id="bar" style="display:none"><span class="path"></span></div>
    <div id="empty">從左欄挑一個檔案開始<br>單擊會取代目前分頁，要另開請按分頁列的「＋」（Ctrl+T）</div>
    <div id="panes" style="display:none">
      <div id="viewWrap"><iframe id="view"></iframe></div>
    </div>
  </section>
</div>"""


# 瀏覽器分頁圖示：樣式比照 app/markdown-editor.html（圓角方塊＋白色圖形），
# 圖形是樹狀結構、底色用本頁的主色。內嵌成 data URI，file:// 開啟也看得到
FAVICON = ("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'%3E"
           "%3Crect width='64' height='64' rx='12' fill='%23285b78'/%3E"
           "%3Cpath fill='%23fff' d='M10 9h24v12H10zM15 21h5v11h11v5H20v10h11v5H15z"
           "M31 28h23v13H31zM31 43h23v13H31z'/%3E%3C/svg%3E")


def build():
    tree, orphans = collect()
    total = sum(f['total'] for f in tree)

    js = JS.replace('__TREE__', json.dumps(tree, ensure_ascii=False))

    out = ['<!DOCTYPE html>', '<html lang="zh-TW">', '<head>',
           '<meta charset="UTF-8">',
           '<meta name="viewport" content="width=device-width,initial-scale=1.0">',
           '<title>Liu的檔案樹</title>',
           '<link rel="icon" type="image/svg+xml" href="%s">' % FAVICON,
           # 繪製前先套用已儲存的主題，避免載入時閃一下預設色；與 index.html 共用 books.theme
           "<script>try{var t=localStorage.getItem('books.theme');"
           "if(t==='light'||t==='dark')document.documentElement.setAttribute('data-theme',t)}catch(e){}</script>",
           '<style>%s</style>' % CSS, '</head>', '<body>', BODY,
           '<script>%s</script>' % js, '</body>', '</html>']

    OUT.write_text('\n'.join(out), encoding='utf-8')

    def find_missing(items):
        out = []
        for i in items:
            if i.get('group'):
                out.extend(find_missing(i['children']))
            elif not i['o']:
                out.append(i['n'])
        return out

    for f in tree:
        miss = find_missing(f['files'])
        if miss:
            print('[未列入 order.md] %s：%s' % (f['name'], '、'.join(miss)))

    print('\n已產生 %s（%d 個資料夾、%d 個檔案，其中 %d 個未列入 order.md）'
          % (OUT, len(tree), total, orphans))


if __name__ == '__main__':
    build()
