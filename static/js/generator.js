/* ParcelDie dieline generator page: live 2D SVG dieline, 3D fold preview, stats & gated exports. */
(function () {
  'use strict';
  var dataEl = document.getElementById('pageData');
  if (!dataEl) return;
  var PAGE = JSON.parse(dataEl.textContent);
  var $ = function (id) { return document.getElementById(id); };

  var UNIT_MM = { mm: 1, cm: 10, 'in': 25.4 };
  var state = {
    slug: PAGE.slug, meta: PAGE.meta,
    L: parseFloat(PAGE.pre.L), W: parseFloat(PAGE.pre.W), H: parseFloat(PAGE.pre.H),
    units: PAGE.pre.units || 'mm', mode: PAGE.pre.mode || 'inner',
    board: PAGE.pre.board || PAGE.meta.board, t: null, bleed: parseFloat(PAGE.pre.bleed || 3),
    material: 'kraft', accent: null, labelImg: null, fold: 1, view: '2d'
  };
  var els = {
    form: $('genForm'), structure: $('structureSelect'),
    L: $('inputL'), W: $('inputW'), H: $('inputH'), wrapW: $('wrapW'), dimsInputs: $('dimsInputs'),
    hexNote: $('hexNote'), lblL: $('lblL'), lblW: $('lblW'), lblH: $('lblH'),
    board: $('boardSelect'), customTWrap: $('customTWrap'), customT: $('customT'), thickValue: $('thickValue'),
    bleed: $('bleedInput'), bleedValue: $('bleedValue'),
    dielineSvg: $('dielineSvg'), view2d: $('view2d'), view3d: $('view3d'),
    canvas3d: $('fold3d'), foldSlider: $('foldSlider'), foldPct: $('foldPct'),
    stats: $('statsRow'), error: $('genError'),
    previewPng: $('btnPreviewPng')
  };

  var foldView = null;
  if (window.PDFold && els.canvas3d) {
    foldView = window.PDFold.create(els.canvas3d);
    window.PDFoldView = foldView;  // handy for debugging and automated checks
  }
  var doc = null, seq = 0, timer = null;
  var layerEls = {};

  // ------------------------------------------------------------------ state <-> inputs

  function unitFactor() { return UNIT_MM[state.units]; }
  function toUnit(mm) { return mm / unitFactor(); }
  function round2(v) { return Math.round(v * 100) / 100; }

  function detectBoardKey() {
    // if t matches a preset within 1e-6 keep that board key, otherwise custom
  }

  function boardParam() {
    if (state.board === 'custom') return 't=' + encodeURIComponent(state.t);
    return 'board=' + encodeURIComponent(state.board);
  }

  function qs() {
    return 'L=' + encodeURIComponent(state.L) + '&W=' + encodeURIComponent(state.W) + '&H=' + encodeURIComponent(state.H) +
      '&units=' + encodeURIComponent(state.units) + '&mode=' + encodeURIComponent(state.mode) +
      '&' + boardParam() + '&bleed=' + encodeURIComponent(state.bleed);
  }

  function syncUrl() {
    try {
      var u = '/dieline/' + state.slug + '?' + qs();
      window.history.replaceState(null, '', u);
    } catch (e) { /* ignore */ }
  }

  function showError(msg) {
    if (!els.error) return;
    els.error.textContent = msg;
    els.error.hidden = false;
  }
  function hideError() { if (els.error) els.error.hidden = true; }

  function showHexFields() {
    var hex = state.slug === 'hexagon-box';
    if (els.wrapW) els.wrapW.classList.toggle('is-hidden', hex);
    if (els.dimsInputs) els.dimsInputs.classList.toggle('two', hex);
    if (els.hexNote) els.hexNote.hidden = !hex;
  }

  function refreshLabels() {
    var m = state.meta;
    if (els.lblL) els.lblL.textContent = m.labels.L;
    if (els.lblW) els.lblW.textContent = m.labels.W;
    if (els.lblH) els.lblH.textContent = m.labels.H;
  }

  function currentThickness() {
    if (state.board === 'custom') return parseFloat(els.customT.value) || 1.5;
    var opt = els.board.querySelector('option[value="' + state.board + '"]');
    return opt ? parseFloat(opt.dataset.t) : 1.5;
  }

  function updateThickLabel() {
    var t = currentThickness();
    if (els.thickValue) els.thickValue.textContent = 't = ' + (Math.round(t * 100) / 100) + ' mm';
    if (els.bleedValue) els.bleedValue.textContent = state.bleed + ' mm';
  }

  // ------------------------------------------------------------------ fetch

  function scheduleFetch() {
    clearTimeout(timer);
    timer = setTimeout(fetchDoc, 200);
  }

  function fetchDoc() {
    var my = ++seq;
    syncUrl();
    updateThickLabel();
    fetch('/api/dieline/' + state.slug + '?' + qs(), { credentials: 'same-origin' })
      .then(function (r) { return r.json().then(function (j) { return { ok: r.ok, body: j }; }); })
      .then(function (res) {
        if (my !== seq) return;
        if (!res.ok || !res.body.ok) {
          showError((res.body && res.body.message) || 'Could not build the dieline for these values.');
          return;
        }
        hideError();
        doc = res.body;
        renderAll();
      })
      .catch(function () {
        if (my !== seq) return;
        showError('Network error — could not build the dieline.');
      });
  }

  function renderAll() {
    render2D(doc);
    renderStats(doc);
    if (foldView) {
      foldView.setModel(doc.model);
      foldView.setMaterial(state.material);
      foldView.setAccent(state.accent);
      foldView.setFold(state.fold);
      if (state.view === '3d') foldView.resize();
    }
  }

  // ------------------------------------------------------------------ 2D SVG

  var NS = 'http://www.w3.org/2000/svg';
  function svgEl(name, attrs) {
    var e = document.createElementNS(NS, name);
    if (attrs) for (var k in attrs) e.setAttribute(k, attrs[k]);
    return e;
  }
  function pathD(points, closed) {
    var s = 'M ' + points[0][0] + ' ' + points[0][1];
    for (var i = 1; i < points.length; i++) s += ' L ' + points[i][0] + ' ' + points[i][1];
    return s + (closed ? ' Z' : '');
  }

  function render2D(d) {
    var host = els.dielineSvg;
    host.innerHTML = '';
    var sh = d.sheet;
    var pageW = sh.page_w, pageH = sh.page_h;
    var minx = sh.minx, miny = sh.miny, margin = sh.margin;
    var svg = svgEl('svg', { viewBox: '0 0 ' + pageW + ' ' + pageH, preserveAspectRatio: 'xMidYMid meet', role: 'img', 'aria-label': d.name + ' 2D dieline preview' });
    var u = pageW / 560;
    var ts = Math.max(1.5, pageW / 300);

    // sheet background
    svg.appendChild(svgEl('rect', { x: 0, y: 0, width: pageW, height: pageH, fill: '#fffdf8', stroke: '#e3dac9', 'stroke-width': u * 0.6 }));
    // geometry is in sheet coordinates -> page coordinates (same transform as the SVG/PDF exporters)
    var root = svgEl('g', { transform: 'translate(' + (margin - minx) + ' ' + (margin - miny) + ')' });
    svg.appendChild(root);

    var gBleed = svgEl('g', { 'data-layer': 'bleed', fill: 'none', stroke: '#10B981', 'stroke-width': 0.45 * u, 'stroke-dasharray': (1.1 * u) + ' ' + (1.5 * u) });
    d.layers.bleed.forEach(function (lp) {
      gBleed.appendChild(svgEl('path', { d: pathD(lp.points, true) }));
    });
    root.appendChild(gBleed);

    var gFold = svgEl('g', { 'data-layer': 'fold', fill: 'none', stroke: '#2563EB', 'stroke-width': 0.5 * u, 'stroke-dasharray': (2.6 * u) + ' ' + (1.3 * u), 'stroke-linecap': 'butt' });
    d.layers.fold.forEach(function (lp) {
      gFold.appendChild(svgEl('path', { d: pathD(lp.points, !!lp.closed) }));
    });
    root.appendChild(gFold);

    var gCut = svgEl('g', { 'data-layer': 'cut', fill: 'none', stroke: '#E11D48', 'stroke-width': 0.62 * u, 'stroke-linejoin': 'round', 'stroke-linecap': 'round' });
    d.layers.cut.concat(d.layers.holes || []).forEach(function (lp) {
      gCut.appendChild(svgEl('path', { d: pathD(lp.points, true) }));
    });
    root.appendChild(gCut);

    var gAnn = svgEl('g', { 'data-layer': 'annotations', fill: '#334155', stroke: 'none', 'font-family': 'Helvetica, Arial, sans-serif' });
    d.layers.annotations.forEach(function (a) {
      if (a.kind === 'title') {
        var t = svgEl('text', { x: a.x, y: a.y, 'font-size': 3.2 * ts, 'font-weight': '700' });
        t.textContent = a.text;
        gAnn.appendChild(t);
      } else if (a.kind === 'text') {
        var size = (a.size || 3) * ts;
        var t1 = svgEl('text', { x: a.x, y: a.y, 'font-size': size * 0.92, 'text-anchor': 'middle', 'font-weight': '700' });
        t1.textContent = a.text;
        gAnn.appendChild(t1);
        if (a.sub) {
          var t2 = svgEl('text', { x: a.x, y: a.y + size * 0.95, 'font-size': size * 0.62, 'text-anchor': 'middle', fill: '#64748b' });
          t2.textContent = a.sub;
          gAnn.appendChild(t2);
        }
      } else if (a.kind === 'dim') {
        gAnn.appendChild(svgEl('line', { x1: a.x1, y1: a.y1, x2: a.x2, y2: a.y2, stroke: '#475569', 'stroke-width': 0.4 * u }));
        if (a.vertical) {
          [a.y1, a.y2].forEach(function (yy) {
            gAnn.appendChild(svgEl('line', { x1: a.x1 - 1.5 * ts, y1: yy, x2: a.x1 + 1.5 * ts, y2: yy, stroke: '#475569', 'stroke-width': 0.4 * u }));
          });
          var tx = svgEl('text', { x: a.x1, y: (a.y1 + a.y2) / 2, 'font-size': 2.7 * ts, 'text-anchor': 'middle', transform: 'rotate(-90 ' + a.x1 + ' ' + ((a.y1 + a.y2) / 2) + ')', 'font-weight': '600' });
          tx.textContent = a.text;
          gAnn.appendChild(tx);
        } else {
          [a.x1, a.x2].forEach(function (xx) {
            gAnn.appendChild(svgEl('line', { x1: xx, y1: a.y1 - 1.5 * ts, x2: xx, y2: a.y1 + 1.5 * ts, stroke: '#475569', 'stroke-width': 0.4 * u }));
          });
          var t3 = svgEl('text', { x: (a.x1 + a.x2) / 2, y: a.y1 - 1.4 * ts, 'font-size': 2.7 * ts, 'text-anchor': 'middle', stroke: '#fffdf8', 'stroke-width': 1.2 * ts, 'paint-order': 'stroke', 'font-weight': '600' });
          t3.textContent = a.text;
          gAnn.appendChild(t3);
        }
      }
    });
    root.appendChild(gAnn);

    host.appendChild(svg);
    layerEls = { bleed: gBleed, fold: gFold, cut: gCut, annotations: gAnn };
    applyLayerVisibility();
    // keep the readable caption for screen readers / tests
    host.setAttribute('data-signature', d.signature);
    host.setAttribute('data-sheet', sh.w + 'x' + sh.h);
  }

  function applyLayerVisibility() {
    document.querySelectorAll('[data-layer] input[type="checkbox"], .layer-toggles input[type="checkbox"]').forEach(function (cb) {
      var key = cb.dataset.layer;
      if (layerEls[key]) layerEls[key].style.display = cb.checked ? '' : 'none';
    });
  }

  function renderStats(d) {
    var st = d.stats, dims = d.dims;
    var cells = [
      ['Flat sheet', st.flat_w + ' × ' + st.flat_h + ' mm'],
      ['Net board area', st.net_area_m2 + ' m² · ' + st.net_area_sqin + ' sq in'],
      ['Cut line', Math.round(st.cut_length) + ' mm'],
      ['Crease line', Math.round(st.fold_length) + ' mm'],
      ['Outside box', dims.outer.L + ' × ' + dims.outer.W + ' × ' + dims.outer.H + ' mm'],
      ['Board', (d.board.short || 'custom') + ' · ' + d.params.t + ' mm']
    ];
    if (d.structure === 'hexagon-box') {
      cells[4] = ['Across flats', dims.across_flats + ' mm'];
    }
    els.stats.innerHTML = cells.map(function (c) {
      return '<div class="stat"><span>' + c[0] + '</span><strong>' + c[1] + '</strong></div>';
    }).join('');
  }

  // ------------------------------------------------------------------ exports

  function exportFile(fmt, isRetry) {
    if (!doc) return;
    var url = '/api/export/' + state.slug + '/' + fmt + '?' + qs();
    fetch(url, { credentials: 'same-origin' })
      .then(function (r) {
        if (r.status === 402 || r.status === 403) {
          return r.json().catch(function () { return {}; }).then(function (j) {
            if (!isRetry && window.PD) {
              window.PD.openDialog(null, { onSuccess: function () { exportFile(fmt, true); } });
            } else if (window.PD) {
              window.PD.toast(j.message || 'A pass is required.', true);
            }
          });
        }
        if (!r.ok) {
          return r.json().catch(function () { return {}; }).then(function (j) {
            if (window.PD) window.PD.toast(j.message || 'Export failed.', true);
          });
        }
        var cd = r.headers.get('Content-Disposition') || '';
        var m = /filename="([^"]+)"/.exec(cd);
        var fname = m ? m[1] : ('parceldie-' + state.slug + '.' + fmt);
        var passHdr = r.headers.get('X-ParcelDie-Pass');
        return r.blob().then(function (blob) {
          var a = document.createElement('a');
          a.href = URL.createObjectURL(blob);
          a.download = fname;
          document.body.appendChild(a);
          a.click();
          setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 800);
          if (window.PD) {
            window.PD.toast('Downloaded ' + fname + (passHdr === 'credit_spent' ? ' · 1 credit used' : ''));
            window.PD.refreshPass();
          }
        });
      })
      .catch(function () { if (window.PD) window.PD.toast('Network error during export.', true); });
  }

  function downloadPreviewPng() {
    if (!doc) return;
    fetch('/api/preview/' + state.slug + '.png?' + qs(), { credentials: 'same-origin' })
      .then(function (r) { if (!r.ok) throw new Error('preview'); return r.blob(); })
      .then(function (blob) {
        var a = document.createElement('a');
        a.href = URL.createObjectURL(blob);
        a.download = 'parceldie-preview-' + state.slug + '.png';
        document.body.appendChild(a);
        a.click();
        setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 800);
        if (window.PD) window.PD.toast('Downloaded watermarked preview PNG (free).');
      })
      .catch(function () { if (window.PD) window.PD.toast('Could not create preview PNG.', true); });
  }

  // ------------------------------------------------------------------ events

  function switchView(v) {
    state.view = v;
    els.view2d.hidden = v !== '2d';
    els.view3d.hidden = v !== '3d';
    document.querySelectorAll('.stage-tab').forEach(function (t) {
      var on = t.dataset.view === v;
      t.classList.toggle('is-active', on);
      t.setAttribute('aria-selected', on ? 'true' : 'false');
    });
    if (v === '3d' && foldView) {
      foldView.resize();
      foldView.setFold(state.fold);
    }
  }

  function bind() {
    els.structure.addEventListener('change', function () {
      window.location.href = '/dieline/' + els.structure.value;
    });

    document.querySelectorAll('.seg-btn[data-unit]').forEach(function (b) {
      b.addEventListener('click', function () {
        var nu = b.dataset.unit;
        if (nu === state.units) return;
        var oldF = unitFactor(), newF = UNIT_MM[nu];
        ['L', 'W', 'H'].forEach(function (k) {
          var mm = state[k] * oldF;
          state[k] = round2(mm / newF);
          els[k].value = state[k];
        });
        state.units = nu;
        document.querySelectorAll('.seg-btn[data-unit]').forEach(function (x) { x.classList.toggle('is-active', x.dataset.unit === nu); });
        fetchDoc();
      });
    });
    document.querySelectorAll('.seg-btn[data-mode]').forEach(function (b) {
      b.addEventListener('click', function () {
        state.mode = b.dataset.mode;
        document.querySelectorAll('.seg-btn[data-mode]').forEach(function (x) { x.classList.toggle('is-active', x.dataset.mode === state.mode); });
        fetchDoc();
      });
    });
    ['L', 'W', 'H'].forEach(function (k) {
      els[k].addEventListener('input', function () {
        var v = parseFloat(els[k].value);
        if (!(v > 0)) return;
        state[k] = v;
        scheduleFetch();
      });
    });
    els.board.addEventListener('change', function () {
      if (els.board.value === 'custom') {
        state.board = 'custom';
        els.customTWrap.hidden = false;
        state.t = parseFloat(els.customT.value) || 1.5;
      } else {
        state.board = els.board.value;
        els.customTWrap.hidden = true;
      }
      updateThickLabel();
      fetchDoc();
    });
    els.customT.addEventListener('input', function () {
      state.t = parseFloat(els.customT.value) || 1.5;
      updateThickLabel();
      scheduleFetch();
    });
    els.bleed.addEventListener('input', function () {
      state.bleed = parseFloat(els.bleed.value);
      updateThickLabel();
      scheduleFetch();
    });
    document.querySelectorAll('#presetChips .chip-btn').forEach(function (b) {
      b.addEventListener('click', function () {
        var p = b.dataset.preset.split(',').map(Number);
        state.L = round2(p[0] / unitFactor());
        state.W = round2(p[1] / unitFactor());
        state.H = round2(p[2] / unitFactor());
        els.L.value = state.L; els.W.value = state.W; els.H.value = state.H;
        fetchDoc();
      });
    });
    document.querySelectorAll('.swatch').forEach(function (b) {
      b.addEventListener('click', function () {
        state.material = b.dataset.material;
        document.querySelectorAll('.swatch').forEach(function (x) { x.classList.toggle('is-active', x === b); });
        if (foldView) foldView.setMaterial(state.material);
      });
    });
    var accent = $('accentColor');
    if (accent) {
      accent.addEventListener('input', function () {
        state.accent = accent.value;
        if (foldView) foldView.setAccent(state.accent);
      });
    }
    var accentClear = $('accentClear');
    if (accentClear) {
      accentClear.addEventListener('click', function () {
        state.accent = null;
        if (foldView) foldView.setAccent(null);
      });
    }
    var upload = $('labelUpload');
    if (upload) {
      upload.addEventListener('change', function () {
        var file = upload.files && upload.files[0];
        if (!file) return;
        if (file.size > 4 * 1024 * 1024) { if (window.PD) window.PD.toast('Image is over 4 MB — pick a smaller file.', true); return; }
        var reader = new FileReader();
        reader.onload = function () {
          var img = new Image();
          img.onload = function () {
            state.labelImg = img;
            if (foldView) foldView.setLabel(img);
            if (state.view !== '3d') switchView('3d');
          };
          img.src = reader.result;
        };
        reader.readAsDataURL(file);
      });
    }
    document.querySelectorAll('.layer-toggles input[type="checkbox"]').forEach(function (cb) {
      cb.addEventListener('change', applyLayerVisibility);
    });
    document.querySelectorAll('.stage-tab').forEach(function (t) {
      t.addEventListener('click', function () { switchView(t.dataset.view); });
    });
    if (els.foldSlider) {
      els.foldSlider.addEventListener('input', function () {
        state.fold = parseFloat(els.foldSlider.value) / 100;
        if (els.foldPct) els.foldPct.textContent = Math.round(state.fold * 100) + '%';
        if (foldView) foldView.setFold(state.fold);
      });
    }
    document.querySelectorAll('[data-fold]').forEach(function (b) {
      b.addEventListener('click', function () {
        var v = parseFloat(b.dataset.fold);
        state.fold = v / 100;
        if (els.foldSlider) els.foldSlider.value = String(v);
        if (els.foldPct) els.foldPct.textContent = v + '%';
        if (foldView) foldView.setFold(state.fold);
      });
    });
    document.querySelectorAll('[data-export]').forEach(function (b) {
      b.addEventListener('click', function () { exportFile(b.dataset.export, false); });
    });
    if (els.previewPng) els.previewPng.addEventListener('click', downloadPreviewPng);
    window.addEventListener('resize', function () { if (state.view === '3d' && foldView) foldView.resize(); });
  }

  function init() {
    // reflect initial state in the controls
    document.querySelectorAll('.seg-btn[data-unit]').forEach(function (x) { x.classList.toggle('is-active', x.dataset.unit === state.units); });
    document.querySelectorAll('.seg-btn[data-mode]').forEach(function (x) { x.classList.toggle('is-active', x.dataset.mode === state.mode); });
    if (PAGE.boards.some(function (b) { return b.key === state.board; })) {
      els.board.value = state.board;
    } else {
      els.board.value = 'custom';
      state.board = 'custom';
      els.customTWrap.hidden = false;
    }
    els.bleed.value = String(state.bleed);
    refreshLabels();
    showHexFields();
    updateThickLabel();
    bind();
    fetchDoc();
  }

  if (window.PD) window.PD.onPassChange(function () { /* badge updated in main.js */ });
  init();
})();
