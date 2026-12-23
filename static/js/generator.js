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
    art: { img: null, url: null, name: '', opacity: 0.85, scale: 1, ox: 0, oy: 0, flip: false, mode: '2d' },
    // Outside / inside board finish (independent colours) + surface gloss (0 matte .. 1 gloss)
    finish: { outer: '#ba8c62', outerKey: 'kraft', inner: '#ba8c62', innerKey: 'kraft', gloss: 0 },
    // Panel-by-panel design: mode 'panel' (Panel Editor) or 'full' (Full Sheet artwork)
    design: { mode: 'panel', editSide: 'outer', selectedFace: null, panels: {} }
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
    autoSpinBtn: $('autoSpinBtn'), save3dPng: $('save3dPng'),
    outerFinishRow: $('outerFinishRow'), innerFinishRow: $('innerFinishRow'),
    outerColor: $('outerColor'), innerColor: $('innerColor'),
    outerColorHex: $('outerColorHex'), innerColorHex: $('innerColorHex'),
    glossSeg: $('glossSeg'), designModeSeg: $('designModeSeg'),
    panelEditor: $('panelEditor'), fullSheetPanel: $('fullSheetPanel'),
    editSideSeg: $('editSideSeg'), panelChips: $('panelChips'), panelEditHead: $('panelEditHead'),
    panelForm: $('panelForm'),
    ppBgCustom: $('ppBgCustom'), ppBgColor: $('ppBgColor'), ppBgSwatches: $('ppBgSwatches'),
    ppInheritHint: $('ppInheritHint'),
    ppText1: $('ppText1'), ppText2: $('ppText2'), ppTextColor: $('ppTextColor'),
    ppBold: $('ppBold'), ppTextSize: $('ppTextSize'), ppTextSizeVal: $('ppTextSizeVal'),
    ppAlignSeg: $('ppAlignSeg'), ppLogoUpload: $('ppLogoUpload'), ppLogoControls: $('ppLogoControls'),
    ppLogoName: $('ppLogoName'), ppLogoScale: $('ppLogoScale'), ppLogoScaleVal: $('ppLogoScaleVal'),
    ppLogoX: $('ppLogoX'), ppLogoXVal: $('ppLogoXVal'), ppLogoY: $('ppLogoY'), ppLogoYVal: $('ppLogoYVal'),
    ppLogoRot: $('ppLogoRot'), ppLogoRotVal: $('ppLogoRotVal'),
    ppLogoReset: $('ppLogoReset'), ppLogoRemove: $('ppLogoRemove'), ppResetPanel: $('ppResetPanel')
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
    // The 3D model comes first: it computes each panel's upright-on-box design basis that the
    // 2D dieline and the panel textures both use.
    if (foldView) {
      foldView.setModel(doc.model);
      applyFinish();
      foldView.setFold(state.fold);
    }
    render2D(doc);
    renderStats(doc);
    // Refresh the panel editor for this structure/size
    var defs = panelsFor(doc);
    if (!state.design.selectedFace || !defs.some(function (x) { return x.faceId === state.design.selectedFace; })) {
      state.design.selectedFace = defaultPanelFace(defs);
    }
    renderPanelChips();
    syncPanelForm();
    if (foldView) {
      syncDesignTo3D();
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
    var defsEl = svgEl('defs', { 'data-layer': 'panelDefs' });
    svg.appendChild(defsEl);
    // geometry is in sheet coordinates -> page coordinates (same transform as the SVG/PDF exporters)
    var root = svgEl('g', { transform: 'translate(' + (margin - minx) + ' ' + (margin - miny) + ')' });
    svg.appendChild(root);

    var gBleed = svgEl('g', { 'data-layer': 'bleed', fill: 'none', stroke: '#10B981', 'stroke-width': 0.45 * u, 'stroke-dasharray': (1.1 * u) + ' ' + (1.5 * u) });
    d.layers.bleed.forEach(function (lp) {
      gBleed.appendChild(svgEl('path', { d: pathD(lp.points, true) }));
    });
    root.appendChild(gBleed);

    // Panel Editor fills: one clipped colour face per panel (outer or inside surface, per edit side)
    var gPanels = svgEl('g', { 'data-layer': 'panels' });
    root.appendChild(gPanels);
    var gPanelSel = svgEl('g', { 'data-layer': 'panelSel', fill: 'none', stroke: '#b07a48', 'stroke-width': 1.6 * u, 'stroke-dasharray': (4 * u) + ' ' + (3 * u), 'stroke-linejoin': 'round' });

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
    root.appendChild(gPanelSel);

    host.appendChild(svg);
    layerEls = { defs: defsEl, bleed: gBleed, perf: gPerf, art: gArt, artImg: artImg, fold: gFold, cut: gCut, annotations: gAnn, panels: gPanels, panelSel: gPanelSel };
    var hasPerf = (d.layers.perf || []).length > 0;
    if (els.layerPerfToggle) els.layerPerfToggle.hidden = !hasPerf;
    if (els.legendPerf) els.legendPerf.hidden = !hasPerf;
    applyLayerVisibility();
    renderPanels2D();
    applyArtwork2D();
    // keep the readable caption for screen readers / tests
    host.setAttribute('data-signature', d.signature);
    host.setAttribute('data-sheet', sh.w + 'x' + sh.h);
  }

  // ------------------------------------------------------------------ panel editor (per-panel design)

  // Friendly English panel names keyed by the real face IDs from geometry.py.
  var PANEL_NAMES = {
    'mailer-box': { base: 'Bottom', back: 'Back', lid: 'Lid / Top', front: 'Front', wl_outer: 'Left', wr_outer: 'Right' },
    'rsc-shipping-box': { p1: 'Front', p2: 'Right', p3: 'Back', p4: 'Left',
      tf1: 'Top Flap 1', tf2: 'Top Flap 2', tf3: 'Top Flap 3', tf4: 'Top Flap 4',
      bf1: 'Bottom Flap 1', bf2: 'Bottom Flap 2', bf3: 'Bottom Flap 3', bf4: 'Bottom Flap 4' },
    'tuck-end-carton': { front: 'Front', side_l: 'Left', back: 'Back', side_r: 'Right', top_closure: 'Lid / Top', bot_closure: 'Bottom' },
    'straight-tuck-end': { front: 'Front', side_l: 'Left', back: 'Back', side_r: 'Right', top_closure: 'Lid / Top', bot_closure: 'Bottom' },
    'sleeve-box': { bottom: 'Bottom', side_a: 'Front', top: 'Lid / Top', side_b: 'Back' },
    'two-piece-box': { b_base: 'Base Bottom', b_front: 'Base Front', b_back: 'Base Back', b_left: 'Base Left', b_right: 'Base Right',
      l_base: 'Lid / Top', l_front: 'Lid Front', l_back: 'Lid Back', l_left: 'Lid Left', l_right: 'Lid Right' },
    'auto-lock-bottom': { front: 'Front', side_l: 'Left', back: 'Back', side_r: 'Right', top_closure: 'Lid / Top',
      bot_back: 'Bottom Lock (Back)', bot_front: 'Bottom Lock (Front)' },
    'snap-lock-bottom': { front: 'Front', side_l: 'Left', back: 'Back', side_r: 'Right', top_closure: 'Lid / Top',
      bot_side_side_l: 'Bottom Side L', bot_side_side_r: 'Bottom Side R', bot_back: 'Bottom Lock (Back)', bot_front: 'Bottom Lock (Front)' },
    'gable-box': { front: 'Front', side_l: 'Left', back: 'Back', side_r: 'Right', roof_front: 'Roof Front', roof_back: 'Roof Back',
      handle_front: 'Top / Handle Front', handle_back: 'Top / Handle Back',
      gable_end_side_l: 'Gable End L', gable_end_side_r: 'Gable End R',
      bot_side_side_l: 'Bottom Side L', bot_side_side_r: 'Bottom Side R', bot_back: 'Bottom Lock (Back)', bot_front: 'Bottom Lock (Front)' },
    'display-tray': { base: 'Bottom', back: 'Back', front: 'Front', left: 'Left', right: 'Right' },
    'hexagon-box': { b_base: 'Base Bottom', b_wall0: 'Base Wall 1', b_wall1: 'Base Wall 2', b_wall2: 'Base Wall 3',
      b_wall3: 'Base Wall 4', b_wall4: 'Base Wall 5', b_wall5: 'Base Wall 6',
      l_base: 'Lid / Top', l_wall0: 'Lid Wall 1', l_wall1: 'Lid Wall 2', l_wall2: 'Lid Wall 3',
      l_wall3: 'Lid Wall 4', l_wall4: 'Lid Wall 5', l_wall5: 'Lid Wall 6' },
    'pillow-box': { front: 'Front', back: 'Back' }
  };

  var PANEL_SWATCHES = ['#ffffff', '#f4e9d8', '#1b2a33', '#b07a48', '#2f6f5e', '#c93b4b', '#f5c542', '#3b82f6'];
  var panelsCache = null;

  function polyBBox(poly) {
    var x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    poly.forEach(function (pt) {
      if (pt[0] < x0) x0 = pt[0]; if (pt[0] > x1) x1 = pt[0];
      if (pt[1] < y0) y0 = pt[1]; if (pt[1] > y1) y1 = pt[1];
    });
    return { x0: x0, y0: y0, x1: x1, y1: y1 };
  }

  function fallbackPanelName(f) {
    if (!f || !f.id) return '';
    var id = String(f.id), lb = String(f.label || '').toUpperCase();
    if (/tab|ear|dust|tuck|glue|roll/.test(id)) return '';
    if (/^(TAB|GLUE|DUST|TUCK|ROLL|CORNER EAR|LID EAR)/.test(lb)) return '';
    return (f.label || id).toLowerCase().replace(/\b\w/g, function (c) { return c.toUpperCase(); });
  }

  function buildPanelDefs(d) {
    var out = [];
    var slug = d.structure || state.slug;
    var map = PANEL_NAMES[slug] || {};
    var holesByFace = {};
    (d.layers.holes || []).forEach(function (h) {
      if (h && h.face) (holesByFace[h.face] = holesByFace[h.face] || []).push(h.points);
    });
    if (d.model && d.model.type === 'rig') {
      var hasMap = Object.keys(map).length > 0;
      d.model.faces.forEach(function (f) {
        var name = map[f.id] || (hasMap ? '' : fallbackPanelName(f));
        if (!name) return;
        var poly = f.poly.map(function (pt) { return [pt[0], -pt[1]]; });
        var bb = polyBBox(poly);
        out.push({
          faceId: f.id, name: name, poly: poly, holes: holesByFace[f.id] || [], bbox: bb,
          w: Math.max(1e-3, bb.x1 - bb.x0), h: Math.max(1e-3, bb.y1 - bb.y0), isPrint: !!f.print
        });
      });
    } else if (d.model && d.model.type === 'pillow') {
      var loops = (d.layers.cut || []).filter(function (lp) { return lp.closed && lp.points && lp.points.length > 8; });
      var midY = (d.sheet.miny + d.sheet.maxy) / 2;
      var frontLoop = null, backLoop = null;
      loops.forEach(function (lp) {
        var cy = 0; lp.points.forEach(function (pt) { cy += pt[1]; }); cy /= lp.points.length;
        if (cy < midY) frontLoop = lp; else backLoop = lp;
      });
      [['front', 'Front', frontLoop], ['back', 'Back', backLoop]].forEach(function (row) {
        if (!row[2]) return;
        var poly = row[2].points;
        var bb = polyBBox(poly);
        out.push({
          faceId: row[0], name: row[1], poly: poly, holes: [], bbox: bb,
          w: Math.max(1e-3, bb.x1 - bb.x0), h: Math.max(1e-3, bb.y1 - bb.y0), isPrint: row[0] === 'front'
        });
      });
    }
    return out;
  }

  function panelsFor(d) {
    var sh = (d && d.sheet) || {};
    var sig = [d && d.signature, d && d.structure, sh.w, sh.h].join('|');
    if (panelsCache && panelsCache.sig === sig) return panelsCache.defs;
    var defs = buildPanelDefs(d);
    panelsCache = { sig: sig, defs: defs, extras: buildExtraFaces(d, defs) };
    return defs;
  }

  // Non-editable faces (tabs, dust flaps, tuck, ears...) are still tinted with the finish colour so
  // the 2D dieline reads as one sheet.
  function buildExtraFaces(d, defs) {
    var ids = {};
    defs.forEach(function (x) { ids[x.faceId] = true; });
    var out = [];
    var holesByFace = {};
    (d.layers.holes || []).forEach(function (h) {
      if (h && h.face) (holesByFace[h.face] = holesByFace[h.face] || []).push(h.points);
    });
    if (d.model && d.model.type === 'rig') {
      d.model.faces.forEach(function (f) {
        if (ids[f.id]) return;
        out.push({ poly: f.poly.map(function (pt) { return [pt[0], -pt[1]]; }), holes: holesByFace[f.id] || [] });
      });
    }
    return out;
  }

  function fallbackBasis(def) {
    return {
      M: [1, 0, 0, 1],
      ref: [(def.bbox.x0 + def.bbox.x1) / 2, (def.bbox.y0 + def.bbox.y1) / 2],
      u0: -def.w / 2, v0: -def.h / 2, dw: def.w, dh: def.h
    };
  }

  // Design frame ("upright on the folded box") -> flat sheet, computed in three-lite at the closed
  // state. Falls back to the sheet frame for the curved pillow box.
  function basisFor(def, side) {
    var b = foldView && foldView.panelBasis && foldView.panelBasis[def.faceId] && foldView.panelBasis[def.faceId][side];
    return b || fallbackBasis(def);
  }

  function defaultPanelFace(defs) {
    var lid = defs.filter(function (x) { return /Lid \/ Top|Top \/ Handle/.test(x.name); })[0];
    if (lid) return lid.faceId;
    var pr = defs.filter(function (x) { return x.isPrint; })[0];
    if (pr) return pr.faceId;
    return defs.length ? defs[0].faceId : null;
  }

  function panelDisplayName(def, side) {
    if (!def) return '';
    if (side === 'outer') return def.name;
    if (def.name === 'Lid / Top') return 'Inside Lid';
    if (def.name === 'Top / Handle Front') return 'Inside Top Handle';
    if (def.name === 'Top / Handle Back') return 'Inside Top Handle Back';
    return 'Inside ' + def.name;
  }

  function newPanelState() {
    return {
      bg: null, text1: '', text2: '', textColor: '#1b2a33', size: 16, bold: true, align: 'center',
      img: null, url: null, name: '', imgTok: 0, scale: 100, ox: 0, oy: 0, rot: 0
    };
  }

  function getPanel(faceId, side) {
    var f = state.design.panels[faceId] || (state.design.panels[faceId] = {});
    if (!f[side]) f[side] = newPanelState();
    return f[side];
  }

  function selectedDef() {
    var defs = doc ? panelsFor(doc) : [];
    var id = state.design.selectedFace;
    for (var i = 0; i < defs.length; i++) if (defs[i].faceId === id) return defs[i];
    return null;
  }

  // Render a panel's text + logo into a transparent canvas sized to the panel (mm -> px).
  function panelTexture(p, wmm, hmm) {
    if (!p || (!p.text1 && !p.text2 && !p.img)) return null;
    var sig = [p.text1, p.text2, p.textColor, p.size, p.bold, p.align, p.imgTok, p.scale, p.ox, p.oy, p.rot,
      wmm.toFixed(2), hmm.toFixed(2)].join('|');
    if (p._tex && p._tex.sig === sig) return p._tex.canvas;
    var pxPerMm = Math.max(2.5, Math.min(9, 720 / Math.max(wmm, hmm)));
    var cw = Math.max(16, Math.round(wmm * pxPerMm));
    var chh = Math.max(16, Math.round(hmm * pxPerMm));
    var cv = document.createElement('canvas');
    cv.width = cw; cv.height = chh;
    var c = cv.getContext('2d');
    c.scale(cw / wmm, chh / hmm);
    c.imageSmoothingEnabled = true;
    if (p.img) {
      var iw = p.img.naturalWidth || p.img.width || 300;
      var ih = p.img.naturalHeight || p.img.height || 300;
      var fit = Math.min(wmm, hmm) * 0.6;
      var dw, dh;
      if (iw >= ih) { dw = fit; dh = fit * ih / iw; } else { dh = fit; dw = fit * iw / ih; }
      var k = (p.scale || 100) / 100;
      dw *= k; dh *= k;
      c.save();
      c.translate(wmm / 2 + (p.ox || 0) / 100 * wmm, hmm / 2 + (p.oy || 0) / 100 * hmm);
      c.rotate((p.rot || 0) * Math.PI / 180);
      try { c.drawImage(p.img, -dw / 2, -dh / 2, dw, dh); } catch (e) { /* ignore */ }
      c.restore();
    }
    var lines = [p.text1, p.text2].filter(function (t) { return t && t.trim(); });
    if (lines.length) {
      var base = Math.max(4, Math.min(60, p.size || 16)) / 100 * hmm;
      var maxW = wmm * 0.92;
      var weight = p.bold ? '800 ' : '500 ';
      var fam = '"Helvetica Neue", Helvetica, Arial, sans-serif';
      c.font = weight + base + 'px ' + fam;
      var widest = 0;
      lines.forEach(function (t) { widest = Math.max(widest, c.measureText(t).width); });
      if (widest > maxW && widest > 0) base = base * maxW / widest;
      c.font = weight + base + 'px ' + fam;
      c.fillStyle = p.textColor || '#1b2a33';
      c.textBaseline = 'middle';
      var align = p.align || 'center';
      c.textAlign = align === 'left' ? 'left' : (align === 'right' ? 'right' : 'center');
      var tx = align === 'left' ? wmm * 0.06 : (align === 'right' ? wmm * 0.94 : wmm / 2);
      var lh = base * 1.14;
      var y0 = hmm / 2 - (lines.length > 1 ? lh * 0.5 : 0);
      lines.forEach(function (t, idx) {
        c.fillText(t, tx, y0 + idx * lh + base * 0.04);
      });
    }
    p._tex = { sig: sig, canvas: cv };
    return cv;
  }

  function renderPanels2D() {
    if (!doc || !layerEls.panels) return;
    var g = layerEls.panels, sel = layerEls.panelSel, defsEl = layerEls.defs;
    g.innerHTML = '';
    sel.innerHTML = '';
    if (defsEl) defsEl.innerHTML = '';
    if (state.design.mode !== 'panel') { g.style.display = 'none'; sel.style.display = 'none'; return; }
    g.style.display = ''; sel.style.display = '';
    var defs = panelsFor(doc);
    var side = state.design.editSide;
    var sideCol = state.finish[side];
    var u = doc.sheet.page_w / 560;
    // Tint non-editable faces (tabs, dust flaps, tuck, ears) with the same finish colour
    if (panelsCache && panelsCache.extras) {
      panelsCache.extras.forEach(function (ex) {
        var ed = pathD(ex.poly, true) + (ex.holes.length ? ' ' + ex.holes.map(function (hp) { return pathD(hp, true); }).join(' ') : '');
        g.appendChild(svgEl('path', { d: ed, fill: sideCol, 'fill-rule': 'evenodd', stroke: 'none', 'pointer-events': 'none' }));
      });
    }
    defs.forEach(function (def) {
      var p = getPanel(def.faceId, side);
      var bg = p.bg || sideCol;
      var dStr = pathD(def.poly, true) + (def.holes.length ? ' ' + def.holes.map(function (hp) { return pathD(hp, true); }).join(' ') : '');
      var pg = svgEl('path', {
        d: dStr, fill: bg, 'fill-rule': 'evenodd', stroke: 'none',
        'data-face-id': def.faceId, 'data-panel-side': side
      });
      pg.addEventListener('click', function (ev) { if (ev && ev.stopPropagation) ev.stopPropagation(); selectFace(def.faceId); });
      g.appendChild(pg);
      var basis = basisFor(def, side);
      var tex = panelTexture(p, basis.dw, basis.dh);
      if (tex) {
        var cid = 'pdclip-' + def.faceId;
        if (defsEl) {
          var cp = svgEl('clipPath', { id: cid, clipPathUnits: 'userSpaceOnUse' });
          cp.appendChild(svgEl('path', { d: dStr, 'clip-rule': 'evenodd' }));
          defsEl.appendChild(cp);
        }
        var url = tex.toDataURL('image/png');
        // Place the design texture through the panel basis. The dieline schematic never shows
        // mirrored lettering and prefers upright text: of the rotation-only placements that fit
        // the panel box, pick the one where the design's "down" points down the sheet.
        var M = basis.M;
        var detM = M[0] * M[3] - M[1] * M[2];
        var cands = detM < 0
          ? [[M[0], M[2], -M[1], -M[3]], [-M[0], -M[2], M[1], M[3]]]
          : [[M[0], M[2], M[1], M[3]], [-M[0], -M[2], -M[1], -M[3]]];
        var pick = cands[0];
        for (var ci = 0; ci < cands.length; ci++) {
          var ca = cands[ci];
          if (ca[3] > 1e-6 || (Math.abs(ca[3]) <= 1e-6 && ca[0] > 0)) { pick = ca; break; }
        }
        var a = pick[0], b = pick[1], c = pick[2], d = pick[3];
        var tx = basis.ref[0] + a * basis.u0 + c * basis.v0;
        var ty = basis.ref[1] + b * basis.u0 + d * basis.v0;
        var mat = [a, b, c, d, tx, ty].map(function (v) { return (+v.toFixed(5)); }).join(' ');
        var wrap = svgEl('g', { 'clip-path': 'url(#' + cid + ')', 'pointer-events': 'none', 'data-panel-wrap': def.faceId });
        var ig = svgEl('g', { transform: 'matrix(' + mat + ')' });
        var im = svgEl('image', {
          x: 0, y: 0, width: basis.dw, height: basis.dh,
          href: url, preserveAspectRatio: 'none', 'data-panel-tex': def.faceId
        });
        try { im.setAttributeNS('http://www.w3.org/1999/xlink', 'xlink:href', url); } catch (e) { /* older Safari */ }
        ig.appendChild(im);
        wrap.appendChild(ig);
        g.appendChild(wrap);
      }
      if (def.faceId === state.design.selectedFace) {
        sel.appendChild(svgEl('path', { d: dStr, 'fill-rule': 'evenodd', 'stroke-width': 1.6 * u }));
      }
    });
  }

  function selectFace(faceId) {
    state.design.selectedFace = faceId;
    renderPanelChips();
    syncPanelForm();
    renderPanels2D();
  }

  function renderPanelChips() {
    if (!els.panelChips || !doc) return;
    var defs = panelsFor(doc);
    els.panelChips.innerHTML = '';
    defs.forEach(function (def) {
      var b = document.createElement('button');
      b.type = 'button';
      b.className = 'panel-chip' + (def.faceId === state.design.selectedFace ? ' is-active' : '');
      b.dataset.faceId = def.faceId;
      b.textContent = def.name;
      b.setAttribute('aria-pressed', def.faceId === state.design.selectedFace ? 'true' : 'false');
      b.addEventListener('click', function () { selectFace(def.faceId); });
      els.panelChips.appendChild(b);
    });
  }

  function syncPanelForm() {
    var def = selectedDef();
    var side = state.design.editSide;
    if (els.panelEditHead) {
      els.panelEditHead.textContent = def ? (panelDisplayName(def, side) + ' · ' + (side === 'outer' ? 'Outside' : 'Inside')) : '';
    }
    var editable = !!def;
    if (els.panelForm) els.panelForm.hidden = !editable;
    if (!def) return;
    var p = getPanel(def.faceId, side);
    if (els.ppInheritHint) els.ppInheritHint.textContent = p.bg ? '' : ('(inherits ' + (side === 'outer' ? 'Outside' : 'Inside') + ' finish)');
    if (els.ppBgCustom) els.ppBgCustom.checked = !!p.bg;
    if (els.ppBgColor) els.ppBgColor.value = p.bg || state.finish[side];
    if (els.ppBgSwatches) {
      els.ppBgSwatches.innerHTML = '';
      PANEL_SWATCHES.forEach(function (col) {
        var b = document.createElement('button');
        b.type = 'button';
        b.className = 'pp-sw' + (p.bg && p.bg.toLowerCase() === col ? ' is-active' : '');
        b.style.background = col;
        b.dataset.color = col;
        b.title = col;
        b.setAttribute('aria-label', 'Panel colour ' + col);
        b.addEventListener('click', function () {
          p.bg = col; syncPanelForm(); refreshDesign();
        });
        els.ppBgSwatches.appendChild(b);
      });
    }
    if (els.ppText1) els.ppText1.value = p.text1 || '';
    if (els.ppText2) els.ppText2.value = p.text2 || '';
    if (els.ppTextColor) els.ppTextColor.value = p.textColor || '#1b2a33';
    if (els.ppBold) els.ppBold.checked = !!p.bold;
    if (els.ppTextSize) els.ppTextSize.value = String(p.size || 16);
    if (els.ppTextSizeVal) els.ppTextSizeVal.textContent = Math.round(p.size || 16) + '%';
    document.querySelectorAll('#ppAlignSeg .seg-btn').forEach(function (b) {
      b.classList.toggle('is-active', (b.dataset.align || 'center') === (p.align || 'center'));
    });
    if (els.ppLogoControls) els.ppLogoControls.hidden = !p.img;
    if (els.ppLogoName) els.ppLogoName.textContent = p.name ? ('Loaded: ' + p.name) : '';
    if (els.ppLogoScale) els.ppLogoScale.value = String(p.scale || 100);
    if (els.ppLogoScaleVal) els.ppLogoScaleVal.textContent = Math.round(p.scale || 100) + '%';
    if (els.ppLogoX) els.ppLogoX.value = String(p.ox || 0);
    if (els.ppLogoXVal) els.ppLogoXVal.textContent = Math.round(p.ox || 0) + '%';
    if (els.ppLogoY) els.ppLogoY.value = String(p.oy || 0);
    if (els.ppLogoYVal) els.ppLogoYVal.textContent = Math.round(p.oy || 0) + '%';
    if (els.ppLogoRot) els.ppLogoRot.value = String(p.rot || 0);
    if (els.ppLogoRotVal) els.ppLogoRotVal.textContent = Math.round(p.rot || 0) + '°';
  }

  function syncDesignTo3D() {
    if (!foldView) return;
    if (state.design.mode !== 'panel' || !doc) { foldView.setPanelDesign(null); return; }
    var defs = panelsFor(doc);
    var panels = {};
    defs.forEach(function (def) {
      var f = state.design.panels[def.faceId];
      if (!f) return;
      ['outer', 'inner'].forEach(function (side) {
        var p = f[side];
        if (!p) return;
        var basis = basisFor(def, side);
        var tex = panelTexture(p, basis.dw, basis.dh);
        if (!p.bg && !tex) return;
        panels[def.faceId] = panels[def.faceId] || {};
        panels[def.faceId][side] = { bg: p.bg || null, tex: tex || null };
      });
    });
    foldView.setPanelDesign({ panels: panels });
  }

  function refreshDesign() {
    renderPanels2D();
    syncDesignTo3D();
  }

  function hexLabel(hex) { return String(hex || '').toUpperCase(); }

  function applyFinish() {
    if (els.outerColorHex) els.outerColorHex.textContent = hexLabel(state.finish.outer);
    if (els.innerColorHex) els.innerColorHex.textContent = hexLabel(state.finish.inner);
    state.material = state.finish.outerKey === 'black' ? 'charcoal' : state.finish.outerKey;
    if (foldView) foldView.setFinish({ outer: state.finish.outer, inner: state.finish.inner, gloss: state.finish.gloss });
  }

  function markFinishRow(row, key, color) {
    if (!row) return;
    row.querySelectorAll('.swatch').forEach(function (b) {
      b.classList.toggle('is-active', key !== 'custom' && b.dataset.finish === key);
    });
    var pick = row.parentNode ? row.parentNode.querySelector('.color-pick') : null;
    if (pick) pick.classList.toggle('is-custom', key === 'custom');
  }

  function setFinishColor(side, color, key) {
    state.finish[side] = color;
    state.finish[side + 'Key'] = key;
    var row = side === 'outer' ? els.outerFinishRow : els.innerFinishRow;
    var inp = side === 'outer' ? els.outerColor : els.innerColor;
    if (inp) inp.value = color;
    markFinishRow(row, key, color);
    applyFinish();
    syncPanelForm();
    renderPanels2D();
  }

  function setDesignMode(mode) {
    state.design.mode = mode === 'full' ? 'full' : 'panel';
    document.querySelectorAll('#designModeSeg .seg-btn').forEach(function (b) {
      b.classList.toggle('is-active', b.dataset.designmode === state.design.mode);
    });
    if (els.panelEditor) els.panelEditor.hidden = state.design.mode !== 'panel';
    if (els.fullSheetPanel) els.fullSheetPanel.hidden = state.design.mode !== 'full';
    refreshDesign();
    applyArtwork2D();
    syncArtworkTo3D();
  }

  function bindPanelEditor() {
    // Outside / inside finish swatches + custom colour pickers
    document.querySelectorAll('.swatch[data-side]').forEach(function (b) {
      b.addEventListener('click', function () {
        setFinishColor(b.dataset.side, b.dataset.color, b.dataset.finish);
      });
    });
    if (els.outerColor) els.outerColor.addEventListener('input', function () { setFinishColor('outer', els.outerColor.value, 'custom'); });
    if (els.innerColor) els.innerColor.addEventListener('input', function () { setFinishColor('inner', els.innerColor.value, 'custom'); });
    if (els.glossSeg) {
      els.glossSeg.querySelectorAll('.seg-btn').forEach(function (b) {
        b.addEventListener('click', function () {
          state.finish.gloss = parseFloat(b.dataset.gloss) || 0;
          els.glossSeg.querySelectorAll('.seg-btn').forEach(function (x) { x.classList.toggle('is-active', x === b); });
          applyFinish();
        });
      });
    }
    // Panel Editor / Full Sheet tabs
    if (els.designModeSeg) {
      els.designModeSeg.querySelectorAll('.seg-btn').forEach(function (b) {
        b.addEventListener('click', function () { setDesignMode(b.dataset.designmode); });
      });
    }
    // Editing side (also chooses which surface the 2D dieline previews)
    if (els.editSideSeg) {
      els.editSideSeg.querySelectorAll('.seg-btn').forEach(function (b) {
        b.addEventListener('click', function () {
          state.design.editSide = b.dataset.side === 'inner' ? 'inner' : 'outer';
          els.editSideSeg.querySelectorAll('.seg-btn').forEach(function (x) { x.classList.toggle('is-active', x === b); });
          syncPanelForm();
          renderPanels2D();
        });
      });
    }
    function editSelected(fn) {
      var def = selectedDef();
      if (!def) return null;
      var p = getPanel(def.faceId, state.design.editSide);
      fn(p);
      return p;
    }
    if (els.ppBgCustom) els.ppBgCustom.addEventListener('change', function () {
      editSelected(function (p) { p.bg = els.ppBgCustom.checked ? (els.ppBgColor ? els.ppBgColor.value : '#ffffff') : null; });
      syncPanelForm(); refreshDesign();
    });
    if (els.ppBgColor) els.ppBgColor.addEventListener('input', function () {
      editSelected(function (p) { p.bg = els.ppBgColor.value; });
      syncPanelForm(); refreshDesign();
    });
    if (els.ppText1) els.ppText1.addEventListener('input', function () { editSelected(function (p) { p.text1 = els.ppText1.value; }); refreshDesign(); });
    if (els.ppText2) els.ppText2.addEventListener('input', function () { editSelected(function (p) { p.text2 = els.ppText2.value; }); refreshDesign(); });
    if (els.ppTextColor) els.ppTextColor.addEventListener('input', function () { editSelected(function (p) { p.textColor = els.ppTextColor.value; }); refreshDesign(); });
    if (els.ppBold) els.ppBold.addEventListener('change', function () { editSelected(function (p) { p.bold = els.ppBold.checked; }); refreshDesign(); });
    if (els.ppTextSize) els.ppTextSize.addEventListener('input', function () {
      var v = parseFloat(els.ppTextSize.value) || 16;
      if (els.ppTextSizeVal) els.ppTextSizeVal.textContent = Math.round(v) + '%';
      editSelected(function (p) { p.size = v; }); refreshDesign();
    });
    if (els.ppAlignSeg) {
      els.ppAlignSeg.querySelectorAll('.seg-btn').forEach(function (b) {
        b.addEventListener('click', function () {
          editSelected(function (p) { p.align = b.dataset.align || 'center'; });
          syncPanelForm(); refreshDesign();
        });
      });
    }
    if (els.ppLogoUpload) {
      els.ppLogoUpload.addEventListener('change', function () {
        var file = els.ppLogoUpload.files && els.ppLogoUpload.files[0];
        if (!file) return;
        if (file.size > 8 * 1024 * 1024) {
          if (window.PD) window.PD.toast('Logo is over 8 MB — pick a smaller file.', true);
          els.ppLogoUpload.value = '';
          return;
        }
        var reader = new FileReader();
        reader.onload = function () {
          var img = new Image();
          img.onload = function () {
            editSelected(function (p) {
              p.img = img; p.url = reader.result; p.name = file.name || 'logo'; p.imgTok = (p.imgTok || 0) + 1;
              p.scale = 100; p.ox = 0; p.oy = 0; p.rot = 0;
            });
            syncPanelForm(); refreshDesign();
            if (window.PD) window.PD.toast('Logo loaded locally — nothing was uploaded.');
          };
          img.onerror = function () { if (window.PD) window.PD.toast('Could not read that image file.', true); };
          img.src = reader.result;
        };
        reader.readAsDataURL(file);
      });
    }
    function logoSlider(el, outEl, unit, key, fn) {
      if (!el) return;
      el.addEventListener('input', function () {
        var v = parseFloat(el.value) || 0;
        if (outEl) outEl.textContent = Math.round(v) + unit;
        editSelected(function (p) { p[key] = fn ? fn(v) : v; });
        refreshDesign();
      });
    }
    logoSlider(els.ppLogoScale, els.ppLogoScaleVal, '%', 'scale');
    logoSlider(els.ppLogoX, els.ppLogoXVal, '%', 'ox');
    logoSlider(els.ppLogoY, els.ppLogoYVal, '%', 'oy');
    logoSlider(els.ppLogoRot, els.ppLogoRotVal, '°', 'rot');
    if (els.ppLogoReset) els.ppLogoReset.addEventListener('click', function () {
      editSelected(function (p) { p.scale = 100; p.ox = 0; p.oy = 0; p.rot = 0; });
      syncPanelForm(); refreshDesign();
    });
    if (els.ppLogoRemove) els.ppLogoRemove.addEventListener('click', function () {
      editSelected(function (p) { p.img = null; p.url = null; p.name = ''; p.imgTok = (p.imgTok || 0) + 1; });
      if (els.ppLogoUpload) els.ppLogoUpload.value = '';
      syncPanelForm(); refreshDesign();
    });
    if (els.ppResetPanel) els.ppResetPanel.addEventListener('click', function () {
      var def = selectedDef();
      if (!def) return;
      var f = state.design.panels[def.faceId] || (state.design.panels[def.faceId] = {});
      f[state.design.editSide] = newPanelState();
      if (els.ppLogoUpload) els.ppLogoUpload.value = '';
      syncPanelForm(); refreshDesign();
    });
    if (els.save3dPng) els.save3dPng.addEventListener('click', saveMockupPng);
  }

  function saveMockupPng() {
    if (!doc || !foldView) return;
    if (state.view !== '3d') switchView('3d');
    foldView.resize();
    foldView.exportPNG().then(function (blob) {
      if (!blob) { if (window.PD) window.PD.toast('Could not create the 3D mockup PNG.', true); return; }
      var a = document.createElement('a');
      a.href = URL.createObjectURL(blob);
      a.download = 'parceldie-' + state.slug + '-3d-mockup.png';
      document.body.appendChild(a);
      a.click();
      setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 800);
      if (window.PD) window.PD.toast('Saved 3D mockup PNG (free).');
    });
  }

  // ------------------------------------------------------------------ client-side artwork (2D overlay + 3D wrap)

  function applyArtwork2D() {
    if (!doc || !layerEls.artImg) return;
    var imgEl = layerEls.artImg;
    var a = state.art;
    if (!a.img || !a.url || a.mode !== '2d' || state.design.mode !== 'full') {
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
    if (a.img && a.mode === '3d' && state.design.mode === 'full') {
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
            setDesignMode('full');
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
    bindPanelEditor();
    bindArtwork();
    bindCamera();
    updateArtwork();
    bind();
    // Sync the finish / design controls with the initial state
    applyFinish();
    setDesignMode(state.design.mode);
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
