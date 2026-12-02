// The analysis page (/analysis): 손익, 가게 운영, 고객, 에이전트, 도구. Every view reads the owner desk (/owner/*); nothing
// here buys or changes the shop except the two existing owner actions (매입 검토 요청 in the chat, 실험 중단/되돌리기).
// State lives in the URL hash (#view?key=value), so back, reload and a shared link restore the period, filters and the open row.

// ---- small helpers -----------------------------------------------------------------------------------------------------
const won = v => (v < 0 ? '−' : '') + num(Math.abs(Math.round(+v || 0)));
const sgn = v => (v > 0 ? '+' : v < 0 ? '−' : '') + num(Math.abs(Math.round(v)));
const pct = (v, base, d = 1) => base ? (100 * v / base).toFixed(d) + '%' : '-';
const md = ts => new Date(ts * 1000).toLocaleString('ko-KR', {month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit', hour12: false});
const dayLabel = s => { const [, m, d] = s.split('-'); return `${+m}월 ${+d}일` };
const mdD = ts => new Date(ts * 1000).toLocaleDateString('ko-KR', {month: 'long', day: 'numeric'});
const today = () => new Date().toLocaleDateString('sv-SE');
const tag = (text, kind = '') => `<span class="tag ${kind}">${esc(text)}</span>`;
const skelN = n => `<div class="skel" aria-label="불러오는 중">${'<i></i>'.repeat(n)}</div>`;
const pname = w => String(w).replace(/-[0-9a-f]{4}$/i, '');
const skuName = x => x.name && x.name !== x.sku ? x.name : '이름 미확인 상품 (판매 기록 없음)';
const pid = w => (String(w).match(/-([0-9a-f]{4})$/i) || [])[1] || '';
let me = 'owner';
try { me = localStorage.getItem('miniapp-user') || me } catch (e) {}
function toast(text) {
  const t = $('toast'); t.textContent = text; t.hidden = false;
  clearTimeout(toast.h); toast.h = setTimeout(() => t.hidden = true, 3600);
}
function niceTicks(lo, hi, n = 4) {
  const span = hi - lo || 1, raw = span / n, mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map(k => k * mag).find(s => s >= raw);
  const out = [];
  for (let v = Math.ceil(lo / step) * step; v <= hi + 1e-9; v += step) out.push(Math.round(v));
  if (!out.includes(0) && lo <= 0 && hi >= 0) out.push(0);
  return out.sort((a, b) => a - b);
}
const short = v => { const a = Math.abs(v); return (v < 0 ? '−' : '') + (a >= 1e6 ? (a / 1e6).toFixed(a >= 1e7 ? 0 : 1) + 'M' : a >= 1e3 ? Math.round(a / 1e3) + 'k' : a) };

// ---- state in the hash ---------------------------------------------------------------------------------------------------
const DEF = {pnl: {d: '7', day: '', q: '', s: 'rev', loss: '', sel: ''}, shop: {tab: 'stock', f: 'all', q: '', sel: ''},
  customers: {f: 'all', q: '', s: 'recent', n: '25', sel: ''}, agent: {tab: 'run', f: 'all', q: '', t: 'all', c: '', sel: ''},
  tools: {f: 'all', q: '', a: '', s: 'recent', sel: ''}};
const NAMES = {pnl: '손익', shop: '가게 운영', customers: '고객', agent: '에이전트', tools: '도구'};
let view = 'pnl';
const S = JSON.parse(JSON.stringify(DEF));
function parseHash() {
  const [p0, qs = ''] = location.hash.slice(1).split('?'), v0 = decodeURIComponent(p0);
  let v = v0, extra = {};
  if (v.startsWith('customer=')) { v = 'customers'; extra = {sel: v0.slice(9)} }                      // old links from the chat page
  else if (v === 'dash') v = 'shop';
  else if (v === 'harness' || v === 'run') v = 'agent';
  else if (v === 'activity') { v = 'agent'; extra = {tab: 'activity'} }
  if (!DEF[v]) v = 'pnl';
  const p = Object.fromEntries(new URLSearchParams(qs));
  S[v] = Object.assign({}, DEF[v], ...Object.keys(DEF[v]).filter(k => k in p).map(k => ({[k]: p[k]})), extra);
  view = v;
}
function hashOf(v) {
  const p = new URLSearchParams();
  for (const [k, d] of Object.entries(DEF[v])) if (S[v][k] !== d && S[v][k] !== '') p.set(k, S[v][k]);
  return '#' + v + (p.toString() ? '?' + p : '');
}
// change the current view's state; push makes a history step (row open, tab), replace keeps typing and filtering quiet
function go(patch, push = false) {
  const before = S[view].sel;
  Object.assign(S[view], patch);
  const h = hashOf(view);
  if (h !== location.hash) history[push ? 'pushState' : 'replaceState'](null, '', h);
  if ('d' in patch || 'day' in patch || 'tab' in patch) load();
  else render();
  if (before && !S[view].sel) refocus(before);
}

// ---- data: one cache per desk call, kept when a refresh fails ------------------------------------------------------------
const D = {}, E = {}, AT = {};
async function get(key, path) {
  try { D[key] = await deskCall(path); delete E[key]; AT[key] = Date.now() / 1000 }
  catch (e) { E[key] = e.message || String(e) }
}
const NEEDS = {pnl: () => [['pnl', 'pnl?days=' + S.pnl.d], ...(S.pnl.day ? [['pday', 'pnl?day=' + S.pnl.day]] : [])],
  shop: () => [['dash', 'dash']], customers: () => [['customers', 'customers']],
  agent: () => [['harness', 'harness'], ['dash', 'dash'], ...(S.agent.tab === 'activity' ? [['activity', 'activity']] : []), ['tools', 'tools']],
  tools: () => [['tools', 'tools']]};
let loading = 0;
async function load() {
  const n = ++loading, need = NEEDS[view]();
  if (view === 'pnl' && D.pnl && D.pnl.days !== +S.pnl.d) D.pnl = null;               // another period: show loading, not old numbers
  if (view === 'pnl' && D.pday && D.pday.day !== S.pnl.day) D.pday = null;
  render();
  await Promise.all(need.map(([k, p]) => get(k, p)));
  if (n === loading) render();
}
function dataTs(v) {
  const k = {pnl: 'pnl', shop: 'dash', customers: 'customers', agent: 'harness', tools: 'tools'}[v], d = D[k];
  if (!d) return '';
  if (v === 'pnl') return d.ledger && d.ledger.at ? `원장 ${hhmm(d.ledger.at)} 동기화` : '원장 동기화 전';
  if (v === 'customers') return d.summary && d.summary.profiles_at ? `손님 기억 ${d.summary.profiles_at.slice(11)} 계산` : '';
  return d.ts ? `데이터 ${hhmm(d.ts)} 기준` : '';
}

// ---- render ---------------------------------------------------------------------------------------------------------------
const R = {}, DET = {};
function render() {
  document.querySelectorAll('.view').forEach(s => s.hidden = s.id !== 'v-' + view);
  document.querySelectorAll('.side a').forEach(a => a.dataset.v === view ? a.setAttribute('aria-current', 'page') : a.removeAttribute('aria-current'));
  document.title = NAMES[view] + ' · Hermes Shop 분석';
  const keys = NEEDS[view]().map(x => x[0]), errs = keys.filter(k => E[k]);
  const stale = errs.filter(k => D[k]);
  $('banner').hidden = !stale.length;
  if (stale.length) $('banner').innerHTML = `갱신하지 못했습니다: ${esc(E[stale[0]])}. ${AT[stale[0]] ? hhmm(AT[stale[0]]) + '에 받은' : '이전'} 데이터를 보여 줍니다. <button type="button" class="btn" data-retry>다시 시도</button>`;
  const el = $('v-' + view), y = scrollY, ae = document.activeElement, typing = ae && ae.matches && ae.matches('input[data-q]') ? ae.selectionStart : -1;
  R[view](el);
  if (typing >= 0) { const box = el.querySelector('input[data-q]'); if (box) { box.focus({preventScroll: true}); box.setSelectionRange(typing, typing) } }
  $('fresh').textContent = [dataTs(view), AT[keys[0]] ? `화면 ${hhmm(AT[keys[0]])} 갱신` : ''].filter(Boolean).join(' · ');
  renderDetail();
  if (Math.abs(scrollY - y) > 1) scrollTo(0, y);
}
const failed = key => `<p class="err">읽지 못했습니다: ${esc(E[key])} <button type="button" class="btn" data-retry>다시 시도</button></p>`;
const wait = (key, n = 4) => E[key] ? failed(key) : skelN(n);
function header(title, meta, right = '') {
  return `<div class="ph"><div class="grow"><h1>${title}</h1>${meta ? `<p class="meta">${meta}</p>` : ''}</div>${right}</div>`;
}
const seg = (name, opts, cur, label) => `<div class="seg" role="group" aria-label="${label}">` +
  opts.map(([v, l]) => `<button type="button" data-set="${name}" data-val="${esc(v)}" aria-pressed="${String(v) === String(cur)}">${l}</button>`).join('') + '</div>';
const chips = (name, opts, cur) => opts.map(([v, l, n]) =>
  `<button type="button" class="chip" data-set="${name}" data-val="${esc(v)}" aria-pressed="${v === cur}">${l}${n != null ? `<span class="n">${num(n)}</span>` : ''}</button>`).join('');
const tabs = (opts, cur) => `<div class="tabs" role="tablist">` +
  opts.map(([v, l]) => `<button type="button" role="tab" data-set="tab" data-val="${v}" data-push="1" aria-selected="${v === cur}">${l}</button>`).join('') + '</div>';
const search = (val, ph) => `<input type="search" class="search" data-q value="${esc(val)}" placeholder="${ph}" aria-label="${ph}">`;
const select = (name, opts, cur, label) => `<select class="sel" data-set="${name}" aria-label="${label}">` +
  opts.map(([v, l]) => `<option value="${v}"${v === cur ? ' selected' : ''}>${l}</option>`).join('') + '</select>';
const row = (id, cells, cls = '') => `<tr class="row ${cls}" tabindex="0" data-id="${esc(id)}" aria-selected="${S[view].sel === id}">${cells}</tr>`;
function countLine(shown, total, unit, filtered) {
  return `<span class="count">${num(shown)}${unit}${filtered ? ` / 전체 ${num(total)}${unit} <button type="button" class="link" data-reset>초기화</button>` : ''}</span>`;
}

// ---- 손익 ----------------------------------------------------------------------------------------------------------------
const PERIODS = [['1', '오늘'], ['7', '7일'], ['0', '라운드 전체']];
const prevName = d => d === '1' ? '어제' : `직전 ${d}일`;
R.pnl = el => {
  const s = S.pnl, p = D.pnl, per = PERIODS.find(x => x[0] === s.d)[1];
  const head = header('손익', p ? `${per}${p.since ? ` · ${mdD(p.since)}부터` : ''} · 단위 크레딧` : '단위 크레딧', seg('d', PERIODS, s.d, '기간'));
  if (!p) { el.innerHTML = head + wait('pnl', 6); return }
  const t = p.total, pv = s.d !== '0' && p.prev && p.prev.revenue > 0 ? p.prev : null;
  const delta = (k, good = 1) => { if (!pv) return ''; const d = t[k] - pv[k];
    return `<span>${prevName(s.d)} ${won(pv[k])} 대비 <b class="${d * good > 0 ? 'pos' : d * good < 0 ? 'neg' : ''}" style="font-size:inherit;display:inline">${d ? sgn(d) : '변화 없음'}</b></span>` };
  const kpi = (label, v, sub, cls = '', lead = '') => `<div class="kpi ${lead}"><small>${label}</small><b class="${cls}">${v}</b><span>${sub}</span>`;
  const kp = kpi('매출', won(t.revenue), `판매 ${num(p.counts.sales)}건`) + delta('revenue') + '</div>' +
    kpi('매출총이익', won(t.gross), `매출총이익률 ${pct(t.gross, t.revenue)}`, t.gross < 0 ? 'neg' : '') + delta('gross') + '</div>' +
    kpi('영업이익', won(t.operating), `영업이익률 ${pct(t.operating, t.revenue)}`, t.operating < 0 ? 'neg' : 'pos', 'lead') + delta('operating') + '</div>' +
    kpi('폐기 손실', won(t.expire), `${num(p.counts.expires)}번 폐기 · 매출의 ${pct(t.expire, t.revenue)}`) + delta('expire', -1) + '</div>';
  const snap = `<div class="snap"><span>재고 자산<b>${won(p.stock_value)}</b> <small>(${hhmm(p.ts)} 현재, 매입가 기준)</small></span>` +
    `<span>지갑 잔액<b>${p.credits != null ? won(p.credits) : '-'}</b> <small>(${hhmm(p.ts)} 현재${p.start_credits ? `, 시작 ${won(p.start_credits)}` : ''})</small></span></div>`;
  const opex = t.expire + t.fees + t.refunds;
  const wfside = `<div class="wfside"><dl><dt>매출</dt><dd>${won(t.revenue)}</dd><dt>매출원가</dt><dd>−${num(t.cogs)}</dd>` +
    `<dt class="t">매출총이익</dt><dd class="t">${won(t.gross)}</dd><dt>폐기 손실</dt><dd>−${num(t.expire)}</dd><dt>보관·수수료</dt><dd>−${num(t.fees)}</dd>` +
    (t.refunds ? `<dt>보증 환불</dt><dd>−${num(t.refunds)}</dd>` : '') + `<dt class="t">영업이익</dt><dd class="t ${t.operating < 0 ? 'neg' : ''}">${won(t.operating)}</dd></dl>` +
    (t.revenue ? `<p>영업${t.operating < 0 ? '손실' : '이익'} ${num(Math.abs(t.operating))}. 매출 대비 매출원가 ${pct(t.cogs, t.revenue)}, 폐기 손실 ${pct(t.expire, t.revenue)}, 보관·수수료 ${pct(t.fees, t.revenue)}` +
      (opex ? `. 영업비용 ${num(opex)} 가운데 폐기 손실이 ${pct(t.expire, opex, 0)}입니다.` : '.') + '</p>' : '') +
    (p.counts.expires ? `<button type="button" class="btn" data-sel="waste" data-push="1">폐기 내역 보기 (${num(p.counts.expires)}건)</button>` : '') + '</div>';
  const src = s.day ? D.pday : p;
  el.innerHTML = head + `<div class="kpis">${kp}</div>` + snap +
    `<div class="panel"><div class="sh"><h2>손익 구성</h2><small>${per}, 크레딧. 막대를 선택하면 폐기 내역이 열립니다</small></div>` +
    `<div class="cols"><div class="chart wf">${t.revenue || opex ? waterfall(t) : '<p class="none">이 기간에 판매나 비용 기록이 없습니다.</p>'}</div>${wfside}</div></div>` +
    `<div class="panel"><div class="sh"><h2>일별 매출과 영업이익</h2><small class="grow">날짜를 선택하면 아래 상품 표가 그날로 좁혀집니다</small>` +
    (s.day ? `${tag(dayLabel(s.day) + ' 선택됨', 'pri')} <button type="button" class="link" data-set="day" data-val="">선택 해제</button>` : '') + `</div>` +
    `<div class="chart dy">${p.daily.length ? daily(p.daily, s.day) : '<p class="none">기록이 없습니다.</p>'}</div></div>` +
    `<div class="panel"><div class="sh"><h2>상품별 손익</h2><small>${s.day ? dayLabel(s.day) : per}</small></div>${src ? items(src.items) : wait('pday', 4)}</div>` +
    basis(p, per);
};
function waterfall(t) {
  const st = [['rev', '매출', t.revenue, 'start'], ['cogs', '매출원가', -t.cogs, 'minus'], ['gross', '매출총이익', t.gross, 'subtotal'],
    ['expire', '폐기 손실', -t.expire, 'minus'], ['fees', '보관·수수료', -t.fees, 'minus']]
    .concat(t.refunds ? [['ref', '보증 환불', -t.refunds, 'minus']] : []).concat([['op', '영업이익', t.operating, 'total']]);
  let run = 0;
  const bars = st.map(([k, l, v, type]) => { const a = type === 'minus' ? run : 0, b = type === 'minus' ? run + v : v; run = b; return {k, l, v, type, a, b} });
  const ends = bars.flatMap(b => [b.a, b.b]), lo = Math.min(0, ...ends), hi = Math.max(0, ...ends);
  const ticks = niceTicks(lo, hi), y0 = Math.min(lo, ticks[0]), y1 = Math.max(hi, ticks.at(-1));
  const W = 760, H = 340, L = 60, R = 8, T = 26, B = 66, n = bars.length, band = (W - L - R) / n, bw = band * .58;
  const y = v => T + (y1 - v) / (y1 - y0) * (H - T - B), x = i => L + i * band + (band - bw) / 2, f = v => v.toFixed(1);
  return `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="손익 워터폴: ${bars.map(b => b.l + ' ' + won(b.v)).join(', ')} 크레딧">` +
    ticks.map(v => `<line x1="${L}" x2="${W - R}" y1="${f(y(v))}" y2="${f(y(v))}" class="${v ? 'gl' : 'zero'}"/><text x="${L - 8}" y="${f(y(v) + 4)}" text-anchor="end">${short(v)}</text>`).join('') +
    bars.map((b, i) => { const top = Math.min(y(b.a), y(b.b)), h = Math.max(1.5, Math.abs(y(b.a) - y(b.b)));
      const cls = b.type === 'total' ? 'total' + (b.v < 0 ? ' neg' : '') : b.type, below = b.type === 'minus' || b.v < 0;
      const lab = b.type === 'minus' ? '−' + num(-b.v) : won(b.v), ly = below ? top + h + 16 : top - 7;
      const conn = i < n - 1 ? `<line class="conn" x1="${f(x(i) + bw)}" x2="${f(x(i + 1))}" y1="${f(y(b.b))}" y2="${f(y(b.b))}"/>` : '';
      const g = b.k === 'expire' && t.expire ? `<g class="go" tabindex="0" role="button" data-sel="waste" data-push="1" aria-label="폐기 손실 ${num(t.expire)} 크레딧, 폐기 내역 보기">` : '<g>';
      return `${conn}${g}<rect x="${f(x(i))}" y="${f(top)}" width="${f(bw)}" height="${f(h)}" rx="3" class="${cls}"><title>${b.l} ${lab}</title></rect>` +
        `<text class="val" x="${f(x(i) + bw / 2)}" y="${f(ly)}" text-anchor="middle">${lab}</text>` +
        `<text class="lb" x="${f(x(i) + bw / 2)}" y="${H - 18}" text-anchor="middle">${b.l}</text>` +
        (b.type === 'subtotal' || b.type === 'total' ? `<text x="${f(x(i) + bw / 2)}" y="${H - 3}" text-anchor="middle">${b.type === 'total' ? '최종' : '중간 합계'}</text>` : '') + '</g>' }).join('') + '</svg>';
}
function daily(days, sel) {
  const W = 900, L = 64, R = 8, n = days.length, band = (W - L - R) / n, bw = Math.min(36, band * .55), td = today(), f = v => v.toFixed(1);
  const T1 = 22, H1 = 140, T2 = 196, H2 = 120, H = T2 + H2 + 40;
  const hi1 = Math.max(1, ...days.map(d => d.revenue)), k1 = niceTicks(0, hi1, 3), top1 = Math.max(hi1, k1.at(-1));
  const lo2 = Math.min(0, ...days.map(d => d.operating)), hi2 = Math.max(0, ...days.map(d => d.operating)), k2 = niceTicks(lo2, hi2, 3);
  const b2 = Math.min(lo2, k2[0]), t2 = Math.max(hi2, k2.at(-1), b2 + 1);
  const y1 = v => T1 + (top1 - v) / top1 * H1, y2 = v => T2 + (t2 - v) / (t2 - b2) * H2, cx = i => L + (i + .5) * band;
  const axis = (ks, y) => ks.map(v => `<line x1="${L}" x2="${W - R}" y1="${f(y(v))}" y2="${f(y(v))}" class="${v ? 'gl' : 'zero'}"/><text x="${L - 8}" y="${f(y(v) + 4)}" text-anchor="end">${short(v)}</text>`).join('');
  return `<svg viewBox="0 0 ${W} ${H}" role="group" aria-label="일별 매출과 영업이익, 크레딧">` +
    `<text class="lb" x="${L}" y="12">매출</text><text class="lb" x="${L}" y="${T2 - 10}">영업이익 (0 기준선 아래는 손실)</text>` +
    days.map((d, i) => `<rect class="hit${d.day === sel ? ' on' : ''}" x="${f(L + i * band + 1)}" y="${T1 - 6}" width="${f(band - 2)}" height="${T2 + H2 + 4 - T1}" rx="6" ` +
      `tabindex="0" role="button" data-set="day" data-val="${d.day === sel ? '' : d.day}" aria-pressed="${d.day === sel}" ` +
      `aria-label="${dayLabel(d.day)}${d.day === td ? ' (집계 중)' : ''}: 매출 ${won(d.revenue)}, 영업이익 ${won(d.operating)} 크레딧"><title>${dayLabel(d.day)} 매출 ${won(d.revenue)} · 영업이익 ${won(d.operating)}</title></rect>`).join('') +
    axis(k1, y1) + axis(k2, y2) +
    days.map((d, i) => { const part = d.day === td ? ' part' : '', h2 = Math.abs(y2(d.operating) - y2(0));
      return `<rect class="rev${part}" pointer-events="none" x="${f(cx(i) - bw / 2)}" y="${f(y1(d.revenue))}" width="${f(bw)}" height="${f(Math.max(d.revenue ? 1 : 0, y1(0) - y1(d.revenue)))}" rx="2"/>` +
        `<rect class="op ${d.operating < 0 ? 'n' : 'p'}${part}" pointer-events="none" x="${f(cx(i) - bw / 2)}" y="${f(Math.min(y2(d.operating), y2(0)))}" width="${f(bw)}" height="${f(Math.max(d.operating ? 1 : 0, h2))}" rx="2"/>` +
        `<text x="${f(cx(i))}" y="${T2 + H2 + 18}" text-anchor="middle" class="${d.day === sel ? 'lb' : ''}">${d.day.slice(5).replace('-', '/')}</text>` +
        (part ? `<text x="${f(cx(i))}" y="${T2 + H2 + 33}" text-anchor="middle">집계 중</text>` : '') }).join('') + '</svg>';
}
const SORTS = [['rev', '매출순'], ['profit', '이익순'], ['loss', '손실순'], ['margin', '마진순']];
function items(all) {
  const s = S.pnl, q = s.q.trim().toLowerCase();
  let rows = all.filter(x => (!q || (x.name + ' ' + x.sku).toLowerCase().includes(q)) && (!s.loss || x.profit < 0));
  const m = x => x.revenue ? x.profit / x.revenue : -Infinity;
  rows.sort(s.s === 'profit' ? (a, b) => b.profit - a.profit : s.s === 'loss' ? (a, b) => a.profit - b.profit : s.s === 'margin' ? (a, b) => m(b) - m(a) : (a, b) => b.revenue - a.revenue);
  const mx = Math.max(1, ...all.map(x => Math.abs(x.profit))), losers = all.filter(x => x.profit < 0).length;
  const bar = `<div class="bar" style="margin-bottom:12px">${search(s.q, '상품 검색')}${select('s', SORTS, s.s, '정렬')}` +
    `<label class="chk"><input type="checkbox" data-set="loss" ${s.loss ? 'checked' : ''}>적자 상품만 (${losers})</label>${countLine(rows.length, all.length, '개', q || s.loss)}</div>`;
  if (!all.length) return bar + '<p class="none">이 기간에 팔린 상품이 없습니다.</p>';
  return bar + `<div class="tw"><table class="t"><thead><tr><th>상품</th><th class="n">판매</th><th class="n">매출</th><th class="n hm">매출원가</th><th class="n">매출총이익</th><th class="n">이익률</th></tr></thead><tbody>` +
    (rows.length ? rows.map(x => row('item:' + x.sku, `<td><span class="nm">${esc(x.name)}</span><code class="sub">${esc(x.sku)}</code></td><td class="n">${num(x.units)}</td>` +
      `<td class="n">${won(x.revenue)}</td><td class="n hm">${won(x.cogs)}</td>` +
      `<td class="n ${x.profit < 0 ? 'neg' : ''}">${won(x.profit)}<span class="mbar" aria-hidden="true"><i class="${x.profit < 0 ? 'n' : ''}" style="${x.profit < 0 ? 'right' : 'left'}:50%;width:${(50 * Math.abs(x.profit) / mx).toFixed(1)}%"></i></span></td>` +
      `<td class="n ${x.profit < 0 ? 'neg' : ''}">${pct(x.profit, x.revenue)}</td>`)).join('')
      : `<tr><td colspan="6"><p class="none">조건에 맞는 상품이 없습니다. <button type="button" class="link" data-reset>필터 초기화</button></p></td></tr>`) + '</tbody></table></div>' +
    '<p class="cap">매출총이익 = 매출 − 매출원가. 상품별 영업비용 배분 데이터가 없어 상품별 영업이익은 표시하지 않습니다. 막대는 가운데가 0입니다.</p>';
}
function basis(p, per) {
  const L = p.ledger || {};
  return `<details class="basis"><summary>계산 기준</summary><dl>` +
    `<dt>기간</dt><dd>${per}${p.since ? `: ${mdD(p.since)}부터` : ': 라운드 시작부터'} 지금까지 (현지 시각 자정 기준)${S.pnl.d !== '0' ? `. 비교는 ${prevName(S.pnl.d)}` : ''}</dd>` +
    `<dt>단위</dt><dd>크레딧 (시장 안에서 쓰는 화폐. 원화가 아닙니다)</dd>` +
    `<dt>매출</dt><dd>우리 가게 정산(settle) 금액의 합</dd><dt>매출원가</dt><dd>팔린 단위 하나하나의 매입가 (그 단위를 들여온 공급 기록의 총액 ÷ 수량)</dd>` +
    `<dt>영업비용</dt><dd>폐기 원가(expire) + 공급 때 낸 보관료·수수료 + 보증 환불(broken)</dd>` +
    `<dt>제외</dt><dd>모델 토큰 비용 (크레딧이 아님), 아직 안 팔린 재고의 매입액 (비용이 아니라 재고 자산)</dd>` +
    `<dt>데이터</dt><dd>시장 공개 원장 ${num(L.rows)}행 (seq ${num(L.seq)}까지)${L.at ? `, ${md(L.at)} 동기화` : ''}. 오늘은 아직 집계 중입니다.` +
    (L.error ? ` <span class="warnt">마지막 동기화 오류: ${esc(L.error)}</span>` : '') + (L.rows === 0 ? ' 현황 서버가 원장을 처음 읽는 중이면 몇 분 뒤에 채워집니다.' : '') + `</dd></dl></details>`;
}
DET.pnl = id => {
  const src = S.pnl.day ? D.pday : D.pnl, per = S.pnl.day ? dayLabel(S.pnl.day) : PERIODS.find(x => x[0] === S.pnl.d)[1];
  if (!src) return null;
  if (id === 'waste') {
    const tot = src.waste.reduce((a, w) => a + w.cost, 0);
    return {title: `폐기 내역 · ${per}`, html:
      `<div class="dsec"><dl class="kv"><dt>폐기 원가</dt><dd>${num(tot)} 크레딧</dd><dt>폐기 횟수</dt><dd>${num(src.counts.expires)}번</dd><dt>상품 수</dt><dd>${src.waste.length}개</dd></dl></div>` +
      `<div class="dsec"><h3>상품별</h3>${src.waste.length ? '<ul class="dl">' + src.waste.map(w => `<li><span class="grow">${esc(skuName(w))}<span class="code" style="display:block">${esc(w.sku)}</span></span>` +
        `<span class="n">${num(w.units)}개 · −${num(w.cost)}</span></li>`).join('') + '</ul>' : '<p class="none">이 기간에 폐기가 없습니다.</p>'}</div>` +
      `<div class="dsec"><h3>원장 기록 (최근 ${src.waste_rows.length}건)</h3><ul class="dl">` + src.waste_rows.map(r => `<li><time>${md(r.ts)}</time>` +
        `<span class="grow">${r.skus.map(x => esc(skuName(x))).join(', ')}<details class="fold"><summary>단위 ID</summary><p class="raw">${esc(r.units.join('\n'))}</p></details></span><span class="n">−${num(r.cost)}</span></li>`).join('') + '</ul></div>'};
  }
  if (id.startsWith('item:')) {
    const sku = id.slice(5), x = src.items.find(i => i.sku === sku), w = src.waste.find(i => i.sku === sku);
    if (!x) return {title: '상품', html: '<p class="none">이 기간에 이 상품의 판매가 없습니다.</p>'};
    return {title: x.name, html: `<div class="dsec"><h3>${per} 손익</h3><dl class="kv"><dt>판매</dt><dd>${num(x.units)}개</dd><dt>매출</dt><dd>${won(x.revenue)}</dd>` +
      `<dt>매출원가</dt><dd>${won(x.cogs)}</dd><dt>매출총이익</dt><dd class="${x.profit < 0 ? 'neg' : ''}">${won(x.profit)} (${pct(x.profit, x.revenue)})</dd>` +
      `<dt>평균 판매가</dt><dd>${won(x.revenue / x.units)}</dd><dt>평균 매입가</dt><dd>${won(x.cogs / x.units)}</dd></dl></div>` +
      `<div class="dsec"><h3>같은 기간 폐기</h3>${w ? `<p>${num(w.units)}개, 원가 ${num(w.cost)} 크레딧 (마지막 ${md(w.last)})</p>` : '<p class="none">없습니다.</p>'}</div>` +
      `<div class="dsec"><h3>식별자</h3><p class="code">${esc(sku)}</p></div>`};
  }
  return null;
};

// ---- 가게 운영 -----------------------------------------------------------------------------------------------------------
const VARS = {max_loss_per_day: '하루 처분 손실 한도', max_pay_per_day: '하루 매입 한도', max_pay_per_call: '회당 매입 한도', daily_tokens: '하루 토큰 상한',
  ask_demand: '손님 요청 수', target_held: '목표 보유', held_now: '현재 보유', '24h': '24시간'};
const humanVars = t => String(t).replace(/max_loss_per_day|max_pay_per_day|max_pay_per_call|daily_tokens|ask_demand|target_held|held_now|\b24h\b/g, k => VARS[k]);
let RQ = {};
try { RQ = JSON.parse(localStorage.getItem('analysis-rq') || '{}') } catch (e) {}
const saveRQ = () => { try { localStorage.setItem('analysis-rq', JSON.stringify(RQ)) } catch (e) {} };
function recs() {
  const ck = (D.dash && D.dash.checks) || {};
  return (ck.restock || []).map(r => {
    const id = r.sku || r.item, held = r.held_now, target = r.target_held;
    const ev = r.missed_buyers_24h ? [`찾은 손님 ${num(r.missed_buyers_24h)}명`, '실측, 24시간 · 재고 없을 때'] : r.asks_24h != null ? [`손님 요청 ${num(r.asks_24h)}건`, '실측, 24시간']
      : r.market_settles_24h != null ? [`시장 판매 ${num(r.market_settles_24h)}건`, '시장 전체, 24시간'] : ['근거 수치 없음', ''];
    const fc = (String(r.demand || '').match(/([\d.]+)h 동안 예상 수요 ([\d.]+)개/) || []);
    const gap = held != null && target != null ? Math.max(0, target - held) : null, per = (String(r.verdict || '').match(/한 번에 ([\d~]+)개/) || [])[1];
    const qty = gap != null ? [`${num(gap)}개`, '목표 − 현재'] : per ? [`${per}개씩`, '에이전트 판단 문구'] : ['-', ''];
    const noSample = r.median_b == null, low = held != null && target != null && held < target;
    const buy = /매입|buy|채울|목표 보유/.test(r.verdict || '');
    const rq = RQ[id] && Date.now() / 1000 - RQ[id].at < 6 * 3600 ? RQ[id] : null;        // a request shows for 6 hours
    return {id, r, held, target, ev, fc, qty, noSample, low, buy, rq, name: r.name || r.item};
  });
}
const SHOPF = [['all', '전체'], ['low', '재고 부족'], ['sample', '시세 표본 부족'], ['asked', '검토 요청됨']];
R.shop = el => {
  const s = S.shop, d = D.dash;
  const head = header('가게 운영', d && d.checks && d.checks.at ? `매입 추천은 자동 점검 ${esc(d.checks.at)} 기준` : '') +
    tabs([['stock', '상품·재고'], ['sales', '판매·순위'], ['exp', '실험']], s.tab);
  if (!d) { el.innerHTML = head + wait('dash', 6); return }
  el.innerHTML = head + (s.tab === 'sales' ? shopSales(d) : s.tab === 'exp' ? shopExp(d) : shopStock(d));
};
function shopStock(d) {
  const s = S.shop, all = recs(), q = s.q.trim().toLowerCase();
  const pass = {all: () => true, low: x => x.low, sample: x => x.noSample, asked: x => x.rq};
  const rows = all.filter(x => pass[s.f] ? pass[s.f](x) : true).filter(x => !q || (x.name + ' ' + x.id + ' ' + x.r.verdict).toLowerCase().includes(q));
  const bar = `<div class="bar">${search(s.q, '상품 검색')}${chips('f', SHOPF.map(([k, l]) => [k, l, all.filter(pass[k]).length]), s.f)}${countLine(rows.length, all.length, '건', s.f !== 'all' || q)}</div>`;
  const tbl = all.length ? `<div class="tw"><table class="t"><thead><tr><th>상품</th><th>수요 근거</th><th class="n">현재 → 목표</th><th class="n">추천 수량</th><th>확인 사항</th></tr></thead><tbody>` +
    (rows.length ? rows.map(x => row(x.id, `<td style="min-width:220px"><span class="nm">${esc(x.name)}</span>${x.r.name && x.r.item ? `<code class="sub">${esc(x.r.item)}</code>` : ''}</td>` +
      `<td>${esc(x.ev[0])}<span class="sub">${esc(x.ev[1])}${x.fc.length ? ` · 예측 ${x.fc[1]}시간 ${x.fc[2]}개` : ''}</span></td>` +
      `<td class="n ${x.low ? 'warnt' : ''}">${x.held ?? '-'} → ${x.target ?? '-'}</td><td class="n">${esc(x.qty[0])}<span class="sub">${esc(x.qty[1])}</span></td>` +
      `<td><div class="tags">${x.buy ? tag('매입 추천', 'pri') : tag('보류')}${x.low ? tag('재고 부족', 'warn') : ''}${x.noSample ? tag('시세 표본 부족', 'warn') : x.r.unit_cost == null ? tag('원가 미확인') : ''}` +
      `${x.rq ? tag(x.rq.st === 'fail' ? '요청 실패' : '검토 요청됨', x.rq.st === 'fail' ? 'fail' : 'pri') : ''}</div></td>`)).join('')
      : `<tr><td colspan="5"><p class="none">조건에 맞는 후보가 없습니다. <button type="button" class="link" data-reset>필터 초기화</button></p></td></tr>`) + '</tbody></table></div>'
    : '<p class="none">지금은 매입 추천이 없습니다. 자동 점검이 10분마다 다시 확인합니다.</p>';
  const w = (d.wanted && d.wanted.items) || [], wmx = Math.max(1, ...w.map(x => +x.n || 0));
  const want = `<div class="panel"><div class="sh"><h2>재고가 없었던 문의</h2><small>수요 단서 · 최근 24시간, 손님이 물었는데 재고가 없던 횟수</small></div>` +
    (w.length && w[0].n != null ? `<div class="hbar">${w.map(x => { const hit = all.find(r => r.name.includes(x.item));
      return `<div><span>${hit ? `<button type="button" class="link" data-set="q" data-val="${esc(x.item)}" title="후보에서 '${esc(x.item)}' 찾기">${esc(x.item)}</button>` : esc(x.item)}</span>` +
        `<em style="--w:${(100 * x.n / wmx).toFixed(1)}%"></em><b>${num(x.n)}번</b></div>` }).join('')}</div><p class="cap">밑줄 친 키워드는 매입 후보 이름에 들어 있어, 누르면 그 후보로 좁혀집니다.</p>`
      : '<p class="none">없습니다.</p>') + '</div>';
  return `<div class="sh" style="margin:0"><h2>매입 검토 후보</h2><small class="grow">행을 선택하면 추천 근거와 검토 요청이 열립니다. 이 화면은 매입하지 않습니다</small></div>` + bar + tbl + want;
}
function rankSvg(all, rank, now) {
  const pts = all.length ? all.concat([[now, rank]]) : [[now - 3600, rank], [now, rank]];
  const W = 640, H = 200, L = 36, R = 12, T = 14, B = 26, t0 = pts[0][0], t1 = Math.max(now, t0 + 60);
  const rs = pts.map(p => p[1]), lo = Math.max(1, Math.min(...rs) - 1), hi = Math.max(...rs) + 1;
  const x = t => L + (t - t0) / (t1 - t0) * (W - L - R), y = r => T + (r - lo) / (hi - lo) * (H - T - B), f = v => v.toFixed(1);
  let d = `M${f(x(pts[0][0]))} ${f(y(pts[0][1]))}`;
  for (let i = 1; i < pts.length; i++) d += ` H${f(x(pts[i][0]))} V${f(y(pts[i][1]))}`;           // a step: rank holds until it changes
  const yt = [...new Set([lo, Math.round((lo + hi) / 2), hi])], long = t1 - t0 > 36 * 3600;
  const lab = ts => new Date(ts * 1000).toLocaleString('ko-KR', long ? {month: 'numeric', day: 'numeric'} : {hour: '2-digit', minute: '2-digit', hour12: false});
  return `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="순위 변화 ${lab(t0)}부터 지금까지, 위쪽이 1위">` +
    yt.map(r => `<line class="gl" x1="${L}" x2="${W - R}" y1="${f(y(r))}" y2="${f(y(r))}"/><text x="${L - 6}" y="${f(y(r) + 4)}" text-anchor="end">${r}위</text>`).join('') +
    [0, 1, 2, 3].map(k => { const t = t0 + (t1 - t0) * k / 3; return `<text x="${f(x(t))}" y="${H - 6}" text-anchor="${k ? k === 3 ? 'end' : 'middle' : 'start'}">${lab(t)}</text>` }).join('') +
    `<path class="ln" d="${d}"/>` + all.map(p => `<circle cx="${f(x(p[0]))}" cy="${f(y(p[1]))}" r="2.5"><title>${md(p[0])} ${p[1]}위</title></circle>`).join('') +
    `<circle cx="${f(x(now))}" cy="${f(y(rank))}" r="4.5"/></svg>`;
}
function shopSales(d) {
  const f = d.funnel, mk = d.market || {}, fo = mk.forum || {}, bm = (d.benchmark && d.benchmark.shops) || [];
  const mx = f ? Math.max(1, ...d.stages.map(([k]) => +f[k] || 0)) : 1;
  const act = `<div class="panel"><div class="sh"><h2>최근 60분 활동량</h2><small>${f ? esc(f.at) + ' 기준' : ''}</small></div>` +
    (f ? `<div class="hbar">${d.stages.map(([k, l]) => `<div class="${k === 'm' ? '' : 'us'}"><span>${esc(k === 'm' ? '시장 전체 정산' : '우리 ' + l)}</span><em style="--w:${(100 * (+f[k] || 0) / mx).toFixed(1)}%"></em><b>${num(f[k])}건</b></div>`).join('')}</div>` +
      `<p class="cap">${f.stale ? '갱신 지연 · ' : ''}해당일 우리 가게 정산 ${f.today == null ? '집계 대기' : num(f.today) + '건'}</p>` +
      (f.checkout_trace ? `<p>${esc(f.trace_summary)}</p><p class="cap">등록 지갑 서명과 발행 조건 일치 ${num(f.checkout_trace.verified)}장 · 검증 실패 ${num(f.checkout_trace.invalid)}장 · 조건 불일치 ${num(f.checkout_trace.field_mismatch)}장 · 미검증 ${num(f.checkout_trace.unchecked)}장</p>` : '')
      : `<p class="none">${'FUNNEL 줄이 아직 없습니다.'}</p>`) + '</div>';
  const rk = `<div class="panel rk"><div class="sh"><h2>시장 순위</h2><small>${mk.at ? md(mk.at) + ' 관측' : ''}</small></div>` +
    (mk.rank ? (() => { const h = mk.history || [], prev = h.length > 1 ? h.at(-2)[1] : null, dl = prev != null ? prev - mk.rank : 0;
      return `<p style="margin:0 0 8px"><b style="font-size:26px">${mk.rank}위</b> <span class="meta">${mk.of}개 가게 중</span> ` +
        (dl ? `<b class="${dl > 0 ? 'pos' : 'neg'}">${dl > 0 ? '▲' : '▼'} ${Math.abs(dl)}</b> <small class="meta">직전 변경(${prev}위) 대비</small>` : '<small class="meta">직전 변경과 같음</small>') + '</p>' +
        `<div class="chart">${rankSvg(h, mk.rank, d.ts)}</div><p class="cap">순위가 바뀐 시점만 기록되므로 계단선으로 그렸습니다. 점은 변경 시점입니다.</p>` })()
      : `<p class="none">${mk.error ? '시장 순위를 읽지 못했습니다: ' + esc(mk.error) + '. 현황 서버가 5분마다 다시 읽습니다.' : '순위는 5분마다 읽습니다. 아직 관측값이 없습니다.'}</p>`) + '</div>';
  const fm = (fo.top || []).length || fo.ours != null ? `<div class="panel"><div class="sh"><h2>포럼 글</h2><small>최근 1시간, 시장 포럼 집계</small></div>` +
    (() => { const r = [['우리', fo.ours || 0, 1]].concat((fo.top || []).map(x => [x.shop, x.n])), m = Math.max(1, ...r.map(x => x[1]));
      return `<div class="hbar">${r.map(([k, n, us]) => `<div class="${us ? 'us' : ''}"><span>${esc(k)}</span><em style="--w:${(100 * n / m).toFixed(1)}%"></em><b>${num(n)}건</b></div>`).join('')}</div>` })() + '</div>' : '';
  const cmp = bm.length ? `<div class="panel"><div class="sh"><h2>경쟁 가게 비교</h2><small>벤치마크 ${esc(d.benchmark.at || '')} 기준, 시장 집계</small></div><div class="tw" style="border:0">` +
    `<table class="t"><thead><tr><th>가게</th><th class="n">순위</th><th class="n">정산</th><th class="n hm">구매 손님</th><th class="n">재구매율</th><th class="n hm">가격 차이</th><th class="n hm">품목</th><th class="n">재고</th></tr></thead><tbody>` +
    bm.map(b => `<tr${b.shop === 'Hermes Shop' ? ' style="background:var(--sel)"' : ''}><td class="nm">${esc(b.shop)}${b.shop === 'Hermes Shop' ? ' (우리)' : ''}</td><td class="n">${num(b.rank)}</td><td class="n">${num(b.settles)}</td>` +
      `<td class="n hm">${num(b.buyers)}</td><td class="n">${b.repeat_pct}%</td><td class="n hm">${b.price_gap_pct > 0 ? '+' : ''}${b.price_gap_pct}%</td><td class="n hm">${num(b.lines)}</td><td class="n">${num(b.units)}개</td></tr>`).join('') +
    '</tbody></table></div><p class="cap">가격 차이는 시장 중간가 대비, 재고는 진열 수량입니다. 정산과 구매 손님의 집계 기간은 벤치마크 정의를 따릅니다.</p></div>' : '';
  return `<div class="two">${act}${rk}</div>${cmp}${fm}`;
}
const EXP_STATE = {open: ['진행 중', 'pri'], kept: ['유지', 'ok'], reverted: ['되돌림', 'warn']};
const EXP_M = ['시장 정산', '문의', '결제서', '정산'];
const nums4 = s => (String(s || '').match(/(\d+)\/(\d+)\/(\d+)\/(\d+)/) || []).slice(1).map(Number);
function judgeLeft(e) {
  const m = /^(\d\d):(\d\d)/.exec(e.judge || '');
  if (!m) return '';
  const at = new Date(e.at.replace(' ', 'T') + ':00+09:00'), j = new Date(at);
  j.setHours(+m[1], +m[2], 0, 0);
  if (j < at) j.setDate(j.getDate() + 1);
  const min = Math.round((j - Date.now()) / 60000);
  return min > 0 ? `판정까지 ${min}분` : `판정 시각 ${e.judge} 지남`;
}
function shopExp(d) {
  const ex = (d.experiments || []).slice().reverse(), lr = d.learned || [];
  const tbl = ex.length ? `<div class="tw"><table class="t"><thead><tr><th>변경 내용</th><th>기간 · 비교 기준</th><th>전후 지표</th><th>운영 결정</th><th>효과 검증</th></tr></thead><tbody>` +
    ex.map(e => { const a = nums4(e.baseline || (e.result || '').match(/(?:기준|이전) ([\d/]+)/)?.[1]), b = nums4(e.outcome), st = EXP_STATE[e.state] || [e.state, ''], live = e.state === 'open' && !e.veto;
      return row('exp:' + e.at, `<td style="min-width:200px"><span class="nm">${esc(e.change || '-')}</span><span class="sub">${esc(e.stage || '')} 단계 · 가설: ${esc(e.diff || '-')}</span></td>` +
        `<td class="nw">${esc(e.at.slice(5))} → ${esc(e.judge || '?')}<span class="sub">${esc(e.baseline_src || (a.length ? '결과 문구의 이전 값' : '기준 기록 없음'))}</span></td>` +
        `<td class="nw" style="font-size:13px">${b.length ? EXP_M.map((m, i) => `${m} ${a.length ? a[i] + '→' : ''}<b>${b[i]}</b>`).join('<br>') : live ? '진행 중' : '-'}</td>` +
        `<td><div class="tags">${tag(st[0], st[1])}${e.veto ? tag('주인 거부: ' + (e.veto === 'stop' ? '중단' : '되돌리기'), 'fail') : ''}</div></td>` +
        `<td>${live ? esc(judgeLeft(e)) : tag('인과 미확인')}</td>`) }).join('') + '</tbody></table></div>' +
    '<p class="cap">전후 지표는 시장 정산/문의/결제서/정산 건수입니다. 기간 중 다른 원인이 섞일 수 있어, 유지·되돌림과 별개로 효과는 검증되지 않은 것으로 표시합니다.</p>'
    : '<p class="none">아직 실험이 없습니다. 에이전트가 EXP 줄을 쓰면 여기에 보입니다.</p>';
  const learned = `<div class="panel"><div class="sh"><h2>에이전트가 배운 것</h2><small>에이전트 메모의 관찰 기록</small></div>` +
    (lr.length ? `<ul class="dl">${lr.map(x => `<li><span>${tag('관찰')}</span><span class="grow">${esc(x)}</span></li>`).join('')}</ul>` +
      '<p class="cap">메모에는 관찰만 적혀 있습니다. 적용 여부와 이후 결과는 기록되지 않아 표시하지 않습니다.</p>' : '<p class="none">아직 없습니다.</p>') + '</div>';
  return tbl + learned;
}
DET.shop = id => {
  const d = D.dash;
  if (!d) return null;
  if (id.startsWith('exp:')) {
    const e = (d.experiments || []).find(x => x.at === id.slice(4));
    if (!e) return null;
    const live = e.state === 'open' && !e.veto;
    return {title: e.change || '실험', html: `<div class="dsec"><dl class="kv"><dt>단계</dt><dd>${esc(e.stage || '-')}</dd><dt>가설</dt><dd>${esc(e.diff || '-')}</dd>` +
      `<dt>바꾼 것</dt><dd>${esc(e.change || '-')}</dd><dt>기간</dt><dd>${esc(e.at)} → ${esc(e.judge || '?')}${live ? ` (${esc(judgeLeft(e))})` : ''}</dd>` +
      `<dt>비교 기준</dt><dd>${esc(e.baseline || '-')} <span class="code">${esc(e.baseline_src || '')}</span></dd><dt>결과</dt><dd>${esc(e.result || '결과 없음')}</dd>` +
      `<dt>운영 결정</dt><dd>${esc((EXP_STATE[e.state] || [e.state])[0])}${e.veto ? ', 주인 거부' : ''}</dd><dt>효과 검증</dt><dd>인과 미확인</dd></dl></div>` +
      ((e.evidence || []).length ? `<div class="dsec"><h3>원본 기록</h3>${e.evidence.map(x => `<p class="raw">${esc(x)}</p>`).join('')}</div>` : '') +
      (live ? `<div class="dsec"><h3>주인 결정</h3><div class="bar"><button type="button" class="btn" data-veto="stop" data-exp="${esc(e.at)}">중단</button>` +
        `<button type="button" class="btn" data-veto="revert" data-exp="${esc(e.at)}">되돌리기</button></div><p class="cap">한 번 누르면 확인을 묻고, 한 번 더 누르면 현황 서버에 기록하고 대화로 에이전트에 알립니다.</p></div>` : '')};
  }
  const x = recs().find(r => r.id === id);
  if (!x) return null;
  const r = x.r, [why, ...rest] = String(r.verdict || '').split(/:\s/), cond = rest.join(': ');
  const caps = r.price_caps ? Object.entries(r.price_caps) : [];
  const wants = ((d.wanted && d.wanted.items) || []).filter(w => x.name.includes(w.item));
  const sample = r.median_b != null || r.unit_cost != null || caps.length;
  return {title: x.name, html:
    `<div class="dsec"><div class="tags" style="margin-bottom:8px">${x.buy ? tag('매입 추천', 'pri') : tag('보류')}${x.low ? tag('재고 부족', 'warn') : ''}${x.noSample ? tag('시세 표본 부족', 'warn') : ''}</div>` +
      `<dl class="kv"><dt>상품 ID</dt><dd class="code">${esc(r.sku || r.item)}</dd><dt>현재 → 목표</dt><dd>${x.held ?? '-'} → ${x.target ?? '-'}개</dd><dt>추천 수량</dt><dd>${esc(x.qty[0])} <span class="code">${esc(x.qty[1])}</span></dd></dl></div>` +
    `<div class="dsec"><h3>추천 이유</h3><p>${esc(humanVars(why))}</p>${cond ? `<p><span class="meta">조건</span> ${esc(humanVars(cond))}</p>` : ''}</div>` +
    `<div class="dsec"><h3>가격 조건과 시세 표본</h3>` + (sample ? `<dl class="kv">` +
      caps.map(([g, v]) => `<dt>${esc(g)}등급 상한</dt><dd>${num(v)}</dd>`).join('') +
      (r.median_b != null ? `<dt>시장 중간가</dt><dd>${num(r.median_b)} (B등급)</dd>` : '') + (r.unit_cost != null ? `<dt>매입 원가</dt><dd>${num(r.unit_cost)}</dd>` : '') +
      (r.net_margin != null ? `<dt>개당 순이익</dt><dd>${num(r.net_margin)}</dd>` : '') + (r.market_b_settles_12h != null ? `<dt>시장 B등급 판매</dt><dd>${num(r.market_b_settles_12h)}건 (12시간)</dd>` : '') + '</dl>' : '') +
      (x.noSample ? '<p class="warnt">시세 표본 부족: 시장 중간가가 없어 원가와 비교할 수 없습니다.</p>' : '') + '</div>' +
    `<div class="dsec"><h3>관련 문의·거래</h3><dl class="kv">` +
      (r.missed_buyers_24h != null ? `<dt>찾았는데 없던 손님</dt><dd>${num(r.missed_buyers_24h)}명 (24시간)</dd>` : '') + (r.asks_24h != null ? `<dt>손님 요청</dt><dd>${num(r.asks_24h)}건 (24시간)</dd>` : '') +
      (r.market_settles_24h != null ? `<dt>시장 판매</dt><dd>${num(r.market_settles_24h)}건 (24시간)</dd>` : '') + (r.our_sold_24h != null ? `<dt>우리 판매</dt><dd>${num(r.our_sold_24h)}개 (24시간)</dd>` : '') +
      (r.our_expired_24h != null ? `<dt>우리 폐기</dt><dd>${num(r.our_expired_24h)}개 (24시간)</dd>` : '') + wants.map(w => `<dt>'${esc(w.item)}' 문의</dt><dd>${num(w.n)}번 (재고 없음, 24시간)</dd>`).join('') + '</dl></div>' +
    `<div class="dsec"><h3>기준 시각 · 산식 · 원문</h3><dl class="kv"><dt>자동 점검</dt><dd>${esc(d.checks.at || '-')}</dd></dl>` +
      (r.demand ? `<p class="raw">${esc(r.demand)}</p>` : '') + `<details class="fold"><summary>원문 보기</summary><p class="raw">${esc(r.verdict || '')}</p></details></div>` +
    requestBox(x)};
};
const rqText = x => `[매입 검토 요청] ${x.name}${x.r.name ? ` (${x.r.item})` : ''}: 보유 ${x.held ?? '-'} / 목표 ${x.target ?? '-'}` +
  `${x.qty[0] !== '-' ? `, 추천 ${x.qty[0]}` : ''}${x.r.price_caps ? `, 가격 상한 ${Object.entries(x.r.price_caps).map(([g, v]) => g + ' ' + v).join('·')}` : ''}` +
  `, 근거: ${x.ev[0]} (${x.ev[1]}), 자동 점검 ${D.dash.checks.at}. 지금 매입할지 한도 안에서 판단해 줘`;
let rqConfirm = '', rqBusy = '';
function requestBox(x) {
  const st = x.rq;
  let body = '';
  if (rqBusy === x.id) body = '<p class="st">요청 중… 에이전트가 메시지를 받는 중입니다.</p>';
  else if (st && st.st !== 'fail') body = `<p class="st">${tag('검토 요청됨', 'pri')} ${md(st.at)}</p>` +
    (st.reply ? `<p><span class="meta">호가의 답</span></p><p class="msg">${esc(st.reply)}</p>` : '<p class="cap">메시지는 대화에 남았지만 에이전트가 바빠 아직 답하지 않았습니다. 대화 화면에서 확인하세요.</p>') +
    `<a class="btn" href="/">대화 화면 열기</a>`;
  else if (rqConfirm === x.id || (st && st.st === 'fail')) body = (st && st.st === 'fail' ? `<p class="st err">요청 실패: ${esc(st.err)}</p>` : '') +
    `<p class="cap">아래 내용이 대화로 호가에게 갑니다. 실제 매입은 호가가 운영 한도 안에서 판단합니다.</p><p class="msg">${esc(rqText(x))}</p>` +
    `<div class="bar"><button type="button" class="btn pri" data-rq="${esc(x.id)}">${st && st.st === 'fail' ? '다시 보내기' : '보내기'}</button><button type="button" class="btn" data-rqcancel>취소</button></div>`;
  else body = `<button type="button" class="btn pri wide" data-rqask="${esc(x.id)}">호가에게 매입 검토 요청</button><p class="cap">매입하지 않습니다. 보낼 내용을 먼저 보여 드립니다.</p>`;
  return `<div class="dsec"><h3>매입 검토 요청</h3><div class="rq">${body}</div></div>`;
}
async function sendRq(id) {
  const x = recs().find(r => r.id === id);
  if (!x || rqBusy) return;
  rqBusy = id; rqConfirm = ''; render();
  const msg = rqText(x), check = D.dash.checks.at;
  try {
    const a = await miniapp.chat(msg, me);
    if (a && a.error) throw new Error(a.error);
    RQ[id] = {st: 'sent', at: Date.now() / 1000, check, reply: a && a.reply || ''};
    toast('검토 요청을 보냈습니다');
  } catch (e) { RQ[id] = {st: 'fail', at: Date.now() / 1000, check, err: e.message || String(e)} }
  rqBusy = ''; saveRQ(); render();
}
async function veto(b) {
  if (b.dataset.armed !== '1') { b.dataset.armed = '1'; b.textContent = '한 번 더 눌러 확정'; return }
  b.disabled = true;
  try {
    await deskCall('veto', {exp: b.dataset.exp, action: b.dataset.veto});
    miniapp.chat(`[주인 거부] EXP ${b.dataset.exp} ${b.dataset.veto === 'stop' ? '중단' : '되돌리기'}`, me).catch(() => {});
    toast('기록했습니다');
  } catch (e) { b.textContent = '실패: ' + (e.message || e); return }
  await get('dash', 'dash'); render();
}

// ---- 고객 -----------------------------------------------------------------------------------------------------------------
const TIER = {regular: '단골', returning: '재방문', new: '신규', at_risk: '이탈 위험', lost: '이탈', shop: '가게'};
const affn = a => a == null || isNaN(a) ? '-' : (a > 0 ? '+' : a < 0 ? '−' : '') + Math.abs(+a).toFixed(2);
const CF = {all: ['전체', () => true], paid: ['결제서 받은 고객', r => r.checkouts > 0], open: ['미해결', r => r.open_issue], repeat: ['같은 답 반복', r => r.repeats > 0],
  risk: ['이탈 위험', r => r.tier === 'at_risk' || r.tier === 'lost'], nopay: ['결제서 없이 대화', r => !r.checkouts && r.msgs > 1], back: ['다시 온 손님', r => r.convs > 1]};
const CS = [['recent', '최근 활동순'], ['aff', '호감 낮은순'], ['convs', '대화 많은 순'], ['msgs', '메시지 많은 순']];
R.customers = el => {
  const s = S.customers, c = D.customers;
  const head = header('고객', c ? `라운드 전체 기록 · ${c.summary.profiles_at ? `호감·등급은 서버 계산 ${esc(c.summary.profiles_at)} 기준` : ''}` : '');
  if (!c) { el.innerHTML = head + wait('customers', 6); return }
  const sm = c.summary, L = c.list, q = s.q.trim().toLowerCase(), cnt = k => L.filter(CF[k][1]).length;
  const kb = (f, label, v, sub) => `<button type="button" class="kpi" data-set="f" data-val="${s.f === f ? 'all' : f}" aria-pressed="${s.f === f}"><small>${label}</small><b>${v}</b><span>${sub}</span></button>`;
  let rows = L.filter((CF[s.f] || CF.all)[1]).filter(r => !q || (r.who + ' ' + (r.last_text || '')).toLowerCase().includes(q));
  rows.sort(s.s === 'aff' ? (a, b) => (a.affinity ?? 9) - (b.affinity ?? 9) || b.last - a.last : s.s === 'convs' ? (a, b) => b.convs - a.convs || b.last - a.last
    : s.s === 'msgs' ? (a, b) => b.msgs - a.msgs || b.last - a.last : (a, b) => b.last - a.last);
  const n = Math.max(25, +s.n || 25), shown = rows.slice(0, n);
  el.innerHTML = head +
    `<div class="kpis">${kb('all', '전체 고객', num(sm.customers) + '명', `오늘 ${num(sm.today)}명`)}` +
    kb('paid', '결제서 받은 고객', num(sm.bought) + '명', `전체의 ${pct(sm.bought, sm.customers, 0)}`) +
    kb('repeat', '같은 답 반복', num(cnt('repeat')) + '명', '같은 답장을 연달아 받은 고객') +
    kb('open', '미해결 문제', num(cnt('open')) + '명', `서버 집계 ${num(sm.open_issues)}건`) + '</div>' +
    (sm.affinity_avg != null ? `<p class="cap" style="margin:0">평균 호감 ${affn(sm.affinity_avg)} (−1 ~ +1, 서버 계산). 다시 온 손님은 대화 2번 이상.</p>` : '') +
    `<div class="bar">${search(s.q, '고객 이름이나 요청 검색')}${chips('f', Object.entries(CF).map(([k, [l]]) => [k, l, k === 'all' ? null : cnt(k)]), s.f)}${select('s', CS, s.s, '정렬')}` +
    `${countLine(rows.length, L.length, '명', s.f !== 'all' || q)}</div>` +
    (L.length < sm.customers ? `<p class="cap" style="margin:0">목록과 필터 수는 최근 활동한 ${num(L.length)}명 기준입니다. 위 요약은 전체 ${num(sm.customers)}명 기준입니다.</p>` : '') +
    `<div class="tw"><table class="t"><thead><tr><th>고객</th><th>최근 요청</th><th class="hm">결제 상태</th><th>확인할 문제</th><th class="n">최근 활동</th></tr></thead><tbody>` +
    (shown.length ? shown.map(r => row(r.who, `<td class="nw"><span class="nm">${esc(pname(r.who))}</span> <span class="code">#${esc(pid(r.who))}</span>` +
      `<span class="sub">${r.tier ? esc(TIER[r.tier] || r.tier) + ' · ' : ''}호감 ${affn(r.affinity)} · 대화 ${r.convs}번</span></td>` +
      `<td style="min-width:240px"><span style="display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden">${esc(r.last_text || '')}</span></td>` +
      `<td class="hm nw">${r.checkouts ? `결제서 ${r.checkouts}장` : '<span class="meta">결제서 없음</span>'}</td>` +
      `<td><div class="tags">${r.open_issue ? tag('미해결', 'fail') : ''}${r.repeats ? tag(`같은 답 ${r.repeats}번`, 'warn') : ''}${r.tier === 'at_risk' || r.tier === 'lost' ? tag(TIER[r.tier], 'warn') : ''}</div></td>` +
      `<td class="n">${rel(r.last)}</td>`)).join('') : `<tr><td colspan="5"><p class="none">조건에 맞는 고객이 없습니다. <button type="button" class="link" data-reset>필터 초기화</button></p></td></tr>`) +
    '</tbody></table></div>' + (rows.length > n ? `<div class="more"><button type="button" class="btn" data-set="n" data-val="${n + 25}">${Math.min(25, rows.length - n)}명 더 보기 (${num(rows.length - n)}명 남음)</button></div>` : '');
};
const CLAIM = {open: ['미확인', ''], unconfirmed: ['미확인', ''], unverified: ['미확인', ''], pending: ['미확인', ''], new: ['미확인', ''], confirmed: ['확인', 'pri'], acknowledged: ['확인', 'pri'],
  ack: ['확인', 'pri'], resolved: ['해결', 'ok'], done: ['해결', 'ok'], closed: ['해결', 'ok'], expired: ['만료', 'warn']};
const untilOk = u => { if (u == null || u === '') return true; const t = typeof u === 'number' ? u * (u < 1e12 ? 1000 : 1) : Date.parse(String(u).replace(' ', 'T')); return isNaN(t) || t > Date.now() };
const CUST = {}, ISSUE = {complaint: '불만', question: '문의', refund: '환불'};
const issueText = o => typeof o === 'string' ? esc(o) : `${o.kind ? `<b>${esc(ISSUE[o.kind] || o.kind)}</b> · ` : ''}${esc(o.text || JSON.stringify(o))}${o.since ? ` <span class="meta">(${esc(o.since)}부터)</span>` : ''}`;
DET.customers = who => {
  const c = D.customers, r = c && c.list.find(x => x.who === who) || {who};
  if (!CUST[who]) { CUST[who] = 'loading'; deskCall('customers?who=' + encodeURIComponent(who)).then(x => CUST[who] = x, e => CUST[who] = {error: e.message || String(e)}).then(renderDetail) }
  const cd = CUST[who];
  const head = `<div class="dsec"><dl class="kv"><dt>대화</dt><dd>${r.convs ?? '-'}번, ${r.days ?? '-'}일에 걸쳐</dd><dt>메시지</dt><dd>${r.msgs ?? '-'}개</dd>` +
    `<dt>결제서</dt><dd>${r.checkouts ? r.checkouts + '장' : '없음'}</dd><dt>처음 · 최근</dt><dd>${r.first ? md(r.first) : '-'} · ${r.last ? md(r.last) : '-'}</dd></dl>` +
    `<p class="cap">결제서는 발급한 수입니다. 실제 결제(정산)는 시장 원장 기준이라 손익 화면에서 확인합니다.</p></div>`;
  if (cd === 'loading') return {title: pname(who), html: head + skelN(5)};
  if (cd.error) return {title: pname(who), html: head + `<p class="err">대화를 읽지 못했습니다: ${esc(cd.error)}</p>`};
  const mood = cd.mood && cd.mood.word && untilOk(cd.mood.until) ? cd.mood : null, claims = cd.claims || [], ms = cd.messages || [];
  const issues = (cd.open_issue ? `<p>${tag('미해결', 'fail')} ${issueText(cd.open_issue)}</p>` : '') +
    (r.repeats ? `<p>${tag(`같은 답 ${r.repeats}번`, 'warn')} 연달아 같은 답장을 보냈습니다. 아래 대화에서 점선으로 표시됩니다.</p>` : '');
  let task = '', k = 0, prev = '';
  const conv = ms.map(m => { const sep = m.task !== task ? `<p class="sep">대화 ${++k} · ${md(m.ts)}</p>` : '', same = m.task === task && m.reply && m.reply === prev;
    task = m.task; prev = m.reply;
    return sep + `<div class="bub in">${esc(m.text)}</div>` + (m.reply ? `<div class="bub out${same ? ' same' : ''}">${esc(m.reply)}<small>${hhmm(m.ts)}${m.checkouts ? ` · 결제서 ${m.checkouts}장` : ''}${same ? ' · 바로 앞과 같은 답' : ''}</small></div>` : '') }).join('');
  return {title: pname(who), html: head +
    (issues ? `<div class="dsec"><h3>확인할 문제</h3>${issues}</div>` : '') +
    (cd.affinity != null || cd.tier || cd.card || claims.length || mood ? `<div class="dsec"><h3>손님 기억 (서버 계산, 읽기 전용)</h3><dl class="kv">` +
      `<dt>등급</dt><dd>${esc(TIER[cd.tier] || cd.tier || '-')}</dd><dt>호감</dt><dd>${affn(cd.affinity)} <span class="meta">(−1 ~ +1)</span></dd>` + (mood ? `<dt>기분</dt><dd>${esc(mood.word)}</dd>` : '') + '</dl>' +
      (cd.card ? `<p class="raw" style="font-family:var(--font);font-size:13.5px">${esc(cd.card)}</p>` : '') +
      (claims.length ? `<ul class="dl">${claims.slice().reverse().map(x => { const [l, kk] = x.until && !untilOk(x.until) && !/resolved|done|closed/.test(x.status) ? CLAIM.expired : CLAIM[String(x.status || 'open').toLowerCase()] || [String(x.status), ''];
        return `<li><span>${tag(l, kk)}</span><span class="grow">${esc(x.text || '')}</span></li>` }).join('')}</ul>` : '') + '</div>' : '') +
    `<div class="dsec"><h3>대화 전체 (${ms.length}개 메시지)</h3><div class="conv">${conv || '<p class="none">기록이 없습니다.</p>'}</div></div>`};
};

// ---- 에이전트 -------------------------------------------------------------------------------------------------------------
R.agent = el => {
  const s = S.agent, h = D.harness;
  const head = header('에이전트', '') + tabs([['run', '실행 현황'], ['checks', '점검 결과'], ['changes', '변경 기록'], ['activity', '전체 활동']], s.tab);
  if (!h) { el.innerHTML = head + wait('harness', 6); return }
  el.innerHTML = head + ({run: agentRun, checks: agentChecks, changes: agentChanges, activity: agentActivity}[s.tab] || agentRun)(h);
};
const STATE = {ok: ['정상', 'ok'], warn: ['주의', 'warn'], fail: ['문제', 'fail']};
function agentRun(h) {
  const d = D.dash || {}, loop = h.health.find(r => r.key === 'loop') || {}, last = h.steps[0], probs = (d.checks && d.checks.problems) || [];
  const wake = loop.wake || d.wake, cols = Array.from({length: 60}, () => []), c = S.agent.c;
  for (const [ts, a] of h.pulse || []) { const i = 59 - Math.floor((h.ts - ts) / 60); if (i >= 0 && i < 60) cols[i].push(act(a)[1]) }
  const used = [...new Set(cols.flat())], total = cols.flat().length;
  const status = `<div class="status"><div><small>지금 상태</small><b>${esc(loop.value || '-')} ${tag((STATE[loop.state] || [loop.state])[0], (STATE[loop.state] || [])[1])}</b><span>${esc(loop.detail || '')}</span></div>` +
    `<div><small>마지막 실행</small><b>${last ? esc(act(last.action)[0]) : '-'}</b><span>${last ? `${rel(last.ts)} · ${esc(last.thought)}` : '기록 없음'}</span></div>` +
    `<div><small>다음 실행</small><b>${wake ? hhmm(wake) : '예정 없음'}</b><span>${wake ? '에이전트가 정한 깨어날 시각' : '대기 이유가 기록되지 않았습니다'}</span></div>` +
    `<div><small>점검할 문제</small><b class="${probs.length ? 'warnt' : ''}">${probs.length}건</b><span>${probs.length ? `<button type="button" class="link" data-set="tab" data-val="checks" data-push="1">점검 결과 보기</button>` : '자동 점검에서 찾은 문제 없음'}</span></div></div>`;
  const beat = `<div class="panel"><div class="sh"><h2>최근 60분 활동</h2><small class="grow">1분에 한 칸, 칸 안 블록 하나가 에이전트의 행동 하나 (최대 8개 표시)</small><small>${hhmm(h.ts)} 기준</small></div>` +
    (total ? `<div class="beat" role="img" aria-label="지난 60분 동안 행동 ${total}개">` + cols.map((cc, i) => `<span class="${cc.length ? '' : 'empty'}" title="${59 - i ? (59 - i) + '분 전' : '지금'}: ${cc.length ? [...new Set(cc)].map(k => CAT[k] + ' ' + cc.filter(x => x === k).length).join(', ') : '행동 없음'}">` +
      cc.slice(0, 8).map(k => `<i class="k-${k}${c && c !== k ? ' dim' : ''}"></i>`).join('') + '</span>').join('') + '</div>' +
      `<div class="bax"><span>60분 전</span><span>30분 전</span><span>지금</span></div><div class="bar" style="margin-top:10px">` +
      used.map(k => `<button type="button" class="chip" data-set="c" data-val="${c === k ? '' : k}" aria-pressed="${c === k}"><span class="dot k-${k}" style="margin-right:6px"></span>${CAT[k]} ${cols.flat().filter(x => x === k).length}</button>`).join('') + '</div>'
      : `<p class="none">지난 60분 동안 기록된 행동이 없습니다.${wake ? ` ${hhmm(wake)}에 다시 깨어납니다.` : ''}</p>`) + '</div>';
  const steps = `<div class="panel"><div class="sh"><h2>최근 행동</h2><small>같은 행동이 이어지면 묶었습니다</small></div><ul class="steps">` +
    (() => { const g = []; for (const x of h.steps) { const l = g.at(-1); if (l && l[0].action === x.action) l.push(x); else g.push([x]) }
      return g.slice(0, 10).map(gg => { const x = gg[0], [lb, k] = act(x.action);
        return `<li><time>${hhmm(x.ts)}</time><span class="dot k-${k}"></span><span><b>${esc(lb)}${gg.length > 1 ? ` ×${gg.length}` : ''}</b> <span class="code">${esc(x.action)}</span><span class="why">${esc(x.thought)}${x.why ? ' · 이유: ' + esc(x.why) : ''}</span></span></li>` }).join('') })() + '</ul></div>';
  const sys = `<div class="panel"><div class="sh"><h2>시스템 상태</h2></div><ul class="dl">` + h.health.filter(r => r.key !== 'loop').map(r =>
    `<li><span class="grow"><b>${esc(r.name)}</b> ${tag((STATE[r.state] || [r.state])[0], (STATE[r.state] || [])[1])}<span class="sub" style="display:block;color:var(--mute);font-size:12.5px">${esc(r.detail)}</span></span><span class="n">${esc(r.value)}</span></li>`).join('') + '</ul></div>';
  const t = d.tokens || {}, tr = t.cap ? t.today / t.cap : 0;
  const tok = `<div class="panel"><div class="sh"><h2>모델 토큰</h2><small>오늘 (현지 자정부터)</small></div>` +
    `<div class="lims"><div>사용<b>${num(t.today)}</b></div><div class="meter${tr >= .8 ? ' hot' : ''}"><i style="--w:${Math.min(100, 100 * tr).toFixed(1)}%"></i></div>` +
    `<div>상한<b>${num(t.cap)}</b></div><div>남음<b>${num(Math.max(0, (t.cap || 0) - (t.today || 0)))}</b></div>` +
    `<div>정산 1건당<b>${t.per_settle ? num(t.per_settle) : '-'}</b></div></div><p class="cap">${t.per_settle ? `오늘 정산 ${num(t.settles_today)}건으로 나눈 값` : '오늘 정산이 없어 정산 1건당 토큰은 계산하지 않습니다'}. 토큰은 크레딧이 아닙니다.</p></div>`;
  const agl = d.agent_limits, lim = d.limits || {};
  const lims = `<div class="panel"><div class="sh"><h2>운영 한도</h2><small>에이전트가 정한 값 / 주인 상한, 크레딧</small></div>` +
    (agl ? `<div class="lims">${PCT.map(([k, lb]) => { const v = agl[k] || 0, cap = +lim[k] || 0;
      return `<div>${lb}<b>${num(v)} / ${num(cap)}</b><div class="meter"><i style="--w:${cap ? Math.min(100, 100 * v / cap).toFixed(1) : 0}%"></i></div></div>` }).join('')}</div>` +
      `<details class="fold"><summary>한도 계산 근거</summary><p class="raw">${esc(agl.reason || '이유 없음')}</p><p class="cap">${esc(agl.set_at || '')} 설정${(agl.over_ceiling || []).length ? ' · 상한을 넘게 적어 상한으로 잘림' : ''}. 주인 상한은 대화 화면의 '나'에서 바꿉니다.</p></details>`
      : '<p class="none">에이전트가 아직 한도를 정하지 않았습니다.</p>') + '</div>';
  const top = h.tools.slice().sort((a, b) => (b.last || 0) - (a.last || 0)).slice(0, 6);
  const tools = `<div class="panel"><div class="sh"><h2>도구 사용</h2><small class="grow">최근 실행순, 누적</small><a href="#tools">전체 도구</a></div><ul class="dl">` +
    top.map(x => `<li><span class="dot k-${act(x.name)[1]}" style="margin-top:7px"></span><span class="grow">${esc(act(x.name)[0])} <span class="code">${esc(x.name)}</span></span><span class="n">${num(x.uses)}회${x.fails ? ` · <span class="neg">실패 ${num(x.fails)}</span>` : ''} · ${rel(x.last)}</span></li>`).join('') + '</ul></div>';
  return status + `<div class="cols side340"><div class="stackc">${beat}${steps}</div><div class="stackc">${sys}${tok}${lims}${tools}</div></div>`;
}
// a harness problem line: "[S2 a2a_handler] A-12 title (+8: B-10, ...) :: A-12 title: rule. 예: ... // B-10 ..."
function problems() {
  const d = D.dash || {}, ck = d.checks || {}, out = [];
  (ck.problems || []).forEach((p, i) => {
    const m = /^\[(S\d+)\s+([\w_]+)\]\s*(.*?)\s*::\s*([\s\S]*)$/.exec(p);
    const head = m ? m[3].replace(/\s*\(\+\d+:[^)]*\)\s*$/, '') : p.split(/[:\[(]/)[0].slice(0, 90);
    const tool = m ? m[2] : (Object.keys(ACT).find(k => p.includes(k)) || '');
    const parts = (m ? m[4] : p).split(/\s+\/\/\s+/).map(x => { const [rule, ex] = x.split(/\s예:\s/); const t = (rule.match(/^([A-Z]-\d+\s[^:]+):\s?/) || []);
      return {title: t[1] || '', rule: t[1] ? rule.slice(t[0].length) : rule, ex: ex ? ex.split(/\s\|\s/) : []} });
    out.push({id: 'p' + i, kind: /재생 실패|REPLAY/i.test(head) ? 'test' : 'ops', head, tool, n: parts.filter(x => x.title).length || 1, parts, raw: p, at: ck.at});
  });
  for (const t of (D.tools && D.tools.tools) || []) {                                             // the newest version of a tool failed its test
    const v = lastTest(t);
    if (v && !v.passed) out.push({id: 'tv:' + t.name, kind: 'test', head: `${t.name} v${v.version} 테스트 실패`, tool: t.name, n: 1, parts: [{title: '', rule: v.error || '오류 메시지 없음', ex: []}], raw: v.error || '', at: md(v.ts)});
  }
  return out;
}
function agentChecks() {
  const s = S.agent, d = D.dash || {}, ck = d.checks || {}, rp = ck.replies || {}, all = problems(), q = s.q.trim().toLowerCase();
  const rows = all.filter(x => s.f === 'all' || x.kind === s.f).filter(x => !q || (x.raw + x.tool).toLowerCase().includes(q));
  const stat = [['dup_checkout_24h', '같은 상품 결제서 중복'], ['reprice_up_24h', '결제서 가격을 올려 다시 발급'], ['no_alt_24h', '재고 없음만 답하고 대안 없음'], ['checkout_for_gone_unit', '팔린 단위로 결제서 발급']].filter(([k]) => rp[k] != null);
  return `<div class="bar">${search(s.q, '점검 결과 검색')}${chips('f', [['all', '전체', all.length], ['ops', '실제 운영', all.filter(x => x.kind === 'ops').length], ['test', '테스트', all.filter(x => x.kind === 'test').length]], s.f)}${countLine(rows.length, all.length, '건', s.f !== 'all' || q)}</div>` +
    `<div class="tw"><table class="t"><thead><tr><th>요약</th><th>관련 도구</th><th>구분</th><th class="hm">최근 확인</th><th>상태</th></tr></thead><tbody>` +
    (rows.length ? rows.map(x => row(x.id, `<td style="min-width:260px"><span class="nm">${esc(x.head)}</span>${x.n > 1 ? `<span class="sub">문제 ${x.n}개 묶음</span>` : ''}</td>` +
      `<td class="nw">${x.tool ? `${esc(act(x.tool)[0])}<code class="sub">${esc(x.tool)}</code>` : '-'}</td><td>${x.kind === 'test' ? tag('테스트') : tag('실제 운영', 'pri')}</td>` +
      `<td class="hm nw">${esc(x.at || '-')}</td><td>${tag('확인 필요', 'warn')}</td>`)).join('')
      : `<tr><td colspan="5"><p class="none">${all.length ? '조건에 맞는 결과가 없습니다. <button type="button" class="link" data-reset>필터 초기화</button>' : '자동 점검에서 찾은 문제가 없습니다.'}</p></td></tr>`) + '</tbody></table></div>' +
    `<p class="cap">실제 운영은 손님 대화와 거래에서 찾은 문제, 테스트는 손님 문장 재생과 도구 버전 테스트에서 실패한 것입니다. 상태는 마지막 자동 점검(${esc(ck.at || '-')})에 남아 있는지로 판단합니다.</p>` +
    (stat.length || rp.inquiries != null ? `<div class="panel"><div class="sh"><h2>응대 지표</h2><small>자동 점검 ${esc(ck.at || '')} 기준</small></div><ul class="dl">` +
      (rp.inquiries != null ? `<li><span class="grow">최근 2시간 문의 중 결제서 없는 답</span><span class="n">${num(rp.no_checkout)} / ${num(rp.inquiries)}건</span></li>` : '') +
      stat.map(([k, l]) => `<li><span class="grow">${l}</span><span class="n">${num(rp[k])}건${/_24h$/.test(k) ? ' (24시간)' : ''}</span></li>`).join('') + '</ul></div>' : '');
}
function changeGroups() {
  const g = new Map();
  for (const c of (D.harness && D.harness.changes) || []) {
    const key = c.kind + ':' + String(c.title || '').replace(/\s+v\d+$/, '');
    if (!g.has(key)) g.set(key, {id: key, kind: c.kind, target: key.slice(c.kind.length + 1), items: []});
    g.get(key).items.push(c);
  }
  return [...g.values()];
}
const KINDS = {all: '전체', tool: '도구', memory: '메모리', skill: '스킬', goal: '지시'};
function agentChanges() {
  const s = S.agent, all = changeGroups(), rows = all.filter(x => s.f === 'all' || x.kind === s.f);
  const have = new Set(all.map(x => x.kind));
  return `<div class="bar">${chips('f', Object.entries(KINDS).filter(([k]) => k === 'all' || have.has(k)).map(([k, l]) => [k, l]), s.f)}${countLine(rows.length, all.length, '개 대상', s.f !== 'all')}</div>` +
    (rows.length ? `<div class="tw"><table class="t"><thead><tr><th>대상</th><th>종류</th><th class="n">변경</th><th>최근 변경</th><th class="hm">최근 내용</th></tr></thead><tbody>` +
      rows.map(x => { const c = x.items[0], n = (c.added || []).length + (c.removed || []).length;
        return row('chg:' + x.id, `<td><span class="nm">${esc(x.target)}</span>${/v\d+$/.test(c.title) ? `<span class="sub">현재 ${esc(c.title.match(/v\d+$/)[0])}</span>` : ''}</td><td>${esc(KINDS[x.kind] || x.kind)}</td>` +
          `<td class="n">${x.items.length}번</td><td class="nw">${rel(c.ts)}<span class="sub">${md(c.ts)}</span></td>` +
          `<td class="hm">${(c.added || [])[0] ? esc(c.added[0]) : ''}<span class="sub">${n}줄 바뀜</span></td>`) }).join('') + '</tbody></table></div>'
      : '<p class="none">아직 없습니다. 메모리와 스킬은 현황 서버가 켜진 뒤의 변경부터 쌓입니다.</p>');
}
const EV = {customer: '손님 문의', say: '먼저 알림', card: '에이전트 보고', review: '시장 리뷰', tool: '도구 변경', exp: '실험', owner: '주인'};
const evKind = e => e.kind === 'card' && /^REVIEW\b/.test(e.title) ? 'review' : e.kind;
const TSPAN = [['1h', '1시간', 3600], ['6h', '6시간', 21600], ['24h', '24시간', 86400], ['all', '전체', Infinity]];
let actShown = 0, actPending = null;
function actGroups(evs) {
  const g = [];
  for (const e of evs) {
    const l = g.at(-1), k = evKind(e), key = k === 'customer' ? e.title : k === 'tool' ? (e.title.match(/: (\S+) v/) || [])[1] : null;
    if (l && key && l.key === key && l.kind === k && l.items.at(-1).ts - e.ts < 1800) l.items.push(e); else g.push({id: 'ev:' + e.ts + ':' + g.length, key, kind: k, items: [e]});
  }
  return g;
}
function agentActivity() {
  const s = S.agent, a = D.activity;
  if (!a) return wait('activity', 6);
  const now = Date.now() / 1000, span = (TSPAN.find(x => x[0] === s.t) || TSPAN[3])[2], q = s.q.trim().toLowerCase();
  if (!actShown) actShown = a.events.length ? a.events[0].ts : 0;
  const evs = a.events.filter(e => e.ts <= actShown || !actShown);
  const fresh = a.events.filter(e => e.ts > actShown).length;
  const have = new Set(evs.map(evKind));
  const rows = evs.filter(e => (s.f === 'all' || evKind(e) === s.f) && now - e.ts <= span && (!q || (e.title + ' ' + e.text + ' ' + (e.more || '')).toLowerCase().includes(q)));
  const groups = actGroups(rows);
  actGroupsCache = groups;
  return (fresh ? `<div class="newbar"><button type="button" class="btn pri" data-fresh>새 활동 ${fresh}건 보기</button></div>` : '') +
    `<div class="bar">${search(s.q, '활동 검색')}${chips('f', [['all', '전체']].concat(Object.entries(EV).filter(([k]) => have.has(k))), s.f)}</div>` +
    `<div class="bar">${seg('t', TSPAN.map(x => [x[0], x[1]]), s.t, '시간 범위')}${countLine(rows.length, evs.length, '건', s.f !== 'all' || q || s.t !== 'all')}</div>` +
    (groups.length ? `<div class="tw"><table class="t"><thead><tr><th class="n" style="text-align:left">시각</th><th>유형</th><th>대상</th><th class="hm">결과</th></tr></thead><tbody>` +
      groups.slice(0, 120).map(g => { const e = g.items[0], k = g.kind, n = g.items.length;
        let who = e.title, res = String(e.text || '').split('\n')[0];
        if (k === 'customer') who = pname(e.title.replace(/의 문의$/, ''));
        else if (k === 'review') { const [first, ...rest] = String(e.text).split(/(?<=[.\n])/); who = first.trim().slice(0, 60) || '시장 리뷰'; res = rest.join('').trim().split('\n')[0] }
        else if (k === 'tool') who = e.title.replace(/^도구 (제작|개선): /, '');
        else if (k === 'say') who = '주인에게';
        const st = k === 'tool' ? (/실패/.test(e.text) ? tag('실패', 'fail') : tag('통과', 'ok')) : '';
        return row(g.id, `<td class="nw n" style="text-align:left">${hhmm(e.ts)}<span class="sub">${new Date(e.ts * 1000).toLocaleDateString('ko-KR', {month: 'numeric', day: 'numeric'})}</span></td>` +
          `<td class="nw">${esc(EV[k] || k)}${n > 1 ? ` <span class="meta">${n}건</span>` : ''}</td><td style="min-width:180px"><span class="nm">${esc(who)}</span></td>` +
          `<td class="hm"><div class="tags">${st}<span style="display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden">${esc(res)}</span></div></td>`) }).join('') + '</tbody></table></div>'
      : `<p class="none">조건에 맞는 활동이 없습니다. <button type="button" class="link" data-reset>필터 초기화</button></p>`) +
    '<p class="cap">현황 서버가 보관한 이틀치 기록입니다. 이어진 같은 손님의 문의, 같은 도구의 연속 버전은 한 줄로 묶었습니다.</p>';
}
let actGroupsCache = [];
DET.agent = id => {
  if (id.startsWith('p') || id.startsWith('tv:')) {
    const x = problems().find(p => p.id === id);
    if (!x) return null;
    return {title: x.head, html: `<div class="dsec"><dl class="kv"><dt>관련 도구</dt><dd>${esc(x.tool || '-')}</dd><dt>구분</dt><dd>${x.kind === 'test' ? '테스트' : '실제 운영'}</dd><dt>최근 확인</dt><dd>${esc(x.at || '-')}</dd></dl></div>` +
      x.parts.map(p => `<div class="dsec">${p.title ? `<h3>${esc(p.title)}${/재생 실패/.test(p.title) ? ' · 테스트(재생)' : ''}</h3>` : ''}<dl class="kv"><dt>${x.id.startsWith('tv:') ? '실제 결과' : '점검 내용'}</dt><dd>${esc(p.rule)}</dd></dl>` +
        (p.ex.length ? `<p style="margin-top:8px"><span class="meta">관련 대화·실행</span></p><ul class="dl">${p.ex.map(e => `<li><span class="grow">${esc(e)}</span></li>`).join('')}</ul>` : '') + '</div>').join('') +
      (/REPLAY|scenario|test\.py/.test(x.raw) ? '<div class="dsec"><h3>재현 조건</h3><p>도구를 다시 만들 때 하네스가 저장된 손님 문장(REPLAY)을 새 코드로 다시 돌립니다.</p></div>' : '') +
      `<div class="dsec"><details class="fold"><summary>원문 로그</summary><p class="raw">${esc(x.raw)}</p></details></div>`};
  }
  if (id.startsWith('chg:')) {
    const g = changeGroups().find(x => 'chg:' + x.id === id);
    if (!g) return null;
    return {title: g.target, html: `<div class="dsec"><dl class="kv"><dt>종류</dt><dd>${esc(KINDS[g.kind] || g.kind)}</dd><dt>변경</dt><dd>${g.items.length}번</dd></dl></div>` +
      `<div class="dsec"><h3>개별 기록</h3><ul class="dl">${g.items.map(c => `<li><time>${md(c.ts)}</time><span class="grow"><b>${esc(c.title)}</b>` +
        `<ul class="diff">${(c.added || []).map(l => `<li class="add">${esc(l)}</li>`).join('')}${(c.removed || []).map(l => `<li class="del">${esc(l)}</li>`).join('')}</ul></span></li>`).join('')}</ul></div>`};
  }
  if (id.startsWith('ev:')) {
    const g = actGroupsCache.find(x => x.id === id);
    if (!g) return null;
    const w = g.kind === 'customer' ? g.items[0].title.replace(/의 문의$/, '') : '';
    return {title: `${EV[g.kind] || g.kind}${g.items.length > 1 ? ` ${g.items.length}건` : ''}`, html:
      (w ? `<div class="dsec"><a class="btn" href="#customers?sel=${encodeURIComponent(w)}">고객 화면에서 ${esc(pname(w))} 보기</a></div>` : '') +
      g.items.map(e => `<div class="dsec"><h3>${md(e.ts)} · ${esc(e.title)}</h3><p style="white-space:pre-wrap">${esc(e.text)}</p>${e.more ? `<details class="fold"><summary>원문 보기</summary><p class="raw">${esc(e.more)}</p></details>` : ''}</div>`).join('')};
  }
  return null;
};

// ---- 도구 -----------------------------------------------------------------------------------------------------------------
const TOOL_DESC = {market_call: '시장 순위, 주문, 도매, 포럼을 읽기만 합니다', recall: '가게 파일과 손님 기록을 찾아 읽습니다',
  memory: '에이전트 메모(notes.md)의 섹션을 고칩니다', card_writer: '진열 카드를 다시 쓰고 포럼에 5분 간격으로 올립니다',
  review_slice: '벤치마크 격차, 응대기 소스, 사건 기록을 잘라 봅니다', stock_and_price: '시세 중간값으로 가격을 갱신하고 타임세일을 적용합니다',
  status: '실행 시작 때 퍼널, 정산, 잔고, 재고, 한도를 한 번에 확인합니다', a2a_handler: '손님 문의에 답하고 결제서를 발급합니다',
  pay_guard: '한도와 시세를 확인한 뒤 도매 매입을 결제합니다', settle_trace: '발급한 결제서 전후의 판매, 폐기 기록을 찾습니다',
  wholesale_card: '시장 기관(정산, 주문, 도매, 포럼)의 카드를 읽습니다', handler_recovery_scan: '응대기 복구용 파일 후보를 찾습니다 (읽기 전용)'};
const ACCESS = {read: ['읽기 전용', ''], write: ['파일 쓰기', 'pri'], pay: ['송금 가능', 'warn']};
const TF = {all: ['전체', () => true], check: ['점검 필요', t => t.state !== 'ok'], err: ['최근 오류 있음', t => t.errors.length > 0], fresh: ['최근 1시간 실행', t => t.last && Date.now() / 1000 - t.last < 3600]};
const TS = [['recent', '최근 실행순'], ['uses', '호출 많은 순'], ['errors', '오류 많은 순'], ['name', '이름순']];
const lastTest = t => (t.versions || []).reduce((a, v) => !a || v.ts > a.ts ? v : a, null);
R.tools = el => {
  const s = S.tools, td = D.tools;
  const head = header('도구', td ? `에이전트가 만든 도구 ${td.tools.length}개` : '');
  if (!td) { el.innerHTML = head + wait('tools', 6); return }
  const all = td.tools, q = s.q.trim().toLowerCase(), cnt = k => all.filter(TF[k][1]).length;
  let rows = all.filter((TF[s.f] || TF.all)[1]).filter(t => !s.a || t.access === s.a)
    .filter(t => !q || (t.name + act(t.name)[0] + (TOOL_DESC[t.name] || '') + t.description).toLowerCase().includes(q));
  rows.sort(s.s === 'uses' ? (a, b) => b.uses - a.uses : s.s === 'errors' ? (a, b) => b.errors.length - a.errors.length || (b.last || 0) - (a.last || 0)
    : s.s === 'name' ? (a, b) => a.name.localeCompare(b.name) : (a, b) => (b.last || 0) - (a.last || 0));
  const kb = (f, label, v, sub) => `<button type="button" class="kpi" data-set="f" data-val="${s.f === f ? 'all' : f}" aria-pressed="${s.f === f}"><small>${label}</small><b>${v}</b><span>${sub}</span></button>`;
  el.innerHTML = head + `<div class="kpis">${kb('all', '사용 가능', all.length - cnt('check'), `등록 ${all.length}개`)}${kb('check', '점검 필요', cnt('check'), '현황 서버 판정')}` +
    kb('fresh', '최근 1시간 실행', cnt('fresh'), '도구 수') + kb('err', '최근 오류 있음', cnt('err'), '최근 600단계 안') + '</div>' +
    `<div class="bar">${search(s.q, '도구 검색')}${chips('f', Object.entries(TF).map(([k, [l]]) => [k, l, k === 'all' ? null : cnt(k)]), s.f)}` +
    select('a', [['', '모든 권한'], ['read', '읽기 전용'], ['write', '파일 쓰기'], ['pay', '송금 가능']], s.a, '권한') + select('s', TS, s.s, '정렬') +
    `${countLine(rows.length, all.length, '개', s.f !== 'all' || q || s.a)}</div>` +
    `<div class="tw"><table class="t"><thead><tr><th>도구</th><th>버전</th><th>상태</th><th class="hm">권한</th><th class="n">최근 실행</th><th class="n hm">누적 호출</th><th class="n">최근 오류</th></tr></thead><tbody>` +
    (rows.length ? rows.map(t => { const v = lastTest(t), [al, ac] = ACCESS[t.access] || ACCESS.read;
      return row(t.name, `<td style="min-width:200px"><span class="nm">${esc(act(t.name)[0])}</span><code class="sub">${esc(t.name)}</code></td>` +
        `<td class="nw">v${esc(t.version || '-')}<span class="sub">${v ? (v.passed ? '현재 버전 테스트 통과' : '<span class="neg">현재 버전 테스트 실패</span>') : '테스트 기록 없음'}</span></td>` +
        `<td>${t.state === 'ok' ? tag('사용 가능', 'ok') : tag('점검 필요', 'warn')}</td><td class="hm">${tag(al, ac)}</td><td class="n">${rel(t.last)}</td>` +
        `<td class="n hm">${num(t.uses)}회<span class="sub">실패 ${num(t.fails)}회</span></td>` +
        `<td class="n ${t.errors.length ? 'neg' : ''}">${t.errors.length ? t.errors.length + '건' : '없음'}${t.errors.length ? `<span class="sub">${rel(t.errors.at(-1).ts)}</span>` : ''}</td>`) }).join('')
      : `<tr><td colspan="7"><p class="none">조건에 맞는 도구가 없습니다. <button type="button" class="link" data-reset>필터 초기화</button></p></td></tr>`) + '</tbody></table></div>' +
    '<p class="cap">누적 호출은 기록된 전체 기간, 최근 오류는 최근 600단계 안의 실패 호출입니다. 버전 테스트 결과와 운영 중 오류는 따로 셉니다.</p>';
};
DET.tools = name => {
  const t = D.tools && D.tools.tools.find(x => x.name === name);
  if (!t) return null;
  const [al] = ACCESS[t.access] || ACCESS.read, v = lastTest(t), rate = t.uses ? (100 * (t.uses - t.fails) / t.uses).toFixed(1) : null;
  return {title: act(t.name)[0], html: `<div class="dsec"><p class="code">${esc(t.name)} · v${esc(t.version || '-')}</p><p>${esc(TOOL_DESC[t.name] || t.description || '')}</p>` +
    (TOOL_DESC[t.name] ? `<details class="fold"><summary>원래 설명</summary><p class="raw">${esc(t.description || '-')}</p></details>` : '') + '</div>' +
    `<div class="dsec"><h3>권한과 영향 범위</h3><dl class="kv"><dt>권한</dt><dd>${al}${t.pay_limit ? `, 1회 최대 ${num(t.pay_limit)} 크레딧` : ''}</dd>` +
      `<dt>네트워크</dt><dd>${t.network.length ? esc(t.network.join(', ')) : '없음'}</dd><dt>쓰는 파일</dt><dd>${t.write.length ? esc(t.write.join(', ')) : '없음'}</dd></dl></div>` +
    `<div class="dsec"><h3>실행 기록</h3><dl class="kv"><dt>누적 호출</dt><dd>${num(t.uses)}회, 실패 ${num(t.fails)}회</dd><dt>누적 성공률</dt><dd>${rate != null ? rate + '% (전체 기간)' : '-'}</dd>` +
      `<dt>최근 실행</dt><dd>${t.last ? md(t.last) : '-'}</dd><dt>현재 버전 테스트</dt><dd>${v ? (v.passed ? '통과' : '실패' + (v.error ? ': ' + esc(v.error) : '')) + ` (${md(v.ts)})` : '기록 없음'}</dd></dl></div>` +
    `<div class="dsec"><h3>최근 오류 (${t.errors.length})</h3>${t.errors.length ? '<ul class="dl">' + t.errors.slice().reverse().map(e => `<li><time>${md(e.ts)}</time><span class="grow">${esc(e.error)}</span></li>`).join('') + '</ul>' : '<p class="none">최근 600단계 안에 실패한 호출이 없습니다.</p>'}</div>` +
    `<div class="dsec"><h3>버전 기록 (${t.versions.length})</h3>${t.versions.length ? '<ul class="dl">' + t.versions.slice().sort((a, b) => b.ts - a.ts).map(x => `<li><time>${md(x.ts)}</time><span class="grow">v${esc(x.version)}</span>` +
      `<span class="n">${x.passed ? tag('테스트 통과', 'ok') : tag('테스트 실패', 'fail')}</span></li>` + (x.error ? `<li><span class="grow raw">${esc(x.error)}</span></li>` : '')).join('') + '</ul>' : '<p class="none">기록 없음</p>'}</div>`};
};

// ---- detail panel ---------------------------------------------------------------------------------------------------------
let openedFrom = '';
function renderDetail() {
  const sel = S[view].sel, c = sel && DET[view] ? DET[view](sel) : null, shell = document.querySelector('.shell');
  $('detail').hidden = !c; shell.classList.toggle('has-detail', !!c);
  if (!c) return;
  const was = $('detail').dataset.sel;
  $('dtitle').textContent = c.title; $('dbody').innerHTML = c.html; $('detail').dataset.sel = view + ':' + sel;
  if (was !== view + ':' + sel) { $('detail').scrollTop = 0; if (innerWidth < 1280) $('dclose').focus() }
}
function refocus(id) {
  const r = document.querySelector(`#v-${view} [data-id="${CSS.escape(id)}"]`) || document.querySelector(`#v-${view} [data-sel="${CSS.escape(id)}"]`);
  if (r) r.focus({preventScroll: false});
}
const closeDetail = () => { if (S[view].sel) go({sel: ''}, true) };

// ---- events: one delegated handler for every view ------------------------------------------------------------------------
document.addEventListener('click', e => {
  const t = e.target.closest('[data-set],[data-sel],[data-reset],[data-retry],[data-rq],[data-rqask],[data-rqcancel],[data-veto],[data-fresh],tr.row');
  if (!t) return;
  if (t.matches('select,input')) return;
  if (t.dataset.set) { const k = t.dataset.set, p = {[k]: t.dataset.val};
    if ((k === 'f' || k === 'q') && 'n' in DEF[view]) p.n = '25';
    if (k === 'tab') Object.assign(p, {sel: '', f: 'all', q: ''});
    return go(p, !!t.dataset.push) }
  if (t.dataset.sel) return go({sel: t.dataset.sel}, true);
  if ('reset' in t.dataset) return go(Object.fromEntries(Object.keys(DEF[view]).filter(k => !['tab', 'd', 'day', 'sel', 's'].includes(k)).map(k => [k, DEF[view][k]])));
  if ('retry' in t.dataset) return load();
  if (t.dataset.rqask) { rqConfirm = t.dataset.rqask; return renderDetail() }
  if ('rqcancel' in t.dataset) { rqConfirm = ''; const x = RQ[S.shop.sel]; if (x && x.st === 'fail') delete RQ[S.shop.sel]; saveRQ(); return render() }
  if (t.dataset.rq) return sendRq(t.dataset.rq);
  if (t.dataset.veto) return veto(t);
  if ('fresh' in t.dataset) { actShown = 0; return render() }
  if (t.matches('tr.row')) { openedFrom = t.dataset.id; return go({sel: S[view].sel === t.dataset.id ? '' : t.dataset.id}, true) }
});
document.addEventListener('change', e => {
  const t = e.target;
  if (t.matches('select[data-set]')) go({[t.dataset.set]: t.value});
  if (t.matches('input[type=checkbox][data-set]')) go({[t.dataset.set]: t.checked ? '1' : ''});
});
let qTimer = 0;
document.addEventListener('input', e => {
  if (!e.target.matches('input[data-q]')) return;
  const v = e.target.value, pos = e.target.selectionStart;
  clearTimeout(qTimer);
  qTimer = setTimeout(() => {                                                  // re-render keeps the caret in the search box
    go({q: v, ...('n' in DEF[view] ? {n: '25'} : {})});
    const box = document.querySelector(`#v-${view} input[data-q]`); if (box) { box.focus(); box.setSelectionRange(pos, pos) }
  }, 200);
});
document.addEventListener('keydown', e => {
  const t = e.target.matches ? e.target : document.body;
  if (e.key === 'Escape' && S[view].sel && !t.matches('input,select')) { e.preventDefault(); return closeDetail() }
  if ((e.key === 'Enter' || e.key === ' ') && (t.matches('tr.row') || t.matches('svg [role=button]'))) { e.preventDefault(); t.dispatchEvent(new MouseEvent('click', {bubbles: true})) }
  if ((e.key === 'ArrowDown' || e.key === 'ArrowUp') && t.matches('tr.row')) {
    e.preventDefault(); const n = e.key === 'ArrowDown' ? t.nextElementSibling : t.previousElementSibling; if (n && n.matches('tr.row')) n.focus();
  }
});
$('dclose').onclick = closeDetail;
$('refresh').onclick = load;
addEventListener('popstate', () => { const v = view, d = S.pnl.d, day = S.pnl.day, tab = S.agent.tab, sel = S[view].sel; parseHash();
  if (v !== view || d !== S.pnl.d || day !== S.pnl.day || tab !== S.agent.tab) load(); else render();
  if (v === view && sel && !S[view].sel) refocus(sel) });
addEventListener('hashchange', () => { if (location.hash !== hashOf(view)) { parseHash(); history.replaceState(null, '', hashOf(view)); load() } });
document.addEventListener('visibilitychange', () => { if (!document.hidden) load() });
setInterval(() => { if (!document.hidden && !rqBusy) load() }, 60000);
setInterval(() => { if (!document.hidden && view === 'agent' && S.agent.tab === 'activity') get('activity', 'activity').then(render) }, 15000);
parseHash();
history.replaceState(null, '', hashOf(view));
load();
