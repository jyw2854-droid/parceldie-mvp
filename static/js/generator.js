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
    design: { mode: 'panel', editSide: 'outer', selectedFace: null, panels: {} },
    // Print PDF options (gated $7 export) + free tile-count plan + 3D share link state
    print: { mode: 'dieline', sheet: 'single', sharedView: false },
    plan: null
  };
  if (PAGE.pre.t != null && PAGE.pre.t !== '') {
    var preT = parseFloat(PAGE.pre.t);
    if (isFinite(preT) && preT >= 0.1 && preT <= 12) { state.t = preT; state.board = 'custom'; }
  }
  // Catalog preset (/template/<slug>): start with the preset's exact structural options
  if (PAGE.pre && PAGE.pre.opt) {
    OPT_KEYS.forEach(function (k) {
      var v = PAGE.pre.opt[k];
      if (typeof v === 'string' && OPT_SPEC[k] && (OPT_SPEC[k].values || []).indexOf(v) >= 0) state.options[k] = v;
    });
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
    ppLogoReset: $('ppLogoReset'), ppLogoRemove: $('ppLogoRemove'), ppResetPanel: $('ppResetPanel'),
    printModeSeg: $('printModeSeg'), printSheetSeg: $('printSheetSeg'), printPlanBadge: $('printPlanBadge'),
    btnShare3d: $('btnShare3d'), share3dBtn: $('share3dBtn')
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

  function isNgonSlug(s) { return s === 'hexagon-box' || s === 'octagon-box'; }

  function showHexFields() {
    var hex = isNgonSlug(state.slug);
    if (els.wrapW) els.wrapW.classList.toggle('is-hidden', hex);
    if (els.dimsInputs) els.dimsInputs.classList.toggle('two', hex);
    if (els.hexNote) {
      els.hexNote.hidden = !hex;
      if (hex) {
        els.hexNote.textContent = state.slug === 'octagon-box'
          ? 'Octagon: W is derived — across flats = cos(22.5°) × across corners = 0.9239 × L.'
          : 'Hexagon: W is derived — across flats = √3/2 × across corners.';
      }
    }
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
    fetchPrintPlan();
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
    'octagon-box': { b_base: 'Base Bottom', b_wall0: 'Base Wall 1', b_wall1: 'Base Wall 2', b_wall2: 'Base Wall 3',
      b_wall3: 'Base Wall 4', b_wall4: 'Base Wall 5', b_wall5: 'Base Wall 6', b_wall6: 'Base Wall 7', b_wall7: 'Base Wall 8',
      l_base: 'Lid / Top', l_wall0: 'Lid Wall 1', l_wall1: 'Lid Wall 2', l_wall2: 'Lid Wall 3', l_wall3: 'Lid Wall 4',
      l_wall4: 'Lid Wall 5', l_wall5: 'Lid Wall 6', l_wall6: 'Lid Wall 7', l_wall7: 'Lid Wall 8' },
    'flip-top-box': { base: 'Bottom', back: 'Back Wall', lid: 'Lid / Top', front: 'Front Wall', left: 'Left', right: 'Right' },
    'drawer-box': { b_base: 'Tray Bottom', b_front: 'Tray Front', b_back: 'Tray Back', b_left: 'Tray Left', b_right: 'Tray Right',
      l_bottom: 'Sleeve Bottom', l_side_a: 'Sleeve Side', l_top: 'Sleeve Top', l_side_b: 'Sleeve Side 2' },
    'hsc-box': { p1: 'Front', p2: 'Side', p3: 'Back', p4: 'Side' },
    'suitcase-box': { front: 'Front', side_l: 'Left', back: 'Back', side_r: 'Right', handle_front: 'Top / Handle', handle_back: 'Top / Handle' },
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
      // the pillow outline is one curved loop; the server hands over the two flat panel polygons
      var mp = d.model.panels || {};
      [['front', 'Front', mp.front], ['back', 'Back', mp.back]].forEach(function (row) {
        if (!row[2]) return;
        var poly = row[2];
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

  // Rotation-only placement of a panel's design frame on the flat sheet (never mirrored).
  // Shared by the 2D panel texture, the 3D texture and the 1:1 artwork PDF export.
  function panelPlacement(def, side) {
    var basis = basisFor(def, side);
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
    return { a: a, b: b, c: c, d: d, tx: tx, ty: ty, dw: basis.dw, dh: basis.dh };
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
        var pl = panelPlacement(def, side);
        var mat = [pl.a, pl.b, pl.c, pl.d, pl.tx, pl.ty].map(function (v) { return (+v.toFixed(5)); }).join(' ');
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
    if (isNgonSlug(d.structure)) {
      cells[4] = ['Across flats', dims.across_flats + ' mm'];
    }
    els.stats.innerHTML = cells.map(function (c) {
      return '<div class="stat"><span>' + c[0] + '</span><strong>' + c[1] + '</strong></div>';
    }).join('');
  }

  // ------------------------------------------------------------------ exports

  function _fnameFromResp(r, fmt) {
    var cd = r.headers.get('Content-Disposition') || '';
    var m = /filename="([^"]+)"/.exec(cd);
    return m ? m[1] : ('parceldie-' + state.slug + '.' + fmt);
  }

  function _downloadBlob(blob, fname, passHdr, note) {
    var a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = fname;
    document.body.appendChild(a);
    a.click();
    setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 800);
    if (window.PD) {
      window.PD.toast('Downloaded ' + fname + (note || '') + (passHdr === 'credit_spent' ? ' · 1 credit used' : ''));
      window.PD.refreshPass();
    }
  }

  function exportFile(fmt, isRetry) {
    if (!doc) return;
    if (fmt === 'pdf') { exportPrintPdf(isRetry); return; }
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
        var fname = _fnameFromResp(r, fmt);
        var passHdr = r.headers.get('X-ParcelDie-Pass');
        return r.blob().then(function (blob) { _downloadBlob(blob, fname, passHdr); });
      })
      .catch(function () { if (window.PD) window.PD.toast('Network error during export.', true); });
  }

  // Print PDF: POSTs the Panel Editor design (artwork mode) so the server can render the
  // 1:1 artwork + dieline proof or the tiled A4 / Letter pages. Paywall (402) is identical.
  function exportPrintPdf(isRetry, override) {
    if (!doc) return;
    var o = override || state.print;
    var mode = o.mode === 'artwork' ? 'artwork' : 'dieline';
    var sheet = (o.sheet === 'a4' || o.sheet === 'letter') ? o.sheet : 'single';
    var payload = { mode: mode, sheet: sheet, design: mode === 'artwork' ? buildDesignPayload() : null };
    var url = '/api/export/' + state.slug + '/pdf?' + qs();
    fetch(url, {
      method: 'POST', credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    })
      .then(function (r) {
        if (r.status === 402 || r.status === 403) {
          return r.json().catch(function () { return {}; }).then(function (j) {
            if (!isRetry && window.PD) {
              window.PD.openDialog(null, { onSuccess: function () { exportPrintPdf(true, o); } });
            } else if (window.PD) {
              window.PD.toast(j.message || 'A pass is required.', true);
            }
          });
        }
        if (!r.ok) {
          return r.json().catch(function () { return {}; }).then(function (j) {
            if (window.PD) window.PD.toast(j.message || 'Print PDF export failed.', true);
          });
        }
        var fname = _fnameFromResp(r, 'pdf');
        var passHdr = r.headers.get('X-ParcelDie-Pass');
        var note = '';
        if (mode === 'artwork') {
          var pn = parseInt(r.headers.get('X-ParcelDie-Artwork-Panels') || '0', 10) || 0;
          var ln = parseInt(r.headers.get('X-ParcelDie-Artwork-Logos') || '0', 10) || 0;
          note = ' · artwork (' + pn + ' panel' + (pn === 1 ? '' : 's') + (ln ? ', ' + ln + ' logo' + (ln === 1 ? '' : 's') : '') + ')';
        }
        return r.blob().then(function (blob) { _downloadBlob(blob, fname, passHdr, note); });
      })
      .catch(function () { if (window.PD) window.PD.toast('Network error during export.', true); });
  }

  // ------------------------------------------------------------------ free tile-count plan

  var planTimer = null;
  function fetchPrintPlan() {
    clearTimeout(planTimer);
    planTimer = setTimeout(function () {
      if (!doc) return;
      fetch('/api/print-plan/' + state.slug + '?' + qs(), { credentials: 'same-origin' })
        .then(function (r) { return r.ok ? r.json() : null; })
        .then(function (j) { if (j && j.ok) { state.plan = j; updatePrintPlanBadge(); } })
        .catch(function () { /* badge keeps its last value */ });
    }, 140);
  }

  function _tileText(tp) {
    return tp.cols + '×' + tp.rows + ' = ' + tp.pages + ' ' + tp.name + ' page' + (tp.pages === 1 ? '' : 's');
  }

  function updatePrintPlanBadge() {
    var el = els.printPlanBadge;
    if (!el) return;
    var p = state.plan;
    if (!p) { el.textContent = 'Free preview: tile count loads with the dieline.'; return; }
    var a4 = p.tiles.a4, lt = p.tiles.letter, sel = state.print.sheet || 'single';
    var over = (sel === 'a4' && a4.pages > p.max_pages) || (sel === 'letter' && lt.pages > p.max_pages);
    var html = 'Free preview · A4 tile: <b>' + _tileText(a4) + '</b> · US Letter tile: <b>' + _tileText(lt) + '</b> · ' + p.overlap_mm + ' mm overlap · 50 mm ruler';
    if (sel === 'a4') html += ' · selected: <b>' + a4.pages + ' A4 pages (' + a4.cols + '×' + a4.rows + ', ' + a4.orientation + ')</b>';
    if (sel === 'letter') html += ' · selected: <b>' + lt.pages + ' US Letter pages (' + lt.cols + '×' + lt.rows + ', ' + lt.orientation + ')</b>';
    if (over) html += ' · over the ' + p.max_pages + '-page tile limit — use the 1:1 single sheet';
    el.innerHTML = html;
    el.classList.toggle('is-over', !!over);
  }

  // ------------------------------------------------------------------ artwork design payload (PDF export)

  // Rasterise a Panel Editor logo (PNG / JPEG / WebP / SVG) to a clean, bounded PNG (or JPEG) data URL.
  function rasterizeLogo(p) {
    if (!p || !p.img) return null;
    if (p._logoData && p._logoData.tok === p.imgTok && p._logoData.src === p.url) return p._logoData.data;
    var img = p.img;
    var iw = img.naturalWidth || img.width || 300, ih = img.naturalHeight || img.height || 300;
    if (!(iw > 0) || !(ih > 0)) { iw = 300; ih = 300; }
    var side = function (maxPx) {
      var k = Math.min(1, maxPx / Math.max(iw, ih));
      return [Math.max(1, Math.round(iw * k)), Math.max(1, Math.round(ih * k))];
    };
    function draw(maxPx) {
      var wh = side(maxPx);
      var cv = document.createElement('canvas');
      cv.width = wh[0]; cv.height = wh[1];
      var ctx = cv.getContext('2d');
      ctx.imageSmoothingEnabled = true;
      ctx.drawImage(img, 0, 0, wh[0], wh[1]);
      return cv;
    }
    var data = null;
    try {
      var cv = draw(800);
      data = cv.toDataURL('image/png');
      if (data.length > 500000) data = cv.toDataURL('image/jpeg', 0.86);
      if (data.length > 1700000) data = draw(520).toDataURL('image/jpeg', 0.82);
    } catch (e) { data = null; }
    p._logoData = { tok: p.imgTok, src: p.url, data: data };
    return data;
  }

  function panelExportItem(p, def, side) {
    if (!p) return null;
    var hasContent = p.bg || (p.text1 && p.text1.trim()) || (p.text2 && p.text2.trim()) || p.img;
    if (!hasContent) return null;
    var pl = panelPlacement(def, side);
    var item = {
      bg: p.bg || null,
      text1: (p.text1 || '').slice(0, 40), text2: (p.text2 || '').slice(0, 40),
      textColor: p.textColor || '#1b2a33', size: p.size || 16, bold: !!p.bold, align: p.align || 'center',
      frame: { m: [pl.a, pl.b, pl.c, pl.d], tx: pl.tx, ty: pl.ty, dw: pl.dw, dh: pl.dh }
    };
    if (p.img) {
      var logo = rasterizeLogo(p);
      if (logo) {
        item.logo = logo; item.logoScale = p.scale || 100; item.logoX = p.ox || 0; item.logoY = p.oy || 0; item.logoRot = p.rot || 0;
      }
    }
    return item;
  }

  function buildDesignPayload() {
    var panels = {};
    if (doc) {
      panelsFor(doc).forEach(function (def) {
        var f = state.design.panels[def.faceId];
        if (!f) return;
        ['outer', 'inner'].forEach(function (side) {
          var item = panelExportItem(f[side], def, side);
          if (!item) return;
          panels[def.faceId] = panels[def.faceId] || {};
          panels[def.faceId][side] = item;
        });
      });
    }
    return {
      v: 1,
      finish: { outer: state.finish.outer, inner: state.finish.inner, gloss: state.finish.gloss ? 1 : 0 },
      panels: panels
    };
  }

  // ------------------------------------------------------------------ 3D share link (#cfg=...)

  function utf8ToB64url(s) {
    var bytes = new TextEncoder().encode(s);
    var bin = '';
    for (var i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
    return btoa(bin).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
  }
  function b64urlToUtf8(s) {
    s = String(s || '').replace(/-/g, '+').replace(/_/g, '/');
    while (s.length % 4) s += '=';
    var bin = atob(s);
    var bytes = new Uint8Array(bin.length);
    for (var i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
    return new TextDecoder().decode(bytes);
  }
  function hexOk(v) { return typeof v === 'string' && /^#[0-9a-fA-F]{6}$/.test(v); }
  function numOk(v) { return typeof v === 'number' && isFinite(v); }
  function keyForColor(color) {
    var c = String(color || '').toLowerCase();
    if (c === '#ba8c62') return 'kraft';
    if (c === '#f3efe4') return 'white';
    if (c === '#2f353b') return 'black';
    return 'custom';
  }

  // Compact, URL-safe snapshot: size, board, options, finish colours, gloss and per-panel
  // background colour + text. Uploaded logo images are never put in a link (size / privacy).
  function buildSharePayload() {
    var cfg = {
      v: 1, vw: '3d',
      L: state.L, W: state.W, H: state.H, u: state.units, m: state.mode,
      b: state.board, bl: state.bleed,
      f: { o: state.finish.outer, i: state.finish.inner, g: state.finish.gloss ? 1 : 0 },
      o: {}, p: {}
    };
    if (state.board === 'custom') cfg.t = state.t != null ? state.t : currentThickness();
    OPT_KEYS.forEach(function (k) {
      var v = state.options[k];
      var def = OPT_SPEC[k] && OPT_SPEC[k].default;
      if (v != null && v !== def) cfg.o[k] = v;
    });
    if (doc) {
      panelsFor(doc).forEach(function (def) {
        var f = state.design.panels[def.faceId];
        if (!f) return;
        var entry = {};
        ['outer', 'inner'].forEach(function (side) {
          var p = f[side];
          if (!p) return;
          var hasContent = p.bg || (p.text1 && p.text1.trim()) || (p.text2 && p.text2.trim());
          if (!hasContent) return;
          var o = { b: p.bg || null, a: (p.text1 || '').slice(0, 40), c: (p.text2 || '').slice(0, 40) };
          if (p.textColor && String(p.textColor).toLowerCase() !== '#1b2a33') o.k = p.textColor;
          if (p.size && Number(p.size) !== 16) o.s = Number(p.size);
          if (p.bold === false) o.w = 0;
          if (p.align && p.align !== 'center') o.l = p.align;
          if (p.img) o.ni = 1;
          entry[side === 'outer' ? 'o' : 'i'] = o;
        });
        if (entry.o || entry.i) cfg.p[def.faceId] = entry;
      });
    }
    return cfg;
  }

  function shareUrl() {
    return window.location.origin + '/dieline/' + state.slug + '?' + qs() + '#cfg=' + utf8ToB64url(JSON.stringify(buildSharePayload()));
  }

  function sanitizeSharedPanel(o) {
    if (!o || typeof o !== 'object') return null;
    var p = newPanelState();
    var clean = function (s) { return String(s).replace(/[\u0000-\u001f\u007f]/g, '').slice(0, 40); };
    if (hexOk(o.b)) p.bg = o.b.toLowerCase();
    if (typeof o.a === 'string') p.text1 = clean(o.a);
    if (typeof o.c === 'string') p.text2 = clean(o.c);
    if (hexOk(o.k)) p.textColor = o.k.toLowerCase();
    if (numOk(o.s)) p.size = Math.max(6, Math.min(36, o.s));
    if (o.w === 0) p.bold = false;
    if (o.l === 'left' || o.l === 'right' || o.l === 'center') p.align = o.l;
    return p;
  }

  function applyShareConfig(cfg) {
    if (!cfg || typeof cfg !== 'object') return false;
    var boards = {};
    (PAGE.boards || []).forEach(function (b) { boards[b.key] = b; });
    var changed = false;
    if (numOk(cfg.L) && numOk(cfg.W) && numOk(cfg.H) && cfg.L > 0 && cfg.W > 0 && cfg.H > 0 && cfg.L <= 100000 && cfg.W <= 100000 && cfg.H <= 100000) {
      state.L = cfg.L; state.W = cfg.W; state.H = cfg.H; changed = true;
    }
    if (cfg.u === 'mm' || cfg.u === 'cm' || cfg.u === 'in') { state.units = cfg.u; changed = true; }
    if (cfg.m === 'inner' || cfg.m === 'outer') { state.mode = cfg.m; changed = true; }
    if (numOk(cfg.bl) && cfg.bl >= 0 && cfg.bl <= 20) { state.bleed = cfg.bl; changed = true; }
    if (cfg.b === 'custom') {
      if (numOk(cfg.t) && cfg.t >= 0.1 && cfg.t <= 12) { state.board = 'custom'; state.t = cfg.t; changed = true; }
    } else if (typeof cfg.b === 'string' && boards[cfg.b]) {
      state.board = cfg.b; state.t = null; changed = true;
    }
    if (cfg.o && typeof cfg.o === 'object') {
      OPT_KEYS.forEach(function (k) {
        var v = cfg.o[k];
        if (typeof v === 'string' && optValid(k, v)) { state.options[k] = v; changed = true; }
      });
    }
    var f = (cfg.f && typeof cfg.f === 'object') ? cfg.f : {};
    if (hexOk(f.o)) { state.finish.outer = f.o.toLowerCase(); state.finish.outerKey = keyForColor(state.finish.outer); changed = true; }
    if (hexOk(f.i)) { state.finish.inner = f.i.toLowerCase(); state.finish.innerKey = keyForColor(state.finish.inner); changed = true; }
    if (f.g === 1 || f.g === 0) { state.finish.gloss = f.g; changed = true; }
    if (cfg.p && typeof cfg.p === 'object') {
      var n = 0;
      Object.keys(cfg.p).slice(0, 60).forEach(function (fid) {
        if (!/^[a-z0-9_]{1,32}$/i.test(fid)) return;
        var e = cfg.p[fid];
        if (!e || typeof e !== 'object') return;
        var o = sanitizeSharedPanel(e.o), i = sanitizeSharedPanel(e.i);
        if (!o && !i) return;
        state.design.panels[fid] = state.design.panels[fid] || {};
        if (o) state.design.panels[fid].outer = o;
        if (i) state.design.panels[fid].inner = i;
        n++;
      });
      if (n) changed = true;
    }
    return changed;
  }

  // Read #cfg=... from the URL. Any damage falls back to the default box — never throws.
  function applyShareFromHash() {
    var h = '';
    try { h = String(window.location.hash || ''); } catch (e) { return false; }
    if (h.indexOf('#cfg=') !== 0) return false;
    var raw = h.slice(5);
    var bad = function () {
      if (window.PD) window.PD.toast('This share link is damaged — showing the default box instead.', true);
      return false;
    };
    if (!raw || raw.length > 12000) return bad();
    var cfg = null;
    try {
      cfg = JSON.parse(b64urlToUtf8(decodeURIComponent(raw)));
    } catch (e) { return bad(); }
    if (!cfg || typeof cfg !== 'object' || cfg.v !== 1) return bad();
    var ok = false;
    try { ok = applyShareConfig(cfg); } catch (e) { ok = false; }
    if (!ok) return bad();
    state.print.sharedView = true;
    return true;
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

  function copyText(text) {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      return navigator.clipboard.writeText(text).then(function () { return true; }).catch(function () { return legacyCopy(text); });
    }
    return Promise.resolve(legacyCopy(text));
  }

  function copyShareLink() {
    if (!doc) return;
    var url = null;
    try { url = shareUrl(); } catch (e) { url = null; }
    if (!url) { if (window.PD) window.PD.toast('Could not build the share link.', true); return; }
    window.PD_SHARE_URL = url;   // exposed for tests / manual copy fallback
    copyText(url).then(function (ok) {
      if (window.PD) {
        if (ok) window.PD.toast('3D share link copied — opens this box in 3D, same colours & text, no login. (Logos stay private.)');
        else window.PD.toast('Share link: ' + url);
      }
    });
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

  // ------------------------------------------------------------------ print options + share binding

  function bindPrintOptions() {
    if (els.printModeSeg) {
      els.printModeSeg.querySelectorAll('.seg-btn').forEach(function (b) {
        b.addEventListener('click', function () {
          state.print.mode = b.dataset.printmode === 'artwork' ? 'artwork' : 'dieline';
          els.printModeSeg.querySelectorAll('.seg-btn').forEach(function (x) { x.classList.toggle('is-active', x === b); });
          updatePrintPlanBadge();
        });
      });
    }
    if (els.printSheetSeg) {
      els.printSheetSeg.querySelectorAll('.seg-btn').forEach(function (b) {
        b.addEventListener('click', function () {
          state.print.sheet = (b.dataset.sheet === 'a4' || b.dataset.sheet === 'letter') ? b.dataset.sheet : 'single';
          els.printSheetSeg.querySelectorAll('.seg-btn').forEach(function (x) { x.classList.toggle('is-active', x === b); });
          updatePrintPlanBadge();
        });
      });
    }
  }

  function bindShare() {
    if (els.btnShare3d) els.btnShare3d.addEventListener('click', copyShareLink);
    if (els.share3dBtn) els.share3dBtn.addEventListener('click', copyShareLink);
  }

  // Push the current state back into the controls (after a #cfg= share link was applied).
  function syncControlsFromState() {
    document.querySelectorAll('.seg-btn[data-unit]').forEach(function (x) { x.classList.toggle('is-active', x.dataset.unit === state.units); });
    document.querySelectorAll('.seg-btn[data-mode]').forEach(function (x) { x.classList.toggle('is-active', x.dataset.mode === state.mode); });
    ['L', 'W', 'H'].forEach(function (k) { if (els[k]) els[k].value = state[k]; });
    if (state.board === 'custom') {
      els.board.value = 'custom';
      els.customTWrap.hidden = false;
      if (state.t != null) els.customT.value = state.t;
    } else if (PAGE.boards.some(function (b) { return b.key === state.board; })) {
      els.board.value = state.board;
      els.customTWrap.hidden = true;
    } else {
      els.board.value = 'custom';
      state.board = 'custom';
      els.customTWrap.hidden = false;
      if (state.t == null) state.t = parseFloat(els.customT.value) || 1.5;
      els.customT.value = state.t;
    }
    if (els.bleed) els.bleed.value = String(state.bleed);
    ['outer', 'inner'].forEach(function (side) {
      var inp = side === 'outer' ? els.outerColor : els.innerColor;
      if (inp) inp.value = state.finish[side];
      markFinishRow(side === 'outer' ? els.outerFinishRow : els.innerFinishRow, state.finish[side + 'Key'], state.finish[side]);
    });
    if (els.glossSeg) {
      els.glossSeg.querySelectorAll('.seg-btn').forEach(function (b) {
        b.classList.toggle('is-active', (parseFloat(b.dataset.gloss) || 0) === (state.finish.gloss ? 1 : 0));
      });
    }
    syncOptionInputs();
    refreshLabels();
    showHexFields();
    updateThickLabel();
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
    // A #cfg=... 3D share link overrides the defaults before the first paint (damaged -> ignored).
    var shared = applyShareFromHash();
    // reflect state in the controls
    syncControlsFromState();
    setupOptionsUI();
    bindOptions();
    bindPanelEditor();
    bindArtwork();
    bindCamera();
    bindPrintOptions();
    bindShare();
    updateArtwork();
    bind();
    // Sync the finish / design controls with the initial state
    applyFinish();
    setDesignMode(state.design.mode);
    if (shared) {
      // shared 3D link: rebuild from the shared geometry and open the 3D view directly
      syncControlsFromState();
      applyFinish();
      fetchDoc();
      switchView('3d');
      if (window.PD) window.PD.toast('Opened a shared 3D design — same box, colours & text. Logo images are not included in links.');
      return;
    }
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
