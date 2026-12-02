// The analysis page's views, moved from index.html's sheets: 가게 현황 (dash), 활동 and 손님, 실행 현황 (harness), 도구.
const EXP_STATE = {open: '진행 중', kept: '유지', reverted: '되돌림'};
function judgeLeft(e) {
  const m = /^(\d\d):(\d\d)/.exec(e.judge || '');
  if (!m) return '';
  const at = new Date(e.at.replace(' ', 'T') + ':00+09:00'), j = new Date(at);
  j.setHours(+m[1], +m[2], 0, 0);
  if (j < at) j.setDate(j.getDate() + 1);
  const min = Math.round((j - Date.now()) / 60000);
  return min > 0 ? `판정까지 ${min}분` : `판정 시각 ${e.judge} 지남`;
}
// Charts for the desk: plain SVG and CSS bars, no library.
function hbars(rows, unit) {
  const max = Math.max(1, ...rows.map(r => r[1] || 0));
  return `<div class="hb">` + rows.map(([k, n, us]) => `<div class="${us ? 'us' : ''}"><span>${esc(k)}</span>` +
    `<em style="--w:${Math.max(n ? 3 : 0, 100 * (n || 0) / max)}%"></em><b>${num(n)}<small>${unit}</small></b></div>`).join('') + '</div>';
}
let rankRange = 'all';
const RANGES = {h6: ['6시간', 6 * 3600], d1: ['하루', 86400], all: ['전체', Infinity]};
// Monotone cubic through the points (no overshoot past a real value), as an SVG path.
function curve(P) {
  const n = P.length, f = v => v.toFixed(1);
  if (n < 3) return 'M' + P.map(p => f(p[0]) + ' ' + f(p[1])).join(' L');
  const m = [], t = [];
  for (let i = 0; i < n - 1; i++) m.push((P[i + 1][1] - P[i][1]) / (P[i + 1][0] - P[i][0]));
  t[0] = m[0]; t[n - 1] = m[n - 2];
  for (let i = 1; i < n - 1; i++) t[i] = m[i - 1] * m[i] <= 0 ? 0 : (m[i - 1] + m[i]) / 2;
  for (let i = 0; i < n - 1; i++) {
    if (!m[i]) { t[i] = t[i + 1] = 0; continue }
    const a = t[i] / m[i], b = t[i + 1] / m[i], q = a * a + b * b;
    if (q > 9) { const k = 3 / Math.sqrt(q); t[i] = k * a * m[i]; t[i + 1] = k * b * m[i] }
  }
  let d = `M${f(P[0][0])} ${f(P[0][1])}`;
  for (let i = 0; i < n - 1; i++) { const h = (P[i + 1][0] - P[i][0]) / 3;
    d += ` C${f(P[i][0] + h)} ${f(P[i][1] + t[i] * h)} ${f(P[i + 1][0] - h)} ${f(P[i + 1][1] - t[i + 1] * h)} ${f(P[i + 1][0])} ${f(P[i + 1][1])}` }
  return d;
}
function rankChart(all, rank, of, now) {
  // board rank over the whole record (or the chosen range) as a step line; 1st place at the top
  const span = RANGES[rankRange][1];
  const before = all.filter(p => p[0] < now - span).at(-1);       // where the line stood when the range starts
  let hist = all.filter(p => p[0] >= now - span);
  if (before) hist = [[now - span, before[1]]].concat(hist);
  const pts = hist.length ? hist.concat([[now, hist.at(-1)[1]]]) : [[now - 3600, rank], [now, rank]];
  const W = 340, H = 150, L = 26, R = 6, T = 10, B = 22;
  const t0 = pts[0][0], t1 = Math.max(now, t0 + 60);
  // the step record, averaged over 48 time slices, drawn as one smooth (monotone) curve
  const at = t => { let v = pts[0][1]; for (const p of pts) { if (p[0] > t) break; v = p[1] } return v };
  const N = 48, step = (t1 - t0) / N, smp = [];
  for (let k = 0; k <= N; k++) {
    const a = t0 + (k - .5) * step, b = t0 + (k + .5) * step, cuts = [a, ...pts.map(p => p[0]).filter(t => t > a && t < b), b];
    let sum = 0; for (let c = 1; c < cuts.length; c++) sum += at(cuts[c - 1]) * (cuts[c] - cuts[c - 1]);
    smp.push([t0 + k * step, sum / (b - a)]);
  }
  smp[0][1] = pts[0][1]; smp[N][1] = rank;
  const rs = all.filter(p => p[0] >= t0).map(p => p[1]).concat(smp.map(p => p[1]), rank);
  const lo0 = Math.min(...rs), hi0 = Math.max(...rs, lo0 + 1), pad = Math.max(1, Math.ceil((hi0 - lo0) * .12));
  const lo = Math.max(1, Math.floor(lo0) - pad), hi = Math.ceil(hi0) + pad;
  const x = t => L + (t - t0) / (t1 - t0) * (W - L - R), y = r => T + (r - lo) / (hi - lo) * (H - T - B);
  const P = smp.map(([t, r]) => [x(t), y(r)]);
  const d = curve(P), area = d + ` L${P.at(-1)[0].toFixed(1)} ${H - B} L${P[0][0].toFixed(1)} ${H - B} Z`;
  const yt = [...new Set([0, 1, 2, 3, 4].map(k => Math.round(lo + (hi - lo) * k / 4)))];
  const prev = all.length > 1 ? all.at(-2)[1] : rank, dl = prev - rank;
  const long = t1 - t0 > 36 * 3600;
  const lab = ts => new Date(ts * 1000).toLocaleString('ko-KR', long ? {month: 'numeric', day: 'numeric'} : {hour: '2-digit', minute: '2-digit', hour12: false});
  // day ticks (midnight) when the range is longer than a day and a half, else four even ticks
  const ticks = [];
  if (long) { const m = new Date(t0 * 1000); m.setHours(24, 0, 0, 0); for (let t = m / 1000; t < t1; t += 86400) ticks.push(t) }
  else for (let k = 0; k < 4; k++) ticks.push(t0 + (t1 - t0) * k / 4);
  const tk = ticks.filter(t => x(t) - L > 14 || !long);
  const best = Math.min(...all.map(p => p[1]).concat(rank));
  return `<div class="rk"><div class="big"><b>${rank}<small>위</small></b><span>${of}개 가게 중</span>` +
    (dl ? `<em class="${dl > 0 ? 'up' : 'down'}">${dl > 0 ? '▲' : '▼'} ${Math.abs(dl)}</em>` : '') + `<span class="best">기록 중 최고 ${best}위</span></div>` +
    `<div class="opts rr">${Object.entries(RANGES).map(([k, [l]]) => `<button type="button" class="chip${k === rankRange ? ' on' : ''}" data-r="${k}" aria-pressed="${k === rankRange}">${l}</button>`).join('')}</div>` +
    `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="순위 변화, ${lab(t0)}부터 지금까지 ${lo}위에서 ${hi}위 사이">` +
    `<defs><linearGradient id="rkg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" class="g0"/><stop offset="1" class="g1"/></linearGradient></defs>` +
    yt.map(r => `<line x1="${L}" x2="${W - R}" y1="${y(r).toFixed(1)}" y2="${y(r).toFixed(1)}" class="gl"/><text x="${L - 6}" y="${(y(r) + 3.5).toFixed(1)}" text-anchor="end">${r}</text>`).join('') +
    tk.map((t, k) => `<text x="${x(t).toFixed(1)}" y="${H - 5}" text-anchor="${k === 0 && !long ? 'start' : 'middle'}">${lab(t)}</text>`).join('') +
    `<path d="${area}" fill="url(#rkg)"/><path d="${d}" class="ln"/>` +
    `<circle cx="${x(now).toFixed(1)}" cy="${y(rank).toFixed(1)}" r="4" class="now"/></svg>` +
    `<p class="cap">${all.length ? lab(all[0][0]) + '부터 순위가 바뀐 ' + all.length + '번' : ''}, 위쪽이 1위</p></div>`;
}
function fillDash() {
  if (!desk) { $('dashsub').textContent = '현황 서버(/owner)에 닿지 못했습니다.'; ['exps', 'wins', 'toks', 'rank', 'want', 'learn', 'chk', 'rst', 'alim'].forEach(id => $(id).innerHTML = ''); return; }
  const f = desk.funnel, l = readLimits();
  $('dashsub').textContent = (f ? `FUNNEL ${f.at} 기준 (최근 60분)` : 'FUNNEL 없음') +
    `, 처분 손실 ${num(desk.loss_today)} / ${num(l.max_loss_per_day)}`;
  const exps = (desk.experiments || []).slice().reverse();
  const opened = new Set([...$('exps').querySelectorAll('details[open]')].map(d => d.dataset.at));
  $('exps').innerHTML = exps.length ? exps.map(e => {
    const tag = e.veto ? `<span class="tag veto">주인 거부: ${e.veto === 'stop' ? '중단' : '되돌리기'}</span>`
                       : `<span class="tag ${e.state}">${EXP_STATE[e.state] || e.state}</span>`;
    const live = e.state === 'open' && !e.veto;
    // list row: status and what changed; open it for the hypothesis, the judgement and the result
    return `<details class="exp" data-at="${esc(e.at)}"${live || opened.has(e.at) ? ' open' : ''}><summary><span class="top"><span>${esc(e.at)} · ${esc((Object.fromEntries(desk.stages)[e.stage]) || e.stage || '')}</span>${tag}</span>` +
      `<b>${esc(e.change || e.diff || '-')}</b>${live ? '' : `<small>${esc(e.result || '결과 없음')}</small>`}</summary>` +
      `<p><span>가설</span>${esc(e.diff || '-')}</p><p><span>바꾼 것</span>${esc(e.change || '-')}</p>` +
      (live ? `<p><span>판정</span>${esc(judgeLeft(e))}</p>` : `<p><span>결과</span>${esc(e.result || '-')}</p>`) +
      `<p><span>기준</span>${e.baseline ? `${esc(e.baseline)} <small class="vm">(${esc(e.baseline_src)})</small>` : '기록 없음'}` +
      (e.outcome ? ` → ${esc(e.outcome)}` : '') + `<br><small class="vm">시장 정산/문의/결제서/정산 수</small></p>` +
      ((e.evidence || []).length ? `<details class="evd"><summary>근거 ${e.evidence.length}줄</summary>${e.evidence.map(x => `<code>${esc(x)}</code>`).join('')}</details>` : '') +
      (live ? `<div class="veto"><button type="button" data-exp="${esc(e.at)}" data-act="stop">중단</button>` +
              `<button type="button" data-exp="${esc(e.at)}" data-act="revert">되돌리기</button></div>` : '') + '</details>';
  }).join('') + '<p class="cap">결과는 실험 기간의 수치 변화입니다. 다른 원인이 섞였을 수 있어 실험 때문이라고 단정하지 않습니다.</p>'
    : '<div class="none">아직 없습니다. 에이전트가 EXP 줄을 쓰면 여기에 보입니다.</div>';
  $('exps').querySelectorAll('.veto button').forEach(b => b.onclick = () => veto(b));
  const w = desk.winners || [], maxU = Math.max(1, ...w.map(r => parseInt(r.units) || 0));
  $('wins').innerHTML = w.length ? `<div class="vb">` + w.map(r => { const u = parseInt(r.units) || 0, us = r.shop === '우리';
    return `<div class="vr${us ? ' us' : ''}"><div class="vl"><b>${esc(r.shop)}</b><span>${esc(r.card)}</span></div>` +
      `<div class="vbar"><em style="--w:${Math.max(2, 100 * u / maxU)}%"></em><b>${num(u)}<small>개</small></b></div>` +
      `<small class="vm">${esc(r.lines)}품목${r.gap && r.gap !== '미확인' ? ', 가격 ' + esc(r.gap) : ''}</small></div>` }).join('') +
    `<p class="cap">막대: 진열 재고 개수</p></div>` : '<p class="none">아직 없습니다. 에이전트의 다음 REVIEW 뒤에 보입니다.</p>';
  const t = desk.tokens || {}, tr = t.cap ? Math.min(1, t.today / t.cap) : 0;
  $('toks').innerHTML = `<div class="tk"><div class="big"><b>${(t.today / 1e6 || 0).toFixed(1)}M</b><span>/ ${(t.cap / 1e6 || 0).toFixed(0)}M</span></div>` +
    `<div class="mt2${tr >= .8 ? ' hot' : ''}"><em style="--w:${Math.round(tr * 100)}%"></em></div>` +
    `<p>${t.per_settle ? `정산 ${t.settles_today}건, 1건에 <b>${(t.per_settle / 1e6).toFixed(2)}M</b> 토큰` : '오늘 정산 0건: 쓴 토큰이 아직 판매로 이어지지 않았습니다'}</p></div>`;
  const mk = desk.market || {}, fo = mk.forum || {};
  $('rank').innerHTML = mk.rank ? rankChart(mk.history || [], mk.rank, mk.of, desk.ts) +
    `<h4>포럼 글, 최근 1시간</h4>` + hbars([['우리', fo.ours || 0, true]].concat((fo.top || []).map(x => [x.shop, x.n])), '건')
    : `<p class="none">${mk.error ? '시장에 닿지 못했습니다: ' + esc(mk.error) : '순위는 5분마다 읽습니다. 잠시 뒤 다시 열어 주세요.'}</p>`;
  $('rank').querySelectorAll('.rr button').forEach(b => b.onclick = () => { rankRange = b.dataset.r; fillDash() });
  const w2 = desk.wanted || {};
  $('want').innerHTML = (w2.items || []).length ? (w2.items[0].n != null ? hbars(w2.items.map(x => [x.item, x.n]), '번') :
    `<p class="none">${esc(w2.items[0].item)}</p>`) + `<p class="cap">최근 24시간, 손님이 물었는데 재고가 없던 횟수</p>` : '<p class="none">없습니다.</p>';
  $('learn').innerHTML = (desk.learned || []).length ? `<ul class="learn">${desk.learned.map(x => `<li>${esc(x)}</li>`).join('')}</ul>` : '<p class="none">아직 없습니다.</p>';
  const agl = desk.agent_limits, lim = desk.limits || {};
  $('alim').innerHTML = agl ? `<div class="hb al">` + PCT.map(([k, lab]) => { const v = agl[k] || 0, c = +lim[k] || 0;
      return `<div><span>${lab}</span><em style="--w:${c ? Math.max(v ? 2 : 0, Math.min(100, 100 * v / c)) : 0}%"></em><b>${num(v)}<small> / ${num(c)}</small></b></div>` }).join('') + '</div>' +
    `<p class="cap">${esc(agl.reason || '이유 없음')}${agl.age_min != null ? `, ${agl.age_min < 60 ? agl.age_min + '분' : Math.floor(agl.age_min / 60) + '시간'} 전 설정` : ''}` +
    `${(agl.over_ceiling || []).length ? ' (상한을 넘게 적어 상한으로 잘림)' : ''}</p>` : '<p class="none">아직 정하지 않았습니다.</p>';
  const ck = desk.checks || {}, rp = ck.replies || {}, probs = ck.problems || [];
  $('chk').innerHTML = ck.at ? `<div class="ck ${probs.length ? 'bad' : 'ok'}"><i></i><div><b>${probs.length ? '문제 ' + probs.length + '개' : '문제 없음'}</b>` +
    `<span>${esc(ck.at)} 기준 최근 2시간, 문의 ${num(rp.inquiries)}건 중 결제서 없는 답 ${num(rp.no_checkout)}건</span>` +
    (probs.length ? `<ul>${probs.map(x => `<li${/5만 넘는 송금/.test(x) ? ' class="warn"' : ''}>${esc(x)}</li>`).join('')}</ul>` : '') + '</div></div>' : '<p class="none">아직 점검 전입니다. 코드가 10분마다 확인합니다.</p>';
  // restock: one card per product - name first, three numbers, then why (recommendation), what backs it (evidence),
  // what bounds it (constraint); the button asks the agent in the chat, nothing is bought from here
  const rs = ck.restock || [];
  $('rst').innerHTML = rs.length ? `<p class="cap">매입 추천 ${rs.length}건 · 하네스 점검 ${esc(ck.at || '')} 기준</p><div class="recs">` + rs.map((r, i) => {
    const buy = /매입|buy|채울|목표 보유/.test(r.verdict || ''), low = r.held_now != null && r.target_held != null && r.held_now < r.target_held;
    const [why, ...rest] = String(r.verdict || '').split(/:\s/), cond = rest.join(': ');
    const m = [r.market_settles_24h != null ? ['시장 판매', num(r.market_settles_24h), '24시간'] : r.asks_24h != null ? ['손님 요청', num(r.asks_24h), '24시간'] : null,
      r.held_now != null ? ['현재 보유', num(r.held_now), '개', low] : null, r.target_held != null ? ['목표 보유', num(r.target_held), '개'] : null].filter(Boolean);
    const caps = r.price_caps ? Object.entries(r.price_caps).map(([g, v]) => `${g}등급 ${num(v)}`).join(' · ') : '';
    return `<article class="rec"><div class="rt"><div><b>${esc(r.name || r.item)}</b>${r.name && r.item ? `<code>${esc(r.item)}</code>` : ''}</div>` +
      `<span class="badge2 ${buy ? 'b-pri' : 'b-mute'}">${buy ? '매입 추천' : '보류'}</span>${low ? '<span class="badge2 b-warn">재고 부족</span>' : ''}</div>` +
      (m.length ? `<div class="m3">${m.map(([k, v, u, w]) => `<div><small>${k}</small><b class="${w ? 'low' : ''}">${v}</b><i>${u}</i></div>`).join('')}</div>` : '') +
      `<div class="why"><div><h5>추천</h5><p>${esc(humanVars(why))}</p></div>` +
      (cond ? `<div><h5>조건</h5><p>${esc(humanVars(cond))}</p></div>` : '') +
      (caps ? `<div><h5>가격 상한</h5><p>${esc(caps)}</p></div>` : '') +
      (r.net_margin != null ? `<div><h5>근거</h5><p>원가 ${num(r.unit_cost)} · 시장 중간가 ${num(r.median_b)}</p></div>`
        : `<p class="unc"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="12" r="10"/><path d="M12 8v4M12 16h.01"/></svg>시세 표본 부족: 원가와 시장 중간가를 비교할 수 없습니다</p>`) +
      `<details><summary>원문 보기</summary><p>${esc(r.verdict || '')}</p></details></div>` +
      `<button type="button" class="btn2 wide" data-rec="${i}">호가에게 매입 검토 요청</button></article>` }).join('') + '</div>'
    : '<p class="none">지금은 매입 추천이 없습니다.</p>';
  $('rst').querySelectorAll('[data-rec]').forEach(b => b.onclick = () => { const r = rs[+b.dataset.rec];
    send(`[매입 검토 요청] ${r.name || r.item}${r.name ? ` (${r.item})` : ''}: 보유 ${r.held_now ?? '-'} / 목표 ${r.target_held ?? '-'}. 지금 매입할지 한도 안에서 판단해 줘`);
    toast('호가에게 보냈습니다. 대화 화면에서 답을 확인하세요') });

}
// internal setting names in the agent's words, shown in the owner's words (the original stays under 원문 보기)
const VARS = {max_loss_per_day: '하루 처분 손실 한도', max_pay_per_day: '하루 매입 한도', max_pay_per_call: '회당 매입 한도', daily_tokens: '하루 토큰 상한',
  ask_demand: '손님 요청 수', target_held: '목표 보유', held_now: '현재 보유', '24h': '24시간'};
const humanVars = t => String(t).replace(/max_loss_per_day|max_pay_per_day|max_pay_per_call|daily_tokens|ask_demand|target_held|held_now|\b24h\b/g, k => VARS[k]);
async function veto(b) {
  if (b.dataset.armed !== '1') { b.dataset.armed = '1'; b.textContent = '한 번 더 눌러 확정'; return; }
  const exp = b.dataset.exp, act = b.dataset.act;
  b.disabled = true;
  try {
    await deskCall('veto', {exp, action: act});
    send(`[주인 거부] EXP ${exp} ${act === 'stop' ? '중단' : '되돌리기'}`);
  } catch (e) { b.textContent = '실패: ' + e.message; }
  loadDesk();
}
const AKINDS = {all: '전체', customer: '손님', agent: '에이전트', exp: '실험', tool: '도구', owner: '주인'};
let adata = null, akind = 'all';
// 손님: grouped by buyer instead of a timeline - who came back, who got a checkout, where the reply repeated itself.
let cdata = null, csort = 'recent', corder = 'recent';
const hue = w => [...String(w)].reduce((h, c) => (h * 31 + c.charCodeAt(0)) % 360, 7);
const CSORT = {recent: '전체', stuck: '주의 필요', loyal: '다시 온 손님', lost: '결제 못 한 손님'};
const pname = w => String(w).replace(/-[0-9a-f]{4}$/i, '');
const loyal = r => r.convs > 1 && r.days > 1 || r.convs >= 3;
// 호감 (buyer_profiles.json, computed on the server): -1..+1 as a bar from the middle, always with the signed number
const TIER = {regular: '단골', returning: '재방문', new: '신규', at_risk: '이탈 위험', lost: '이탈', shop: '가게'};
const affn = a => a == null || isNaN(a) ? '-' : (a > 0 ? '+' : a < 0 ? '−' : '') + Math.abs(+a).toFixed(2);
const affbar = a => a == null ? '' : `<span class="aff" role="img" aria-label="호감 ${affn(a)}"><span class="afft"><i class="${a < 0 ? 'neg' : 'pos'}" style="${a < 0 ? 'right:50%' : 'left:50%'};width:${(Math.min(1, Math.abs(a)) * 50).toFixed(1)}%"></i></span><b class="${a < 0 ? 'neg' : a > 0 ? 'pos' : ''}">${affn(a)}</b></span>`;
const tierChip = t => t ? `<span class="badge2 ${t === 'at_risk' || t === 'lost' ? 'b-warn' : t === 'regular' ? 'b-pri' : 'b-mute'}">${esc(TIER[t] || t)}</span>` : '';
const untilOk = u => { if (u == null || u === '') return true; const t = typeof u === 'number' ? u * (u < 1e12 ? 1000 : 1) : Date.parse(String(u).replace(' ', 'T')); return isNaN(t) || t > Date.now() };
const CLAIM = {open: ['미확인', 'b-mute'], unconfirmed: ['미확인', 'b-mute'], pending: ['미확인', 'b-mute'], new: ['미확인', 'b-mute'],
  confirmed: ['확인', 'b-pri'], acknowledged: ['확인', 'b-pri'], ack: ['확인', 'b-pri'], resolved: ['해결', 'b-ok'], done: ['해결', 'b-ok'], closed: ['해결', 'b-ok'],
  expired: ['만료', 'b-warn']};
// the daily average as a small line: no library, 0 drawn as a dashed line when it is in range
function affTrend(daily) {
  const pts = (daily || []).filter(d => d && d.affinity_avg != null && !isNaN(d.affinity_avg));
  if (pts.length < 2) return '';
  const v = pts.map(d => +d.affinity_avg), lo = Math.min(0, ...v) - .05, hi = Math.max(0, ...v) + .05, W = 300, H = 56;
  const x = i => (i / (pts.length - 1) * (W - 8) + 4).toFixed(1), y = a => (H - 4 - (a - lo) / (hi - lo) * (H - 8)).toFixed(1);
  const last = v.at(-1), d = last - v[0];
  return `<figure class="atrend"><figcaption><span>평균 호감 추이 · 최근 ${pts.length}일</span><b class="${last < 0 ? 'neg' : 'pos'}">${affn(last)}</b>` +
    `<small>${d ? (d > 0 ? '▲' : '▼') + Math.abs(d).toFixed(2) + ' (' + esc(pts[0].day || '') + ' 대비)' : '변화 없음'}</small></figcaption>` +
    `<svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" role="img" aria-label="평균 호감 ${esc(pts[0].day || '')} ${affn(v[0])}에서 ${esc(pts.at(-1).day || '')} ${affn(last)}">` +
    `<line x1="0" x2="${W}" y1="${y(0)}" y2="${y(0)}" class="z"/><polyline points="${v.map((a, i) => x(i) + ',' + y(a)).join(' ')}"/>` +
    `<circle cx="${x(v.length - 1)}" cy="${y(last)}" r="3"/></svg>` +
    `<div class="tax"><span>${esc(pts[0].day || '')}</span><span>${esc(pts.at(-1).day || '')}</span></div></figure>`;
}
async function drawCustomers() {
  if (!cdata) { $('afeed').innerHTML = skel(5);
    try { cdata = await deskCall('customers') } catch (e) { $('afeed').innerHTML = `<p class="none">손님 기록을 읽지 못했습니다: ${esc(e.message || e)}</p>`; return } }
  const sm = cdata.summary, pc = n => sm.customers ? Math.round(100 * n / sm.customers) + '%' : '-';
  let rows = cdata.list.slice();
  if (csort === 'loyal') rows = rows.filter(r => r.convs > 1).sort((a, b) => b.convs - a.convs || b.days - a.days);
  if (csort === 'lost') rows = rows.filter(r => !r.checkouts && r.msgs > 1);
  if (csort === 'stuck') rows = rows.filter(r => r.repeats).sort((a, b) => b.repeats - a.repeats);
  if (corder === 'convs') rows.sort((a, b) => b.convs - a.convs || b.last - a.last);
  else if (corder === 'msgs') rows.sort((a, b) => b.msgs - a.msgs || b.last - a.last);
  else if (corder === 'aff') rows.sort((a, b) => (a.affinity ?? 9) - (b.affinity ?? 9) || b.last - a.last);   // no score: last
  else if (csort !== 'loyal' && csort !== 'stuck') rows.sort((a, b) => b.last - a.last);
  $('afeed').innerHTML = `<div class="csum"><div><b>${num(sm.customers)}</b><span>전체 손님</span></div>` +
    `<div class="${sm.repeats ? 'bad' : ''}"><b>${num(sm.repeats)}</b><span>같은 답 반복 (주의 필요)</span></div>` +
    `<div><b>${pc(sm.returning)}</b><span>다시 온 손님 ${num(sm.returning)}명 / ${num(sm.customers)}명</span></div>` +
    `<div><b>${pc(sm.bought)}</b><span>결제서 받은 손님 ${num(sm.bought)}명 / ${num(sm.customers)}명</span></div>` +
    '</div>' + (sm.affinity_avg != null || sm.tiers || sm.open_issues != null ? '<div class="csum csum3">' : '<div hidden>') +
    (sm.affinity_avg != null ? `<div><b class="${sm.affinity_avg < 0 ? 'neg' : 'pos'}">${affn(sm.affinity_avg)}</b><span>평균 호감 (−1 ~ +1)</span></div>` : '') +
    (sm.tiers ? `<div class="${(sm.tiers.at_risk || 0) ? 'bad' : ''}"><b>${num(sm.tiers.at_risk || 0)}명</b><span>at_risk (이탈 위험)</span></div>` : '') +
    (sm.open_issues != null ? `<div class="${sm.open_issues ? 'bad' : ''}"><b>${num(sm.open_issues)}건</b><span>미해결 문제</span></div>` : '') + '</div>' +
    affTrend(sm.daily) +
    `<p class="cap">라운드 전체 기록 기준. 다시 온 손님은 대화 2번 이상${sm.profiles_at ? `. 호감·등급은 서버 계산 ${esc(sm.profiles_at)} 기준` : ''}</p>` +
    `<div class="crow"><div class="opts csort">${Object.entries(CSORT).map(([k, v]) => `<button type="button" class="chip${k === csort ? ' on' : ''}" data-k="${k}" aria-pressed="${k === csort}">${v}</button>`).join('')}</div>` +
    `<select id="corder" aria-label="정렬"><option value="recent">최근순</option>${cdata.list.some(r => r.affinity != null) ? '<option value="aff">호감 낮은순</option>' : ''}<option value="convs">대화 많은 순</option><option value="msgs">메시지 많은 순</option></select></div>` +
    (rows.length ? `<div class="clist">${rows.map((r, i) => { const id = (r.who.match(/-([0-9a-f]{4})$/i) || [])[1];
      return `<button type="button" class="cust${i >= 25 ? ' more' : ''}" data-w="${esc(r.who)}">` +
      `<span class="cav" style="--h:${hue(r.who)}">${esc(pname(r.who).slice(0, 1))}</span><span class="cbody"><span class="ctop"><b>${esc(pname(r.who))}</b>${id ? `<small>#${esc(id)}</small>` : ''}` +
      (r.repeats ? `<span class="badge2 b-warn">주의 필요</span>` : '') + `<time>${rel(r.last)}</time></span>` +
      (r.affinity != null || r.tier || r.open_issue ? `<span class="crel">${affbar(r.affinity)}${tierChip(r.tier)}${r.open_issue ? '<span class="badge2 b-fail">미해결</span>' : ''}</span>` : '') +
      `<span class="clast">${esc(r.last_text)}</span>` +
      `<span class="cmeta">대화 ${r.convs}번 · 메시지 ${r.msgs}개${loyal(r) ? ' · 단골' : ''}${r.checkouts ? ` · 결제서 ${r.checkouts}장` : ''}${r.repeats ? ` · <span class="warnt">같은 답 ${r.repeats}번</span>` : ''}</span></span></button>` }).join('')}` +
      (rows.length > 25 ? `<button type="button" class="morebtn">${rows.length - 25}명 더 보기</button>` : '') + '</div>'
      : '<p class="none">해당하는 손님이 없습니다.</p>');
  $('afeed').querySelectorAll('.csort button').forEach(b => b.onclick = () => { csort = b.dataset.k; drawCustomers() });
  $('corder').value = $('corder').querySelector(`option[value="${corder}"]`) ? corder : 'recent'; $('corder').onchange = () => { corder = $('corder').value; drawCustomers() };
  $('afeed').querySelectorAll('.cust').forEach(b => b.onclick = () => openCustomer(b.dataset.w));
  const cl = $('afeed').querySelector('.clist'); if (cl) wireMore(cl);
}
async function openCustomer(who) {
  if (!cdata) try { cdata = await deskCall('customers') } catch (e) { cdata = {summary: {}, list: []} }
  const r = cdata.list.find(x => x.who === who) || {};
  $('custname').textContent = pname(who);
  $('custinfo').textContent = `대화 ${r.convs}번, ${r.days}일, 처음 ${new Date(r.first * 1000).toLocaleString('ko-KR', {month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit'})}`;
  $('custbody').innerHTML = skel(4);
  $('cust').hidden = false;
  let ms = [], cd = {};
  try { cd = await deskCall('customers?who=' + encodeURIComponent(who)); ms = cd.messages || [] } catch (e) { $('custbody').innerHTML = `<p class="none">${esc(e.message || e)}</p>`; return }
  const mood = cd.mood && cd.mood.word && untilOk(cd.mood.until) ? cd.mood : null, claims = cd.claims || [];
  const prof = cd.affinity != null || cd.tier || cd.card || claims.length || mood || cd.open_issue ?
    `<section class="cprof"><div class="cph">${affbar(cd.affinity)}${tierChip(cd.tier)}${mood ? `<span class="badge2 b-mute">기분: ${esc(mood.word)}</span>` : ''}</div>` +
    (cd.card ? `<p class="ccard">${esc(cd.card)}</p>` : '') +
    (cd.open_issue ? `<p class="cissue"><span class="badge2 b-fail">미해결</span> ${esc(typeof cd.open_issue === 'string' ? cd.open_issue : JSON.stringify(cd.open_issue))}</p>` : '') +
    (claims.length ? `<h5>손님이 한 말 (${claims.length})</h5><ul class="claims">` + claims.slice().reverse().map(c => {
      const [l, k] = c.until && !untilOk(c.until) && !/resolved|done|closed/.test(c.status) ? CLAIM.expired : CLAIM[String(c.status || 'open').toLowerCase()] || [String(c.status), 'b-mute'];
      return `<li><span class="badge2 ${k}">${esc(l)}</span><span>${esc(c.text || '')}<small>${c.since ? esc(c.since) + '부터' : ''}${c.until ? ` · ${esc(c.until)}까지` : ''}</small></span></li>` }).join('') + '</ul>' : '') +
    `<p class="cap">에이전트 서버가 계산한 손님 기억입니다. 이 화면은 읽기만 합니다.</p></section>` : '';
  let task = '', n = 0, prev = '';
  $('custbody').innerHTML = prof + ms.map(m => {
    const head = m.task !== task ? `<div class="mk sep">대화 ${++n}, ${new Date(m.ts * 1000).toLocaleString('ko-KR', {month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit'})}</div>` : '';
    const same = m.task === task && m.reply && m.reply === prev; task = m.task; prev = m.reply;
    return head + `<div class="msgrow ag"><div class="mrow"><span class="av cav">${esc(pname(who).slice(0, 1))}</span><div class="mcol"><div class="bub">${esc(m.text)}</div></div></div></div>` +
      (m.reply ? `<div class="msgrow me"><div class="mcol"><div class="bub${same ? ' same' : ''}">${esc(m.reply)}</div>` +
        `<div class="mfoot">${hhmm(m.ts)}${m.checkouts ? `, 결제서 ${m.checkouts}장` : ''}${same ? ', <b class="warnt">바로 앞과 같은 답</b>' : ''}</div></div></div>` : '');
  }).join('') || '<p class="none">기록이 없습니다.</p>';
}
$('afeed').addEventListener('click', e => { const b = e.target.closest('.custlink'); if (b) openCustomer(b.dataset.w) });
async function loadActivity() {
  cdata = null;
  if (!adata) $('afeed').innerHTML = skel(5);
  try { adata = await deskCall('activity') } catch (e) { $('afeed').innerHTML = `<p class="none">활동을 읽지 못했습니다: ${esc(e.message || e)}</p>` }
  drawActivity();
}
// Activity as a timeline: an icon and a label per kind (not colour alone), the time, a title, two lines that open in place.
// Back-to-back questions from one customer, and back-to-back versions of one tool, fold into one row.
const EV_ICON = {customer: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M7.9 20A9 9 0 1 0 4 16.1L2 22Z"/></svg>', say: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m3 11 18-8v18L3 13z"/><path d="M11.6 16.8a3 3 0 1 1-5.8-1.6"/></svg>', card: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6M8 13h8M8 17h5"/></svg>', review: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 3v18h18"/><path d="m7 15 4-4 3 3 5-6"/></svg>', tool: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.77-3.77a6 6 0 0 1-7.94 7.94l-6.91 6.91a2.12 2.12 0 0 1-3-3l6.91-6.91a6 6 0 0 1 7.94-7.94l-3.76 3.76z"/></svg>', exp: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M9 3h6M10 3v6L4 20h16L14 9V3"/></svg>', owner: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="8" r="5"/><path d="M20 21a8 8 0 0 0-16 0"/></svg>'};
const EV_NAME = {customer: '손님 문의', say: '에이전트가 먼저 말함', card: '에이전트 보고', review: '시장 리뷰', tool: '도구', exp: '실험', owner: '주인'};
const evKind = e => e.kind === 'card' && /^REVIEW\b/.test(e.title) ? 'review' : e.kind;
const evGroup = e => ({customer: 'customer', say: 'agent', card: 'agent', review: 'agent', tool: 'tool', exp: 'exp', owner: 'owner'})[evKind(e)];
function drawActivity() {
  const evs = adata ? adata.events : [], have = new Set(evs.map(evGroup));
  $('afilter').innerHTML = Object.entries(AKINDS).filter(([k]) => k === 'all' || k === 'customer' || have.has(k)).map(([k, v]) =>
    `<button type="button" role="tab" data-k="${k}" aria-selected="${k === akind}">${v}</button>`).join('');
  $('afilter').querySelectorAll('button').forEach(b => b.onclick = () => { akind = b.dataset.k; drawActivity() });
  $('aq').hidden = akind === 'customer';
  $('asub').textContent = akind === 'customer' ? '문의한 손님 전체, 마지막으로 온 순서' : '에이전트의 최근 실행과 손님과의 대화, 이틀치';
  if (akind === 'customer') return drawCustomers();
  if (!adata) return;
  const q = $('aq').value.trim().toLowerCase();
  const rows = evs.filter(e => (akind === 'all' || evGroup(e) === akind) && (!q || (e.title + ' ' + e.text + ' ' + (e.more || '')).toLowerCase().includes(q)));
  const groups = [];
  for (const e of rows) {
    const g = groups.at(-1), k = evKind(e);
    const key = k === 'customer' ? e.title : k === 'tool' ? (e.title.match(/: (\S+) v/) || [])[1] : null;
    if (g && key && g.key === key && g.kind === k && g.items.at(-1).ts - e.ts < 1800) g.items.push(e); else groups.push({key, kind: k, items: [e]});
  }
  let day = '';
  $('afeed').innerHTML = groups.length ? '<div class="tlv">' + groups.slice(0, 60).map((g, gi) => {
    const e = g.items[0], k = g.kind, d = new Date(e.ts * 1000).toLocaleDateString('ko-KR', {month: 'long', day: 'numeric', weekday: 'long'});
    const head = d !== day ? `<div class="tday">${d}</div>` : ''; day = d;
    let title = e.title, sub = '';
    if (k === 'customer') { const w = e.title.replace(/의 문의$/, ''); title = pname(w); sub = (w.match(/-([0-9a-f]{4})$/i) || [])[1] || '' }
    else if (k === 'review') title = String(e.text).split(/[.\n]/)[0].slice(0, 60) || '시장 리뷰';
    else if (k === 'tool') title = e.title.replace(/^도구 (제작|개선): /, '');
    else if (k === 'say') title = '먼저 알림';
    const n = g.items.length, body = g.items.map(x => esc(x.text) + (x.more ? `<q>${esc(x.more)}</q>` : '')).join('<hr style="border:0;border-top:1px solid var(--line);margin:8px 0">');
    const extra = k === 'tool' ? `<div class="${/실패/.test(e.text) ? 'bad' : 'ok'}">${esc(e.text)}${n > 1 ? ` · 버전 ${n}개` : ''}</div>` : '';
    return head + `<div class="tev k-${k}" data-i="${gi}"><span class="ic">${EV_ICON[k] || EV_ICON.say}</span><div class="tb">` +
      `<div class="evh"><b>${EV_NAME[k] || k}${n > 1 ? ` ${n}건` : ''}</b><time>${hhmm(e.ts)}</time></div>` +
      `<div class="evt">${esc(title)}${sub ? `<small>#${esc(sub)}</small>` : ''}</div>` +
      (k === 'tool' ? extra : `<div class="tx">${body}</div><button type="button" class="more" aria-expanded="false">자세히</button>`) +
      (k === 'customer' ? ` <button type="button" class="more custlink" data-w="${esc(e.title.replace(/의 문의$/, ''))}">대화 전체 보기</button>` : '') + '</div></div>' }).join('') + '</div>'
    : `<p class="none">${q ? '검색 결과가 없습니다.' : '이틀 동안 기록된 활동이 없습니다.'}</p>`;
  $('afeed').querySelectorAll('.tev .more:not(.custlink)').forEach(b => b.onclick = () => {
    const t = b.closest('.tev'), o = t.classList.toggle('open'); b.textContent = o ? '접기' : '자세히'; b.setAttribute('aria-expanded', o) });
}
$('aq').oninput = () => drawActivity();
const KINDS = {all: '전체', tool: '도구', memory: '메모리', skill: '스킬', goal: '지시'};
let hdata = null, hkind = 'all', htimer = 0, atimer = 0;
function beat(h) {
  // the last hour of the ReAct loop, one column per minute, one block per step, coloured by what the step was for
  const now = h.ts, cols = Array.from({length: 60}, () => []);
  for (const [ts, a] of h.pulse || []) { const i = 59 - Math.floor((now - ts) / 60); if (i >= 0 && i < 60) cols[i].push(act(a)[1]) }
  const loop = h.health.find(r => r.key === 'loop') || {};
  const used = [...new Set(cols.flat())];
  return `<div class="bhead"><i class="${esc(loop.state)}"></i><b>${esc(loop.value || '')}</b>` +
    `<span>${loop.wake ? hhmm(loop.wake) + '에 깨어남' : (h.pulse || []).length + '걸음 / 1시간'}</span></div>` +
    (!(h.pulse || []).length ? `<p class="none bempty">지난 1시간 동안 움직임이 없습니다. ${loop.wake ? hhmm(loop.wake) + '에 다시 깨어납니다.' : ''}</p>` :
    `<div class="bars" role="img" aria-label="지난 60분 동안 ${(h.pulse || []).length}걸음">` +
    cols.map((c, i) => `<span title="${59 - i ? (59 - i) + '분 전' : '지금'}${c.length ? ', ' + [...new Set(c)].map(k => CAT[k] + ' ' + c.filter(x => x === k).length).join(' · ') : ', 움직임 없음'}">` +
      c.slice(0, 8).map(k => `<i class="c-${k}${hcat && hcat !== k ? ' dim' : ''}"></i>`).join('') + '</span>').join('') + '</div>' +
    `<div class="baxis"><span>60분 전</span><span>30분 전</span><span>지금</span></div>` +
    `<div class="legend" role="group" aria-label="활동 유형으로 거르기">${used.map(k => `<button type="button" data-c="${k}" aria-pressed="${hcat === k}"${hcat && hcat !== k ? ' class="off"' : ''}>` +
      `<i class="c-${k}"></i>${CAT[k]} ${cols.flat().filter(x => x === k).length}</button>`).join('')}</div>`);
}
let hcat = '';
function drawBeat() {
  $('hbeat').innerHTML = beat(hdata);
  $('hbeat').querySelectorAll('.legend button').forEach(b => b.onclick = () => { hcat = hcat === b.dataset.c ? '' : b.dataset.c; drawBeat() });
}
function healthRow(r) {
  const bars = r.bars ? (() => { const max = Math.max(1, ...r.bars.map(b => b.n));
    return `<div class="cmp">${r.bars.map((b, i) => `<div class="${i ? '' : 'us'}"><span>${esc(b.shop)}</span><em style="--w:${Math.max(2, 100 * b.n / max)}%"></em><b>${num(b.n)}</b></div>`).join('')}</div>` })() : '';
  return `<details class="hr tile ${esc(r.state)}"><summary><span><i></i>${esc(r.name)}</span><b>${esc(r.value)}</b></summary>` +
    (r.meter != null ? `<div class="mt"><em style="--w:${Math.round(100 * r.meter)}%"></em></div>` : '') + bars +
    `<p>${esc(r.detail)}</p></details>`;
}
async function loadHarness() {
  try { hdata = await deskCall('harness') }
  catch (e) { $('hbeat').innerHTML = `<p class="none">하네스를 읽지 못했습니다: ${esc(e.message || e)}. 서버에서 run_server.sh restart 후 다시 열어 주세요.</p>`; return }
  $('hsub').textContent = hhmm(hdata.ts) + ' 기준, 열려 있는 동안 1분마다 갱신';
  drawBeat();
  const open = new Set([...document.querySelectorAll('#hhealth details[open]')].map(d => d.dataset.k));
  $('hhealth').className = 'tiles';
  $('hhealth').innerHTML = hdata.health.map(r => healthRow(r).replace('<details', `<details data-k="${esc(r.key)}"${open.has(r.key) ? ' open' : ''}`)).join('');
  let prev = '';
  // the same action back to back folds into one row with a count; opening it lists each step
  const groups = [];
  for (const x of hdata.steps) { const g = groups.at(-1); if (g && g[0].action === x.action) g.push(x); else groups.push([x]) }
  $('hsteps').innerHTML = groups.map((g, i) => { const x = g[0], [label, k] = act(x.action), t = hhmm(x.ts), show = t !== prev; prev = t;
    return `<details class="step${i >= 6 ? ' more' : ''}"><summary><time>${show ? t : ''}</time><i class="c-${k}"></i><b>${esc(label)}${g.length > 1 ? ` <small>×${g.length}</small>` : ''}</b><span>${esc(x.thought)}</span></summary>` +
      g.map(y => `<p>${g.length > 1 ? `<small>${hhmm(y.ts)}</small> ` : ''}${esc(y.thought)}${y.why ? '<br>이유: ' + esc(y.why) : ''}</p>`).join('') +
      `<p><small>${esc(x.action)}</small></p></details>` }).join('') + moreBtn(groups.length - 6);
  wireMore($('hsteps'));
  const top = Math.sqrt(Math.max(1, ...hdata.tools.map(t => t.uses || 0)));
  $('htools').innerHTML = hdata.tools.map(t => `<div class="tl"><span title="${esc(t.name)}"><i class="c-${act(t.name)[1]}"></i>${esc(act(t.name)[0])}</span>` +
    `<em style="--w:${Math.max(3, 100 * Math.sqrt(t.uses || 0) / top)}%"></em><b>${num(t.uses)}</b>` +
    `<small>${t.fails ? `<u>실패 ${num(t.fails)}</u> ` : ''}${rel(t.last)}</small></div>`).join('');
  drawChanges();
}
function drawChanges() {
  $('hfilter').innerHTML = Object.entries(KINDS).map(([k, v]) => `<button type="button" class="chip${k === hkind ? ' on' : ''}" data-k="${k}" aria-pressed="${k === hkind}">${v}</button>`).join('');
  $('hfilter').querySelectorAll('button').forEach(b => b.onclick = () => { hkind = b.dataset.k; drawChanges() });
  const rows = (hdata ? hdata.changes : []).filter(c => hkind === 'all' || c.kind === hkind);
  const line = (x, sign) => `<li class="${sign === '+' ? 'add' : 'del'}">${esc(x)}</li>`;
  $('hchanges').innerHTML = rows.length ? rows.slice(0, 40).map((c, i) => { const ls = (c.added || []).map(x => line(x, '+')).concat((c.removed || []).map(x => line(x, '-')));
    return `<details class="chg k-${esc(c.kind)}${i >= 6 ? ' more' : ''}"><summary><b>${esc(c.title || '')}</b><small>${esc(KINDS[c.kind] || c.kind)}, ${rel(c.ts)}</small>` +
      `<span>${ls.length} 줄 바뀜</span></summary><ul>${ls.join('')}</ul></details>` }).join('') + moreBtn(Math.min(40, rows.length) - 6)
    : '<p class="none">아직 없습니다. 메모리와 스킬은 현황 서버가 켜진 뒤의 변경부터 쌓입니다.</p>';
  wireMore($('hchanges'));
}
// Tools (GET /owner/tools): what each tool is for, what it may touch, how it has been doing, its versions and failures.
const TOOL_DESC = {market_call: '시장 순위, 주문, 도매, 포럼을 읽기만 합니다', recall: '가게 파일과 손님 기록을 찾아 읽습니다',
  memory: '에이전트 메모(notes.md)의 섹션을 고칩니다', card_writer: '진열 카드를 다시 쓰고 포럼에 5분 간격으로 올립니다',
  review_slice: '벤치마크 격차, 응대기 소스, 사건 기록을 잘라 봅니다', stock_and_price: '시세 중간값으로 가격을 갱신하고 타임세일을 적용합니다',
  status: '실행 시작 때 퍼널, 정산, 잔고, 재고, 한도를 한 번에 확인합니다', a2a_handler: '손님 문의에 답하고 결제서를 발급합니다',
  pay_guard: '한도와 시세를 확인한 뒤 도매 매입을 결제합니다', settle_trace: '발급한 결제서 전후의 판매, 폐기 기록을 찾습니다',
  wholesale_card: '시장 기관(정산, 주문, 도매, 포럼)의 카드를 읽습니다', handler_recovery_scan: '응대기 복구용 파일 후보를 찾습니다 (읽기 전용)'};
const ACCESS = {read: ['읽기 전용', 'b-mute'], write: ['파일 쓰기', 'b-pri'], pay: ['송금 가능', 'b-warn']};
let tdata = null;
async function loadTools() {
  try { tdata = await deskCall('tools') } catch (e) { tdata = tdata || {error: e.message || String(e)} }
  drawTools();
}
function drawTools() {
  if (!tdata) { $('tlist').innerHTML = skel(4); return }
  if (tdata.error && !tdata.tools) { $('tlist').innerHTML = `<p class="none">도구 목록을 읽지 못했습니다: ${esc(tdata.error)}</p>`; return }
  const all = tdata.tools, q = $('tq').value.trim().toLowerCase(), now = Date.now() / 1000;
  const bad = all.filter(t => t.state !== 'ok').length;
  $('tsub').textContent = `등록된 도구 ${all.length}개 · ${hhmm(tdata.ts)} 기준`;
  $('tsum').innerHTML = `<div class="tsum"><div><small>사용 가능</small><b>${all.length - bad}</b></div>` +
    `<div><small>점검 필요</small><b style="color:${bad ? 'var(--warn)' : 'inherit'}">${bad}</b></div>` +
    `<div><small>최근 1시간 실행</small><b>${all.filter(t => t.last && now - t.last < 3600).length}</b></div></div>`;
  const rows = all.filter(t => !q || (t.name + act(t.name)[0] + (TOOL_DESC[t.name] || '') + t.description).toLowerCase().includes(q));
  $('tlist').innerHTML = rows.length ? rows.map(t => {
    const [label, k] = act(t.name), [al, ac] = ACCESS[t.access] || ACCESS.read, rate = t.uses ? Math.round(100 * (t.uses - t.fails) / t.uses) : null;
    const st = t.state === 'ok' ? (t.last && now - t.last < 120 ? ['방금 실행', 'b-ok'] : ['사용 가능', 'b-ok']) : ['점검 필요', 'b-warn'];
    return `<details class="tcard"><summary><span class="ti"><i class="c-${k}" style="width:10px;height:10px;border-radius:50%"></i></span>` +
      `<span class="tn"><b>${esc(label)}</b><code>${esc(t.name)}${t.version ? ' · v' + esc(t.version) : ''}</code><p>${esc(TOOL_DESC[t.name] || t.description)}</p></span>` +
      `<span class="tst"><span class="badge2 ${st[1]}">${st[0]}</span><span class="badge2 ${ac}">${al}</span></span>` +
      `<span class="tfoot"><span>${num(t.uses)}회 호출</span>${rate != null ? `<span>성공률 ${rate}%</span>` : ''}<span>최근 ${rel(t.last)}</span>${t.errors.length ? `<span style="color:var(--fail)">최근 오류 ${t.errors.length}건</span>` : ''}</span></summary>` +
      `<div class="tdet"><div><h5>원래 설명</h5>${esc(t.description || '-')}</div>` +
      `<div><h5>권한과 영향 범위</h5><ul><li>${al}${t.pay_limit ? `, 1회 최대 ${num(t.pay_limit)} 크레딧` : ''}</li>` +
        `<li>네트워크: ${t.network.length ? esc(t.network.join(', ')) : '없음'}</li><li>쓰는 파일: ${t.write.length ? esc(t.write.join(', ')) : '없음'}</li></ul></div>` +
      `<div><h5>버전 기록 (${t.versions.length})</h5>${t.versions.length ? '<ul>' + t.versions.map(v => `<li><time>${new Date(v.ts * 1000).toLocaleString('ko-KR', {month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit', hour12: false})}</time>` +
        `<span>v${esc(v.version)} · ${v.passed ? '<span style="color:var(--ok)">테스트 통과</span>' : `<span style="color:var(--fail)">테스트 실패</span>${v.error ? ': ' + esc(v.error) : ''}`}</span></li>`).join('') + '</ul>' : '<p class="none">기록 없음</p>'}</div>` +
      `<div><h5>최근 오류</h5>${t.errors.length ? '<ul>' + t.errors.slice().reverse().map(e => `<li><time>${hhmm(e.ts)}</time><span>${esc(e.error)}</span></li>`).join('') + '</ul>' : '<p class="none">최근 600단계 안에 실패한 호출이 없습니다</p>'}</div></div></details>`;
  }).join('') : '<p class="none">맞는 도구가 없습니다.</p>';
}
