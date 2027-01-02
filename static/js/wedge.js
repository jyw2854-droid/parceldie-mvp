/* ParcelDie hero DIM calculator — product + current box → right-sized box (wedge spec 2026-12-26).
 *
 * Honesty rules:
 *   - Nothing is calculated or shown before the visitor submits / edits (placeholder until then).
 *   - No dollar figure without a visitor-entered rate → billable-weight difference only.
 *   - Monthly savings only when monthly shipments were entered (T24).
 *   - "I don't have a current box" → right-sized box only, no savings.
 *   - Zero / negative savings are reported as "already right-sized".
 *   - Every result carries its "Based on:" basis line (divisor, rounding, monthly volume, rate source).
 *   - Carrier comparison is same-box only; savings never come from switching carriers.
 * Telemetry: dim_calc_completed fires only on a REAL user calculation; dim_open_optimal_dieline on CTA.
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
    curL: $('wCurL'), curW: $('wCurW'), curH: $('wCurH'), noCurrent: $('wNoCurrent'), curRow: $('wCurRow'),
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
  // 2026-12-29 "diagnosis free, cure paid": the free result (dims_locked) shows the billable
  // weight, weight saved and $ savings; the exact right-sized size + 1:1 dieline unlock with the
  // $5 Single Dieline Pass (cta.label from the API). Pass active → unlocked render with the link.
  var WEDGE_CTA_PRE_LOCK = 'Your billable weight and savings are free. The exact right-sized size (inside + outside, with the clearance and board you chose above) and its production dieline are one $5 pass: it reveals the exact size, opens it pre-filled in the 3D fold preview, and downloads the clean 1:1 file.';
  var WEDGE_CTA_PRE_OPEN = 'Your exact right-sized inside dimensions open pre-filled in the dieline generator: 2D, 3D fold preview and fit check are free; your pass covers the clean 1:1 files when the fit is right.';
  var lastLocked = false;
  var pendingScroll = false;
  var activeBtn = document.querySelector('#dim-calculator .seg-btn.is-active');
  var state = { unit: activeBtn ? activeBtn.getAttribute('data-wunit') : 'in' };
  var timer = null;
  var lastSig = null;

  function track(ev) {
    try { if (window.PD && typeof window.PD.track === 'function') window.PD.track(ev, { page: 'home' }); } catch (e) { /* ignore */ }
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
  function noCurrent() { return !!(els.noCurrent && els.noCurrent.checked); }

  function syncUnitUi() {
    document.querySelectorAll('#dim-calculator .seg-btn[data-wunit]').forEach(function (b) {
      var on = b.getAttribute('data-wunit') === state.unit;
      b.classList.toggle('is-active', on);
      b.setAttribute('aria-pressed', on ? 'true' : 'false');
    });
    var wl = state.unit === 'in' ? 'in' : 'mm';
    document.querySelectorAll('#dim-calculator .wu').forEach(function (e) { e.textContent = wl; });
    syncRateUnit(false);
  }

  // 2026-12-27 P1 #2: the rate is $ per billable unit of the SELECTED divisor profile (lb for
  // US Domestic / US Retail, kg for Metric / Intl; a custom divisor follows the mm/in toggle) —
  // exactly the unit the API prints in the result table and the "Based on:" line. The dimension
  // toggle never relabels the rate field unless the billable unit itself changes.
  function rateUnit() {
    var map = {};
    try { map = JSON.parse(form.getAttribute('data-rate-units') || '{}'); } catch (e0) { map = {}; }
    var u = els.divisor ? map[els.divisor.value] : null;
    if (u !== 'lb' && u !== 'kg') u = state.unit === 'in' ? 'lb' : 'kg';
    return u;
  }
  var rateUnitNow = null;
  function syncRateUnit(convert) {
    var next = rateUnit();
    if (convert && rateUnitNow && next !== rateUnitNow) {
      var rv = numVal(els.rate);
      if (isFinite(rv) && rv >= 0) {
        var f = (rateUnitNow === 'lb' && next === 'kg') ? 2.2046226218
          : (rateUnitNow === 'kg' && next === 'lb') ? (1 / 2.2046226218) : 1;
        if (f !== 1) els.rate.value = String(r2(rv * f));
      }
    }
    rateUnitNow = next;
    document.querySelectorAll('#dim-calculator .wu-rate').forEach(function (e) { e.textContent = next; });
  }

  function syncDivisor() {
    if (els.customWrap) els.customWrap.hidden = els.divisor.value !== 'custom';
    var hint = $('wRuleHint');
    if (hint) {
      var rules = {};
      try { rules = JSON.parse(form.getAttribute('data-divisor-rules') || '{}'); } catch (e0) { rules = {}; }
      var text = rules[els.divisor.value] || '';
      if (els.divisor.value === 'custom' && els.customDivisor && els.customDivisor.value) {
        text = text.replace('your own divisor', '÷' + els.customDivisor.value);
      }
      hint.textContent = text;
    }
  }

  function syncCurrent() {
    if (els.curRow) els.curRow.hidden = noCurrent();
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
    state.unit = to;
    // Only a custom divisor's billable unit follows the mm/in toggle; US/metric presets keep
    // their own billable unit (lb/kg), so the rate value is converted only when that unit changes.
    syncRateUnit(true);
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
      divisor_preset: els.divisor.value,
      clearance_in: parseFloat(els.clearance.value),
      box_style: els.style.value,
      monthly_shipments: monthly
    };
    if (noCurrent()) {
      p.no_current_box = true;
      p.current_box = null;
    } else {
      p.current_box = { L: numVal(els.curL), W: numVal(els.curW), H: numVal(els.curH) };
    }
    // Rate is OPTIONAL: blank → the API returns the billable-weight difference only (no dollar).
    var rate = optNum(els.rate);
    if (rate !== null) p.rate_per_unit = rate;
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
    // Invalid input invalidates the previous result (and its paid CTA) completely.
    resultsEl.innerHTML = '<div class="res-error" id="wedgeError">' + esc(msg) + '</div>';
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
    if (!p.no_current_box && !(p.current_box.L > 0 && p.current_box.W > 0 && p.current_box.H > 0)) {
      showError('Enter your current box length, width and height — or tick "I don\'t have a current box".');
      return;
    }
    if (p.divisor_preset === 'custom' && !(p.custom_divisor > 0)) {
      showError('Enter a custom DIM divisor greater than 0.');
      return;
    }
    if (p.rate_per_unit !== undefined && p.rate_per_unit < 0) {
      showError('Your rate per billable unit must be 0 or more — leave it blank to see the weight difference only.');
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
        if (pendingScroll) {
          // 2026-12-29 chairman: the $ saving is the top number — when the visitor presses
          // "Calculate my savings — free" the result is brought into view without them scrolling.
          pendingScroll = false;
          try { resultsEl.scrollIntoView({ behavior: 'smooth', block: 'start' }); } catch (e) { /* ignore */ }
        }
        if (userTriggered) {
          if (sig !== lastSig) {
            lastSig = sig;
            track('dim_calc_completed');
          }
        }
      })
      .catch(function () { showError('Network error — could not reach the calculator.'); });
  }

  // 2027-01-02: locked preview above the $5 unlock button — a blurred generic 2D dieline + 3D box
  // of the structure the visitor picked (static thumbnail files) and a break-even payback line at
  // the visitor's own rate. No computed L×W×H, volume or dieline link is read or rendered here.
  var LOCK_PREVIEW_NAMES = { 'mailer-box': 'Mailer Box', 'rsc-shipping-box': 'RSC Shipping Box', 'tuck-end-carton': 'Tuck-End Carton' };
  var LOCK_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="4" y="11" width="16" height="10" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/></svg>';
  function lockPreviewHtml() {
    var slug = (els.style && LOCK_PREVIEW_NAMES[els.style.value]) ? els.style.value : 'mailer-box';
    return '<div class="lock-preview" id="wedgeLockPreview">' +
      '<div class="lock-preview-tiles">' +
      '<span class="lock-tile lock-tile-3d"><img src="/static/thumbs_pbr/' + slug + '.webp" alt="" width="720" height="540" loading="lazy" decoding="async"></span>' +
      '<span class="lock-tile lock-tile-2d"><img src="/thumb2d/' + slug + '.svg" alt="" width="264" height="168" loading="lazy" decoding="async"></span>' +
      '<span class="lock-preview-badge">' + LOCK_SVG + 'Exact L×W×H &amp; 1:1 cut lines locked</span>' +
      '</div>' +
      '<p class="lock-preview-note">Sample preview — a generic ' + esc(LOCK_PREVIEW_NAMES[slug]) + ' example, not your size. Unlocks your exact box size and 1:1 dieline.</p>' +
      '</div>';
  }
  // Break-even: pass price ÷ the saving per order at the rate entered above (ceil). Shown only when
  // the result actually has a positive $ saving from a visitor-entered rate — never an invented one.
  function paybackHtml(r) {
    var s = (r && r.savings) || {};
    if (s.verdict !== 'savings' || !s.rate_provided) return '';
    var perOrder = Number(s.est_savings_per_order);
    if (!(perOrder > 0)) return '';
    var price = 5;
    var m = String((r.cta && r.cta.price) || r.pass_price || '').replace(/,/g, '').match(/[0-9]+(\.[0-9]+)?/);
    if (m) price = parseFloat(m[0]);
    if (!(price > 0)) return '';
    var n = Math.max(1, Math.ceil(price / perOrder - 1e-9));
    return '<p class="wedge-payback" id="wedgePayback"><strong>Pays for itself in ' + n + (n === 1 ? ' parcel' : ' parcels') + '</strong>' +
      ' — ' + esc('$' + price + ' pass ÷ $' + perOrder.toFixed(2) + ' saved per order, based on your rate.') + '</p>';
  }

  function render(r) {
    var d = r.display, s = r.savings, cta = r.cta || {};
    var locked = !!r.dims_locked;
    lastLocked = locked;
    var hasCur = !!r.current;
    var lockedTitle = 'Right-sized ' + (r.box_style_noun || 'box') + ' — exact size locked (in the $5 pass)';
    var html = '';

    // ---- verdict block
    // 2026-12-29 chairman: lead with the dollar saving — $/order and $/month are the top numbers,
    // the billable weight before → after is the line under them. No rate → no invented dollar.
    html += '<div class="wedge-verdict is-' + esc(s.verdict) + '" id="wedgeVerdict">';
    html += '<span class="wedge-verdict-tag">' + esc(d.verdict_text) + '</span>';
    if (s.verdict === 'savings' && s.rate_provided) {
      html += '<div class="wedge-money-row" id="wedgeMoneyRow">';
      html += '<div class="wedge-money-cell"><b class="wedge-money-num" id="wedgeMoneyOrder">' + esc(d.est_per_order) + '</b><span class="wedge-money-per">/ order</span></div>';
      if (d.est_per_month) {
        html += '<div class="wedge-money-cell"><b class="wedge-money-num" id="wedgeMoneyMonth">' + esc(d.est_per_month) + '</b><span class="wedge-money-per">/ month</span>';
        html += '<span class="wedge-money-sub">at ' + esc(d.monthly_shipments) + ' shipments/month</span></div>';
      } else {
        html += '<div class="wedge-money-cell is-empty"><b class="wedge-money-num">—</b><span class="wedge-money-per">/ month</span>';
        html += '<span class="wedge-money-sub">enter monthly shipments</span></div>';
      }
      html += '</div>';
      html += '<span class="wedge-verdict-money">Billable weight <b>' + esc(d.current_billable) + ' → ' + esc(d.optimal_billable) + '</b> per shipment' +
        (d.saved_weight ? ' · <b>' + esc(d.saved_weight) + (d.saved_pct ? ' (' + esc(d.saved_pct) + ')' : '') + ' less</b>' : '') +
        ' · your rate ' + esc(d.rate_plain || '') + '/' + esc(r.weight_unit_label) + ' <em>(using your rate)</em></span>';
    } else if (s.verdict === 'savings') {
      html += '<strong class="wedge-verdict-main">' + esc(d.savings_line) + '</strong>';
      html += '<span class="wedge-verdict-money">Enter your rate per billable ' + esc(r.weight_unit_label) + ' to see your $ saving per order and per month (we never invent one).</span>';
    } else if (s.verdict === 'no_current') {
      html += '<strong class="wedge-verdict-main">' + esc(locked ? lockedTitle : d.optimal_title) + '</strong>';
      html += '<span class="wedge-verdict-money">' + esc(d.savings_line) + '</span>';
    } else {
      html += '<strong class="wedge-verdict-main">' + esc(d.savings_line) + '</strong>';
      html += '<span class="wedge-verdict-money">' + (s.billable_weight_saved !== null
        ? esc(d.saved_weight + ' difference; the right-sized box is ' + (locked ? 'locked (exact size in the $5 pass)' : d.optimal_title))
        : '') + '</span>';
    }
    html += '</div>';

    // ---- always-visible basis line (divisor, rounding, monthly volume, rate source)
    html += '<p class="wedge-basis wedge-basis-line" id="wedgeBasisLine"><strong>' + esc(d.basis_line) + '</strong></p>';

    // ---- right-sized box line
    html += '<p class="wedge-optimal-line" id="wedgeOptimalLine">' + (locked
      ? esc('Right-sized box: ' + d.optimal_billable + ' billable · exact inside & outside size 🔒 in the $5 pass')
      : esc(d.optimal_title)) + '</p>';

    // ---- comparison table (current optional)
    html += '<table class="wedge-cmp"><thead><tr><th>Box</th><th>Size</th><th class="num">DIM wt</th><th class="num">Billable</th></tr></thead><tbody>';
    if (hasCur) {
      html += '<tr><td>Your box today</td><td><span class="wedge-size">' + esc(d.current_size) + '</span><small class="wedge-sub">' + esc(d.current_volume) + '</small></td>';
      html += '<td class="num">' + esc(d.current_dim) + '</td><td class="num">' + esc(d.current_billable) + '</td></tr>';
    }
    if (locked) {
      html += '<tr class="is-opt"><td>Right-sized</td><td><span class="wedge-size wedge-locked">🔒 Locked</span><small class="wedge-sub">exact inside &amp; outside size · $5 pass</small></td>';
      html += '<td class="num">' + esc(d.optimal_dim) + '</td><td class="num">' + esc(d.optimal_billable) + '</td></tr>';
    } else {
      html += '<tr class="is-opt"><td>Right-sized</td><td><span class="wedge-size">' + esc(d.optimal_inside) + ' inside</span><small class="wedge-sub">' + esc(d.optimal_volume) + ' · outside ' + esc(d.optimal_outside) + '</small></td>';
      html += '<td class="num">' + esc(d.optimal_dim) + '</td><td class="num">' + esc(d.optimal_billable) + '</td></tr>';
    }
    html += '</tbody></table>';

    if (d.why_line) {
      html += '<p class="wedge-why" id="wedgeWhy">' + esc(d.why_line) + '</p>';
    }

    // ---- paid CTA — only with a settled right-sized box
    if (cta.label) {
      html += '<p class="wedge-cta-pre" id="wedgeCtaPre">' + esc(locked ? WEDGE_CTA_PRE_LOCK : WEDGE_CTA_PRE_OPEN) + '</p>';
      if (locked) {
        html += lockPreviewHtml();
        html += paybackHtml(r);
      }
      if (locked || !cta.href) {
        // free view: the unlock button opens the existing $5 Single Dieline Pass payDialog
        html += '<button type="button" class="btn btn-kraft btn-lg wedge-cta" id="wedgeCta" data-tier="single" data-href="' + esc(cta.href || '/pricing') + '">' + esc(cta.label) + '</button>';
      } else {
        html += '<a class="btn btn-kraft btn-lg wedge-cta" id="wedgeCta" href="' + esc(cta.href) + '" data-slug="' + esc(cta.slug) + '">' + esc(cta.label) + '</a>';
      }
      html += '<p class="wedge-cta-micro">' + esc(cta.formats || '') + ' · 14-day file-defect guarantee · ' + esc(cta.price_notice || '') + '</p>';
      html += '<p class="wedge-cta-micro">' + esc(cta.fold_check || '') + ' ' + esc(cta.dummy_line || '') + '</p>';
      html += '<p class="wedge-cta-micro">' + esc(cta.refund_line || '') + '</p>';
    }

    // ---- same-box carrier comparison (billable weight only — never a cross-carrier savings claim)
    if (r.carrier_compare && r.carrier_compare.length) {
      html += '<div class="wedge-carriers" id="wedgeCarriers"><strong>Same right-sized box across carriers — billable weight (no savings comparison across carriers)</strong><ul>';
      r.carrier_compare.forEach(function (c) {
        html += '<li' + (c.selected ? ' class="is-selected"' : '') + '><span>' + esc(c.name) + '</span> ' +
          (c.dim_weight === null ? 'actual weight only (under 1 ft³)' : esc(String(c.dim_weight)) + ' ' + esc(c.unit_label) + ' DIM') +
          ' → <b>' + esc(String(c.billable_weight)) + ' ' + esc(c.unit_label) + '</b></li>';
      });
      html += '</ul></div>';
    }

    // ---- three separately labelled volumes — internal cavity / actual outer / carrier rounded
    var vl = (d && d.volume_lines) || {};
    if ((vl.current && vl.current.length) || (vl.optimal && vl.optimal.length)) {
      html += '<div class="wedge-volumes" id="wedgeVolumes"><strong>Volume breakdown</strong><ul>';
      (vl.current || []).forEach(function (ln) { html += '<li><span>Current box</span> ' + esc(ln) + '</li>'; });
      (vl.optimal || []).forEach(function (ln) { html += '<li><span>Right-sized box</span> ' + esc(ln) + '</li>'; });
      html += '</ul></div>';
    }

    html += '<p class="wedge-basis"><strong>Rule applied:</strong> ' + esc(r.rule_line || d.rule_line || '') + '</p>';
    html += '<p class="wedge-basis"><strong>How this is estimated:</strong> ' + (d.formula_current ? 'Current box ' + esc(d.formula_current) + '. ' : '') +
      'Right-sized box ' + (locked ? esc('exact size locked — ' + (d.optimal_billable || '') + ' billable (details in the $5 pass)') : esc(d.formula_optimal)) + '. ' + esc(r.basis.dim_rule) + ' ' + esc(r.basis.actual) + '</p>';
    html += '<p class="wedge-basis-detail">' + esc(r.basis.clearance) + ' ' + esc(r.basis.board) + ' ' + esc(r.basis.rate) + ' ' + esc(r.basis.tare || '') + ' ' + esc(r.basis.carrier_note) + ' <strong>' + esc(d.disclaimer) + '</strong></p>';
    if (r.box_tare) {
      var tO = r.box_tare.optimal, tC = r.box_tare.current;
      var tareLen = function (t) { return ' ' + esc(t.grams) + ' g' + (t.formula ? ' (' + esc(t.formula) + ')' : ''); };
      html += '<p class="wedge-basis-detail"><strong>Box tare:</strong> ' +
        (hasCur ? (tC ? ('current' + tareLen(tC)) : 'current — no estimate (enter a measured tare)') : 'no current box') + ' · ' +
        (tO ? ('right-sized' + tareLen(tO)) : 'right-sized — no estimate (enter a measured tare)') +
        (r.actual_breakdown ? (' · actual weight incl. box tare: ' + esc(r.actual_breakdown.optimal_total_g) + ' g (right-sized)' + (hasCur ? ' / ' + esc(r.actual_breakdown.current_total_g) + ' g (current)' : '')) : '') + '</p>';
    }

    resultsEl.innerHTML = html;
  }

  form.addEventListener('submit', function (e) { e.preventDefault(); pendingScroll = true; run(true); });
  [els.prodL, els.prodW, els.prodH, els.weight, els.monthly, els.curL, els.curW, els.curH, els.rate, els.customDivisor,
    els.tare, els.paddingW, els.tapeW, els.customDivisor]
    .forEach(function (el) { if (el) el.addEventListener('input', function () { if (el === els.customDivisor) syncDivisor(); schedule(); }); });
  [els.weightUnit, els.clearance, els.style, els.divisor, els.noCurrent].forEach(function (el) {
    if (el) el.addEventListener('change', function () {
      if (el === els.divisor) syncRateUnit(true);
      syncDivisor(); syncUnitUi(); syncCurrent(); run(true);
    });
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
      if (a) {
        track('dim_open_optimal_dieline');
        if (a.tagName === 'BUTTON') {
          // 2026-12-29 free view: open the existing $5 Single Dieline Pass payDialog
          e.preventDefault();
          if (window.PD && typeof window.PD.openDialog === 'function') window.PD.openDialog('single');
          else window.location.href = a.getAttribute('data-href') || '/pricing';
        }
      }
    });
  }
  // 2026-12-29: after a successful $5 pass payment, re-run the calculation so the server returns
  // the unlocked result (exact size + pre-filled generator link). Not a user calculation (null).
  if (window.PD && typeof window.PD.onPassChange === 'function') {
    window.PD.onPassChange(function (p) {
      if (p && p.active && lastLocked) run(null);
    });
  }

  // Initial paint: use the generator's saved mm | in preference when one exists.
  try {
    var pref = localStorage.getItem(UNIT_KEY);
    if ((pref === 'mm' || pref === 'in') && pref !== state.unit) convertDims(state.unit, pref);
  } catch (e) { /* ignore storage errors */ }
  syncUnitUi();
  syncDivisor();
  syncCurrent();
  // NO automatic calculation: the placeholder "Your estimate appears here…" stays until the
  // visitor presses "Calculate my savings — free" or edits a field (wedge spec §1.2).
})();
