/* DIM weight & box size optimizer UI (landing hero + /dim-weight-calculator). */
(function () {
  'use strict';
  var form = document.getElementById('dimForm');
  if (!form) return;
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
  var lastRes = null;
  var timer = null;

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
    timer = setTimeout(run, 260);
  }

  function run() {
    var p = payload();
    if (!(p.product.L > 0 && p.product.W > 0 && p.product.H > 0 && p.weight.value > 0)) {
      resultsEl.innerHTML = '<div class="res-error">Enter positive product length, width, height and weight.</div>';
      return;
    }
    fetch('/api/dim/calculate', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(p)
    }).then(function (r) { return r.json().then(function (j) { return { ok: r.ok, body: j }; }); })
      .then(function (res) {
        if (!res.ok || !res.body.ok) {
          resultsEl.innerHTML = '<div class="res-error">' + esc((res.body && res.body.message) || 'Could not calculate.') + '</div>';
          return;
        }
        lastRes = res.body;
        render(res.body);
      })
      .catch(function () {
        resultsEl.innerHTML = '<div class="res-error">Network error — could not reach the calculator.</div>';
      });
  }

  function render(r) {
    var u = r.unit_label;
    var snug = r.snug, big = r.oversize, sav = r.savings;
    var dimTxt = function (v) { return v === null || v === undefined ? 'not applied' : (num(v) + ' ' + u); };
    var html = '';
    html += '<div class="res-head">';
    html += '<div><div class="res-label">Recommended snug box · inside</div><div class="res-size">' + mm(snug.inner.L) + ' × ' + mm(snug.inner.W) + ' × ' + mm(snug.inner.H) + ' mm</div>';
    html += '<div class="res-outer">Outside ' + mm(snug.outer.L) + ' × ' + mm(snug.outer.W) + ' × ' + mm(snug.outer.H) + ' mm · ' + num(r.product.board_t, 2) + ' mm board · fill ' + num(snug.fill_pct, 1) + '%</div></div>';
    html += '<span class="pill pill-green">' + esc(r.carrier.short) + ' · divisor ' + esc(r.carrier.divisor) + ' ' + esc(r.carrier.divisor_unit) + '</span>';
    html += '</div>';

    html += '<div class="res-nums">';
    html += '<div class="res-num"><span>Actual weight</span><strong>' + num(snug.actual_weight) + ' ' + u + '</strong></div>';
    html += '<div class="res-num"><span>DIM weight</span><strong>' + dimTxt(snug.dim_weight) + '</strong></div>';
    html += '<div class="res-num is-bill"><span>Billable weight</span><strong>' + num(snug.billable_weight) + ' ' + u + '</strong></div>';
    html += '</div>';

    html += '<table class="res-cmp"><thead><tr><th>Box</th><th>Inside (mm)</th><th class="num">DIM weight</th><th class="num">Billable</th></tr></thead><tbody>';
    html += '<tr class="is-snug"><td>Recommended snug box</td><td>' + mm(snug.inner.L) + '×' + mm(snug.inner.W) + '×' + mm(snug.inner.H) + '</td><td class="num">' + dimTxt(snug.dim_weight) + '</td><td class="num">' + num(snug.billable_weight) + ' ' + u + '</td></tr>';
    html += '<tr><td>Next stock box · ' + esc(big.label) + '</td><td>' + mm(big.inner.L) + '×' + mm(big.inner.W) + '×' + mm(big.inner.H) + '</td><td class="num">' + dimTxt(big.dim_weight) + '</td><td class="num">' + num(big.billable_weight) + ' ' + u + '</td></tr>';
    html += '</tbody></table>';

    // savings banner
    html += '<div class="res-savings">';
    if (sav.billable_weight_saved > 0.001) {
      html += 'Shrinking to the snug box cuts billable weight <strong>' + num(big.billable_weight) + ' → ' + num(snug.billable_weight) + ' ' + u + '</strong> (' + num(sav.billable_pct_saved, 1) + '% less, ' + num(sav.billable_weight_saved) + ' ' + u + ' saved per parcel).';
    } else {
      html += 'At this actual weight the billable weight is unchanged (' + num(snug.billable_weight) + ' ' + u + ').';
      if (sav.dim_pct_saved) html += ' DIM weight still drops <strong>' + num(sav.dim_pct_saved, 1) + '%</strong> — that is headroom for heavier orders.';
    }
    if (sav.volume_pct_saved) html += ' Box volume −' + num(sav.volume_pct_saved, 1) + '% (less board, less void fill).';
    if (snug.tier) {
      html += ' <br>Amazon size tier: <strong>' + esc(snug.tier) + '</strong>' + (sav.tier_change ? ' (vs ' + esc(big.tier) + ' for the big box — tier saved!)' : ' (same as the big box)') + '.';
    }
    if (snug.cubic_tier) {
      html += ' <br>USPS Priority Mail Cubic tier: <strong>' + esc(snug.cubic_tier) + '</strong>' + (sav.cubic_change && big.cubic_tier ? ' (vs ' + esc(big.cubic_tier) + ')' : '');
    }
    html += '</div>';

    // CTA: generate dieline
    var links = r.links || {};
    var opts = Object.keys(links).map(function (k) {
      return '<option value="' + esc(k) + '">' + esc(STRUCT_NAMES[k] || k) + '</option>';
    }).join('');
    html += '<div class="res-cta">';
    html += '<select id="dimStructure" aria-label="Dieline structure">' + opts + '</select>';
    html += '<a class="btn btn-ink" id="dimGenLink" href="' + esc(links['mailer-box'] || '/dielines') + '">Generate dieline for this box →</a>';
    html += '</div>';
    html += '<p class="res-rule"><strong>Rule applied:</strong> ' + esc(r.rule_line || '') + ' · ' + esc(snug.detail || r.carrier.notes || '') + ' · ' + esc(r.carrier.notes) + '</p>';
    // T20: three separately labelled volumes (internal cavity / actual outer / carrier rounded)
    var vols = (snug.volumes || (r.volumes && r.volumes.snug)) || null;
    if (vols) {
      html += '<div class="res-volumes" id="dimVolumes"><strong>Volume breakdown (recommended snug box)</strong><ul>';
      ['inner', 'outer_actual', 'carrier_rounded'].forEach(function (k) {
        if (vols[k] && vols[k].line) html += '<li>' + esc(vols[k].line) + '</li>';
      });
      html += '</ul></div>';
    }
    if (r.box_tare) {
      var ts = r.box_tare.snug, tb = r.box_tare.oversize;
      html += '<p class="res-rule"><strong>Box tare:</strong> snug ' +
        (ts ? (esc(ts.grams) + ' g (' + esc(ts.formula) + ')') : 'no estimate — enter a measured tare') +
        ' · next stock ' + (tb ? (esc(tb.grams) + ' g (' + esc(tb.formula) + ')') : 'no estimate') +
        (r.actual_breakdown ? (' · actual weight incl. tare: snug ' + esc(r.actual_breakdown.snug_total_g) + ' g / next ' + esc(r.actual_breakdown.oversize_total_g) + ' g') : '') + '</p>';
    }
    html += '<p class="res-rule">' + esc(r.disclaimer || '') + '</p>';

    resultsEl.innerHTML = html;
    var sel = document.getElementById('dimStructure');
    var link = document.getElementById('dimGenLink');
    if (sel && link) {
      sel.addEventListener('change', function () { link.setAttribute('href', links[sel.value] || '/dielines'); });
    }
  }

  form.addEventListener('submit', function (e) { e.preventDefault(); run(); });
  [els.L, els.W, els.H, els.weightValue, els.boxTare, els.padWeight, els.tapeAllow].forEach(function (el) {
    if (el) el.addEventListener('input', schedule);
  });
  [els.unit, els.weightUnit, els.carrier, els.boardT, els.boxStyle].forEach(function (el) {
    if (el) el.addEventListener('change', run);
  });
  els.padding.addEventListener('input', function () {
    els.paddingOut.textContent = els.padding.value + ' mm';
    schedule();
  });

  run();
})();
