// 比較 HTML を Growi 用の Markdown に変換する。図は SVG で書き出し（PNG 化は別の Python）、切り替えのある節は本文で参照している状態を追加で出す。
// 使い方: node html2growi.js <html> <outdir>   → <outdir>/draft.md, <outdir>/svg/*.svg, <outdir>/svg/*.txt
const { JSDOM } = require('jsdom');
const fs = require('fs');
const [file, outdir] = process.argv.slice(2);
fs.mkdirSync(`${outdir}/svg`, { recursive: true });
const dom = new JSDOM(fs.readFileSync(file, 'utf8'), { runScripts: 'dangerously', pretendToBeVisual: true });
const w = dom.window, d = w.document;
const SELF = 'https://uelab.growi.cloud/6affd826def5acd85a34fca6';

const CSS = `text{fill:#52514e;font-size:11px;font-family:'Noto Sans CJK JP'} text.tick,text.nlab{fill:#898781;font-size:10px}
.grid{stroke:#e1e0d9;stroke-width:1}.axis{stroke:#c3c2b7;stroke-width:1}.bar-old{fill:#2a78d6}.bar-new{fill:#eb6834}.divider{stroke:#52514e}.hit{fill:transparent}
.line-new{fill:none;stroke:#eb6834;stroke-width:2;stroke-linejoin:round}.refline{stroke:#52514e;stroke-width:1.5;stroke-dasharray:5 4}
.line-old{fill:none;stroke:#2a78d6;stroke-width:1.5;stroke-opacity:0.55}.obsdot{fill:#2a78d6;stroke:#fcfcfb;stroke-width:2}.fitline{fill:none;stroke:#52514e;stroke-width:1.5;stroke-dasharray:5 4}
text.dlab{fill:#0b0b0b;font-size:12px} .exdot{fill:#eb6834;stroke:#fcfcfb;stroke-width:2} text.exlab{fill:#0b0b0b;font-size:12px} text.exsub{fill:#52514e;font-size:11px} .xh{opacity:0}`;
function dumpSvg(svg, name, scale) {
  const c = svg.cloneNode(true);
  c.setAttribute('xmlns', 'http://www.w3.org/2000/svg');
  const vb = c.getAttribute('viewBox').split(' ').map(Number);
  c.setAttribute('width', vb[2] * scale); c.setAttribute('height', vb[3] * scale);
  const st = d.createElementNS('http://www.w3.org/2000/svg', 'style'); st.textContent = CSS; c.insertBefore(st, c.firstChild);
  const bg = d.createElementNS('http://www.w3.org/2000/svg', 'rect');
  for (const [k, v] of Object.entries({ x: -20, y: -20, width: vb[2] + 40, height: vb[3] + 40, fill: '#fcfcfb' })) bg.setAttribute(k, v);
  c.insertBefore(bg, st.nextSibling);
  fs.writeFileSync(`${outdir}/svg/${name}.svg`, c.outerHTML);
}
function press(id, key, v) { d.querySelector(`#${id} .seg[data-key="${key}"] button[data-v="${v}"]`).dispatchEvent(new w.MouseEvent('click', { bubbles: true })); }
function stateLabel(id) { return [...d.querySelectorAll(`#${id} button[aria-pressed="true"]`)].map(b => b.textContent).join('・'); }

// ---- インライン ----
const SW = { 'sw-old': '<span style="color:#2a78d6">■</span>', 'sw-new': '<span style="color:#eb6834">■</span>',
  'key-new': '<span style="color:#eb6834">━</span>', 'key-ref': '- - - ', 'key-old': '<span style="color:#2a78d6">━</span>',
  dotkey: '<span style="color:#eb6834">●</span>', 'dotkey-old': '<span style="color:#2a78d6">●</span>' };
function inline(n) {
  if (n.nodeType === 3) return n.textContent.replace(/[ \t\n\r]+/g, ' ');
  if (n.nodeType !== 1) return '';
  const tag = n.tagName.toLowerCase(), kids = () => [...n.childNodes].map(inline).join('');
  if (tag === 'b' || tag === 'strong') {   // 「。」で終わる太字は、閉じの ** が効かないので「。」を外に出す
    let t = kids().trim(), tail = '';
    const m = t.match(/[。、]+$/); if (m) { tail = m[0]; t = t.slice(0, -tail.length); }
    return t ? `**${t}**${tail}` : '';
  }
  if (tag === 'code') return '`' + n.textContent + '`';
  if (tag === 'sub') return `<sub>${kids()}</sub>`;
  if (tag === 'br') return '<br>';
  if (tag === 'i') { for (const c of n.classList) if (c === 'dotkey-old') return SW[c]; for (const c of n.classList) if (SW[c]) return SW[c]; return ''; }
  if (tag === 'a') {
    const href = n.getAttribute('href') || '', t = kids().trim();
    if (href === SELF) return `${t}（このページ）`;
    if (href.startsWith('http')) return `[${t}](${href})`;
    if (href.startsWith('#')) return `${t}（下の節）`;
    return '`' + href.replace(/^(\.\.\/)+/, '') + '`';
  }
  return kids();
}
const tidy = s => s.replace(/[ \t]+/g, ' ').replace(/ ?<br> ?/g, '<br>').trim();

// ---- 表 ----
function tableMd(t) {
  const grid = [], isHead = [], align = [];
  const rows = [...t.querySelectorAll('tr')];
  rows.forEach((tr, r) => {
    grid[r] = grid[r] || [];
    isHead[r] = !!tr.closest('thead');
    let c = 0;
    for (const cell of tr.children) {
      while (grid[r][c] !== undefined) c++;
      const cs = +(cell.getAttribute('colspan') || 1), rs = +(cell.getAttribute('rowspan') || 1);
      const txt = tidy(inline(cell)).replace(/\|/g, '\\|');
      for (let i = 0; i < rs; i++) for (let j = 0; j < cs; j++) {
        grid[r + i] = grid[r + i] || [];
        // ヘッダーは結合を展開して同じ文字を入れる（あとで列ごとにまとめる）。本文は先頭のセルだけ
        grid[r + i][c + j] = (isHead[r] || (i === 0 && j === 0)) ? txt : '';
        if (cell.classList.contains('n')) align[c + j] = 'r';
      }
      c += cs;
    }
  });
  const ncol = Math.max(...grid.map(r => r.length));
  const hr = grid.filter((_, i) => isHead[i]), br = grid.filter((_, i) => !isHead[i]);
  const head = [];
  for (let j = 0; j < ncol; j++) {
    const parts = [];
    hr.forEach(r => { const v = r[j] || ''; if (v && parts[parts.length - 1] !== v) parts.push(v); });
    head.push(parts.join(' '));
  }
  const line = a => '| ' + a.map(x => x || ' ').join(' | ') + ' |';
  const out = [line(head), '| ' + head.map((_, j) => align[j] === 'r' ? '---:' : '---').join(' | ') + ' |'];
  br.forEach(r => out.push(line(Array.from({ length: ncol }, (_, j) => r[j] || ''))));
  const cap = t.querySelector('caption');
  let md = out.join('\n');
  if (cap) md += '\n\n' + tidy(inline(cap));
  return md;
}

// ---- 図 ----
const images = [];   // [name, kind]
function img(name, alt) { images.push(name); return `![${alt}](img/${name}.png)`; }
function periodGrid(tag) {
  const panels = [...d.querySelectorAll('#period-grid .panel')];
  panels.forEach((p, i) => {
    dumpSvg(p.querySelector('svg'), `period_${tag}_${i}`, 2);
    fs.writeFileSync(`${outdir}/svg/period_${tag}_${i}.txt`, p.querySelector('h4').textContent + '\n' + p.querySelector('.sub').textContent);
  });
  images.push(`period_${tag}`);
  return `![竣工期別の割当（${stateLabel('period-controls')}）](img/period_${tag}.png)`;
}

// ---- ブロック ----
function block(el, ctx) {
  const tag = el.tagName.toLowerCase(), cls = el.classList;
  if (tag === 'nav' || tag === 'script' || cls.contains('tip')) return [];
  if (/^h[1-4]$/.test(tag)) return ['#'.repeat(+tag[1]) + ' ' + tidy(inline(el))];
  if (tag === 'p') { const t = tidy(inline(el)); return t ? [t] : []; }
  if (tag === 'ul' || tag === 'ol') return [[...el.children].map((li, i) => (tag === 'ol' ? `${i + 1}. ` : '- ') + tidy(inline(li))).join('\n')];
  if (tag === 'header' || tag === 'section') return [...el.children].flatMap(c => block(c, ctx));
  if (cls.contains('tablewrap')) return [tableMd(el.querySelector('table'))];
  if (tag === 'table') return [tableMd(el)];
  if (cls.contains('tiles')) {
    const rows = [...el.querySelectorAll('.tile')].map(t => `| ${tidy(inline(t.querySelector('.lab')))} | ${tidy(inline(t.querySelector('.val')))} | ${tidy(inline(t.querySelector('.sub')))} |`);
    return [['| 項目 | 値 | 補足 |', '| --- | ---: | --- |', ...rows].join('\n')];
  }
  if (cls.contains('flow')) return [[...el.children].map(div => {
    const b = div.querySelector('b'), label = b ? b.textContent.trim() : '';
    const rest = [...div.childNodes].filter(n => n !== b).map(inline).join('');
    return `- **${label}**：${tidy(rest)}`;
  }).join('\n')];
  if (cls.contains('formula')) return ['> ' + tidy(inline(el))];
  if (cls.contains('legend')) return ['凡例：' + [...el.children].map(s => tidy(inline(s))).join('　')];
  if (cls.contains('controls')) return [`（表示：${stateLabel(el.id)}）`];
  if (el.id === 'hist') { dumpSvg(el.querySelector('svg'), 'hist', 1.5); return [img('hist', '竣工年ごとの棟数')]; }
  if (el.id === 'wex-chart') { dumpSvg(el.querySelector('svg'), 'weight_led_by_year', 1.5); return [img('weight_led_by_year', '事務所の照明の年ごとの LED の確率')]; }
  if (el.id === 'pfit-chart') { dumpSvg(el.querySelector('svg'), 'weight_led_fit', 1.5); return [img('weight_led_fit', 'P と全国ストック表の S')]; }
  if (el.id === 'period-grid') return [periodGrid('2022_all_cp_cnt')];
  if (tag === 'details') {
    const sum = el.querySelector('summary').textContent.replace('を開く', '').replace('（いまの選択の全項目）', `（${stateLabel('period-controls')}、全項目）`);
    const out = [`**${sum}**`, ...[...el.children].filter(c => c.tagName !== 'SUMMARY').flatMap(c => block(c, ctx))];
    if (el.closest('#s-period')) out.push(...periodExtra());
    return out;
  }
  if (tag === 'div') return [...el.children].flatMap(c => block(c, ctx));
  return [tidy(inline(el))];
}

// 竣工期別：本文で参照している「改修実効年の年代」と「YOLO判定なし」の状態を追加
function periodExtra() {
  const out = [];
  press('period-controls', 'group', 'ep');
  out.push(`#### 改修実効年の年代別（${stateLabel('period-controls')}）`, periodGrid('2022_all_ep_cnt'),
    `**数値の表（${stateLabel('period-controls')}、全項目）**`, tableMd(d.getElementById('period-table')));
  press('period-controls', 'scope', 'noyolo');
  out.push(`#### YOLO判定なしの建物（${stateLabel('period-controls')}）`, tableMd(d.getElementById('period-table')));
  press('period-controls', 'scope', 'all'); press('period-controls', 'group', 'cp');
  return out;
}

const parts = [];
for (const el of d.querySelector('main').children) {
  parts.push(...block(el, {}));
  if (el.id === 's-stock') {
    // 本文で触れている2030年の表を追加
    press('stock-controls', 'year', '2030');
    const extra = [`**2030年の表（${stateLabel('stock-controls')}）**`, tableMd(d.getElementById('stock-table'))];
    // 箇条書き（読み取れること）の前に入れる
    const li = parts.length - 1;
    parts.splice(li, 0, ...extra);
    press('stock-controls', 'year', '2022');
  }
}
// ---- 仕上げ：Growi では切り替え・ホバーができないので、その前提の言い回しだけ直す ----
let md = parts.join('\n\n') + '\n';
const SRC = '`02_SelectedBuildingModels/261010_中央区_yolo_竣工年/竣工年にもとづく割当_従来手法との比較.html`';
const POST = [
  ['2026-11-20 作成。\n', `2026-11-20 作成。\n\nこのページは、比較の HTML（${SRC}）の内容を Growi に移したもの。HTML では図にカーソルを合わせて数値を確かめたり、シナリオ年・範囲などを切り替えたりできる。ここでは、本文で触れている表示の図と表を載せた。\n`],
  ['（このHTMLと同じフォルダ）', '（比較の HTML と同じフォルダ）'],
  ['- このHTMLの集計：', '- 比較の HTML の集計：'],
  ['「改修実効年の年代」に切り替えると、NoIns1 は', '「改修実効年の年代」で見ると（上の図と表）、NoIns1 は'],
  ['（範囲「YOLO判定なし」で確認できる）', '（上の「YOLO判定なしの建物」の表）'],
  ['（表示：2022年・全用途・竣工期・棟数比）', '（表示：2022年・全用途・竣工期・棟数比。HTML では、シナリオ年・範囲（全用途／事務所／YOLO判定なし）・区分（竣工期／改修実効年の年代）・割合（棟数比／延床面積比）を切り替えられる）'],
];
for (const [a, b] of POST) { if (md.split(a).length !== 2) throw new Error('置換対象が1つでない: ' + a); md = md.replace(a, b); }
md = md.split('項目名にカーソルを合わせると定義が出る。').join('');
// 項目の定義（HTML ではホバーで出る）を、竣工期別の最初の表の後に入れる
const ITEMS = JSON.parse(d.getElementById('data').textContent).items;
const defs = ['**項目の定義**', '| 項目 | 定義 |\n| --- | --- |\n' + Object.values(ITEMS).map(it => `| ${it.label} | ${it.desc} |`).join('\n')].join('\n\n');
const anchor = '#### 改修実効年の年代別';
if (md.split(anchor).length !== 2) throw new Error('anchor');
md = md.replace(anchor, defs + '\n\n' + anchor);
fs.writeFileSync(`${outdir}/draft.md`, md);
fs.writeFileSync(`${outdir}/images.json`, JSON.stringify(images));
console.log('blocks', parts.length, 'images', images.join(', '));
