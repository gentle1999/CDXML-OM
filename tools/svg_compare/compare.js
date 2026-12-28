const byId = id => document.getElementById(id);
const all = selector => [...document.querySelectorAll(selector)];
const records = JSON.parse(byId('data').textContent);
const stage = byId('stage');
const viewport = byId('computed').querySelector('.viewport');
const state = { index: 0, token: 0, zoom: 1, x: 0, y: 0, result: null, focus: null, negative: null };
let drag;

function applyTransform() {
  const box = byId('svg').parentElement;
  // Edge regions need room to move to the center of the viewport.
  const limitX = Math.max(0, (state.zoom * box.clientWidth - (state.focus ? 0 : viewport.clientWidth)) / 2);
  const limitY = Math.max(0, (state.zoom * box.clientHeight - (state.focus ? 0 : viewport.clientHeight)) / 2);
  state.x = Math.max(-limitX, Math.min(limitX, state.x));
  state.y = Math.max(-limitY, Math.min(limitY, state.y));
  for (const paper of all('.paper')) {
    paper.style.transform = 'translate(-50%,-50%) translate(' + state.x + 'px,' + state.y + 'px) scale(' + state.zoom + ')';
  }
  if (state.focus) {
    // Keep the outline outside the scaled paper so its width stays at one pixel.
    const [x, y, r, d] = state.focus.box;
    const record = records[state.index];
    const paper = box.getBoundingClientRect();
    for (const outline of all('.focus')) {
      Object.assign(outline.style, {
        left: 'calc(50% + ' + (state.x + (x/record.width - 0.5)*paper.width) + 'px)',
        top: 'calc(50% + ' + (state.y + (y/record.height - 0.5)*paper.height) + 'px)',
        width: (r-x)*paper.width/record.width + 'px',
        height: (d-y)*paper.height/record.height + 'px',
      });
    }
  }
  byId('fit').textContent = Math.round(state.zoom * 100) + '%';
  const slider = Number(byId('split').value);
  stage.style.setProperty('--slider', slider + '%');
  const position = (slider / 100 - 0.5) * viewport.clientWidth - state.x;
  const ratio = position / (state.zoom * box.clientWidth) + 0.5;
  stage.style.setProperty('--cut', Math.max(0, Math.min(100, 100 * (1 - ratio))) + '%');
}

function layout() {
  const record = records[state.index];
  const aspect = record.width / record.height;
  const available = Math.max(120, viewport.clientWidth - 24);
  const reserved = record.regions.length ? 360 : 288;
  const width = Math.min(available, Math.max(290, window.innerHeight - reserved) * aspect);
  const height = width / aspect;
  for (const view of all('.viewport')) view.style.height = (height + 24) + 'px';
  for (const paper of all('.paper')) {
    paper.style.width = width + 'px';
    paper.style.height = height + 'px';
  }
  if (state.focus) {
    const [x, y, r, d] = state.focus.box;
    const fit = Math.min(record.width / (r-x), record.height / (d-y));
    state.zoom = Math.max(1, Math.min(64, 0.78 * fit));
    state.x = (0.5 - (x+r)/(2*record.width)) * width * state.zoom;
    state.y = (0.5 - (y+d)/(2*record.height)) * height * state.zoom;
  }
  applyTransform();
}

function controlFor(record, region) {
  const index = record.regions.indexOf(region);
  return record.controls.find(c => c.regions.includes(index));
}

function showControl(record) {
  const region = state.negative || state.focus;
  const control = controlFor(record, region);
  byId('control').hidden = !control;
  if (!control) return;
  byId('toggle').setAttribute('aria-pressed', Boolean(state.negative));
  byId('toggle').textContent = state.negative ? '恢复正常 SVG' : '查看负对照';
  byId('defect').textContent = control.label;
  byId('normal-score').textContent = state.negative ? '正常 SVG　' + region.normalScore : '';
}

function focusRegion(region) {
  state.focus = region;
  all('.focus').forEach(el => el.remove());
  const record = records[state.index];
  all('#regions button').forEach(btn =>
    btn.setAttribute('aria-pressed', region === record.regions[btn.dataset.region]));
  showControl(record);
  if (!region) return;
  for (const view of all('.viewport')) {
    const outline = document.createElement('div');
    outline.className = 'focus';
    view.append(outline);
  }
  layout();
}

function regionButtons(record, left, right) {
  if (!record.regions.length) return;
  const nav = byId('regions');
  nav.textContent = state.negative ? '负对照 F1 · 2 px' : '局部 F1 · 2 px';
  record.regions.forEach((region, i) => {
    if (state.negative && region !== state.negative) return;
    const score = compareRegion(left, right, record.width, region.box, i);
    const button = document.createElement('button');
    let value = (100 * score.near).toFixed(2) + '%';
    if (region.color) value += '　RGB 差异 ' + score.changed + '/' + score.shared;
    if (!state.negative) region.normalScore = value;
    button.textContent = region.label + '　' + value;
    button.dataset.region = i;
    button.setAttribute('aria-pressed', 'false');
    button.title = '定位区域 · ' + region.box.join(', ') + ' px';
    button.addEventListener('click', () =>
      region === state.focus ? changeZoom(1) : focusRegion(region));
    nav.append(button);
  });
}

function changeZoom(zoom) {
  if (zoom <= 1) focusRegion(null);
  const next = Math.max(1, Math.min(state.focus ? 64 : 12, zoom));
  state.x *= next / state.zoom;
  state.y *= next / state.zoom;
  state.zoom = next;
  applyTransform();
}

function showDifference() {
  if (!state.result || stage.dataset.mode !== 'diff') return;
  const { width, height } = records[state.index];
  paintDiff(byId('delta'), state.result, width, height, byId('tolerance').checked);
}

function heading(name) {
  const title = {pair:'CDXML-OM',split:'左侧 ChemDraw  ·  右侧 SVG',diff:'前景差异'}[name];
  byId('heading').textContent = (state.negative ? '负对照 · ' : '') + title;
  stage.classList.toggle('negative', Boolean(state.negative));
}

function mode(name) {
  stage.dataset.mode = name;
  for (const btn of all('button[data-mode]')) {
    btn.setAttribute('aria-pressed', btn.dataset.mode === name);
  }
  heading(name);
  byId('info').textContent = name === 'pair' ? 'SVG' : '';
  byId('threshold').hidden = name !== 'diff';
  byId('tip').textContent = name === 'split' ? '拖动圆点切换对照范围' : '放大后拖动可同步平移';
  layout();
  showDifference();
}

async function select(index, focus = null, negative = false) {
  const record = records[index];
  if (!focus && record.regions.length === 1 && record.controls.length) {
    const [x, y, r, d] = record.regions[0].box;
    if (!x && !y && r === record.width && d === record.height) focus = record.regions[0];
  }
  const control = negative ? controlFor(record, focus) : null;
  const token = ++state.token;
  state.index = index;
  state.result = null;
  state.negative = control ? focus : null;
  heading(stage.dataset.mode);
  byId('regions').replaceChildren();
  byId('delta').width = 0;
  byId('exact').textContent = byId('near').textContent = '计算中';
  byId('status').textContent = record.issues.join(' · ');
  byId('method').textContent = '';
  byId('size').textContent = record.width + ' × ' + record.height + ' px';
  byId('credit').textContent = record.credit;
  byId('hash').textContent = 'CDXML SHA-256  ' + record.sourceHash + '\nPNG   SHA-256  ' + record.referenceHash;
  byId('png').src = byId('curtain').src = 'data:image/png;base64,' + record.reference;
  const source = control ? control.svg : record.svg;
  byId('svg').src = byId('download').href = 'data:image/svg+xml;base64,' + source;
  byId('svg').alt = control ? '负对照 · ' + control.label : 'CDXML-OM 生成的 SVG';
  const suffix = control ? '-negative-' + (record.regions.indexOf(focus) + 1) : '';
  byId('download').download = record.name + suffix + '.svg';
  document.title = record.name + ' · CDXML-OM 绘图对照';
  all('#tabs button').forEach((btn,i) => btn.setAttribute('aria-pressed', i === index));
  changeZoom(1);
  layout();
  try {
    const w = record.width, h = record.height;
    await Promise.all([byId('png').decode(), byId('svg').decode()]);
    await new Promise(resolve => requestAnimationFrame(resolve));
    if (state.token !== token) return;
    if (w*h > 40000000 || Math.max(w,h) > 16384) {
      throw Error('图幅超过本地差异计算的内存预算。可使用并排和滑动对照。');
    }
    const boxes = record.regions.map(region => region.box);
    const ref = foreground(byId('png'), w, h, record.onWhite ? false : undefined, boxes);
    const svg = foreground(byId('svg'), w, h, ref.transparent, boxes);
    regionButtons(record, ref, svg);
    if (focus) focusRegion(focus);
    const result = comparePixels(ref.mask, svg.mask, w);
    const format = value => (result.ref + result.svg) ? (100 * value).toFixed(2) + '%' : '无前景';
    state.result = result;
    byId('exact').textContent = format(result.exact);
    byId('near').textContent = format(result.near);
    const threshold = ref.transparent ? '根据透明度（α ≥ 128）' : '根据白底色差（最暗通道 ≤ 127）';
    byId('method').textContent = threshold + '提取前景。参考图 ' + result.ref.toLocaleString() +
      ' 像素，SVG ' + result.svg.toLocaleString() + ' 像素。2 px 容差下仅参考图有 ' +
      result.missed.toLocaleString() + ' 像素，仅 SVG 有 ' + result.extra.toLocaleString() + ' 像素。';
    showDifference();
  } catch (error) {
    if (state.token !== token) return;
    byId('status').textContent = error.message;
    byId('exact').textContent = byId('near').textContent = '不可用';
  }
}

if (records.length > 6 || records.some(record => record.label)) {
  const menu = document.createElement('select');
  menu.setAttribute('aria-label', '选择样例和特性');
  for (const record of records) {
    menu.add(new Option([record.name, record.label].filter(Boolean).join(' · ')));
  }
  menu.addEventListener('change', () => select(menu.selectedIndex));
  byId('tabs').append(menu);
} else {
  records.forEach((record,i) => {
    const button = document.createElement('button');
    button.textContent = record.name;
    button.addEventListener('click', () => select(i));
    byId('tabs').append(button);
  });
}
all('button[data-mode]').forEach(btn => btn.addEventListener('click', () => mode(btn.dataset.mode)));
byId('toggle').addEventListener('click', () =>
  select(state.index, state.negative || state.focus, !state.negative));
byId('split').addEventListener('input', applyTransform);
byId('tolerance').addEventListener('change', showDifference);
byId('fit').addEventListener('click', () => changeZoom(1));
byId('in').addEventListener('click', () => changeZoom(state.zoom * 1.5));
byId('out').addEventListener('click', () => changeZoom(state.zoom / 1.5));
for (const view of all('.viewport')) {
  view.addEventListener('pointerdown', e => {
    if (e.target === byId('split') || e.button !== 0) return;
    view.setPointerCapture(e.pointerId);
    drag = [e.clientX - state.x, e.clientY - state.y];
  });
  view.addEventListener('pointermove', e => {
    if (!drag || !view.hasPointerCapture(e.pointerId)) return;
    state.x = e.clientX - drag[0];
    state.y = e.clientY - drag[1];
    applyTransform();
  });
  view.addEventListener('lostpointercapture', () => drag = null);
  view.addEventListener('dblclick', () => changeZoom(state.zoom === 1 ? 2 : 1));
}
window.addEventListener('resize', layout);
select(0);
