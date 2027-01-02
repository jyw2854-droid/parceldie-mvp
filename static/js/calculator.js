/* DIM weight & box size optimizer UI (landing hero + /dim-weight-calculator). */
(function () {
  'use strict';
  var form = document.getElementById('dimForm');
  if (!form) return;
  var KO = (window.PD && window.PD.lang === 'ko') || (document.documentElement.lang || '').toLowerCase() === 'ko';
  function T(en, ko) { return KO ? ko : en; }
  // 2026-12-28 P3 microcopy + unit labels. KO price comes from the server-rendered data attribute
  // (ko_price_display = "$4 (VAT 포함)"); never hardcode "$5" on the Korean page.
  var KO_PRICE = form.getAttribute('data-ko-price') || '$4 (VAT 포함)';
  var DIM_MM = { mm: 1, cm: 10, 'in': 25.4 };
  var WEIGHT_G = { g: 1, kg: 1000, oz: 28.349523125, lb: 453.59237 };
  var UNIT_KEY = 'parceldie.unit';
  var WUNIT_KEY = 'parceldie.calc_wunit';
  // 2026-12-29 "diagnosis free, cure paid": the result above (billable weight, savings, volume
  // reduction %) is free; the exact right-sized inside/outside dimensions and the 1:1 dieline are
  // the paid unlock — the same $5 Single Dieline Pass (14-day file-defect guarantee).
  var P3_LOCK_EN = 'Your billable weight and savings are free. The exact right-sized size (inside + outside, with the clearance and board you chose above) and its production dieline are one $5 pass: it reveals the exact size, opens it pre-filled in the 3D fold preview, and downloads the clean 1:1 file.';
  var P3_LOCK_KO = '과금 무게와 절감액은 무료입니다. 위에서 고른 여유(clearance)와 원지 두께로 계산된 정확한 추천 내경·외경과 도면 파일은 ' + KO_PRICE + ' 1회권입니다: 결제 후 정확한 치수가 열리고 3D 접기 미리보기에 채워지며, 깨끗한 1:1 파일을 내려받습니다.';
  var P3_OPEN_EN = 'Your exact right-sized inside dimensions open pre-filled in the dieline generator: 2D, 3D fold preview and fit check are free; your pass covers the clean 1:1 files when the fit is right.';
  var P3_OPEN_KO = '위에서 고른 여유(clearance)와 원지 두께로 계산된 정확한 추천 내경이 도면 생성기에 미리 채워져 열립니다. 2D·3D 접기 미리보기와 핏 확인은 무료이고, 1:1 깨끗한 파일은 보유하신 이용권으로 받습니다.';
  var LOCK_LEGAL_EN = 'SVG · PDF · DXF · Illustrator-compatible .ai, 1:1 scale · 14-day file-defect guarantee · $5 Launch Event price (regional discount applied automatically at checkout) — until 24 January 2027 (UTC). Always cut a physical dummy with your actual board before production.';
  var LOCK_LEGAL_KO = 'SVG · PDF · DXF · 일러스트레이터 호환 .ai, 1:1 실척 · 14일 파일 결함 보장 · 1회 결제 ' + KO_PRICE + ' · 런칭가 2027-01-24 UTC까지. 양산 전 반드시 실제 원지로 더미를 먼저 접어 확인하세요.';
  var UNLOCK_LABEL_EN = 'Unlock optimal box size & 1:1 dieline — $5 one-time';
  var UNLOCK_LABEL_KO = '최적 박스 치수 & 1:1 도면 잠금 해제 — ' + KO_PRICE + ' 1회 결제';
  var EXPORT_NOTE_EN = 'Dieline files export at exact 1:1 true scale in mm (25.4 mm = 1 in), whatever unit you enter above.';
  var EXPORT_NOTE_KO = '도면 파일은 위에서 고른 단위와 관계없이 항상 정확한 1:1 실척 mm(25.4 mm = 1 in)로 내보내집니다.';
  // 2026-12-30 Chairman Directive #2: value proof right above the pay button — the concrete
  // $ saving (the visitor's own $/order · $/month from their rate × the weight saved, else the
  // clearly labelled example) + print-shop / die-maker readiness. Free view only: no optimal
  // box size and no /dieline/ link — this is the value proof, not the answer.
  var PROOF_FORMAT_EN = '1:1 real-scale SVG · PDF · DXF · .ai (separate CUT / CREASE / BLEED layers, print-shop & CAD ready — cut a physical dummy first)';
  var PROOF_FORMAT_KO = '1:1 실척 SVG · PDF · DXF · .ai (CUT / CREASE / BLEED 레이어 분리, 인쇄소·CAD 바로 사용 — 실제 더미 먼저 접어 확인)';
  var PROOF_EXAMPLE_EN = '$2/order · $1,000/mo @ 500 orders';
  var PROOF_EXAMPLE_KO = '$2/주문 · $1,000/월 @ 500건';
  // 2026-12-30 (irresistible payback + zero-risk proof) — break-even payback ceil(pass price ÷
  // $ saved per order), the existing 14-day file-defect guarantee (same scope as /refund — no
  // wider promise), and a direct link to the EXISTING free fixed-size layered sample file
  // (no user-custom free dieline, no optimal box dims). Display-only price: EN launch price,
  // KR parsed from the server-rendered local display price — Paddle prices untouched.
  var PROOF_PASS_PRICE = (function () {
    var m = String(KO ? KO_PRICE : '$5').replace(/,/g, '').match(/[0-9]+(\.[0-9]+)?/);
    return m ? parseFloat(m[0]) : 5;
  })();
  var PROOF_EXAMPLE_RATE = 2;
  var PROOF_GUARANTEE_EN = 'File won\'t open at your print shop? Full refund or free fix within 14 days.';
  var PROOF_GUARANTEE_KO = '인쇄소에서 파일 안 열리면 14일 안에 무료 수정 또는 전액 환불.';
  var PROOF_SAMPLE_SVG = '/api/sample/mailer-box-layered.svg';
  var PROOF_SAMPLE_PDF = '/api/sample/mailer-box-layered.pdf';
  var PROOF_SAMPLE_LEAD_EN = 'Before you pay: open a real layered sample — CUT / CREASE layers, fixed 200 × 150 × 50 mm mailer box (not your size):';
  var PROOF_SAMPLE_LEAD_KO = '결제 전 실제 레이어 확인 — CUT / CREASE 레이어, 고정 200 × 150 × 50 mm 메일러 박스(내 치수 아님):';
  function withLang(href) {
    if (!KO || /[?&]lang=/.test(href)) return href;
    return href + (href.indexOf('?') >= 0 ? '&' : '?') + 'lang=ko';
  }
  function ruleLineKo(r) {
    var c = r.carrier || {};
    var d = c.divisor;
    var unit = String(c.divisor_unit || '');
    var metric = unit.indexOf('cm') === 0;
    var step = c.step;
    var stepTxt = (step === undefined || step === null) ? '' : String(step);
    if (metric) {
      return T('', '') + 'DIM = 부피 ÷ ' + d + ' cm³/kg · 치수 반올림 없음 · 무게 ' + stepTxt + ' kg 단위로 올림 · 과금 = max(실제, DIM)';
    }
    var rnd = (c.dim_round === 'ceil_in') ? '각 변을 다음 1인치로 올림' : '치수 반올림 없음';
    return 'DIM = 반올림 부피 ÷ ' + d + ' in³/lb · ' + rnd + ' · 무게 ' + stepTxt + ' lb 단위로 올림 · 과금 = max(실제, DIM)';
  }
  var VOL_KO = { inner: '내부 용적', outer_actual: '실제 바깥 용적', carrier_rounded: '택배사 반올림 용적' };
  var KO_DISCLAIMER = '2026년 공개된 택배사 정가 부피무게 계산식을 사용한 추정치입니다. 협의 계약 요율, 정가·일반 요율, 실제 택배사 스캔에 따라 달라질 수 있습니다.';
  var resultsEl = document.getElementById('dimResults');
  var $ = function (id) { return document.getElementById(id); };
  var els = {
    L: $('dimL'), W: $('dimW'), H: $('dimH'), unit: $('dimUnit'),
    weightValue: $('weightValue'), weightUnit: $('weightUnit'),
    padding: $('padding'), paddingOut: $('paddingOut'),
    carrier: $('carrier'), boardT: $('boardT'),
    boxTare: $('boxTare'), boxStyle: $('boxStyle'), padWeight: $('padWeight'), tapeAllow: $('tapeAllow'),
    rate: $('dimRate'), monthly: $('dimMonthly')
  };
  function optNum(el) {
    if (!el) return null;
    var raw = String(el.value == null ? '' : el.value).trim();
    if (raw === '') return null;
    var v = parseFloat(raw);
    return isFinite(v) && v >= 0 ? v : null;
  }
  var STRUCT_NAMES = {
    'mailer-box': 'Mailer Box · FEFCO 0427',
    'rsc-shipping-box': 'RSC Shipping Box · FEFCO 0201',
    'tuck-end-carton': 'Reverse Tuck End Carton',
    'snap-lock-bottom': 'Snap-Lock 1-2-3 Bottom Box',
    'pillow-box': 'Pillow Box'
  };
  var KO_STRUCT_NAMES = {
    'mailer-box': '메일러 박스 · FEFCO 0427',
    'rsc-shipping-box': 'RSC 택배 박스 · FEFCO 0201',
    'tuck-end-carton': '리버스 텍 단상자',
    'snap-lock-bottom': '스냅락 1-2-3 바닥 박스',
    'pillow-box': '필로우 박스'
  };
  var lastRes = null;
  var timer = null;
  var lastSig = null;

  // 2026-12-28 measurement gap (G5): dim_calc_completed was only wired on the home hero wedge
  // (wedge.js). /dim-weight-calculator completions now report the same event with page='calculator'
  // so the admin metrics can tell the calculator apart from the home widget. Only a real user
  // action (submit / input / change) counts; the initial automatic run on page load does not.
  function track(ev) {
    try { if (window.PD && typeof window.PD.track === 'function') window.PD.track(ev, { page: 'calculator' }); } catch (e) { /* ignore */ }
  }

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  function num(v, d) {
    if (v === null || v === undefined || isNaN(v)) return '—';
    var n = Number(v);
    var s = n.toFixed(d === undefined ? 1 : d);
    if (d === undefined) s = String(Math.round(n * 100) / 100);
    return s.replace(/\.0+$/, '').replace(/(\.\d*?)0+$/, '$1');
  }
  function mm(v) { return num(v, 1); }
  function moneyFmt(v) {
    var r = Math.round(Math.max(0, Number(v) || 0) * 100) / 100;
    var whole = Math.abs(r - Math.round(r)) < 0.005;
    var parts = (whole ? String(Math.round(r)) : r.toFixed(2)).split('.');
    parts[0] = parts[0].replace(/\B(?=(\d{3})+(?!\d))/g, ',');
    return '$' + parts.join('.');
  }
  function intFmt(v) {
    return String(Math.round(Math.max(0, Number(v) || 0))).replace(/\B(?=(\d{3})+(?!\d))/g, ',');
  }
  function proofHtml(r) {
    var sav = (r && r.savings) || {};
    var u = (r && r.unit_label) || 'lb';
    var saved = Math.max(0, Number(sav.billable_weight_saved) || 0);
    var rate = els.rate ? optNum(els.rate) : null;
    var monthly = els.monthly ? optNum(els.monthly) : null;
    var label, value, basis;
    if (saved > 0.001 && rate !== null && rate > 0) {
      var perOrder = saved * rate;
      var rateIsExample = Math.abs(rate - 2) < 0.005;
      label = rateIsExample ? T('Example rate $2 — edit your rate above', '예시 요율 $2 기준 — 위에서 내 요율로 수정')
        : T('Your saving at your rate', '내 요율 기준 절감액');
      value = moneyFmt(perOrder) + T('/order', '/주문');
      if (monthly !== null && monthly > 0) {
        value += ' · ' + moneyFmt(perOrder * monthly) + T('/mo @ ' + intFmt(monthly) + ' orders', '/월 @ ' + intFmt(monthly) + '건');
      } else {
        value += T(' — add monthly shipments for $/month', ' — 월 발송량 입력 시 월 절감액');
      }
      basis = T((rateIsExample ? 'at the $2 example rate' : 'at your ' + moneyFmt(rate) + '/' + u + ' rate') + ' × ' + num(saved) + ' ' + u + ' saved per parcel — edit your rate above',
                (rateIsExample ? '예시 요율 $2' : '내 요율 ' + moneyFmt(rate) + '/' + u) + ' × 건당 ' + num(saved) + ' ' + u + ' 절감 기준 — 위에서 요율을 고쳐 보세요');
    } else {
      label = (rate === null || rate <= 0)
        ? T('Example saving — enter your rate above for yours', '예시 절감액 — 위에 요율을 입력하면 내 금액')
        : T('Example saving — no billable-weight saving at your current weight', '예시 절감액 — 현재 조건에서는 과금 무게 절감 없음');
      value = T(PROOF_EXAMPLE_EN, PROOF_EXAMPLE_KO);
      basis = T('1 lb saved × $2/lb, 500 parcels/mo', '1 lb 절감 × $2/lb, 월 500건 기준');
    }
    // Break-even payback: how many parcels of this saving pay for the pass — ceil(pass ÷ $/order).
    // Dynamic with the visitor's own $/order; otherwise the labelled $2/order example.
    var perOrderSaved = null;
    if (saved > 0.001 && rate !== null && rate > 0) perOrderSaved = saved * rate;
    var paybackN = Math.max(1, Math.ceil(PROOF_PASS_PRICE / (perOrderSaved !== null ? perOrderSaved : PROOF_EXAMPLE_RATE) - 1e-9));
    var paybackHead = T('Pays for itself in ' + paybackN + (paybackN === 1 ? ' parcel' : ' parcels'),
                        '딱 ' + paybackN + '건만 줄여도 바로 본전');
    var paybackBasis = perOrderSaved !== null
      ? T('$' + PROOF_PASS_PRICE + ' pass ÷ ' + moneyFmt(perOrderSaved) + '/order saved',
          '이용권 ' + KO_PRICE + ' ÷ 주문당 ' + moneyFmt(perOrderSaved) + ' 절감')
      : T('example: $2/order → ' + paybackN + ' parcels', '예시: 주문당 $2 → ' + paybackN + '건');
    var html = '<div class="res-proof" id="dimProof">';
    html += '<p class="res-proof-savings" id="dimProofSavings"><span class="res-proof-label">' + esc(label) + '</span><strong>' + esc(value) + '</strong><span class="res-proof-basis">' + esc(basis) + '</span></p>';
    html += '<p class="res-proof-payback" id="dimProofPayback"><strong>' + esc(paybackHead) + '</strong> <span class="res-proof-basis">' + esc(paybackBasis) + '</span></p>';
    html += '<p class="res-proof-guarantee" id="dimProofGuarantee"><strong>' + esc(T(PROOF_GUARANTEE_EN, PROOF_GUARANTEE_KO)) + '</strong> <a href="' + withLang('/refund') + '">' + esc(T('Full refund policy →', '환불 정책 전체 →')) + '</a></p>';
    html += '<p class="res-proof-format" id="dimProofFormat">' + esc(T(PROOF_FORMAT_EN, PROOF_FORMAT_KO)) + '</p>';
    html += '<p class="res-proof-sample" id="dimProofSample">' + esc(T(PROOF_SAMPLE_LEAD_EN, PROOF_SAMPLE_LEAD_KO)) + ' <a href="' + PROOF_SAMPLE_SVG + '" download>' + esc(T('Sample SVG', '샘플 SVG')) + '</a> · <a href="' + PROOF_SAMPLE_PDF + '" download>PDF</a></p>';
    html += '</div>';
    return html;
  }
  function fmtInput(v) {
    if (!isFinite(v)) return '';
    return String(Math.round(v * 100) / 100);
  }
  function convertDimInputs(fromUnit, toUnit) {
    var f = (DIM_MM[fromUnit] || 1) / (DIM_MM[toUnit] || 1);
    if (!f || f === 1) return;
    [els.L, els.W, els.H].forEach(function (el) {
      var v = parseFloat(el.value);
      if (isFinite(v) && v > 0) el.value = fmtInput(v * f);
    });
  }
  function convertWeightInput(fromUnit, toUnit) {
    var f = (WEIGHT_G[fromUnit] || 1) / (WEIGHT_G[toUnit] || 1);
    if (!f || f === 1) return;
    var v = parseFloat(els.weightValue.value);
    if (isFinite(v) && v > 0) els.weightValue.value = fmtInput(v * f);
  }

  // 2027-01-02: locked preview right above the $5 unlock button — a blurred generic 2D dieline +
  // 3D box of the box style picked above (static thumbnail files only). No computed L×W×H,
  // volume or generator link from this result is read or rendered here.
  var LOCK_PREVIEW_SLUGS = { 'mailer-box': 1, 'rsc-shipping-box': 1, 'tuck-end-carton': 1 };
  var LOCK_ICON_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="4" y="11" width="16" height="10" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/></svg>';
  function lockedPreviewHtml() {
    var slug = (els.boxStyle && LOCK_PREVIEW_SLUGS[els.boxStyle.value]) ? els.boxStyle.value : 'mailer-box';
    var name = String((KO ? (KO_STRUCT_NAMES[slug] || STRUCT_NAMES[slug]) : (STRUCT_NAMES[slug] || slug)) || slug).split(' · ')[0];
    var pv = '';
    pv += '<div class="lock-preview" id="dimLockPreview">';
    pv += '<div class="lock-preview-tiles">';
    pv += '<span class="lock-tile lock-tile-3d"><img src="/static/thumbs_pbr/' + slug + '.webp" alt="" width="720" height="540" loading="lazy" decoding="async"></span>';
    pv += '<span class="lock-tile lock-tile-2d"><img src="/thumb2d/' + slug + '.svg" alt="" width="264" height="168" loading="lazy" decoding="async"></span>';
    pv += '<span class="lock-preview-badge">' + LOCK_ICON_SVG + T('Exact L×W×H &amp; 1:1 cut lines locked', '정확한 L×W×H · 1:1 칼선 잠금') + '</span>';
    pv += '</div>';
    pv += '<p class="lock-preview-note">' + T('Sample preview — a generic ' + esc(name) + ' example, not your size. Unlocks your exact box size and 1:1 dieline.', '예시 미리보기 — 일반 ' + esc(name) + ' 샘플이며 내 치수가 아닙니다. 결제하면 정확한 내 박스 치수와 1:1 도면이 열립니다.') + '</p>';
    pv += '</div>';
    return pv;
  }

    function payload() {
    var unit = els.unit.value;
    var p = {
      product: { L: parseFloat(els.L.value), W: parseFloat(els.W.value), H: parseFloat(els.H.value), unit: unit },
      weight: { value: parseFloat(els.weightValue.value), unit: els.weightUnit.value },
      padding_mm: parseFloat(els.padding.value),
      carrier: els.carrier.value,
      board_t: parseFloat(els.boardT.value),
      box_style: els.boxStyle ? els.boxStyle.value : 'mailer-box'
      // Phase 3 §5.1: no `system` here — the carrier profile decides the divisor / unit system,
      // so the same box in mm vs in yields identical billable weight & savings (T18).
    };
    // T25: manual box tare override + optional padding / tape weight (blank = auto blank area × gsm)
    var tare = optNum(els.boxTare);
    if (tare !== null) p.box_tare_g = tare;
    var pw = optNum(els.padWeight);
    if (pw !== null) p.padding_weight_g = pw;
    var tw = optNum(els.tapeAllow);
    if (tw !== null) p.tape_allowance_g = tw;
    return p;
  }

  function schedule() {
    clearTimeout(timer);
    timer = setTimeout(function () { run(true); }, 260);
  }

  function run(userTriggered) {
    var p = payload();
    if (!(p.product.L > 0 && p.product.W > 0 && p.product.H > 0 && p.weight.value > 0)) {
      resultsEl.innerHTML = '<div class="res-error">' + T('Enter positive product length, width, height and weight.', '제품 길이 · 폭 · 높이와 무게를 0보다 크게 입력해 주세요.') + '</div>';
      return;
    }
    var sig = JSON.stringify(p);
    fetch('/api/dim/calculate', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: sig
    }).then(function (r) { return r.json().then(function (j) { return { ok: r.ok, body: j }; }); })
      .then(function (res) {
        if (!res.ok || !res.body.ok) {
          resultsEl.innerHTML = '<div class="res-error">' + esc((res.body && res.body.message) || T('Could not calculate.', '계산하지 못했습니다.')) + '</div>';
          return;
        }
        lastRes = res.body;
        render(res.body);
        if (userTriggered && sig !== lastSig) {
          lastSig = sig;
          track('dim_calc_completed');
        }
      })
      .catch(function () {
        resultsEl.innerHTML = '<div class="res-error">' + T('Network error — could not reach the calculator.', '네트워크 오류 — 계산기에 연결하지 못했습니다.') + '</div>';
      });
  }

  // 2026-12-29: "Copy result link" — share the exact inputs (size, weight, carrier, board, padding…)
  // as a query string; opening the link restores the same numbers and result immediately.
  function copyText(text) {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      return navigator.clipboard.writeText(text).then(function () { return true; }).catch(function () { return legacyCopy(text); });
    }
    return Promise.resolve(legacyCopy(text));
  }
  function legacyCopy(text) {
    try {
      var ta = document.createElement('textarea');
      ta.value = text;
      ta.setAttribute('readonly', '');
      ta.style.position = 'fixed';
      ta.style.left = '-9999px';
      ta.style.top = '0';
      document.body.appendChild(ta);
      ta.select();
      ta.setSelectionRange(0, text.length);
      var ok = false;
      try { ok = document.execCommand('copy'); } catch (e) { ok = false; }
      ta.remove();
      return ok;
    } catch (e) { return false; }
  }
  function resultParams() {
    var p = new URLSearchParams();
    p.set('L', String(els.L.value).trim());
    p.set('W', String(els.W.value).trim());
    p.set('H', String(els.H.value).trim());
    p.set('unit', els.unit.value);
    p.set('weight', String(els.weightValue.value).trim());
    p.set('wunit', els.weightUnit.value);
    p.set('padding', els.padding.value);
    p.set('carrier', els.carrier.value);
    p.set('board', els.boardT.value);
    if (els.boxStyle) p.set('box', els.boxStyle.value);
    if (els.boxTare && String(els.boxTare.value).trim() !== '') p.set('tare', String(els.boxTare.value).trim());
    if (els.padWeight && String(els.padWeight.value).trim() !== '') p.set('padw', String(els.padWeight.value).trim());
    if (els.tapeAllow && String(els.tapeAllow.value).trim() !== '') p.set('tape', String(els.tapeAllow.value).trim());
    if (els.rate && String(els.rate.value).trim() !== '') p.set('rate', String(els.rate.value).trim());
    if (els.monthly && String(els.monthly.value).trim() !== '') p.set('monthly', String(els.monthly.value).trim());
    if (KO) p.set('lang', 'ko');
    return p;
  }
  function resultUrl() {
    return window.location.origin + window.location.pathname + '?' + resultParams().toString();
  }
  function copyResultLink() {
    var url = resultUrl();
    window.PD_RESULT_URL = url;   // exposed for tests / manual copy fallback
    copyText(url).then(function (ok) {
      if (window.PD) {
        if (ok) window.PD.toast(T('Result link copied — opens with the same inputs, weight and result.', '결과 링크를 복사했습니다 — 같은 입력값·무게로 결과가 바로 열립니다.'));
        else window.PD.toast(T('Result link: ', '결과 링크: ') + url);
      }
    });
  }
  // Read ?L=&W=&H=&unit=&weight=&wunit=&padding=&carrier=&board=&box=&tare=&padw=&tape= back into the
  // form. Returns true when any shared value was applied (saved unit preferences are then skipped).
  function applyShareParams() {
    var q;
    try { q = new URLSearchParams(window.location.search); } catch (e) { return false; }
    var applied = false;
    function numTo(el, name, floor) {
      if (!el || !q.has(name)) return;
      var raw = String(q.get(name) || '').trim();
      var v = parseFloat(raw);
      var lo = (floor === undefined) ? 0.01 : floor;
      if (raw === '' || !isFinite(v) || v < lo) return;
      el.value = String(v);
      applied = true;
    }
    function pick(el, name) {
      if (!el || !q.has(name)) return;
      var val = String(q.get(name) || '').trim().toLowerCase();
      var ok = Array.prototype.some.call(el.options, function (o) { return o.value.toLowerCase() === val; });
      if (ok) { el.value = val; applied = true; }
    }
    numTo(els.L, 'L'); numTo(els.W, 'W'); numTo(els.H, 'H');
    numTo(els.weightValue, 'weight');
    pick(els.unit, 'unit');
    pick(els.weightUnit, 'wunit') || pick(els.weightUnit, 'weight_unit');
    if (els.padding && q.has('padding')) {
      var pad = parseFloat(q.get('padding'));
      if (isFinite(pad) && pad >= 0 && pad <= 50) {
        els.padding.value = String(Math.round(pad));
        if (els.paddingOut) els.paddingOut.textContent = Math.round(pad) + ' mm';
        applied = true;
      }
    }
    pick(els.carrier, 'carrier');
    pick(els.boardT, 'board');
    pick(els.boxStyle, 'box');
    numTo(els.boxTare, 'tare', 0);
    numTo(els.padWeight, 'padw', 0);
    numTo(els.tapeAllow, 'tape', 0);
    numTo(els.rate, 'rate', 0);
    numTo(els.monthly, 'monthly', 0);
    return applied;
  }

  function render(r) {
    var u = r.unit_label;
    var snug = r.snug, big = r.oversize, sav = r.savings;
    // 2026-12-29 "diagnosis free, cure paid": free view (dims_locked) hides the box sizes in the
    // DOM; a visitor with an active paid pass receives the unlocked result (dims_locked:false).
    var locked = !!r.dims_locked;
    // 2026-12-28 unit consistency: the result dimensions are shown in the dimension unit the
    // visitor selected (mm / cm / in) — header and values always carry the same unit.
    var du = String((r.product && r.product.unit) || els.unit.value || 'mm').toLowerCase();
    if (du !== 'in' && du !== 'cm') du = 'mm';
    var df = DIM_MM[du] || 1;
    var ddec = du === 'mm' ? 1 : (du === 'cm' ? 1 : 2);
    var dimN = function (vmm) { return num(Number(vmm) / df, ddec); };
    var dimsTxt = function (o) { return dimN(o.L) + ' × ' + dimN(o.W) + ' × ' + dimN(o.H); };
    var dimTxt = function (v) { return v === null || v === undefined ? T('not applied', '적용 안 됨') : (num(v) + ' ' + u); };
    var html = '';
    html += '<div class="res-head' + (locked ? ' is-locked' : '') + '">';
    if (locked) {
      html += '<div><div class="res-label">' + T('Right-sized box · billable', '딱 맞는 박스 · 과금 무게') + '</div><div class="res-size" id="dimLockedSize">' + num(snug.billable_weight) + ' ' + u + '</div>';
      html += '<div class="res-outer">' + T('Exact inside & outside size 🔒 in the ', '정확한 안치수·바깥 치수는 🔒 ') + T('$5 pass', KO_PRICE + ' 이용권') + ' · ' + num(Number(r.product.board_t) / df, 2) + ' ' + du + T(' board', ' 원지') + '</div></div>';
    } else {
      html += '<div><div class="res-label">' + T('Recommended snug box · inside', '추천 딱 맞는 박스 · 안치수') + '</div><div class="res-size">' + dimsTxt(snug.inner) + ' ' + du + '</div>';
      html += '<div class="res-outer">' + T('Outside ', '바깥 치수 ') + dimsTxt(snug.outer) + ' ' + du + ' · ' + num(Number(r.product.board_t) / df, 2) + ' ' + du + T(' board · fill ', ' 원지 · 충진율 ') + num(snug.fill_pct, 1) + '%</div></div>';
    }
    html += '<span class="pill pill-green">' + esc(r.carrier.short) + ' · ' + T('divisor ', '배수 ') + esc(r.carrier.divisor) + ' ' + esc(r.carrier.divisor_unit) + '</span>';
    html += '</div>';

    html += '<div class="res-nums">';
    html += '<div class="res-num"><span>' + T('Actual weight', '실제 무게') + '</span><strong>' + num(snug.actual_weight) + ' ' + u + '</strong></div>';
    html += '<div class="res-num"><span>' + T('DIM weight', '부피무게(DIM)') + '</span><strong>' + dimTxt(snug.dim_weight) + '</strong></div>';
    html += '<div class="res-num is-bill"><span>' + T('Billable weight', '과금 무게') + '</span><strong>' + num(snug.billable_weight) + ' ' + u + '</strong></div>';
    html += '</div>';

    html += '<table class="res-cmp"><thead><tr><th>' + T('Box', '박스') + '</th><th>' + T('Inside (' + du + ')', '안치수 (' + du + ')') + '</th><th class="num">' + T('DIM weight (' + u + ')', '부피무게 (' + u + ')') + '</th><th class="num">' + T('Billable (' + u + ')', '과금 무게 (' + u + ')') + '</th></tr></thead><tbody>';
    if (locked) {
      // Review §2-3(a): one size row is locked — today's box (the next stock size up we compare
      // against) first, then the right-sized box; billable & DIM weights stay free.
      html += '<tr><td>' + T('Your box today (next size up)', '지금 박스 (다음 규격)') + '</td><td><span class="res-locked-cell" id="dimLockedCell">🔒 ' + T('Size in the $5 pass', '치수는 ' + KO_PRICE + ' 이용권') + '</span></td><td class="num">' + dimTxt(big.dim_weight) + '</td><td class="num">' + num(big.billable_weight) + ' ' + u + '</td></tr>';
      html += '<tr class="is-snug"><td>' + T('Right-sized box', '딱 맞는 박스') + '</td><td><span class="res-locked-cell">🔒 ' + T('Size in the $5 pass', '치수는 ' + KO_PRICE + ' 이용권') + '</span></td><td class="num">' + dimTxt(snug.dim_weight) + '</td><td class="num">' + num(snug.billable_weight) + ' ' + u + '</td></tr>';
    } else {
      html += '<tr class="is-snug"><td>' + T('Recommended snug box', '추천 딱 맞는 박스') + '</td><td>' + dimsTxt(snug.inner) + '</td><td class="num">' + dimTxt(snug.dim_weight) + '</td><td class="num">' + num(snug.billable_weight) + ' ' + u + '</td></tr>';
      html += '<tr><td>' + T('Next stock box · ', '다음 규격 박스 · ') + esc(big.label) + '</td><td>' + dimsTxt(big.inner) + '</td><td class="num">' + dimTxt(big.dim_weight) + '</td><td class="num">' + num(big.billable_weight) + ' ' + u + '</td></tr>';
    }
    html += '</tbody></table>';

    // savings banner
    html += '<div class="res-savings">';
    if (sav.billable_weight_saved > 0.001) {
      if (KO) {
        html += '딱 맞는 박스로 줄이면 과금 무게가 <strong>' + num(big.billable_weight) + ' → ' + num(snug.billable_weight) + ' ' + u + '</strong> 로 줄어듭니다 (약 ' + num(sav.billable_pct_saved, 1) + '% 절감, 1건당 ' + num(sav.billable_weight_saved) + ' ' + u + ' 절약).';
      } else {
        html += 'Shrinking to the snug box cuts billable weight <strong>' + num(big.billable_weight) + ' → ' + num(snug.billable_weight) + ' ' + u + '</strong> (' + num(sav.billable_pct_saved, 1) + '% less, ' + num(sav.billable_weight_saved) + ' ' + u + ' saved per parcel).';
      }
    } else {
      html += T('At this actual weight the billable weight is unchanged (', '현재 실제 무게 기준으로는 과금 무게가 그대로입니다 (') + num(snug.billable_weight) + ' ' + u + ').';
      if (sav.dim_pct_saved) html += T(' DIM weight still drops <strong>', ' 부피무게는 <strong>') + num(sav.dim_pct_saved, 1) + T('%</strong> — that is headroom for heavier orders.', '%</strong> 줄어듭니다 — 더 무거운 주문을 위한 여유분입니다.');
    }
    if (sav.volume_pct_saved) html += T(' Box volume −', ' 박스 부피 −') + num(sav.volume_pct_saved, 1) + T('% (less board, less void fill).', '% (골판지·완충재 절약).');
    if (snug.tier) {
      html += ' <br>' + T('Amazon size tier: <strong>', 'Amazon 크기 등급: <strong>') + esc(snug.tier) + '</strong>' + (sav.tier_change ? T(' (vs ' + esc(big.tier) + ' for the big box — tier saved!)', ' (큰 박스 ' + esc(big.tier) + ' 대비 — 등급 한 단계 절감!)') : T(' (same as the big box)', ' (큰 박스와 동일)')) + '.';
    }
    if (snug.cubic_tier) {
      html += ' <br>' + T('USPS Priority Mail Cubic tier: <strong>', 'USPS Priority Mail Cubic 구간: <strong>') + esc(snug.cubic_tier) + '</strong>' + (sav.cubic_change && big.cubic_tier ? T(' (vs ' + esc(big.cubic_tier) + ')', ' (기존 ' + esc(big.cubic_tier) + ')') : '');
    }
    html += '</div>';

    // 2026-12-29 conversion block (chairman directive): the savings number stays on top, then
    // ONE aligned action block. Free view (dims_locked): primary = "Unlock optimal box size &
    // 1:1 dieline — $5 one-time" (opens the existing $5 Single Dieline Pass payDialog) +
    // "Copy result link" (inputs only). Pass active (unlocked): the pre-filled generator link.
    var links = r.links || {};
    var opts = Object.keys(links).map(function (k) {
      return '<option value="' + esc(k) + '">' + esc(KO ? (KO_STRUCT_NAMES[k] || STRUCT_NAMES[k] || k) : (STRUCT_NAMES[k] || k)) + '</option>';
    }).join('');
    var firstKey = Object.keys(links)[0];
    var defaultHref = withLang(links['mailer-box'] || '/dielines');
    var shareBtn = '<button type="button" class="btn btn-ghost res-share-btn" id="dimShareBtn" title="' + T('Copy a link that opens this calculator with the same inputs, weight and result — no login needed', '같은 입력값·무게로 이 계산 결과를 여는 링크 복사 — 로그인 불필요') + '">' +
      '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 3l8 4.5v9L12 21l-8-4.5v-9L12 3z"/><path d="M4 7.5l8 4.5 8-4.5"/><path d="M12 12v9"/></svg>' +
      '<span>' + T('Copy result link', '결과 링크 복사') + '</span></button>';
    html += '<div class="res-actions" id="dimActions">';
    if (locked) {
      var unlockLabel = (r.unlock && r.unlock.label) || T(UNLOCK_LABEL_EN, UNLOCK_LABEL_KO);
      // 2026-12-30 Chairman Directive #2: value proof (saving + print-shop readiness) sits
      // directly ABOVE the pay button so the visitor sees what the $5 pass is worth before paying.
      html += proofHtml(r);
      // 2027-01-02: blurred generic 2D dieline + 3D box preview, directly above the pay button.
      html += lockedPreviewHtml();
      html += '<div class="res-cta">';
      html += '<button type="button" class="btn btn-kraft btn-lg res-primary-cta" id="dimUnlockBtn" data-tier="single">' + esc(unlockLabel) + '</button>';
      html += '</div>';
      html += '<div class="res-action-row">' + shareBtn + '</div>';
      html += '<p class="res-cta-pre" id="dimCtaPre">' + esc(T(P3_LOCK_EN, P3_LOCK_KO)) + '</p>';
      html += '<p class="res-export-note" id="dimExportNote">' + esc(T(LOCK_LEGAL_EN, LOCK_LEGAL_KO)) + '</p>';
      html += '<p class="res-export-note">' + esc(T(EXPORT_NOTE_EN, EXPORT_NOTE_KO)) + '</p>';
    } else {
      html += '<div class="res-cta">';
      html += '<select id="dimStructure" aria-label="' + T('Dieline structure', '도면 구조') + '">' + opts + '</select>';
      html += '<a class="btn btn-kraft btn-lg res-primary-cta" id="dimGenLink" href="' + esc(defaultHref) + '">' + T('Generate dieline for this box →', '이 박스 도면 만들기 →') + '</a>';
      html += '</div>';
      html += '<div class="res-action-row">' + shareBtn + '</div>';
      html += '<p class="res-cta-pre" id="dimCtaPre">' + esc(T(P3_OPEN_EN, P3_OPEN_KO)) + '</p>';
      html += '<p class="res-export-note" id="dimExportNote">' + esc(T(EXPORT_NOTE_EN, EXPORT_NOTE_KO)) + '</p>';
    }
    html += '</div>';
    html += '<p class="res-rule"><strong>' + T('Rule applied:', '적용된 규칙:') + '</strong> ' + esc(KO ? ruleLineKo(r) : ((r.rule_line || '') + ' · ' + (snug.detail || r.carrier.notes || '') + ' · ' + (r.carrier.notes || ''))) + '</p>';
    // T20: three separately labelled volumes (internal cavity / actual outer / carrier rounded)
    // 2026-12-29: the volume breakdown (absolute volumes + dims) is not returned to free users;
    // the volume reduction % above stays free. Paid pass holders still see the full breakdown.
    var vols = (snug.volumes || (r.volumes && r.volumes.snug)) || null;
    if (!locked && vols) {
      html += '<div class="res-volumes" id="dimVolumes"><strong>' + T('Volume breakdown (recommended snug box)', '용적 상세 (추천 딱 맞는 박스)') + '</strong><ul>';
      ['inner', 'outer_actual', 'carrier_rounded'].forEach(function (k) {
        if (!vols[k]) return;
        if (KO) {
          var v = vols[k];
          var unitTxt = vols.unit || '';
          var txt = (VOL_KO[k] || k) + ' (' + (v.value_text || '') + ' ' + unitTxt + (k === 'carrier_rounded' && v.dims_text ? ' — ' + v.dims_text : (k === 'outer_actual' && v.dims_text ? ' — ' + v.dims_text : '')) + ')';
          html += '<li>' + esc(txt) + '</li>';
        } else if (vols[k].line) {
          html += '<li>' + esc(vols[k].line) + '</li>';
        }
      });
      html += '</ul></div>';
    }
    if (r.box_tare) {
      var ts = r.box_tare.snug, tb = r.box_tare.oversize;
      var tareTxt = function (t, fallback) {
        if (!t) return fallback;
        return esc(t.grams) + ' g' + (t.formula ? ' (' + esc(t.formula) + ')' : '');
      };
      html += '<p class="res-rule"><strong>' + T('Box tare:', '빈 박스 무게:') + '</strong> ' + T('snug ', '딱 맞는 박스 ') +
        tareTxt(ts, T('no estimate — enter a measured tare', '추정 불가 — 실측 무게를 직접 입력')) +
        (tb ? (' · ' + T('next stock ', '다음 규격 ') + tareTxt(tb, '')) : (locked ? '' : ' · ' + T('next stock ', '다음 규격 ') + T('no estimate', '추정 불가'))) +
        (r.actual_breakdown ? (T(' · actual weight incl. tare: snug ', ' · 빈 박스 포함 실제 무게: 딱 맞는 박스 ') + esc(r.actual_breakdown.snug_total_g) + ' g' + (r.actual_breakdown.oversize_total_g !== undefined && r.actual_breakdown.oversize_total_g !== null ? ' / ' + T('next ', '다음 ') + esc(r.actual_breakdown.oversize_total_g) + ' g' : '')) : '') + '</p>';
    }
    html += '<p class="res-rule">' + esc(KO ? KO_DISCLAIMER : (r.disclaimer || '')) + '</p>';

    resultsEl.innerHTML = html;
    var sel = document.getElementById('dimStructure');
    var link = document.getElementById('dimGenLink');
    if (sel && link) {
      sel.addEventListener('change', function () { link.setAttribute('href', withLang(links[sel.value] || '/dielines')); });
    }
  }

  if (resultsEl) {
    // 2026-12-28 measurement gap (G5): the DIM result CTA ("Generate dieline for this box") was
    // never counted on /dim-weight-calculator. Delegated click so it survives every re-render;
    // reported with page='calculator' to match dim_calc_completed on the same page.
    // 2026-12-29: the free CTA is now the paid unlock — same $5 Single Dieline Pass payDialog.
    resultsEl.addEventListener('click', function (e) {
      var t = e.target;
      var a = t && t.closest ? t.closest('#dimGenLink') : null;
      if (a) track('dim_open_optimal_dieline');
      var ub = t && t.closest ? t.closest('#dimUnlockBtn') : null;
      if (ub) {
        track('dim_open_optimal_dieline');
        if (window.PD && typeof window.PD.openDialog === 'function') window.PD.openDialog('single');
        else window.location.href = '/pricing';
        return;
      }
      var sb = t && t.closest ? t.closest('#dimShareBtn') : null;
      if (sb) copyResultLink();
    });
  }
  // 2026-12-29: after a successful $5 pass payment (payDialog / Paddle overlay → pass cookie
  // set), re-run the calculation so the server returns the unlocked result with the exact size
  // and the pre-filled generator link.
  if (window.PD && typeof window.PD.onPassChange === 'function') {
    window.PD.onPassChange(function (p) {
      if (p && p.active && lastRes && lastRes.dims_locked) run(false);
    });
  }

  form.addEventListener('submit', function (e) { e.preventDefault(); run(true); });
  [els.L, els.W, els.H, els.weightValue, els.boxTare, els.padWeight, els.tapeAllow].forEach(function (el) {
    if (el) el.addEventListener('input', schedule);
  });
  // 2026-12-30 Directive #2: the optional rate / monthly volume re-render the value proof.
  [els.rate, els.monthly].forEach(function (el) {
    if (el) el.addEventListener('input', schedule);
  });
  // A 'change' listener calls run(event) — the Event object is truthy, so it counts as a user
  // trigger (kept as the exact two-line listener the T22 test asserts). The initial paint below
  // calls run(false), which is never counted.
  // 2026-12-28 locale-aware defaults / saved state: the server already rendered the locale default
  // (US English = in + lb, Korean/metric = mm + g) and any explicit ?unit= / ?wunit= override. If the
  // URL did not set a unit, honour an existing saved preference (parceldie.unit, shared with the
  // generator/hero toggle) and convert the example numbers to that unit. A manual change below is
  // never overwritten.
  function qparam(name) {
    try { return (new URLSearchParams(window.location.search).get(name) || '').trim().toLowerCase(); }
    catch (e) { return ''; }
  }
  var urlUnit = qparam('unit');
  var urlWUnit = qparam('wunit') || qparam('weight_unit');
  var curUnit = els.unit.value;
  var curWUnit = els.weightUnit.value;
  // 2026-12-29: a shared result link restores its exact inputs first; saved unit preferences
  // must never overwrite the numbers that came with the link.
  var shareApplied = applyShareParams();
  if (shareApplied) { curUnit = els.unit.value; curWUnit = els.weightUnit.value; }
  if (!shareApplied && !(urlUnit in DIM_MM)) {
    try {
      var savedUnit = localStorage.getItem(UNIT_KEY);
      if ((savedUnit === 'in' || savedUnit === 'mm') && savedUnit !== curUnit) {
        convertDimInputs(curUnit, savedUnit);
        els.unit.value = savedUnit;
        curUnit = savedUnit;
        if (!(urlWUnit in WEIGHT_G)) {
          var wFollow = savedUnit === 'in' ? 'lb' : 'g';
          if (wFollow !== curWUnit) {
            convertWeightInput(curWUnit, wFollow);
            els.weightUnit.value = wFollow;
            curWUnit = wFollow;
          }
        }
      }
    } catch (e) { /* ignore storage errors */ }
  }
  if (!shareApplied && !(urlWUnit in WEIGHT_G)) {
    try {
      var savedW = localStorage.getItem(WUNIT_KEY);
      if (savedW && (savedW in WEIGHT_G) && savedW !== curWUnit) {
        convertWeightInput(curWUnit, savedW);
        els.weightUnit.value = savedW;
        curWUnit = savedW;
      }
    } catch (e) { /* ignore storage errors */ }
  }
  // Manual unit switches keep the same physical box/weight (no 330 in surprise) and remember the
  // choice. Registered before the shared change->run listener so run() sees the converted numbers.
  var lastDimUnit = els.unit.value;
  var lastWUnit = els.weightUnit.value;
  els.unit.addEventListener('change', function () {
    var to = els.unit.value;
    if (to !== lastDimUnit) {
      convertDimInputs(lastDimUnit, to);
      lastDimUnit = to;
      try { localStorage.setItem(UNIT_KEY, to === 'in' ? 'in' : 'mm'); } catch (e) { /* ignore */ }
    }
  });
  els.weightUnit.addEventListener('change', function () {
    var to = els.weightUnit.value;
    if (to !== lastWUnit) {
      convertWeightInput(lastWUnit, to);
      lastWUnit = to;
      try { localStorage.setItem(WUNIT_KEY, to); } catch (e) { /* ignore */ }
    }
  });
  [els.unit, els.weightUnit, els.carrier, els.boardT, els.boxStyle].forEach(function (el) {
    if (el) el.addEventListener('change', run);
  });
  els.padding.addEventListener('input', function () {
    els.paddingOut.textContent = els.padding.value + ' mm';
    schedule();
  });

  // Initial paint only — never counted as a calc completion.
  run(false);
})();
