/* ParcelDie hero DIM savings calculator — current box vs optimal box (ESTIMATED).
 *
 * Honesty: every dollar figure is an estimate built from the visitor's own editable rate;
 * each render carries the DIM divisor, formula and clearance assumption.
 * Telemetry: dim_calc_completed fires only on a REAL user change (never the initial demo
 * render); dim_open_optimal_dieline fires on the CTA click into the generator.
 */
(function () {
  'use strict';
  var form = document.getElementById('wedgeForm');
  if (!form) return;
  var resultsEl = document.getElementById('wedgeResults');
  var $ = function (id) { return document.getElementById(id); };
  var els = {
    prodL: $('wProdL'), prodW: $('wProdW'), prodH: $('wProdH'),
    weight: $('wWeight'), weightUnit: $('wWeightUnit'), monthly: $('wMonthly'),
    curL: $('wCurL'), curW: $('wCurW'), curH: $('wCurH'),
    clearance: $('wClearance'), style: $('wStyle'), rate: $('wRate'),
    divisor: $('wDivisor'), customDivisor: $('wCustomDivisor'), customWrap: $('wCustomWrap'),
    tare: $('wTare'), paddingW: $('wPaddingW'), tapeW: $('wTapeW')
  };
  function optNum(el) {
    if (!el) return null;
    var raw = String(el.value == null ? '' : el.value).trim();
    if (raw === '') return null;
    var v = parseFloat(raw);
    return isFinite(v) && v >= 0 ? v : null;
  }
  var UNIT_KEY = 'parceldie.unit';
  var activeBtn = document.querySelector('#dim-calculator .seg-btn.is-active');
  var state = { unit: activeBtn ? activeBtn.getAttribute('data-wunit') : 'in' };
  var timer = null;
  var lastSig = null;

  function track(ev) {
    try { if (window.PD && typeof window.PD.track === 'function') window.PD.track(ev); } catch (e) { /* ignore */ }
  }
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  function numVal(el) {
    if (!el) return NaN;
    var v = parseFloat(el.value);
    return isFinite(v) ? v : NaN;
  }
  function r2(v) { return Math.round(v * 100) / 100; }
  function r3(v) { return Math.round(v * 1000) / 1000; }

  function syncUnitUi() {
    document.querySelectorAll('#dim-calculator .seg-btn[data-wunit]').forEach(function (b) {
      var on = b.getAttribute('data-wunit') === state.unit;
      b.classList.toggle('is-active', on);
      b.setAttribute('aria-pressed', on ? 'true' : 'false');
    });
    var wl = state.unit === 'in' ? 'in' : 'mm';
    document.querySelectorAll('#dim-calculator .wu').forEach(function (e) { e.textContent = wl; });
    var rl = state.unit === 'in' ? 'lb' : 'kg';
    document.querySelectorAll('#dim-calculator .wu-rate').forEach(function (e) { e.textContent = rl; });
  }

  function syncDivisor() {
    if (els.customWrap) els.customWrap.hidden = els.divisor.value !== 'custom';
  }

  // mm <-> in: convert the dimension fields, the weight value + unit (lb<->kg, oz<->g) and the rate.
  function convertDims(from, to) {
    if (from === to) return;
    var f = to === 'mm' ? 25.4 : (1 / 25.4);
    ['prodL', 'prodW', 'prodH', 'curL', 'curW', 'curH'].forEach(function (k) {
      var v = numVal(els[k]);
      if (isFinite(v) && v > 0) els[k].value = String(r2(v * f));
    });
    var wconv = {
      lb: ['kg', 0.45359237], kg: ['lb', 1 / 0.45359237],
      oz: ['g', 28.349523125], g: ['oz', 1 / 28.349523125]
    };
    var w = wconv[els.weightUnit.value];
    if (w) {
      var wval = numVal(els.weight);
      if (isFinite(wval) && wval > 0) els.weight.value = String(r3(wval * w[1]));
      els.weightUnit.value = w[0];
    }
    var rf = to === 'mm' ? 2.2046226218 : (1 / 2.2046226218);
    var rv = numVal(els.rate);
    if (isFinite(rv) && rv >= 0) els.rate.value = String(r2(rv * rf));
    state.unit = to;
    syncUnitUi();
  }

  function payload() {
    // T24: a blank monthly volume sends null → the API hides monthly savings entirely.
    var mraw = String(els.monthly && els.monthly.value != null ? els.monthly.value : '').trim();
    var monthly = mraw === '' ? null : Math.max(0, Math.round(numVal(els.monthly) || 0));
    var p = {
      unit: state.unit,
      product: { L: numVal(els.prodL), W: numVal(els.prodW), H: numVal(els.prodH), unit: state.unit },
      weight: { value: numVal(els.weight), unit: els.weightUnit.value },
      current_box: { L: numVal(els.curL), W: numVal(els.curW), H: numVal(els.curH) },
      divisor_preset: els.divisor.value,
      clearance_in: parseFloat(els.clearance.value),
      box_style: els.style.value,
      monthly_shipments: monthly,
      rate_per_unit: Math.max(0, numVal(els.rate) || 0)
    };
    // T25: box tare override / padding / tape extras (blank = auto estimate from blank area × gsm)
    var tare = optNum(els.tare);
    if (tare !== null) p.box_tare_g = tare;
    var pw = optNum(els.paddingW);
    if (pw !== null) p.padding_weight_g = pw;
    var tw = optNum(els.tapeW);
    if (tw !== null) p.tape_allowance_g = tw;
    if (p.divisor_preset === 'custom') p.custom_divisor = numVal(els.customDivisor);
    return p;
  }

  function showError(msg) {
    resultsEl.innerHTML = '<div class="res-error">' + esc(msg) + '</div>';
  }

  function schedule() {
    clearTimeout(timer);
    timer = setTimeout(function () { run(true); }, 250);
  }

  function run(userTriggered) {
    var p = payload();
    if (!(p.product.L > 0 && p.product.W > 0 && p.product.H > 0)) {
      showError('Enter positive product length, width and height.');
      return;
    }
    if (!(p.weight.value > 0)) { showError('Enter the actual product weight.'); return; }
    if (!(p.current_box.L > 0 && p.current_box.W > 0 && p.current_box.H > 0)) {
      showError('Enter your current box length, width and height.');
      return;
    }
    if (p.divisor_preset === 'custom' && !(p.custom_divisor > 0)) {
      showError('Enter a custom DIM divisor greater than 0.');
      return;
    }
    var sig = JSON.stringify(p);
    fetch('/api/dim/savings', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: sig
    }).then(function (r) { return r.json().then(function (j) { return { ok: r.ok, body: j }; }); })
      .then(function (res) {
        if (!res.ok || !res.body.ok) {
          showError((res.body && res.body.message) || 'Could not calculate.');
          return;
        }
        render(res.body);
        if (userTriggered) {
          if (sig !== lastSig) {
            lastSig = sig;
            track('dim_calc_completed');
          }
        } else if (lastSig === null) {
          lastSig = sig; // passive demo render — never counted
        }
      })
      .catch(function () { showError('Network error — could not reach the calculator.'); });
  }

  function render(r) {
    var d = r.display, s = r.savings;
    var html = '';
    html += '<div class="wedge-verdict is-' + esc(s.verdict) + '" id="wedgeVerdict">';
    if (s.verdict === 'savings') {
      html += '<span class="wedge-verdict-tag">Estimated savings</span>';
      html += '<strong class="wedge-verdict-main">' + esc(d.saved_weight) + ' billable weight <small>(' + esc(d.saved_pct) + ' less per parcel)</small></strong>';
      // T24: only show the monthly saving when a monthly volume was entered.
      if (d.est_per_month) {
        html += '<span class="wedge-verdict-money">≈ <b>' + esc(d.est_per_order) + '/order</b> · ≈ <b>' + esc(d.est_per_month) + '/month</b> at ' + esc(d.monthly_shipments) + ' orders</span>';
      } else {
        html += '<span class="wedge-verdict-money">≈ <b>' + esc(d.est_per_order) + '/order</b> · enter monthly shipments to see a monthly estimate</span>';
      }
    } else if (s.verdict === 'larger') {
      html += '<span class="wedge-verdict-tag">No estimated DIM savings</span>';
      html += '<strong class="wedge-verdict-main">Your current box is already at or below the optimal size</strong>';
      html += '<span class="wedge-verdict-money">Optimal inside size for your product is ' + esc(d.optimal_inside) + ' — nothing to shrink.</span>';
    } else {
      html += '<span class="wedge-verdict-tag">No estimated DIM savings</span>';
      html += '<strong class="wedge-verdict-main">Billable weight stays ' + esc(d.current_billable) + '</strong>';
      html += '<span class="wedge-verdict-money">At ' + esc(d.actual_weight) + ' actual weight, DIM weight is not the driver — the billable weight does not change.</span>';
    }
    html += '</div>';

    html += '<table class="wedge-cmp"><thead><tr><th>Box</th><th>Size</th><th class="num">DIM wt</th><th class="num">Billable</th></tr></thead><tbody>';
    html += '<tr><td>Current</td><td><span class="wedge-size">' + esc(d.current_size) + '</span><small class="wedge-sub">' + esc(d.current_volume) + '</small></td>';
    html += '<td class="num">' + esc(d.current_dim) + '</td><td class="num">' + esc(d.current_billable) + '</td></tr>';
    html += '<tr class="is-opt"><td>Optimal</td><td><span class="wedge-size">' + esc(d.optimal_inside) + ' inside</span><small class="wedge-sub">' + esc(d.optimal_volume) + ' · outside ' + esc(d.optimal_outside) + '</small></td>';
    html += '<td class="num">' + esc(d.optimal_dim) + '</td><td class="num">' + esc(d.optimal_billable) + '</td></tr>';
    html += '</tbody></table>';

    html += '<a class="btn btn-kraft btn-lg wedge-cta" id="wedgeCta" href="' + esc(r.cta.href) + '" data-slug="' + esc(r.cta.slug) + '">' + esc(r.cta.label) + '</a>';
    html += '<p class="wedge-cta-micro">Print-ready SVG / PDF / DXF / AI — <strong>$5 one-time</strong>, 14-day file-defect guarantee. No subscription.</p>';
    if (r.current && r.current.fits_product === false) {
      html += '<p class="wedge-warn">Heads up: your current box is smaller than the product on at least one side — check the numbers.</p>';
    }
    // T20: three separately labelled volumes — internal cavity / actual outer / carrier rounded
    var vl = (r.display && r.display.volume_lines) || {};
    if ((vl.current && vl.current.length) || (vl.optimal && vl.optimal.length)) {
      html += '<div class="wedge-volumes" id="wedgeVolumes"><strong>Volume breakdown</strong><ul>';
      (vl.current || []).forEach(function (ln) { html += '<li><span>Current box</span> ' + esc(ln) + '</li>'; });
      (vl.optimal || []).forEach(function (ln) { html += '<li><span>Optimal box</span> ' + esc(ln) + '</li>'; });
      html += '</ul></div>';
    }
    html += '<p class="wedge-basis"><strong>Rule applied:</strong> ' + esc(r.rule_line || d.rule_line || '') + '</p>';
    html += '<p class="wedge-basis"><strong>How this is estimated:</strong> Current box ' + esc(d.formula_current) + '. Optimal box ' + esc(d.formula_optimal) + '. ' + esc(r.basis.dim_rule) + ' ' + esc(r.basis.actual) + '</p>';
    html += '<p class="wedge-basis-detail">' + esc(r.basis.clearance) + ' ' + esc(r.basis.board) + ' ' + esc(r.basis.rate) + ' ' + esc(r.basis.tare || '') + ' ' + esc(r.basis.carrier_note) + ' <strong>' + esc(d.disclaimer) + '</strong></p>';
    if (r.box_tare) {
      var tO = r.box_tare.optimal, tC = r.box_tare.current;
      html += '<p class="wedge-basis-detail"><strong>Box tare:</strong> ' +
        (tC ? ('current ' + esc(tC.grams) + ' g' + (tC.source === 'manual' ? ' (manual)' : ' (' + esc(tC.formula) + ')')) : 'current — no estimate (enter a measured tare)') + ' · ' +
        (tO ? ('optimal ' + esc(tO.grams) + ' g' + (tO.source === 'manual' ? ' (manual)' : ' (' + esc(tO.formula) + ')')) : 'optimal — no estimate (enter a measured tare)') +
        (r.actual_breakdown ? (' · actual weight incl. box tare: ' + esc(r.actual_breakdown.optimal_total_g) + ' g (optimal) / ' + esc(r.actual_breakdown.current_total_g) + ' g (current)') : '') + '</p>';
    }

    resultsEl.innerHTML = html;
  }

  form.addEventListener('submit', function (e) { e.preventDefault(); run(true); });
  [els.prodL, els.prodW, els.prodH, els.weight, els.monthly, els.curL, els.curW, els.curH, els.rate, els.customDivisor,
    els.tare, els.paddingW, els.tapeW]
    .forEach(function (el) { if (el) el.addEventListener('input', schedule); });
  [els.weightUnit, els.clearance, els.style, els.divisor].forEach(function (el) {
    if (el) el.addEventListener('change', function () { syncDivisor(); syncUnitUi(); run(true); });
  });
  document.querySelectorAll('#dim-calculator .seg-btn[data-wunit]').forEach(function (b) {
    b.addEventListener('click', function () {
      var to = b.getAttribute('data-wunit');
      if (to === state.unit) return;
      convertDims(state.unit, to);
      try { localStorage.setItem(UNIT_KEY, to); } catch (e) { /* ignore */ }
      run(true);
    });
  });
  if (resultsEl) {
    resultsEl.addEventListener('click', function (e) {
      var t = e.target;
      var a = t && t.closest ? t.closest('#wedgeCta') : null;
      if (a) track('dim_open_optimal_dieline');
    });
  }

  // Initial paint: use the generator's saved mm | in preference when one exists.
  try {
    var pref = localStorage.getItem(UNIT_KEY);
    if ((pref === 'mm' || pref === 'in') && pref !== state.unit) convertDims(state.unit, pref);
  } catch (e) { /* ignore storage errors */ }
  syncUnitUi();
  syncDivisor();
  run(false);
})();
