/* ParcelDie sheet nesting / imposition yield — shared API client + crisp SVG diagram renderer. */
(function () {
  'use strict';
  var NS = 'http://www.w3.org/2000/svg';
  function el(name, attrs) {
    var e = document.createElementNS(NS, name);
    if (attrs) for (var k in attrs) e.setAttribute(k, attrs[k]);
    return e;
  }
  function buildQuery(params) {
    var keys = Object.keys(params || {});
    return keys.map(function (k) {
      return encodeURIComponent(k) + '=' + encodeURIComponent(params[k] == null ? '' : params[k]);
    }).join('&');
  }
  function fmt(v, nd) {
    var n = Number(v);
    if (!isFinite(n)) return '';
    return String(Math.round(n * Math.pow(10, nd == null ? 1 : nd)) / Math.pow(10, nd == null ? 1 : nd));
  }

  function render(host, res) {
    if (!host) return;
    host.innerHTML = '';
    if (!res || !res.ok) {
      var msg = document.createElement('div');
      msg.className = 'yield-empty';
      msg.textContent = (res && res.message) || 'Enter a blank size to calculate sheet yield.';
      host.appendChild(msg);
      return;
    }
    var sh = res.sheet;
    var pad = Math.max(sh.w, sh.h) * 0.07;
    var vbW = sh.w + pad * 2, vbH = sh.h + pad * 2;
    var svg = el('svg', {
      viewBox: '0 0 ' + fmt(vbW, 1) + ' ' + fmt(vbH, 1),
      preserveAspectRatio: 'xMidYMid meet', role: 'img',
      'aria-label': 'Sheet nesting diagram — ' + res.ups + ' up on a ' + sh.label + ' sheet'
    });
    // paper sheet
    svg.appendChild(el('rect', { x: fmt(pad, 1), y: fmt(pad, 1), width: fmt(sh.w, 1), height: fmt(sh.h, 1),
      rx: fmt(Math.min(sh.w, sh.h) * 0.012, 1), fill: '#fffdf8', stroke: '#d2c6b0', 'stroke-width': fmt(pad * 0.035, 2) }));
    var g = el('g', { transform: 'translate(' + fmt(pad, 1) + ' ' + fmt(pad, 1) + ')' });
    // gripper band
    var gb = res.gripper_band;
    if (gb && res.gripper > 0) {
      g.appendChild(el('rect', { x: fmt(gb.x, 2), y: fmt(gb.y, 2), width: fmt(gb.w, 2), height: fmt(gb.h, 2),
        fill: '#f1e3d0', stroke: '#d9b98f', 'stroke-width': fmt(pad * 0.02, 2) }));
      var gt = el('text', { x: fmt(gb.x + gb.w / 2, 2), y: fmt(gb.y + gb.h * 0.66, 2),
        'font-size': fmt(Math.min(gb.h * 0.5, sh.w * 0.018), 2), 'text-anchor': 'middle', fill: '#8f5f33',
        'font-family': 'Helvetica, Arial, sans-serif', 'font-weight': '600' });
      gt.textContent = 'GRIPPER ' + fmt(res.gripper, 1) + ' mm — no print';
      g.appendChild(gt);
    }
    // usable area
    var u = res.usable;
    g.appendChild(el('rect', { x: fmt(u.x, 2), y: fmt(u.y, 2), width: fmt(u.w, 2), height: fmt(u.h, 2),
      fill: 'none', stroke: '#b07a48', 'stroke-width': fmt(pad * 0.02, 2), 'stroke-dasharray': fmt(pad * 0.07, 2) + ' ' + fmt(pad * 0.05, 2) }));
    // blank footprints
    var boxes = res.boxes || [];
    var fs = Math.max(1.2, Math.min(res.blank.w, res.blank.h) * 0.075);
    boxes.forEach(function (b, i) {
      var col = b.rot ? '#2f6f5e' : '#b07a48';
      g.appendChild(el('rect', { x: fmt(b.x, 2), y: fmt(b.y, 2), width: fmt(b.w, 2), height: fmt(b.h, 2),
        fill: b.rot ? 'rgba(47,111,94,0.16)' : 'rgba(176,122,72,0.18)', stroke: col,
        'stroke-width': fmt(pad * 0.028, 2), rx: fmt(Math.min(b.w, b.h) * 0.01, 2) }));
      // corner dog-ear tick to show the rotated orientation
      g.appendChild(el('path', { d: 'M ' + fmt(b.x + b.w * 0.08, 2) + ' ' + fmt(b.y + b.h * 0.92, 2) +
        ' L ' + fmt(b.x + b.w * 0.08, 2) + ' ' + fmt(b.y + b.h * 0.72, 2) +
        ' M ' + fmt(b.x + b.w * 0.08, 2) + ' ' + fmt(b.y + b.h * 0.92, 2) +
        ' L ' + fmt(b.x + b.w * 0.28, 2) + ' ' + fmt(b.y + b.h * 0.92, 2),
        fill: 'none', stroke: col, 'stroke-width': fmt(pad * 0.022, 2), 'stroke-linecap': 'round' }));
      if (Math.min(b.w, b.h) > fs * 2.4) {
        var t = el('text', { x: fmt(b.x + b.w / 2, 2), y: fmt(b.y + b.h / 2 + fs * 0.35, 2),
          'font-size': fmt(fs, 2), 'text-anchor': 'middle', fill: col,
          'font-family': 'Helvetica, Arial, sans-serif', 'font-weight': '700', opacity: '0.85' });
        t.textContent = (i + 1) + (b.rot ? ' ↻' : '');
        g.appendChild(t);
      }
    });
    // sheet size caption outside the sheet
    var cap = el('text', { x: fmt(pad + sh.w / 2, 1), y: fmt(pad * 0.72, 2), 'font-size': fmt(pad * 0.42, 2),
      'text-anchor': 'middle', fill: '#334155', 'font-family': 'Helvetica, Arial, sans-serif', 'font-weight': '700' });
    cap.textContent = /mm|in\b/.test(sh.label) ? sh.label : (sh.label + ' mm');
    svg.appendChild(cap);
    if (!res.feasible) {
      var warn = el('text', { x: fmt(pad + sh.w / 2, 1), y: fmt(pad + sh.h / 2, 2), 'font-size': fmt(pad * 0.36, 2),
        'text-anchor': 'middle', fill: '#86122b', 'font-family': 'Helvetica, Arial, sans-serif', 'font-weight': '700' });
      warn.textContent = 'Blank does not fit this sheet';
      svg.appendChild(warn);
    }
    svg.appendChild(g);
    host.appendChild(svg);
  }

  function statsHtml(res) {
    if (!res || !res.ok) return '';
    function cell(k, v, cls) { return '<div class="ystat' + (cls ? ' ' + cls : '') + '"><span>' + k + '</span><strong>' + v + '</strong></div>'; }
    return [
      cell('Boxes / sheet (ups)', String(res.ups)),
      cell('Utilisation', fmt(res.utilization_pct, 1) + '%'),
      cell('Waste', fmt(res.waste_pct, 1) + '%'),
      cell('Sheets needed', res.feasible ? String(res.sheets) : '—'),
      cell('Sheets (no buffer)', res.feasible ? String(res.sheets_no_buffer) : '—'),
      cell('Layout', res.orientation_label),
      cell('Blank', fmt(res.blank.w, 1) + ' × ' + fmt(res.blank.h, 1) + ' mm'),
      cell('Overage', res.feasible ? ('+' + res.overage + ' pcs') : '—'),
    ].join('');
  }

  function calculate(params) {
    return fetch('/api/nesting?' + buildQuery(params), { credentials: 'same-origin' })
      .then(function (r) { return r.json(); });
  }

  window.PDNest = { calculate: calculate, render: render, statsHtml: statsHtml, fmt: fmt };
})();
