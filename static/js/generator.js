/* ParcelDie dieline generator page: live 2D SVG dieline, 3D fold preview, stats & gated exports. */
(function () {
  'use strict';
  var dataEl = document.getElementById('pageData');
  if (!dataEl) return;
  var PAGE = JSON.parse(dataEl.textContent);
  var $ = function (id) { return document.getElementById(id); };

  var UNIT_MM = { mm: 1, cm: 10, 'in': 25.4 };
  var OPT_KEYS = ['handle_style', 'window_style', 'window_size', 'thumb_notch', 'hang_tab', 'tear_strip'];
  var OPT_SPEC = (PAGE.meta && PAGE.meta.options) || {};
  function defaultOptions() {
    var o = {};
    OPT_KEYS.forEach(function (k) {
      o[k] = (OPT_SPEC[k] && OPT_SPEC[k].default) || (k === 'window_size' ? 'medium' : (k === 'thumb_notch' || k === 'tear_strip' ? 'off' : 'none'));
    });
    return o;
  }
  var state = {
    slug: PAGE.slug, meta: PAGE.meta,
    L: parseFloat(PAGE.pre.L), W: parseFloat(PAGE.pre.W), H: parseFloat(PAGE.pre.H),
    units: PAGE.pre.units || 'mm', mode: PAGE.pre.mode || 'inner',
    board: PAGE.pre.board || PAGE.meta.board, t: null, bleed: parseFloat(PAGE.pre.bleed || 3),
    material: 'kraft', accent: null, labelImg: null, fold: 1, view: '2d',
    options: defaultOptions(),
    art: { img: null, url: null, name: '', opacity: 0.85, scale: 1, ox: 0, oy: 0, flip: false, mode: '2d' }
  };
  if (PAGE.pre.t != null && PAGE.pre.t !== '') {
    var preT = parseFloat(PAGE.pre.t);
    if (isFinite(preT) && preT >= 0.1 && preT <= 12) { state.t = preT; state.board = 'custom'; }
  }
  var els = {
    form: $('genForm'), structure: $('structureSelect'),
    L: $('inputL'), W: $('inputW'), H: $('inputH'), wrapW: $('wrapW'), dimsInputs: $('dimsInputs'),
    hexNote: $('hexNote'), lblL: $('lblL'), lblW: $('lblW'), lblH: $('lblH'),
    board: $('boardSelect'), customTWrap: $('customTWrap'), customT: $('customT'), thickValue: $('thickValue'),
    bleed: $('bleedInput'), bleedValue: $('bleedValue'),
    dielineSvg: $('dielineSvg'), view2d: $('view2d'), view3d: $('view3d'),
    canvas3d: $('fold3d'), foldSlider: $('foldSlider'), foldPct: $('foldPct'),
    stats: $('statsRow'), error: $('genError'),
    previewPng: $('btnPreviewPng'),
    optHandle: $('optHandleStyle'), optWindow: $('optWindowStyle'), optWindowSize: $('optWindowSize'),
    optHang: $('optHangTab'), optThumb: $('optThumbNotch'), optTear: $('optTearStrip'),
    fHandle: $('optFieldHandle'), fWindow: $('optFieldWindow'), fHang: $('optFieldHang'),
    fThumb: $('optFieldThumb'), fTear: $('optFieldTear'), optChips: $('optPresetChips'),
    artUpload: $('artworkUpload'), artControls: $('artControls'), artName: $('artFileName'),
    artOpacity: $('artOpacity'), artOpacityVal: $('artOpacityVal'),
    artScale: $('artScale'), artScaleVal: $('artScaleVal'),
    artOffX: $('artOffX'), artOffY: $('artOffY'),
    artFit: $('artFit'), artFlip: $('artFlip'), artClear: $('artClear'),
    layerPerfToggle: $('layerPerfToggle'), legendPerf: $('legendPerf'),
    zoomPct: $('zoomPct'), zoomIn: $('zoomIn'), zoomOut: $('zoomOut'),
    autoSpinBtn: $('autoSpinBtn')
  };

  var doc = null, seq = 0, timer = null;
  var layerEls = {};
  var foldView = window.PDFold && els.canvas3d ? window.PDFold.create(els.canvas3d) : null;
  if (foldView) {
    window.PDFoldView = foldView;  // handy for debugging and automated checks
    foldView.onZoom = function (z) {
      if (els.zoomPct) els.zoomPct.textContent = Math.round(z * 100) + '%';
    };
    foldView.onAutoSpinChange = function (on) {
      if (els.autoSpinBtn) {
        els.autoSpinBtn.classList.toggle('is-active', on);
        els.autoSpinBtn.setAttribute('aria-pressed', on ? 'true' : 'false');
      }
    };
    foldView.onOrbit = function () {
      // A manual drag leaves the preset highlight behind.
      document.querySelectorAll('.cam-btn[data-cam]').forEach(function (x) { x.classList.remove('is-active'); });
    };
  }

  // ------------------------------------------------------------------ state <-> inputs

  function unitFactor() { return UNIT_MM[state.units]; }
  function toUnit(mm) { return mm / unitFactor(); }
  function round2(v) { return Math.round(v * 100) / 100; }

  function detectBoardKey() {
    // if t matches a preset within 1e-6 keep that board key, otherwise custom
  }

  function boardParam() {
    if (state.board === 'custom') {
      var t = parseFloat(state.t);
      if (!isFinite(t) || t < 0.1 || t > 12) t = parseFloat(els.customT.value) || 1.5;
      return 't=' + encodeURIComponent(t);
    }
    return 'board=' + encodeURIComponent(state.board);
  }

  function qs() {
    var s = 'L=' + encodeURIComponent(state.L) + '&W=' + encodeURIComponent(state.W) + '&H=' + encodeURIComponent(state.H) +
      '&units=' + encodeURIComponent(state.units) + '&mode=' + encodeURIComponent(state.mode) +
      '&' + boardParam() + '&bleed=' + encodeURIComponent(state.bleed);
    OPT_KEYS.forEach(function (k) {
      var v = state.options[k];
      var def = OPT_SPEC[k] && OPT_SPEC[k].default;
      if (v != null && v !== def) s += '&' + k + '=' + encodeURIComponent(v);
    });
    return s;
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
      syncArtworkTo3D();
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

    var gPerf = svgEl('g', { 'data-layer': 'perf', fill: 'none', stroke: '#7c3aed', 'stroke-width': 0.6 * u, 'stroke-dasharray': (3.4 * u) + ' ' + (1.4 * u), 'stroke-linecap': 'butt' });
    (d.layers.perf || []).forEach(function (lp) {
      gPerf.appendChild(svgEl('path', { d: pathD(lp.points, false) }));
    });
    root.appendChild(gPerf);

    // client-side artwork overlay (aligned to the flat sheet bounding box; never stored on the server)
    var gArt = svgEl('g', { 'data-layer': 'artwork' });
    var artImg = svgEl('image', { preserveAspectRatio: 'none', x: minx, y: miny, width: sh.w, height: sh.h, opacity: 0 });
    artImg.setAttribute('data-art-img', '1');
    gArt.appendChild(artImg);
    root.appendChild(gArt);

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
    layerEls = { bleed: gBleed, perf: gPerf, art: gArt, artImg: artImg, fold: gFold, cut: gCut, annotations: gAnn };
    var hasPerf = (d.layers.perf || []).length > 0;
    if (els.layerPerfToggle) els.layerPerfToggle.hidden = !hasPerf;
    if (els.legendPerf) els.legendPerf.hidden = !hasPerf;
    applyLayerVisibility();
    applyArtwork2D();
    // keep the readable caption for screen readers / tests
    host.setAttribute('data-signature', d.signature);
    host.setAttribute('data-sheet', sh.w + 'x' + sh.h);
  }

  // ------------------------------------------------------------------ client-side artwork (2D overlay + 3D wrap)

  function applyArtwork2D() {
    if (!doc || !layerEls.artImg) return;
    var imgEl = layerEls.artImg;
    var a = state.art;
    if (!a.img || !a.url || a.mode !== '2d') {
      imgEl.setAttribute('opacity', '0');
      if (layerEls.art) layerEls.art.style.display = 'none';
      return;
    }
    var sh = doc.sheet;
    var cx = (sh.minx + sh.maxx) / 2, cy = (sh.miny + sh.maxy) / 2;
    var sx = a.scale * (a.flip ? -1 : 1), sy = a.scale;
    imgEl.setAttribute('href', a.url);
    try { imgEl.setAttributeNS('http://www.w3.org/1999/xlink', 'xlink:href', a.url); } catch (e) { /* older Safari */ }
    imgEl.setAttribute('opacity', String(a.opacity));
    imgEl.setAttribute('transform', 'translate(' + (cx + a.ox) + ' ' + (cy + a.oy) + ') scale(' + sx.toFixed(4) + ' ' + sy.toFixed(4) + ') translate(' + (-cx) + ' ' + (-cy) + ')');
    if (layerEls.art) layerEls.art.style.display = '';
  }

  function syncArtworkTo3D() {
    if (!foldView) return;
    var a = state.art;
    if (a.img && a.mode === '3d') {
      foldView.setArtwork({ img: a.img, opacity: a.opacity, scale: a.scale, ox: a.ox, oy: a.oy, flip: a.flip });
    } else {
      foldView.setArtwork(null);
    }
  }

  function updateArtwork() {
    var a = state.art;
    if (els.artControls) els.artControls.hidden = !a.img;
    if (els.artName) els.artName.textContent = a.name ? ('Loaded: ' + a.name) : '';
    if (els.artOpacity && els.artOpacityVal) els.artOpacityVal.textContent = Math.round(a.opacity * 100) + '%';
    if (els.artScale && els.artScaleVal) els.artScaleVal.textContent = Math.round(a.scale * 100) + '%';
    if (els.artFlip) els.artFlip.classList.toggle('is-active', !!a.flip);
    applyArtwork2D();
    syncArtworkTo3D();
  }

  function bindArtwork() {
    if (els.artUpload) {
      els.artUpload.addEventListener('change', function () {
        var file = els.artUpload.files && els.artUpload.files[0];
        if (!file) return;
        if (file.size > 12 * 1024 * 1024) {
          if (window.PD) window.PD.toast('Artwork is over 12 MB — pick a smaller file.', true);
          els.artUpload.value = '';
          return;
        }
        var reader = new FileReader();
        reader.onload = function () {
          var img = new Image();
          img.onload = function () {
            state.art.img = img;
            state.art.url = reader.result;
            state.art.name = file.name || 'artwork';
            state.art.mode = '2d';
            document.querySelectorAll('#artModeSeg .seg-btn').forEach(function (b) {
              b.classList.toggle('is-active', b.dataset.artmode === '2d');
            });
            updateArtwork();
            if (window.PD) window.PD.toast('Artwork loaded locally — preview only, nothing was uploaded.');
          };
          img.onerror = function () {
            if (window.PD) window.PD.toast('Could not read that image file.', true);
          };
          img.src = reader.result;
        };
        reader.readAsDataURL(file);
      });
    }

    document.querySelectorAll('#artModeSeg .seg-btn').forEach(function (b) {
      b.addEventListener('click', function () {
        state.art.mode = b.dataset.artmode;
        document.querySelectorAll('#artModeSeg .seg-btn').forEach(function (x) {
          x.classList.toggle('is-active', x === b);
        });
        if (state.art.mode === '3d') switchView('3d');
        updateArtwork();
      });
    });

    if (els.artOpacity) {
      els.artOpacity.addEventListener('input', function () {
        state.art.opacity = Math.max(0, Math.min(100, parseFloat(els.artOpacity.value))) / 100;
        updateArtwork();
      });
    }
    if (els.artScale) {
      els.artScale.addEventListener('input', function () {
        state.art.scale = Math.max(0.4, Math.min(1.6, parseFloat(els.artScale.value) / 100));
        updateArtwork();
      });
    }
    if (els.artOffX) {
      els.artOffX.addEventListener('input', function () {
        state.art.ox = parseFloat(els.artOffX.value) || 0;
        updateArtwork();
      });
    }
    if (els.artOffY) {
      els.artOffY.addEventListener('input', function () {
        state.art.oy = parseFloat(els.artOffY.value) || 0;
        updateArtwork();
      });
    }
    if (els.artFit) {
      els.artFit.addEventListener('click', function () {
        state.art.scale = 1; state.art.ox = 0; state.art.oy = 0; state.art.flip = false;
        if (els.artScale) els.artScale.value = '100';
        if (els.artOffX) els.artOffX.value = '0';
        if (els.artOffY) els.artOffY.value = '0';
        updateArtwork();
      });
    }
    if (els.artFlip) {
      els.artFlip.addEventListener('click', function () {
        state.art.flip = !state.art.flip;
        updateArtwork();
      });
    }
    if (els.artClear) {
      els.artClear.addEventListener('click', function () {
        state.art.img = null; state.art.url = null; state.art.name = '';
        state.art.scale = 1; state.art.ox = 0; state.art.oy = 0; state.art.flip = false;
        if (els.artUpload) els.artUpload.value = '';
        if (els.artScale) els.artScale.value = '100';
        if (els.artOffX) els.artOffX.value = '0';
        if (els.artOffY) els.artOffY.value = '0';
        updateArtwork();
      });
    }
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

  // ------------------------------------------------------------------ structure options UI

  var OPT_PRESETS = [
    { id: 'gift', label: 'Gift Window', need: 'window_style', set: { window_style: 'rect', window_size: 'medium' } },
    { id: 'handle', label: 'Carry Handles', need: 'handle_style', set: null },
    { id: 'hang', label: 'Retail Hang', need: 'hang_tab', set: { hang_tab: 'round' } },
    { id: 'tear', label: 'Tear Strip', need: 'tear_strip', set: { tear_strip: 'on' } }
  ];

  function optValid(key, val) {
    var sp = OPT_SPEC[key];
    return !sp || (sp.values || []).indexOf(val) >= 0;
  }

  function syncWindowSizeEnabled() {
    if (els.optWindowSize) els.optWindowSize.disabled = state.options.window_style === 'none' || !optValid('window_style', 'rect');
  }

  function syncOptionInputs() {
    if (els.optHandle) els.optHandle.value = state.options.handle_style;
    if (els.optWindow) els.optWindow.value = state.options.window_style;
    if (els.optWindowSize) els.optWindowSize.value = state.options.window_size;
    if (els.optHang) els.optHang.value = state.options.hang_tab;
    if (els.optThumb) els.optThumb.checked = state.options.thumb_notch === 'on';
    if (els.optTear) els.optTear.checked = state.options.tear_strip === 'on';
    syncWindowSizeEnabled();
  }

  function setupOptionsUI() {
    // read optional option values from the shareable URL
    try {
      var q = new URLSearchParams(window.location.search);
      OPT_KEYS.forEach(function (k) {
        var v = q.get(k);
        if (v != null && optValid(k, v)) state.options[k] = v;
      });
    } catch (e) { /* ignore */ }

    function showField(key, el) {
      var sp = OPT_SPEC[key];
      var multi = !!(sp && (sp.values || []).length > 1);
      if (el) el.hidden = !multi;
      return multi;
    }
    showField('handle_style', els.fHandle);
    showField('window_style', els.fWindow);
    showField('hang_tab', els.fHang);
    showField('thumb_notch', els.fThumb);
    showField('tear_strip', els.fTear);

    function filterSelect(sel, key) {
      if (!sel) return;
      var sp = OPT_SPEC[key];
      var vals = sp ? sp.values : null;
      if (vals) {
        Array.prototype.forEach.call(sel.options, function (o) {
          var ok = vals.indexOf(o.value) >= 0;
          o.hidden = !ok;
          o.disabled = !ok;
        });
        if (vals.indexOf(state.options[key]) < 0) state.options[key] = sp.default;
      }
      sel.value = state.options[key];
    }
    filterSelect(els.optHandle, 'handle_style');
    filterSelect(els.optWindow, 'window_style');
    filterSelect(els.optWindowSize, 'window_size');
    filterSelect(els.optHang, 'hang_tab');
    syncOptionInputs();

    if (els.optChips) {
      els.optChips.innerHTML = '';
      OPT_PRESETS.forEach(function (p) {
        var sp = OPT_SPEC[p.need];
        if (sp && (sp.values || []).length <= 1) return;
        var b = document.createElement('button');
        b.type = 'button';
        b.className = 'chip chip-btn';
        b.textContent = p.label;
        b.dataset.optPreset = p.id;
        b.addEventListener('click', function () {
          var set = p.set;
          if (p.id === 'handle') set = { handle_style: state.slug === 'gable-box' ? 'top_slot' : 'side_oval' };
          Object.keys(set).forEach(function (k) { if (optValid(k, set[k])) state.options[k] = set[k]; });
          syncOptionInputs();
          fetchDoc();
        });
        els.optChips.appendChild(b);
      });
      var rb = document.createElement('button');
      rb.type = 'button';
      rb.className = 'chip chip-btn';
      rb.textContent = 'Reset options';
      rb.addEventListener('click', function () {
        state.options = defaultOptions();
        syncOptionInputs();
        fetchDoc();
      });
      els.optChips.appendChild(rb);
    }
  }

  function bindOptions() {
    function onSel(el, key) {
      if (!el) return;
      el.addEventListener('change', function () {
        state.options[key] = el.value;
        syncWindowSizeEnabled();
        fetchDoc();
      });
    }
    onSel(els.optHandle, 'handle_style');
    onSel(els.optWindow, 'window_style');
    onSel(els.optWindowSize, 'window_size');
    onSel(els.optHang, 'hang_tab');
    if (els.optThumb) {
      els.optThumb.addEventListener('change', function () {
        state.options.thumb_notch = els.optThumb.checked ? 'on' : 'off';
        fetchDoc();
      });
    }
    if (els.optTear) {
      els.optTear.addEventListener('change', function () {
        state.options.tear_strip = els.optTear.checked ? 'on' : 'off';
        fetchDoc();
      });
    }
  }

  function bindCamera() {
    if (!foldView) return;
    if (els.autoSpinBtn) {
      els.autoSpinBtn.addEventListener('click', function () { foldView.toggleAutoSpin(); });
    }
    document.querySelectorAll('.cam-btn[data-cam]').forEach(function (b) {
      b.addEventListener('click', function () {
        document.querySelectorAll('.cam-btn[data-cam]').forEach(function (x) { x.classList.toggle('is-active', x === b); });
        foldView.setPreset(b.dataset.cam, true);
      });
    });
    if (els.zoomIn) els.zoomIn.addEventListener('click', function () { foldView.zoomBy(1.18); });
    if (els.zoomOut) els.zoomOut.addEventListener('click', function () { foldView.zoomBy(1 / 1.18); });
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
    if (foldView && v !== '3d') foldView.setAutoSpin(false);
    if (v === '3d' && foldView) {
      foldView.resize();
      foldView.setFold(state.fold);
      syncArtworkTo3D();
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
    function markFoldBtn(v) {
      document.querySelectorAll('[data-fold]').forEach(function (x) {
        x.classList.toggle('is-active', String(v) === x.dataset.fold);
      });
    }
    if (els.foldSlider) {
      els.foldSlider.addEventListener('input', function () {
        state.fold = parseFloat(els.foldSlider.value) / 100;
        if (els.foldPct) els.foldPct.textContent = Math.round(state.fold * 100) + '%';
        markFoldBtn(Math.round(state.fold * 100));
        if (foldView) foldView.setFold(state.fold);
      });
    }
    document.querySelectorAll('[data-fold]').forEach(function (b) {
      b.addEventListener('click', function () {
        var v = parseFloat(b.dataset.fold);
        state.fold = v / 100;
        if (els.foldSlider) els.foldSlider.value = String(v);
        if (els.foldPct) els.foldPct.textContent = v + '%';
        markFoldBtn(v);
        if (foldView) foldView.animateFold(state.fold, 200);
      });
    });
    document.querySelectorAll('[data-export]').forEach(function (b) {
      b.addEventListener('click', function () { exportFile(b.dataset.export, false); });
    });
    if (els.previewPng) els.previewPng.addEventListener('click', downloadPreviewPng);
    window.addEventListener('resize', function () { if (state.view === '3d' && foldView) foldView.resize(); });
    // Mobile browser bars / rotation change the canvas height without always firing window.resize.
    if (window.ResizeObserver && els.canvas3d && foldView) {
      var ro = new ResizeObserver(function () { if (state.view === '3d' && foldView) foldView.resize(); });
      ro.observe(els.canvas3d);
    }
  }

  function init() {
    // reflect initial state in the controls
    document.querySelectorAll('.seg-btn[data-unit]').forEach(function (x) { x.classList.toggle('is-active', x.dataset.unit === state.units); });
    document.querySelectorAll('.seg-btn[data-mode]').forEach(function (x) { x.classList.toggle('is-active', x.dataset.mode === state.mode); });
    if (state.board !== 'custom' && PAGE.boards.some(function (b) { return b.key === state.board; })) {
      els.board.value = state.board;
    } else {
      els.board.value = 'custom';
      state.board = 'custom';
      els.customTWrap.hidden = false;
      if (state.t == null) state.t = parseFloat(els.customT.value) || 1.5;
      els.customT.value = state.t;
    }
    els.bleed.value = String(state.bleed);
    refreshLabels();
    showHexFields();
    updateThickLabel();
    setupOptionsUI();
    bindOptions();
    bindArtwork();
    bindCamera();
    updateArtwork();
    bind();
    // First paint comes from the document the server already embedded (no API round trip).
    if (PAGE.doc && PAGE.doc.sheet && PAGE.doc.layers) {
      doc = PAGE.doc;
      renderAll();
    } else {
      fetchDoc();
    }
  }

  if (window.PD) window.PD.onPassChange(function () { /* badge updated in main.js */ });
  init();
})();
