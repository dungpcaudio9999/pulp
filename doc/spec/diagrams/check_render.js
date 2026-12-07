// Layout check + PNG export for the generated SVG diagrams.
// Usage: node check_render.js [name ...]   (default: every *.svg here)
// Text sizes are measured with the browser's real font metrics (getBBox).
// Exit code 1 if any layout problem is found.
const { chromium } = require('playwright');
const fs = require('fs');
const path = require('path');

const DIR = __dirname;
const names = process.argv.slice(2).length
  ? process.argv.slice(2)
  : fs.readdirSync(DIR).filter(f => f.endsWith('.svg')).map(f => f.slice(0, -4));

function checkInPage() {
  const P = 4;     // min padding text <-> box border (px)
  const errs = [];
  const R = el => { const b = el.getBBox(); return { x: b.x, y: b.y, w: b.width, h: b.height }; };
  const inter = (a, b, m = 0) => a.x + m < b.x + b.w && b.x + m < a.x + a.w && a.y + m < b.y + b.h && b.y + m < a.y + a.h;
  const inside = (a, b, m = 0) => a.x >= b.x + m && a.y >= b.y + m && a.x + a.w <= b.x + b.w - m && a.y + a.h <= b.y + b.h - m;
  const svg = document.querySelector('svg');
  const W = +svg.getAttribute('width'), H = +svg.getAttribute('height');
  const boxes = [...document.querySelectorAll('rect[data-box]')].map(el => ({
    id: el.dataset.box, c: el.dataset.container === '1', r: R(el) }));
  const byId = Object.fromEntries(boxes.map(b => [b.id, b]));
  const leaves = boxes.filter(b => !b.c), conts = boxes.filter(b => b.c);
  // 1. canvas
  for (const b of boxes) if (!inside(b.r, { x: 0, y: 0, w: W, h: H })) errs.push(`box ${b.id} outside canvas`);
  // 2. leaf/leaf overlap
  for (let i = 0; i < leaves.length; i++) for (let j = i + 1; j < leaves.length; j++)
    if (inter(leaves[i].r, leaves[j].r)) errs.push(`boxes overlap: ${leaves[i].id} / ${leaves[j].id}`);
  // 3. partial overlap with containers
  for (const c of conts) for (const b of boxes) if (b !== c && inter(b.r, c.r) && !inside(b.r, c.r) && !inside(c.r, b.r))
    errs.push(`box ${b.id} crosses border of container ${c.id}`);
  // 4. text inside own box; container titles must not hit children
  const texts = [...document.querySelectorAll('text[data-owner]')];
  const titleRects = [];
  for (const t of texts) {
    const b = byId[t.dataset.owner], r = R(t);
    if (!inside(r, b.r, P)) errs.push(`text "${t.textContent}" overflows box ${b.id}`);
    if (b.c) titleRects.push({ id: b.id, r });
  }
  for (const tr of titleRects) for (const b of boxes) if (b.id !== tr.id && !inside(byId[tr.id].r, b.r) && inter(tr.r, b.r))
    errs.push(`title of ${tr.id} hits box ${b.id}`);
  // 5. edges must not cross leaf boxes (allow touching borders)
  const segHits = (p, q, r) => {
    const s = { x: r.x + 2, y: r.y + 2, w: r.w - 4, h: r.h - 4 };
    for (let k = 0; k <= 40; k++) {
      const x = p[0] + (q[0] - p[0]) * k / 40, y = p[1] + (q[1] - p[1]) * k / 40;
      if (x > s.x && x < s.x + s.w && y > s.y && y < s.y + s.h) return true;
    }
    return false;
  };
  for (const pl of document.querySelectorAll('polyline[data-edge]')) {
    const pts = pl.getAttribute('points').trim().split(/\s+/).map(p => p.split(',').map(Number));
    for (let i = 0; i + 1 < pts.length; i++) for (const b of leaves)
      if (segHits(pts[i], pts[i + 1], b.r)) errs.push(`edge ${pl.dataset.edge} crosses box ${b.id}`);
    for (const p of pts) if (p[0] < 0 || p[1] < 0 || p[0] > W || p[1] > H) errs.push(`edge ${pl.dataset.edge} outside canvas`);
  }
  // 6. edge labels: fit their background, avoid boxes, texts and other labels
  const labels = [...document.querySelectorAll('text[data-label]')].map(t => ({ id: t.dataset.label, r: R(t), t }));
  for (const l of labels) {
    const bg = R(document.querySelector(`rect[data-lblbg="${l.id}"]`));
    if (!inside(l.r, bg)) errs.push(`label ${l.id} "${l.t.textContent}" wider than its background`);
    for (const b of leaves) if (inter(l.r, b.r, 1)) errs.push(`label ${l.id} "${l.t.textContent}" overlaps box ${b.id}`);
    for (const t of texts) if (inter(l.r, R(t))) errs.push(`label ${l.id} overlaps text "${t.textContent}"`);
  }
  for (let i = 0; i < labels.length; i++) for (let j = i + 1; j < labels.length; j++)
    if (inter(labels[i].r, labels[j].r)) errs.push(`labels ${labels[i].id} / ${labels[j].id} overlap`);
  return { errs, W, H };
}

(async () => {
  const browser = await chromium.launch();
  let bad = 0;
  for (const n of names) {
    const svg = fs.readFileSync(path.join(DIR, n + '.svg'), 'utf8');
    const page = await browser.newPage({ deviceScaleFactor: 3 });
    await page.setContent(`<html><body style="margin:0">${svg}</body></html>`);
    const { errs, W, H } = await page.evaluate(checkInPage);
    await page.setViewportSize({ width: Math.ceil(W), height: Math.ceil(H) });
    await page.screenshot({ path: path.join(DIR, n + '.png'), clip: { x: 0, y: 0, width: W, height: H } });
    await page.close();
    if (errs.length) { bad++; console.log(`✗ ${n}`); for (const e of errs) console.log('   ' + e); }
    else console.log(`✓ ${n}`);
  }
  await browser.close();
  process.exit(bad ? 1 : 0);
})();
