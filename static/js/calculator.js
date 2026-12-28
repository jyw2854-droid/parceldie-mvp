/* DIM weight & box size optimizer UI (landing hero + /dim-weight-calculator). */
(function () {
  'use strict';
  var form = document.getElementById('dimForm');
  if (!form) return;
  var KO = (window.PD && window.PD.lang === 'ko') || (document.documentElement.lang || '').toLowerCase() === 'ko';
  function T(en, ko) { return KO ? ko : en; }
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
    boxTare: $('boxTare'), boxStyle: $('boxStyle'), padWeight: $('padWeight'), tapeAllow: $('tapeAllow')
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

  function render(r) {
    var u = r.unit_label;
    var snug = r.snug, big = r.oversize, sav = r.savings;
    var dimTxt = function (v) { return v === null || v === undefined ? T('not applied', '적용 안 됨') : (num(v) + ' ' + u); };
    var html = '';
    html += '<div class="res-head">';
    html += '<div><div class="res-label">' + T('Recommended snug box · inside', '추천 딱 맞는 박스 · 안치수') + '</div><div class="res-size">' + mm(snug.inner.L) + ' × ' + mm(snug.inner.W) + ' × ' + mm(snug.inner.H) + ' mm</div>';
    html += '<div class="res-outer">' + T('Outside ', '바깥 치수 ') + mm(snug.outer.L) + ' × ' + mm(snug.outer.W) + ' × ' + mm(snug.outer.H) + ' mm · ' + num(r.product.board_t, 2) + T(' mm board · fill ', ' mm 원지 · 충진율 ') + num(snug.fill_pct, 1) + '%</div></div>';
    html += '<span class="pill pill-green">' + esc(r.carrier.short) + ' · ' + T('divisor ', '배수 ') + esc(r.carrier.divisor) + ' ' + esc(r.carrier.divisor_unit) + '</span>';
    html += '</div>';

    html += '<div class="res-nums">';
    html += '<div class="res-num"><span>' + T('Actual weight', '실제 무게') + '</span><strong>' + num(snug.actual_weight) + ' ' + u + '</strong></div>';
    html += '<div class="res-num"><span>' + T('DIM weight', '부피무게(DIM)') + '</span><strong>' + dimTxt(snug.dim_weight) + '</strong></div>';
    html += '<div class="res-num is-bill"><span>' + T('Billable weight', '과금 무게') + '</span><strong>' + num(snug.billable_weight) + ' ' + u + '</strong></div>';
    html += '</div>';

    html += '<table class="res-cmp"><thead><tr><th>' + T('Box', '박스') + '</th><th>' + T('Inside (mm)', '안치수 (mm)') + '</th><th class="num">' + T('DIM weight', '부피무게') + '</th><th class="num">' + T('Billable', '과금 무게') + '</th></tr></thead><tbody>';
    html += '<tr class="is-snug"><td>' + T('Recommended snug box', '추천 딱 맞는 박스') + '</td><td>' + mm(snug.inner.L) + '×' + mm(snug.inner.W) + '×' + mm(snug.inner.H) + '</td><td class="num">' + dimTxt(snug.dim_weight) + '</td><td class="num">' + num(snug.billable_weight) + ' ' + u + '</td></tr>';
    html += '<tr><td>' + T('Next stock box · ', '다음 규격 박스 · ') + esc(big.label) + '</td><td>' + mm(big.inner.L) + '×' + mm(big.inner.W) + '×' + mm(big.inner.H) + '</td><td class="num">' + dimTxt(big.dim_weight) + '</td><td class="num">' + num(big.billable_weight) + ' ' + u + '</td></tr>';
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

    // CTA: generate dieline
    var links = r.links || {};
    var opts = Object.keys(links).map(function (k) {
      return '<option value="' + esc(k) + '">' + esc(KO ? (KO_STRUCT_NAMES[k] || STRUCT_NAMES[k] || k) : (STRUCT_NAMES[k] || k)) + '</option>';
    }).join('');
    var firstKey = Object.keys(links)[0];
    var defaultHref = withLang(links['mailer-box'] || '/dielines');
    html += '<div class="res-cta">';
    html += '<select id="dimStructure" aria-label="' + T('Dieline structure', '도면 구조') + '">' + opts + '</select>';
    html += '<a class="btn btn-ink" id="dimGenLink" href="' + esc(defaultHref) + '">' + T('Generate dieline for this box →', '이 박스 도면 만들기 →') + '</a>';
    html += '</div>';
    html += '<p class="res-rule"><strong>' + T('Rule applied:', '적용된 규칙:') + '</strong> ' + esc(KO ? ruleLineKo(r) : ((r.rule_line || '') + ' · ' + (snug.detail || r.carrier.notes || '') + ' · ' + (r.carrier.notes || ''))) + '</p>';
    // T20: three separately labelled volumes (internal cavity / actual outer / carrier rounded)
    var vols = (snug.volumes || (r.volumes && r.volumes.snug)) || null;
    if (vols) {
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
      html += '<p class="res-rule"><strong>' + T('Box tare:', '빈 박스 무게:') + '</strong> ' + T('snug ', '딱 맞는 박스 ') +
        (ts ? (esc(ts.grams) + ' g (' + esc(ts.formula) + ')') : T('no estimate — enter a measured tare', '추정 불가 — 실측 무게를 직접 입력')) +
        ' · ' + T('next stock ', '다음 규격 ') + (tb ? (esc(tb.grams) + ' g (' + esc(tb.formula) + ')') : T('no estimate', '추정 불가')) +
        (r.actual_breakdown ? (T(' · actual weight incl. tare: snug ', ' · 빈 박스 포함 실제 무게: 딱 맞는 박스 ') + esc(r.actual_breakdown.snug_total_g) + ' g / ' + T('next ', '다음 ') + esc(r.actual_breakdown.oversize_total_g) + ' g') : '') + '</p>';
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
    resultsEl.addEventListener('click', function (e) {
      var t = e.target;
      var a = t && t.closest ? t.closest('#dimGenLink') : null;
      if (a) track('dim_open_optimal_dieline');
    });
  }

  form.addEventListener('submit', function (e) { e.preventDefault(); run(true); });
  [els.L, els.W, els.H, els.weightValue, els.boxTare, els.padWeight, els.tapeAllow].forEach(function (el) {
    if (el) el.addEventListener('input', schedule);
  });
  // A 'change' listener calls run(event) — the Event object is truthy, so it counts as a user
  // trigger (kept as the exact two-line listener the T22 test asserts). The initial paint below
  // calls run(false), which is never counted.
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
