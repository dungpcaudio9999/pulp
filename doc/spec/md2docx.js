// Convert the spec Markdown files to plain, professional DOCX.
// Usage: node md2docx.js [file.md ...]   (default: HAS_*.md HDS_*.md) -> docx/<name>.docx
// Images "diagrams/X.svg" are replaced by "diagrams/X.png" (made by diagrams/check_render.js).
const fs = require('fs');
const path = require('path');
const {
  Document, Packer, Paragraph, TextRun, Table, TableRow, TableCell, ImageRun,
  HeadingLevel, AlignmentType, BorderStyle, WidthType, ShadingType, LevelFormat,
  TableOfContents, Header, Footer, PageNumber, PageBreak, ExternalHyperlink,
} = require('docx');

const DIR = __dirname;
const OUT = path.join(DIR, 'docx');
const FONT = 'Arial', MONO = 'Consolas';
const PAGE_W = 11906, MARGIN = 1134, CONTENT_W = PAGE_W - 2 * MARGIN;   // A4, 2 cm margins
const BODY = 21;    // half-points (10.5 pt)

const thin = { style: BorderStyle.SINGLE, size: 4, color: '000000' };
const borders = { top: thin, bottom: thin, left: thin, right: thin };

// ---------------------------------------------------------------- inline
function inline(text, base = {}) {
  const runs = [];
  const re = /(\*\*([^*]+)\*\*|`([^`]+)`|\[([^\]]+)\]\(([^)]+)\)|\*([^*\s\[][^*\[]*)\*)/g;
  let last = 0, m;
  const push = (t, o = {}) => { if (t) runs.push(new TextRun({ text: t, font: FONT, size: BODY, ...base, ...o })); };
  while ((m = re.exec(text))) {
    push(text.slice(last, m.index));
    if (m[2] !== undefined) push(m[2], { bold: true });
    else if (m[3] !== undefined) push(m[3], { font: MONO, size: BODY - 2 });
    else if (m[4] !== undefined) {
      if (/^https?:/.test(m[5])) runs.push(new ExternalHyperlink({ link: m[5],
        children: [new TextRun({ text: m[4], font: FONT, size: BODY, underline: {}, ...base })] }));
      else push(m[4].replace(/\.md$/, ''), { italics: true });
    } else push(m[6], { italics: true });
    last = re.lastIndex;
  }
  push(text.slice(last));
  return runs.length ? runs : [new TextRun({ text: '', font: FONT, size: BODY })];
}
const plain = t => t.replace(/\*\*|`/g, '').replace(/\[([^\]]+)\]\([^)]+\)/g, '$1');

// ---------------------------------------------------------------- blocks
function table(rows) {
  const n = rows[0].length;
  const len = Array(n).fill(4), tok = Array(n).fill(3);
  for (const r of rows) r.forEach((c, i) => {
    const t = plain(c);
    len[i] = Math.max(len[i], Math.min(t.length, 60));
    for (const wd of t.split(/\s+/)) tok[i] = Math.max(tok[i], Math.min(wd.length, 24));
  });
  const minW = tok.map(t => t * 118 + 230);                 // keep words / addresses unbroken
  const spare = Math.max(0, CONTENT_W - minW.reduce((a, b) => a + b, 0));
  const tot = len.reduce((a, b) => a + b, 0);
  let w = minW.map((m, i) => m + spare * len[i] / tot);
  const s = w.reduce((a, b) => a + b, 0);
  w = w.map(x => Math.floor(x * CONTENT_W / s));
  w[n - 1] += CONTENT_W - w.reduce((a, b) => a + b, 0);
  return new Table({
    width: { size: CONTENT_W, type: WidthType.DXA }, columnWidths: w,
    rows: rows.map((r, ri) => new TableRow({
      tableHeader: ri === 0, cantSplit: true,
      children: w.map((cw, ci) => new TableCell({
        borders, width: { size: cw, type: WidthType.DXA },
        shading: ri === 0 ? { fill: 'E7E7E7', type: ShadingType.CLEAR, color: 'auto' } : undefined,
        margins: { top: 40, bottom: 40, left: 90, right: 90 },
        children: [new Paragraph({ spacing: { before: 0, after: 0 },
          children: inline(r[ci] || '', { size: BODY - 2, bold: ri === 0 || undefined }) })],
      })),
    })),
  });
}

function figure(alt, src, fig) {
  const png = path.join(DIR, src.replace(/\.svg$/, '.png'));
  const svg = fs.readFileSync(path.join(DIR, src.replace(/\.png$/, '.svg')), 'utf8');
  const W = +svg.match(/width="([\d.]+)"/)[1], H = +svg.match(/height="([\d.]+)"/)[1];
  const maxW = CONTENT_W / 15, maxH = 600;                 // px at 96 dpi
  let w = maxW, h = maxW * H / W;
  if (h > maxH) { h = maxH; w = maxH * W / H; }
  return [
    new Paragraph({ alignment: AlignmentType.CENTER, keepNext: true, spacing: { before: 120, after: 60 },
      children: [new ImageRun({ type: 'png', data: fs.readFileSync(png),
        transformation: { width: Math.round(w), height: Math.round(h) },
        altText: { title: alt, description: alt, name: path.basename(png) } })] }),
    new Paragraph({ alignment: AlignmentType.CENTER, spacing: { before: 0, after: 200 },
      children: [new TextRun({ text: `Hình ${fig}. `, bold: true, font: FONT, size: BODY - 1 }),
                 new TextRun({ text: alt, font: FONT, size: BODY - 1 })] }),
  ];
}

function codeBlock(lines) {
  return lines.map((l, i) => new Paragraph({
    spacing: { before: 0, after: 0, line: 240 }, keepNext: i < lines.length - 1,
    shading: { fill: 'F2F2F2', type: ShadingType.CLEAR, color: 'auto' },
    border: {
      left: thin, right: thin,
      ...(i === 0 ? { top: thin } : {}), ...(i === lines.length - 1 ? { bottom: thin } : {}),
    },
    indent: { left: 120, right: 120 },
    children: [new TextRun({ text: l.replace(/\t/g, '    ') || ' ', font: MONO, size: 17 })],
  })).concat([new Paragraph({ spacing: { before: 0, after: 80 }, children: [] })]);
}

// ---------------------------------------------------------------- document
function convert(file) {
  const src = fs.readFileSync(path.join(DIR, file), 'utf8').split('\n');
  let title = path.basename(file, '.md'), i = 0, fig = 0, numId = 0;
  const body = [];
  const meta = [];
  if (src[0].startsWith('# ')) { title = src[0].slice(2).trim(); i = 1; }
  const docId = path.basename(file, '.md');

  while (i < src.length) {
    const l = src[i];
    if (!l.trim() || /^-{3,}\s*$/.test(l)) { i++; continue; }
    if (l.startsWith('```')) {
      const code = []; i++;
      while (i < src.length && !src[i].startsWith('```')) code.push(src[i++]);
      i++; body.push(...codeBlock(code)); continue;
    }
    if (l.startsWith('|')) {
      const rows = [];
      while (i < src.length && src[i].startsWith('|')) {
        if (!/^\|[\s:|-]+\|?\s*$/.test(src[i]))
          rows.push(src[i].trim().replace(/^\||\|$/g, '').split(/(?<!\\)\|/).map(c => c.trim().replace(/\\\|/g, '|')));
        i++;
      }
      // the metadata table right after the title goes onto the cover page
      if (!body.length && !meta.length) meta.push(rows); else body.push(table(rows), new Paragraph({ spacing: { before: 0, after: 120 }, children: [] }));
      continue;
    }
    let m;
    if ((m = l.match(/^(#{1,4})\s+(.*)$/))) {
      const lvl = Math.min(m[1].length - 1, 3) || 1;
      body.push(new Paragraph({ heading: [HeadingLevel.HEADING_1, HeadingLevel.HEADING_1, HeadingLevel.HEADING_2, HeadingLevel.HEADING_3][lvl],
        children: [new TextRun({ text: plain(m[2]) })] }));
      i++; continue;
    }
    if ((m = l.match(/^\*Nguồn: \[([^\]]+)\].*\*$/))) {
      body.push(new Paragraph({ alignment: AlignmentType.CENTER, spacing: { before: 0, after: 200 },
        children: [new TextRun({ text: `Nguồn sơ đồ (draw.io): ${m[1]}`, italics: true, font: FONT, size: 16 })] }));
      i++; continue;
    }
    if ((m = l.match(/^!\[([^\]]*)\]\(([^)]+)\)/))) { body.push(...figure(m[1], m[2], ++fig)); i++; continue; }
    if ((m = l.match(/^(\s*)([-*]|\d+\.)\s+(.*)$/))) {
      const ordered = /\d/.test(m[2]);
      const ref = ordered ? `num${numId++}` : 'bullet';
      while (i < src.length && (m = src[i].match(/^(\s*)([-*]|\d+\.)\s+(.*)$/))) {
        let text = m[3]; i++;
        while (i < src.length && /^\s{2,}\S/.test(src[i]) && !/^\s*([-*]|\d+\.)\s/.test(src[i])) text += ' ' + src[i++].trim();
        body.push(new Paragraph({ numbering: { reference: ordered ? ref : 'bullet', level: m[1].length >= 2 ? 1 : 0 },
          spacing: { before: 0, after: 60 }, children: inline(text) }));
      }
      continue;
    }
    if (l.startsWith('>')) {
      const q = [];
      while (i < src.length && src[i].startsWith('>')) q.push(src[i++].replace(/^>\s?/, ''));
      body.push(new Paragraph({ indent: { left: 360 }, border: { left: { ...thin, size: 12, space: 8 } },
        spacing: { before: 60, after: 120 }, children: inline(q.join(' '), { italics: true }) }));
      continue;
    }
    const para = [l.trim()]; i++;
    while (i < src.length && src[i].trim() && !/^(#|\||```|!\[|>|\s*([-*]|\d+\.)\s)/.test(src[i])) para.push(src[i++].trim());
    body.push(new Paragraph({ spacing: { before: 0, after: 120 }, alignment: AlignmentType.JUSTIFIED, children: inline(para.join(' ')) }));
  }

  // cover page
  const cover = [
    new Paragraph({ spacing: { before: 2400, after: 120 }, alignment: AlignmentType.CENTER,
      children: [new TextRun({ text: 'PULP PLATFORM', font: FONT, size: 24, bold: true })] }),
    new Paragraph({ alignment: AlignmentType.CENTER, spacing: { before: 0, after: 480 },
      border: { bottom: { ...thin, size: 8, space: 12 } },
      children: [new TextRun({ text: docId.startsWith('HAS') ? 'Hardware Architecture Specification (HAS)' : 'Hardware Design Specification (HDS)', font: FONT, size: 24 })] }),
    new Paragraph({ alignment: AlignmentType.CENTER, spacing: { before: 0, after: 720 },
      children: [new TextRun({ text: title, font: FONT, size: 40, bold: true })] }),
    ...(meta.length ? [table(meta[0])] : []),
    new Paragraph({ children: [new PageBreak()] }),
    new Paragraph({ spacing: { before: 0, after: 200 }, children: [new TextRun({ text: 'Mục lục', font: FONT, size: 28, bold: true })] }),
    new TableOfContents('Mục lục', { hyperlink: true, headingStyleRange: '1-3' }),
    new Paragraph({ children: [new PageBreak()] }),
  ];

  const levels = (fmt, txt) => [0, 1].map(lv => ({ level: lv, format: fmt, text: txt(lv), alignment: AlignmentType.LEFT,
    style: { paragraph: { indent: { left: 400 + lv * 400, hanging: 280 } } } }));
  const numbering = { config: [{ reference: 'bullet', levels: levels(LevelFormat.BULLET, lv => (lv ? '–' : '•')) }] };
  for (let k = 0; k < numId; k++) numbering.config.push({ reference: `num${k}`, levels: levels(LevelFormat.DECIMAL, lv => `%${lv + 1}.`) });

  const H = (size, before, after) => ({ run: { font: FONT, size, bold: true, color: '000000' },
    paragraph: { spacing: { before, after }, keepNext: true, keepLines: true } });
  const doc = new Document({
    creator: 'PULP spec', title, description: title,
    features: { updateFields: true },
    styles: {
      default: { document: { run: { font: FONT, size: BODY, color: '000000' } } },
      paragraphStyles: [
        { id: 'Heading1', name: 'Heading 1', basedOn: 'Normal', next: 'Normal', quickFormat: true, ...H(30, 360, 160), paragraph: { ...H(30, 360, 160).paragraph, outlineLevel: 0, border: { bottom: { ...thin, space: 4 } } } },
        { id: 'Heading2', name: 'Heading 2', basedOn: 'Normal', next: 'Normal', quickFormat: true, ...H(25, 240, 120), paragraph: { ...H(25, 240, 120).paragraph, outlineLevel: 1 } },
        { id: 'Heading3', name: 'Heading 3', basedOn: 'Normal', next: 'Normal', quickFormat: true, ...H(22, 200, 80), paragraph: { ...H(22, 200, 80).paragraph, outlineLevel: 2 } },
      ],
    },
    numbering,
    sections: [{
      properties: { page: { size: { width: PAGE_W, height: 16838 }, margin: { top: MARGIN, bottom: MARGIN, left: MARGIN, right: MARGIN, header: 567, footer: 567 } },
        titlePage: true },
      headers: { default: new Header({ children: [new Paragraph({ border: { bottom: { ...thin, space: 4 } }, spacing: { after: 0 },
        children: [new TextRun({ text: `${docId}  —  ${title}`, font: FONT, size: 16 })] })] }) },
      footers: { default: new Footer({ children: [new Paragraph({ alignment: AlignmentType.CENTER,
        children: [new TextRun({ font: FONT, size: 16, children: ['Trang ', PageNumber.CURRENT, ' / ', PageNumber.TOTAL_PAGES] })] })] }) },
      children: [...cover, ...body],
    }],
  });
  return Packer.toBuffer(doc).then(buf => {
    fs.mkdirSync(OUT, { recursive: true });
    const out = path.join(OUT, docId + '.docx');
    fs.writeFileSync(out, buf);
    console.log(out, `(${fig} figures)`);
  });
}

const files = process.argv.slice(2).length ? process.argv.slice(2)
  : fs.readdirSync(DIR).filter(f => /^(HAS|HDS)_.*\.md$/.test(f)).sort();
(async () => { for (const f of files) await convert(f); })();
