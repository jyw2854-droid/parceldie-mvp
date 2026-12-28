/* ParcelDie dieline generator page: live 2D SVG dieline, 3D fold preview, stats & gated exports. */
(function () {
  'use strict';
  var dataEl = document.getElementById('pageData');
  if (!dataEl) return;
  var PAGE = JSON.parse(dataEl.textContent);
  var $ = function (id) { return document.getElementById(id); };
  // Full Korean mode when the tool is opened from /ko (?lang=ko): every key label, stat and toast
  // switches to Korean, and syncUrl keeps lang=ko on every state change.
  var LANG_KO = !!PAGE.langKo;
  function T(en, ko) { return LANG_KO ? ko : en; }
  var DEBOUNCE_MS = 250;
  // Phase 0 sales gate: Beta / preview only structures can never export paid files.
  var BETA = !!PAGE.beta;
  // Phase 2 custom thickness allowed range (mm) — out-of-range input is an explicit error, never clamped.
  var CUSTOM_T_MIN = 0.3, CUSTOM_T_MAX = 8.0;
  // Phase 2 §4.1 dimension range (mm) — immediate error + invalidated summary + disabled exports.
  var DIM_MIN_MM = 20, DIM_MAX_MM = 2500, BLEED_MIN_MM = 0, BLEED_MAX_MM = 10;
  var INVALID = false;  // true while the inputs are in an error state (no stale summary / export)
  // Display / input unit ('mm' | 'in'). The backend is ALWAYS millimetres (single source of truth,
  // zero rounding drift): state.L/W/H, state.t and cutout mm values stay in mm and every API
  // request sends units=mm. Only on-screen inputs and the stats bar are converted (1 in = 25.4 mm).
  var MM_PER_IN = 25.4;
  var UNIT_KEY = 'parceldie.unit';
  var OPT_KEYS = ['handle_style', 'window_style', 'window_size', 'thumb_notch', 'hang_tab', 'tear_strip', 'carry_handle', 'handle_mount', 'lid_mode'];
  // Numeric cutout controls (mm): size + centre offset of handle / window / hang-tab holes
  var NUM_KEYS = ['handle_w', 'handle_h', 'handle_x', 'handle_y',
    'window_w', 'window_h', 'window_x', 'window_y', 'hang_hole_x', 'hang_hole_w'];
  var KIND_NUM_KEYS = {
    handle: ['handle_w', 'handle_h', 'handle_x', 'handle_y'],
    window: ['window_w', 'window_h', 'window_x', 'window_y'],
    hang: ['hang_hole_x', 'hang_hole_w']
  };
  var OPT_SPEC = (PAGE.meta && PAGE.meta.options) || {};
  function defaultOptions() {
    var o = {};
    OPT_KEYS.forEach(function (k) {
      o[k] = (OPT_SPEC[k] && OPT_SPEC[k].default) || (k === 'window_size' ? 'medium' : (k === 'thumb_notch' || k === 'tear_strip' ? 'off' : (k === 'handle_mount' ? 'slot' : 'none')));
    });
    NUM_KEYS.forEach(function (k) { o[k] = null; });
    return o;
  }
  function numOpt(v) {
    if (v === null || v === undefined || v === '') return null;
    var n = typeof v === 'number' ? v : parseFloat(v);
    return isFinite(n) ? n : null;
  }
  var state = {
    slug: PAGE.slug, meta: PAGE.meta,
    L: parseFloat(PAGE.pre.L), W: parseFloat(PAGE.pre.W), H: parseFloat(PAGE.pre.H),
    units: 'mm', // backend unit — always mm (see state.unit for the mm | in display toggle)
    unit: 'mm',  // display/input unit: 'mm' | 'in'
    mode: PAGE.pre.mode || 'inner',
    board: PAGE.pre.board || PAGE.meta.board, t: null, bleed: parseFloat(PAGE.pre.bleed || 3),
    material: 'kraft', accent: null, labelImg: null, fold: 1, view: '3d',
    options: defaultOptions(),
    art: { img: null, url: null, name: '', opacity: 0.85, scale: 1, ox: 0, oy: 0, flip: false, mode: '2d' },
    // Outside / inside board finish (independent colours) + surface gloss (0 matte .. 1 gloss)
    finish: { outer: '#ba8c62', outerKey: 'kraft', inner: '#ba8c62', innerKey: 'kraft', gloss: 0,
      sheen: 'matte', foil: null, texture: 'kraft', fluteEdge: true },
    // Insert / divider generator (synced to box inside L × W × H minus clearance)
    insert: { mode: 'none', rows: 2, cols: 2, height: 80, t: 0.5, clearance: 1, shape: 'circle',
      diameter: 40, cw: 50, ch: 40, count: 4, show3d: true },
    // 3D studio backdrop / lighting / material boost
    studio: { backdrop: 'warm', lighting: 'softbox', material: 'auto' },
    // Quick cost + weight estimator inputs (estimates only)
    cost: { productG: 250, qty: 1000, paperM2: '', printBox: 0.10, setup: 35, die: 120, shipPct: 8, gsm: '' },
    // Sheet yield tab inputs
    yieldCfg: { sheet: 'mm700x1000', sheetW: 700, sheetH: 1000, margin: 10, gripper: 12, gap: 4, qty: 1000, makeready: 5 },
    // Local projects (localStorage)
    projects: { list: [], name: '' },
    // Panel-by-panel design: mode 'panel' (Panel Editor) or 'full' (Full Sheet artwork)
    design: { mode: 'panel', editSide: 'outer', selectedFace: null, panels: {} },
    // Print PDF options (gated $7 export) + free tile-count plan + 3D share link state
    print: { mode: 'dieline', sheet: 'single', sharedView: false },
    plan: null
  };
  // Server-embedded insert pre-fill (?insert=cross&ins_rows=…&ins_cols=…)
  if (PAGE.pre && PAGE.pre.insert && PAGE.pre.insert.mode && PAGE.pre.insert.mode !== 'none') {
    var pi = PAGE.pre.insert;
    ['rows', 'cols', 'height_pct', 't', 'clearance', 'shape', 'diameter', 'cw', 'ch', 'count'].forEach(function (k) {
      if (pi[k] != null) state.insert[k === 'height_pct' ? 'height' : k] = pi[k];
    });
    state.insert.mode = pi.mode;
  }
  if (PAGE.pre.t != null && PAGE.pre.t !== '') {
    var preT = parseFloat(PAGE.pre.t);
    if (isFinite(preT) && preT >= CUSTOM_T_MIN && preT <= CUSTOM_T_MAX) { state.t = preT; state.board = 'custom'; }
  }
  // Catalog preset (/template/<slug>): start with the preset's exact structural options
  if (PAGE.pre && PAGE.pre.opt) {
    OPT_KEYS.forEach(function (k) {
      var v = PAGE.pre.opt[k];
      if (typeof v === 'string' && OPT_SPEC[k] && (OPT_SPEC[k].values || []).indexOf(v) >= 0) state.options[k] = v;
    });
  }
  // Display unit: explicit ?unit= → localStorage → mm.
  try {
    var urlUnit = PAGE.pre && PAGE.pre.unit;
    if (urlUnit === 'mm' || urlUnit === 'in') {
      state.unit = urlUnit;
    } else if (localStorage.getItem(UNIT_KEY) === 'in') {
      state.unit = 'in';
    }
  } catch (e) { /* ignore storage errors */ }
  state.units = 'mm';

  var els = {
    form: $('genForm'), structure: $('structureSelect'),
    L: $('inputL'), W: $('inputW'), H: $('inputH'), wrapW: $('wrapW'), dimsInputs: $('dimsInputs'),
    hexNote: $('hexNote'), lblL: $('lblL'), lblW: $('lblW'), lblH: $('lblH'),
    board: $('boardSelect'), customTWrap: $('customTWrap'), customT: $('customT'), thickValue: $('thickValue'),
    bleed: $('bleedInput'), bleedValue: $('bleedValue'),
    dielineSvg: $('dielineSvg'), view2d: $('view2d'), view3d: $('view3d'),
    canvas3d: $('fold3d'), foldSlider: $('foldSlider'), foldPct: $('foldPct'),
    stats: $('statsRow'), error: $('genError'), warnings: $('genWarnings'),
    previewPng: $('btnPreviewPng'),
    optHandle: $('optHandleStyle'), optWindow: $('optWindowStyle'), optWindowSize: $('optWindowSize'),
    optHang: $('optHangTab'), optThumb: $('optThumbNotch'), optTear: $('optTearStrip'),
    optLidMode: $('optLidMode'), fLidMode: $('optFieldLidMode'),
    optCarry: $('optCarryHandle'), fCarry: $('optFieldCarryHandle'),
    optMount: $('optHandleMount'), fMount: $('optFieldHandleMount'),
    fHandle: $('optFieldHandle'), fWindow: $('optFieldWindow'), fHang: $('optFieldHang'),
    fThumb: $('optFieldThumb'), fTear: $('optFieldTear'), optChips: $('optPresetChips'),
    optHandleW: $('optHandleW'), optHandleH: $('optHandleH'), optHandleX: $('optHandleX'), optHandleY: $('optHandleY'),
    optWindowW: $('optWindowW'), optWindowH: $('optWindowH'), optWindowX: $('optWindowX'), optWindowY: $('optWindowY'),
    optHangW: $('optHangW'), optHangX: $('optHangX'),
    handleCutoutControls: $('handleCutoutControls'), windowCutoutControls: $('windowCutoutControls'), hangCutoutControls: $('hangCutoutControls'),
    handleClampNote: $('handleClampNote'), windowClampNote: $('windowClampNote'), hangClampNote: $('hangClampNote'),
    optHandleReset: $('optHandleReset'), optWindowReset: $('optWindowReset'), optHangReset: $('optHangReset'),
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
    bcType: $('bcType'), bcData: $('bcData'), bcDataWrap: $('bcDataWrap'), bcDataLabel: $('bcDataLabel'),
    bcSize: $('bcSize'), bcSizeVal: $('bcSizeVal'), bcFace: $('bcFace'), bcHint: $('bcHint'),
    printModeSeg: $('printModeSeg'), printSheetSeg: $('printSheetSeg'), printPlanBadge: $('printPlanBadge'),
    btnShare3d: $('btnShare3d'), share3dBtn: $('share3dBtn'),
    // insert / divider
    insertMode: $('insertMode'), insertCrossFields: $('insertCrossFields'), insertTrayFields: $('insertTrayFields'),
    insertCommonFields: $('insertCommonFields'), insertInfo: $('insertInfo'),
    insertShow3dWrap: $('insertShow3dWrap'), insertShow3d: $('insertShow3d'),
    insRows: $('insRows'), insCols: $('insCols'), insShape: $('insShape'), insCount: $('insCount'),
    insDiam: $('insDiam'), insCw: $('insCw'), insCh: $('insCh'), insHeight: $('insHeight'),
    insHeightUnit: $('insHeightUnit'), insT: $('insT'), insClear: $('insClear'),
    insCircleRow: $('insCircleRow'), insRectRow: $('insRectRow'), legendInsert: $('legendInsert'),
    // studio + mockup
    studioBackdrop: $('studioBackdrop'), studioLighting: $('studioLighting'), studioMaterial: $('studioMaterial'),
    saveSheetPng: $('saveSheetPng'), exampleStrip: $('exampleStrip'),
    // sheen + flute edge
    sheenSeg: $('sheenSeg'), fluteEdgeChk: $('fluteEdgeChk'), fluteEdgeWrap: $('fluteEdgeWrap'),
    // sheet yield tab
    viewYield: $('viewYield'), yieldSheet: $('yieldSheet'), yieldCustomRow: $('yieldCustomRow'),
    yieldSheetW: $('yieldSheetW'), yieldSheetH: $('yieldSheetH'), yieldMargin: $('yieldMargin'),
    yieldGripper: $('yieldGripper'), yieldGap: $('yieldGap'), yieldQty: $('yieldQty'),
    yieldMakeready: $('yieldMakeready'), yieldStats: $('yieldStats'), yieldSvg: $('yieldSvg'),
    yieldBlankSize: $('yieldBlankSize'), yieldOpenPage: $('yieldOpenPage'), yieldNote: $('yieldNote'),
    // cost estimator
    costPanel: $('costPanel'), costReadout: $('costReadout'), costShipReadout: $('costShipReadout'),
    costProductG: $('costProductG'), costQty: $('costQty'), costPaperM2: $('costPaperM2'),
    costPrintBox: $('costPrintBox'), costSetup: $('costSetup'), costDie: $('costDie'),
    costShipPct: $('costShipPct'), costGsm: $('costGsm'), costSheetLink: $('costSheetLink'),
    // projects + examples
    projectsCount: $('projectsCount'), projectName: $('projectName'), saveDraftBtn: $('saveDraftBtn'),
    openProjectsBtn: $('openProjectsBtn'), projectsDialog: $('projectsDialog'), projectsList: $('projectsList'),
    projectsClose: $('projectsClose'), projectsDoneBtn: $('projectsDoneBtn'),
    exportProjectsBtn: $('exportProjectsBtn'), importProjectsBtn: $('importProjectsBtn'),
    projectImportInput: $('projectImportInput')
  };

  var doc = null, seq = 0, timer = null;
  var layerEls = {};
  // Free 2D preview watermark (subtle diagonal tiled text). The 3D view and every paid
  // export (SVG / PDF / DXF / AI / tiled print PDF) stay 100% clean — never add it there.
  var PREVIEW_WATERMARK = { text: 'PARCELDIE PREVIEW', opacity: 0.10, angle: -27 };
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

  function isInch() { return state.unit === 'in'; }
  function mmToDisplay(mm) { return isInch() ? mm / MM_PER_IN : mm; }
  function displayToMm(v) { return isInch() ? v * MM_PER_IN : v; }
  function round2(v) { return Math.round(v * 100) / 100; }
  function round3(v) { return Math.round(v * 1000) / 1000; }
  function round4(v) { return Math.round(v * 10000) / 10000; }
  // Format an internal mm value for an input box in the current display unit.
  // Phase 4 §6.3: inch display precision is 0.001 in (never 0.01 in).
  function dispVal(mm) {
    if (mm === null || mm === undefined || mm === '') return '';
    var n = Number(mm);
    if (!isFinite(n)) return '';
    return String(isInch() ? round3(mmToDisplay(n)) : round2(mmToDisplay(n)));
  }
  function fmtDisplay(mm, dp) {
    var n = mmToDisplay(Number(mm));
    var s = n.toFixed(dp == null ? (isInch() ? 3 : 1) : dp);
    if (s.indexOf('.') >= 0) s = s.replace(/0+$/, '').replace(/\.$/, '');
    return s;
  }
  function saveUnitPref() {
    try { localStorage.setItem(UNIT_KEY, state.unit); } catch (e) { /* ignore */ }
  }

  // Reflect the mm | in mode in the controls: active button, step/min/max attributes, unit labels.
  function applyUnitMode() {
    var inch = isInch();
    document.querySelectorAll('.seg-btn[data-unit]').forEach(function (x) {
      var on = x.dataset.unit === state.unit;
      x.classList.toggle('is-active', on);
      x.setAttribute('aria-pressed', on ? 'true' : 'false');
    });
    ['L', 'W', 'H'].forEach(function (k) {
      if (!els[k]) return;
      els[k].step = inch ? '0.01' : '1';
      els[k].min = inch ? '0.01' : '0.1';
    });
    document.querySelectorAll('[data-mm-step]').forEach(function (el) {
      el.step = inch ? '0.01' : (el.dataset.mmStep || '1');
      if (el.dataset.mmMin) el.min = inch ? String(round2(Number(el.dataset.mmMin) / MM_PER_IN)) : el.dataset.mmMin;
      if (el.dataset.mmMax) el.max = inch ? String(round2(Number(el.dataset.mmMax) / MM_PER_IN)) : el.dataset.mmMax;
    });
    if (els.customT) {
      els.customT.step = inch ? '0.01' : '0.1';
      els.customT.min = inch ? '0.012' : '0.3';
      els.customT.max = inch ? '0.315' : '8.0';
    }
    document.querySelectorAll('.unit-lbl').forEach(function (x) { x.textContent = inch ? (LANG_KO ? '(인치)' : '(in)') : '(mm)'; });
    document.querySelectorAll('.unit-suffix').forEach(function (x) { x.textContent = inch ? 'in' : 'mm'; });
  }

  function detectBoardKey() {
    // if t matches a preset within 1e-6 keep that board key, otherwise custom
  }

  function boardParam() {
    if (state.board === 'custom') {
      var t = parseFloat(state.t);
      if (!isFinite(t) || t < CUSTOM_T_MIN || t > CUSTOM_T_MAX) t = displayToMm(parseFloat(els.customT.value));
      if (!isFinite(t) || t < CUSTOM_T_MIN || t > CUSTOM_T_MAX) t = 1.5;
      return 't=' + encodeURIComponent(round4(t));
    }
    return 'board=' + encodeURIComponent(state.board);
  }

  function qs() {
    var s = 'L=' + encodeURIComponent(round4(state.L)) + '&W=' + encodeURIComponent(round4(state.W)) + '&H=' + encodeURIComponent(round4(state.H)) +
      '&units=mm&mode=' + encodeURIComponent(state.mode) +
      '&' + boardParam() + '&bleed=' + encodeURIComponent(state.bleed);
    OPT_KEYS.forEach(function (k) {
      var v = state.options[k];
      var def = OPT_SPEC[k] && OPT_SPEC[k].default;
      if (v != null && v !== def) s += '&' + k + '=' + encodeURIComponent(v);
    });
    NUM_KEYS.forEach(function (k) {
      var v = numOpt(state.options[k]);
      if (v !== null) s += '&' + k + '=' + encodeURIComponent(v);
    });
    return s + insertQs();
  }

  function insertQs() {
    var i = state.insert;
    if (!i || i.mode === 'none') return '';
    var s = '&insert=' + encodeURIComponent(i.mode) + '&ins_t=' + encodeURIComponent(i.t) +
      '&ins_clear=' + encodeURIComponent(i.clearance) + '&ins_h=' + encodeURIComponent(i.height);
    if (i.mode === 'cross') {
      s += '&ins_rows=' + encodeURIComponent(i.rows) + '&ins_cols=' + encodeURIComponent(i.cols);
    } else {
      s += '&ins_shape=' + encodeURIComponent(i.shape) + '&ins_count=' + encodeURIComponent(i.count) +
        '&ins_diam=' + encodeURIComponent(i.diameter) + '&ins_cw=' + encodeURIComponent(i.cw) + '&ins_ch=' + encodeURIComponent(i.ch);
    }
    return s;
  }

  function syncUrl() {
    try {
      var u = '/dieline/' + state.slug + '?' + qs() + '&unit=' + state.unit + (PAGE.langKo ? '&lang=ko' : '');
      window.history.replaceState(null, '', u);
    } catch (e) { /* ignore */ }
  }

  function showError(msg) {
    if (!els.error) return;
    els.error.textContent = msg;
    els.error.hidden = false;
  }
  function hideError() { if (els.error) els.error.hidden = true; }

  // Phase 0/2: paid export buttons are disabled while the structure is Beta / preview only or
  // while the current inputs are in an error state.
  function setExportsEnabled(on) {
    var enabled = !!on && !BETA;
    document.querySelectorAll('[data-export]').forEach(function (b) {
      b.disabled = !enabled;
      if (enabled) b.removeAttribute('aria-disabled'); else b.setAttribute('aria-disabled', 'true');
    });
  }

  // Free downloads are disabled only while the current inputs are invalid (never on Beta pages).
  function setFreeExportsEnabled(on) {
    ['btnPreviewPng', 'btnTestFold'].forEach(function (id) {
      var b = document.getElementById(id);
      if (b) b.disabled = !on;
    });
  }

  // Phase 2 T13: an invalid input also disables the Buy buttons (pay dialog tiers / .js-buy).
  function setBuyEnabled(on) {
    document.querySelectorAll('#payDialog .pay-tier, .js-buy').forEach(function (b) {
      b.disabled = !on;
      if (on) b.removeAttribute('aria-disabled'); else b.setAttribute('aria-disabled', 'true');
    });
  }

  // 2026-12-26: factory-confirmation / oversized sizes (aspect > 1:10, blank over the standard die
  // sheet) lock the paid download — the server export API answers 400 and the Buy buttons go off.
  function productionBlocked(d) {
    var dd = d || doc;
    return !!(dd && dd.production_block && dd.production_block.required);
  }
  // 2026-12-27 P1 #3: a pillow box with H > W is not a closable shape — the server marks it
  // production_block.code = 'pillow_geometry_invalid'. No weight or cost number may stay on
  // screen for an invalid shape (the /api/costing endpoint refuses it with 400 too).
  function invalidGeometry(d) {
    var dd = d || doc;
    return !!(dd && dd.production_block && dd.production_block.code === 'pillow_geometry_invalid');
  }
  function applyProductionBlockUI(d) {
    var note = document.getElementById('productionBlockNote');
    var pb = d && d.production_block;
    if (!note) return;
    if (pb && pb.required) {
      var head = (pb.code === 'pillow_geometry_invalid')
        ? (LANG_KO ? '성립하지 않는 필로우 형상 — 유료 다운로드 잠김: ' : 'Invalid pillow-box shape — paid download locked: ')
        : (LANG_KO ? '공장 확인 필요 — 유료 다운로드 잠김: ' : 'Factory confirmation required — paid download locked: ');
      note.textContent = head + (pb.message || '');
      note.hidden = false;
    } else {
      note.hidden = true;
      note.textContent = '';
    }
  }

  // Phase 2 T13 / T14: an error state invalidates the previous summary, formula table and 2D
  // preview so no stale specification can be read, copied or exported.
  function invalidateSummary(msg) {
    INVALID = true;
    doc = null;
    setExportsEnabled(false);
    setFreeExportsEnabled(false);
    setBuyEnabled(false);
    applyProductionBlockUI(null);
    hideWarnings();
    if (els.stats) {
      els.stats.innerHTML = '<div class="stat is-invalid"><span>' +
        T('Summary invalidated — fix the input error', '요약 무효화 — 입력 오류를 고치세요') +
        '</span><strong>' + (msg ? escHtml(msg) : '—') + '</strong></div>';
    }
    var ftb = $('formulaTableBody'); if (ftb) ftb.innerHTML = '';
    var dt = $('dimTypes'); if (dt) dt.innerHTML = '';
    var cn = $('clampNotes'); if (cn) cn.innerHTML = '';
    if (els.dielineSvg) {
      els.dielineSvg.innerHTML = '<text x="50%" y="45%" text-anchor="middle" font-size="14" fill="#b91c1c">' +
        escHtml(T('Invalid input — no dieline', '입력 오류 — 도면 없음')) + '</text>';
    }
    var ppb = $('printPlanBadge'); if (ppb) ppb.textContent = '';
    clearCostReadout();
  }
  function hideWarnings() {
    var box = els.warnings || $('genWarnings');
    if (box) { box.hidden = true; box.innerHTML = ''; }
  }
  // Client-side immediate validation (§4.1): returns an error string or null.
  function validateInputsClient() {
    var keys = ['L', 'W', 'H'];
    for (var i = 0; i < keys.length; i++) {
      var k = keys[i], mm = state[k];
      if (!isFinite(mm) || mm <= 0) {
        return T(k + ' must be greater than 0 (you entered ' + dispVal(mm) + ' ' + (isInch() ? 'in' : 'mm') + ').',
                 k + ' 값은 0보다 커야 합니다 (입력값: ' + dispVal(mm) + (isInch() ? ' in' : ' mm') + ').');
      }
      if (mm > DIM_MAX_MM + 1e-9 || mm < DIM_MIN_MM - 1e-9) {
        var shown = isInch() ? round3(mm / MM_PER_IN) + ' in' : round2(mm) + ' mm';
        return T(k + ' = ' + shown + ' is outside the allowed range (' + DIM_MIN_MM + '–' + DIM_MAX_MM + ' mm). Enter a value between ' + DIM_MIN_MM + ' and ' + DIM_MAX_MM + ' mm.',
                 k + ' = ' + shown + ' 은(는) 허용 범위(' + DIM_MIN_MM + '–' + DIM_MAX_MM + ' mm)를 벗어났습니다. ' + DIM_MIN_MM + '–' + DIM_MAX_MM + ' mm 사이로 입력하세요.');
      }
    }
    if (!isFinite(state.bleed) || state.bleed < BLEED_MIN_MM || state.bleed > BLEED_MAX_MM) {
      return T('Bleed must be between ' + BLEED_MIN_MM + ' and ' + BLEED_MAX_MM + ' mm (you entered ' + state.bleed + ' mm).',
               '도련(bleed)은 ' + BLEED_MIN_MM + '–' + BLEED_MAX_MM + ' mm 범위여야 합니다 (입력값: ' + state.bleed + ' mm).');
    }
    return null;
  }

  function fmtRowNum(v) {
    var n = Number(v);
    if (!isFinite(n)) return String(v);
    var x = n.toFixed(2).replace(/0+$/, '').replace(/\.$/, '');
    return x;
  }

  function renderWarnings(d) {
    var box = els.warnings || $('genWarnings');
    if (!box) return;
    var ws = (d && d.warnings) || [];
    if (!ws.length) { box.hidden = true; box.innerHTML = ''; return; }
    box.innerHTML = ws.map(function (w) {
      var cls = /factory confirmation|large die|split production/i.test(w) ? 'gen-warning is-critical' : 'gen-warning';
      return '<p class="' + cls + '">' + escHtml(w) + '</p>';
    }).join('');
    box.hidden = false;
  }

  function renderFormula(d) {
    var ft = d && d.formula_table;
    if (!ft) return;   // non-core structures keep the static server-rendered formula table
    var body = $('formulaTableBody');
    if (body) {
      body.innerHTML = (ft.rows || []).map(function (r) {
        var cls = (r.clamp && r.clamp.active) ? ' class="is-clamp-active"' : '';
        return '<tr' + cls + '><td><strong>' + escHtml(r.label) + '</strong></td><td class="mono">' +
          escHtml(r.formula) + '</td><td class="mono">' + escHtml(r.value || '') + '</td></tr>';
      }).join('');
    }
    var dt = $('dimTypes');
    if (dt) {
      var labels = LANG_KO
        ? { cavity: '내부 유효치수 (cavity)', score: '접는선 간 (score)', blank: '전개 원지 · 블리드 제외', blank_bleed: '전개 원지 · 블리드 포함', outer: '최대 외형 (outer · DIM)' }
        : { cavity: 'Cavity · inside usable', score: 'Score · crease-to-crease', blank: 'Blank · excl. bleed', blank_bleed: 'Blank · incl. bleed', outer: 'Outer · max assembled (DIM)' };
      dt.innerHTML = (ft.dims || []).map(function (x) {
        return '<div class="dim-type" data-dim="' + escHtml(x.key) + '"><span>' + (labels[x.key] || escHtml(x.label)) +
          '</span><strong>' + escHtml(x.value) + '</strong></div>';
      }).join('');
    }
    var cn = $('clampNotes');
    if (cn) {
      cn.innerHTML = (ft.clamps || []).map(function (c) {
        return '<p class="clamp-note' + (c.active ? ' is-active' : '') + '"><code>' + escHtml(c.expr) + '</code> → ' +
          fmtRowNum(c.value) + ' mm' + (c.active ? ' <strong>' + T('(clamp active: raw ', '(clamp 발동: 원값 ') + fmtRowNum(c.raw) + ' mm)</strong>' : '') +
          ' <span class="fine">' + escHtml(c.note || '') + '</span></p>';
      }).join('');
    }
  }

  function isNgonSlug(s) { return s === 'hexagon-box' || s === 'octagon-box'; }

  function showHexFields() {
    var hex = isNgonSlug(state.slug);
    if (els.wrapW) els.wrapW.classList.toggle('is-hidden', hex);
    if (els.dimsInputs) els.dimsInputs.classList.toggle('two', hex);
    if (els.hexNote) {
      els.hexNote.hidden = !hex;
      if (hex) {
        if (LANG_KO) {
          els.hexNote.textContent = state.slug === 'octagon-box'
            ? '팔각형: 폭 W는 자동 계산 — 마주보는 변 = cos(22.5°) × 마주보는 꼭짓점 = 0.9239 × L.'
            : '육각형: 폭 W는 자동 계산 — 마주보는 변 = √3/2 × 마주보는 꼭짓점.';
        } else {
          els.hexNote.textContent = state.slug === 'octagon-box'
            ? 'Octagon: W is derived — across flats = cos(22.5°) × across corners = 0.9239 × L.'
            : 'Hexagon: W is derived — across flats = √3/2 × across corners.';
        }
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
    if (state.board === 'custom') {
      if (state.t != null && isFinite(state.t)) return state.t;
      var tv = parseFloat(els.customT.value);
      return isFinite(tv) ? displayToMm(tv) : 1.5;
    }
    var opt = els.board.querySelector('option[value="' + state.board + '"]');
    return opt ? parseFloat(opt.dataset.t) : 1.5;
  }

  function updateThickLabel() {
    var t = currentThickness();
    if (els.thickValue) {
      els.thickValue.textContent = 't = ' + (isInch()
        ? fmtDisplay(t, 2) + ' in'
        : (Math.round(t * 100) / 100) + ' mm');
    }
    if (els.bleedValue) els.bleedValue.textContent = state.bleed + ' mm';
  }

  // ------------------------------------------------------------------ fetch

  function scheduleFetch() {
    clearTimeout(timer);
    timer = setTimeout(fetchDoc, DEBOUNCE_MS);
  }

  function fetchDoc(after) {
    var my = ++seq;
    // Phase 2 §4.1: validate immediately — an invalid input never reaches the API and never
    // leaves a previous summary standing.
    var bad = validateInputsClient();
    if (bad) {
      showError(bad);
      invalidateSummary(bad);
      return;
    }
    INVALID = false;
    syncUrl();
    updateThickLabel();
    fetch('/api/dieline/' + state.slug + '?' + qs(), { credentials: 'same-origin' })
      .then(function (r) { return r.json().then(function (j) { return { ok: r.ok, body: j }; }); })
      .then(function (res) {
        if (my !== seq) return;
        if (!res.ok || !res.body.ok) {
          // Phase 2: an error state invalidates the previous summary and disables paid exports.
          var emsg = (res.body && res.body.message) || 'Could not build the dieline for these values.';
          if (res.body && res.body.error === 'board_blocked' && res.body.alternative) {
            emsg += ' ' + T('Suggested alternative: ', '추천 대체 구조: ') + res.body.alternative + ' → /dieline/' + res.body.alternative;
          }
          showError(emsg);
          invalidateSummary(emsg);
          return;
        }
        hideError();
        INVALID = false;
        doc = res.body;
        var blockedNow = productionBlocked(doc);
        setExportsEnabled(!BETA && !blockedNow);
        setFreeExportsEnabled(true);
        setBuyEnabled(!blockedNow);
        applyProductionBlockUI(doc);
        renderAll();
        if (typeof after === 'function') after();
        else if (after && typeof after.after === 'function') after.after();
      })
      .catch(function () {
        if (my !== seq) return;
        showError('Network error — could not build the dieline.');
        invalidateSummary();
      });
  }

  function renderAll() {
    // The 3D model comes first: it computes each panel's upright-on-box design basis that the
    // 2D dieline and the panel textures both use.
    if (foldView) {
      foldView.setModel(doc.model);
      foldView.setBoard({ t: doc.board && doc.board.t, family: doc.board && doc.board.family });
      foldView.setCarryHandle(doc.model && doc.model.carryHandle ? doc.model.carryHandle.style : 'none');
      applyFinish();
      applyStudio();
      foldView.setInsertHint(doc.insert && doc.insert.active ? doc.insert.hint3d : null);
      foldView.setShowInsertHint(state.insert.show3d !== false);
      foldView.setFold(state.fold);
    }
    render2D(doc);
    renderStats(doc);
    renderFormula(doc);
    renderWarnings(doc);
    syncCutoutNotes();
    renderInsertInfo();
    fetchPrintPlan();
    scheduleYieldRefresh();
    if (invalidGeometry(doc)) {
      clearCostReadout(T('No weight or cost estimate for an invalid pillow-box shape (H > W) — fix the error above.',
                         '성립하지 않는 필로우 박스 형상(H > W)이라 무게·원가 추정을 표시하지 않습니다 — 위 오류를 고치세요.'));
    } else {
      scheduleCostRefresh();
    }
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
    var ins = d.insert;
    var pg = (ins && ins.active && ins.page) ? ins.page : null;
    var pageW = pg ? pg.page_w : sh.page_w, pageH = pg ? pg.page_h : sh.page_h;
    var minx = pg ? pg.minx : sh.minx, miny = pg ? pg.miny : sh.miny, margin = pg ? pg.margin : sh.margin;
    var svg = svgEl('svg', { viewBox: '0 0 ' + pageW + ' ' + pageH, preserveAspectRatio: 'xMidYMid meet', role: 'img', 'aria-label': d.name + ' 2D dieline preview', draggable: 'false' });
    var u = pageW / 560;
    var ts = Math.max(1.5, pageW / 300);

    // sheet background
    svg.appendChild(svgEl('rect', { x: 0, y: 0, width: pageW, height: pageH, fill: '#fffdf8', stroke: '#e3dac9', 'stroke-width': u * 0.6 }));
    var defsEl = svgEl('defs', { 'data-layer': 'panelDefs' });
    svg.appendChild(defsEl);
    // Glue hatch pattern lives in its own <defs> so the panel editor's defs reset never wipes it
    var glueDefsEl = svgEl('defs', { 'data-layer': 'glueDefs' });
    svg.appendChild(glueDefsEl);
    var glueFaces = (d.layers && d.layers.glue) || [];
    if (glueFaces.length) {
      // 2026-12-27 glue audit: the old preview hatch (#FFE3B8, 0.55 stroke) was drawn straight
      // over the kraft panel fill (#ba8c62) and vanished — the bond area read as just another
      // panel. Hatch + outline now use the same dark amber as the exported GLUE layer.
      var gpat = svgEl('pattern', { id: 'glueHatch2d', patternUnits: 'userSpaceOnUse', width: 3.2, height: 3.2, patternTransform: 'rotate(45)' });
      gpat.appendChild(svgEl('line', { x1: 0, y1: 0, x2: 0, y2: 3.2, stroke: '#C2701A', 'stroke-width': 0.62, 'stroke-opacity': 0.95 }));
      glueDefsEl.appendChild(gpat);
    }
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

    // glue / adhesive area: faint 45° amber hatch + dashed outline, under the fold / cut lines
    var gGlue = svgEl('g', { 'data-layer': 'glueArea', 'aria-label': 'Glue areas' });
    glueFaces.forEach(function (gf) {
      // near-opaque cream bond-area wash + dark amber 45° hatch + dashed outline: readable on
      // any panel finish (kraft, white, black, printed artwork), never just a faint tint
      gGlue.appendChild(svgEl('path', { d: pathD(gf.points, true), fill: '#FFF4DC', 'fill-opacity': 0.94, stroke: 'none' }));
      gGlue.appendChild(svgEl('path', { d: pathD(gf.points, true), fill: 'url(#glueHatch2d)', stroke: '#A85B0B', 'stroke-width': 0.45, 'stroke-dasharray': '1.4 0.9', 'stroke-opacity': 0.95 }));
    });
    root.appendChild(gGlue);

    // PET window film guide (cake-popup-handle-box): dashed cyan sheet on the lid underside, non-cutting
    var gFilm = svgEl('g', { 'data-layer': 'film', 'aria-label': 'PET window film guide', fill: 'none', stroke: '#0891B2', 'stroke-width': 0.5 * u, 'stroke-dasharray': (2.4 * u) + ' ' + (1.5 * u), 'stroke-linejoin': 'round' });
    ((d.layers && d.layers.film) || []).forEach(function (lp) {
      gFilm.appendChild(svgEl('path', { d: pathD(lp.points, true), fill: '#E0F2FE', 'fill-opacity': 0.38 }));
    });
    root.appendChild(gFilm);

    var gFold = svgEl('g', { 'data-layer': 'fold', fill: 'none', stroke: '#2563EB', 'stroke-width': 0.5 * u, 'stroke-dasharray': (2.6 * u) + ' ' + (1.3 * u), 'stroke-linecap': 'butt' });
    d.layers.fold.forEach(function (lp) {
      gFold.appendChild(svgEl('path', { d: pathD(lp.points, !!lp.closed) }));
    });
    root.appendChild(gFold);

    var gCut = svgEl('g', { 'data-layer': 'cut', fill: 'none', stroke: '#E11D48', 'stroke-width': 0.62 * u, 'stroke-linejoin': 'round', 'stroke-linecap': 'round' });
    d.layers.cut.concat(d.layers.holes || []).forEach(function (lp) {
      gCut.appendChild(svgEl('path', { d: pathD(lp.points, lp.closed !== false) }));
    });
    root.appendChild(gCut);

    // GRAIN / FLUTE direction arrow — same convention as the paid SVG / PDF (vertical, double-headed,
    // drawn in the left margin beside the blank).  2026-12-26 audit: the live 2D preview had no
    // GRAIN layer while the paid sample did.
    var gGrain = svgEl('g', { 'data-layer': 'grain', fill: 'none', stroke: '#B45309', 'stroke-width': 0.45 * u, 'stroke-linecap': 'round' });
    if (d.grain && d.grain.x != null) {
      var gr = d.grain;
      var gx = gr.x, gy1 = gr.y1, gy2 = gr.y2, gh = 1.7 * ts;
      [[gx, gy1, gx, gy2], [gx, gy1, gx - gh * 0.55, gy1 + gh], [gx, gy1, gx + gh * 0.55, gy1 + gh],
        [gx, gy2, gx - gh * 0.55, gy2 - gh], [gx, gy2, gx + gh * 0.55, gy2 - gh]].forEach(function (sg) {
        gGrain.appendChild(svgEl('line', { x1: sg[0], y1: sg[1], x2: sg[2], y2: sg[3] }));
      });
      var gmid = (gy1 + gy2) / 2;
      var gtx = svgEl('text', { x: gx, y: gmid, 'font-size': 2.0 * ts, 'text-anchor': 'middle', fill: '#B45309', stroke: 'none', 'font-weight': '700',
        transform: 'rotate(-90 ' + gx + ' ' + gmid + ')' });
      gtx.textContent = gr.label || 'GRAIN / FLUTE ↕';
      gGrain.appendChild(gtx);
    }
    root.appendChild(gGrain);

    var gAnn = svgEl('g', { 'data-layer': 'annotations', fill: '#334155', stroke: 'none', 'font-family': 'Helvetica, Arial, sans-serif' });
    d.layers.annotations.forEach(function (a) {
      if (a.kind === 'title') {
        // 2026-12-27 audit: on wide blanks (page_w > ~640 mm -> ts > 2.1) the 3.2*ts title was
        // taller than the 4 mm top margin and its top was clipped by the SVG viewBox
        // (bottle-carrier-4, cupcake-carrier-4). Keep the title baseline page-y at >= 4 + the
        // extra glyph height, and shrink it if it would run past the right page edge.
        var tfs = 3.2 * ts;
        var tlen = (a.text || '').length || 1;
        var tmax = (pageW - margin - 3) / (0.52 * tlen);
        if (tmax > 2.4 && tfs > tmax) tfs = tmax;
        var tdy = Math.max(0, tfs * 0.82 - 3.2);
        var t = svgEl('text', { x: a.x, y: a.y + tdy, 'font-size': tfs, 'font-weight': '700' });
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
      } else if (a.kind === 'glue_label') {
        // GLUE marker: dark amber bold on the cream bond-area wash, with a cream halo so the
        // word stays readable over printed artwork / dark finishes too
        var tglFs = Math.max(1.2, (a.size || 2.2) * ts * 0.82);
        var tglAttr = { x: a.x, y: a.y, 'font-size': tglFs, 'text-anchor': 'middle', fill: '#7C2D12', 'font-weight': '800', 'letter-spacing': '0.25', stroke: '#FFF8E7', 'stroke-width': tglFs * 0.22, 'stroke-linejoin': 'round', 'paint-order': 'stroke' };
        if (a.rotate) tglAttr.transform = 'rotate(' + a.rotate + ' ' + a.x + ' ' + a.y + ')';
        var tgl = svgEl('text', tglAttr);
        tgl.textContent = a.text;
        gAnn.appendChild(tgl);
      } else if (a.kind === 'film_label') {
        var fsz = (a.size || 2.4) * ts;
        var tfl = svgEl('text', { x: a.x, y: a.y, 'font-size': Math.max(1.0, fsz * 0.82), 'text-anchor': 'middle', fill: '#0E7490', 'font-weight': '700' });
        tfl.textContent = a.text;
        gAnn.appendChild(tfl);
        if (a.sub) {
          var tfl2 = svgEl('text', { x: a.x, y: a.y + fsz * 0.95, 'font-size': Math.max(0.9, fsz * 0.6), 'text-anchor': 'middle', fill: '#0891B2', 'fill-opacity': '0.9' });
          tfl2.textContent = a.sub;
          gAnn.appendChild(tfl2);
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
    if (glueFaces.length) {
      var leg = svgEl('text', { x: sh.minx, y: sh.maxy + sh.margin - 1.6, 'font-size': 2.3 * ts, fill: '#8A3B05', 'font-weight': '700' });
      leg.textContent = T('GLUE hatch = adhesive bonding area — fold & bond (not a cut line) · ' + glueFaces.length + ' glue face(s)', 'GLUE 빗금 = 접착면 — 접어서 붙이는 곳 (재단선 아님) · 접착면 ' + glueFaces.length + '개');
      gAnn.appendChild(leg);
    }
    root.appendChild(gPanelSel);

    // ---- INSERT / DIVIDER section: labelled extra section below the main blank (paid exports too)
    if (ins && ins.active) {
      var gIns = svgEl('g', { 'data-layer': 'insert', fill: 'none' });
      (ins.cut || []).concat(ins.holes || []).forEach(function (lp) {
        gIns.appendChild(svgEl('path', { d: pathD(lp.points, true), stroke: '#E11D48', 'stroke-width': 0.66 * u, 'stroke-linejoin': 'round', 'stroke-linecap': 'round' }));
      });
      (ins.slots || []).forEach(function (lp) {
        gIns.appendChild(svgEl('path', { d: pathD(lp.points, !!lp.closed), stroke: '#B45309', 'stroke-width': 0.78 * u, 'stroke-linejoin': 'round', 'stroke-linecap': 'round' }));
      });
      (ins.fold || []).forEach(function (lp) {
        gIns.appendChild(svgEl('path', { d: pathD(lp.points, !!lp.closed), stroke: '#2563EB', 'stroke-width': 0.5 * u, 'stroke-dasharray': (2.6 * u) + ' ' + (1.3 * u), 'stroke-linecap': 'butt' }));
      });
      var insAnn = svgEl('g', { 'data-layer': 'insertAnnotations', fill: '#334155', stroke: 'none', 'font-family': 'Helvetica, Arial, sans-serif' });
      (ins.annotations || []).forEach(function (a) {
        if (a.kind === 'section') {
          var t = svgEl('text', { x: a.x, y: a.y, 'font-size': (a.size || 3.6) * ts, 'font-weight': '800', fill: '#7c2d12' });
          t.textContent = a.text;
          insAnn.appendChild(t);
          if (a.sub) {
            var t2 = svgEl('text', { x: a.x, y: a.y + (a.size || 3.6) * ts * 1.2, 'font-size': 2.5 * ts, fill: '#64748b' });
            t2.textContent = a.sub;
            insAnn.appendChild(t2);
          }
        } else {
          var size = (a.size || 2.6) * ts;
          var tt = svgEl('text', { x: a.x, y: a.y, 'font-size': size * 0.86, 'text-anchor': 'middle', 'font-weight': a.kind === 'part' ? '700' : '600' });
          tt.textContent = a.text;
          insAnn.appendChild(tt);
          if (a.sub) {
            var ts2 = svgEl('text', { x: a.x, y: a.y + size * 1.0, 'font-size': size * 0.62, 'text-anchor': 'middle', fill: '#64748b' });
            ts2.textContent = a.sub;
            insAnn.appendChild(ts2);
          }
        }
      });
      gIns.appendChild(insAnn);
      root.appendChild(gIns);
    }
    if (els.legendInsert) els.legendInsert.hidden = !(ins && ins.active);

    // ---- free 2D preview watermark: subtle diagonal repeating watermark text on top of
    // the drawing. pointer-events: none keeps the panel editor clickable; aria-hidden keeps it
    // out of screen readers. It lives in its own <defs> so renderPanels2D() never wipes it.
    var wmDefsEl = svgEl('defs', { 'data-layer': 'watermarkDefs' });
    var wmFs = Math.max(7, pageW / 30);
    var wmPatW = wmFs * 13, wmPatH = wmFs * 5.5;
    var wmPat = svgEl('pattern', { id: 'pdPreviewWatermarkPat', 'data-layer': 'watermarkPattern', patternUnits: 'userSpaceOnUse', width: wmPatW, height: wmPatH, patternTransform: 'rotate(' + PREVIEW_WATERMARK.angle + ')' });
    var wmText = svgEl('text', { x: wmFs * 0.35, y: wmPatH * 0.62, 'font-family': 'Helvetica, Arial, sans-serif', 'font-size': wmFs, 'font-weight': '800', 'letter-spacing': wmFs * 0.05, fill: '#0f172a', 'fill-opacity': PREVIEW_WATERMARK.opacity });
    wmText.textContent = PREVIEW_WATERMARK.text;
    wmPat.appendChild(wmText);
    wmDefsEl.appendChild(wmPat);
    svg.appendChild(wmDefsEl);
    var gWatermark = svgEl('g', { 'data-layer': 'watermark', 'data-watermark': PREVIEW_WATERMARK.text, 'aria-hidden': 'true', 'pointer-events': 'none' });
    gWatermark.appendChild(svgEl('rect', { x: 0, y: 0, width: pageW, height: pageH, fill: 'url(#pdPreviewWatermarkPat)', 'pointer-events': 'none' }));
    svg.appendChild(gWatermark);

    host.appendChild(svg);
    layerEls = { defs: defsEl, bleed: gBleed, glue: gGlue, film: gFilm, perf: gPerf, art: gArt, artImg: artImg, fold: gFold, cut: gCut, annotations: gAnn, panels: gPanels, panelSel: gPanelSel };
    var hasPerf = (d.layers.perf || []).length > 0;
    if (els.layerPerfToggle) els.layerPerfToggle.hidden = !hasPerf;
    if (els.legendPerf) els.legendPerf.hidden = !hasPerf;
    applyLayerVisibility();
    renderPanels2D();
    applyArtwork2D();
    // keep the readable caption for screen readers / tests
    host.setAttribute('data-signature', d.signature);
    host.setAttribute('data-sheet', sh.w + 'x' + sh.h);
    host.setAttribute('data-has-insert', (ins && ins.active) ? (ins.mode || '1') : '0');
    host.setAttribute('data-watermark', PREVIEW_WATERMARK.text);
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

  // Korean panel names (display only — geometry face IDs / defaultPanelFace keep the English names).
  var PANEL_KO = {
    'Bottom': '바닥', 'Back': '뒷면', 'Back Wall': '뒷면', 'Lid / Top': '덮개 / 윗면', 'Front': '앞면',
    'Front Wall': '앞면', 'Left': '왼쪽', 'Right': '오른쪽', 'Side': '옆면', 'Side Wall': '옆면',
    'Roof Front': '지붕 앞면', 'Roof Back': '지붕 뒷면', 'Top / Handle Front': '상단 / 손잡이 앞',
    'Top / Handle Back': '상단 / 손잡이 뒤', 'Top / Handle': '상단 / 손잡이', 'Gable End L': '게이블 끝 왼쪽',
    'Gable End R': '게이블 끝 오른쪽', 'Bottom Lock (Back)': '바닥 잠금 (뒤)', 'Bottom Lock (Front)': '바닥 잠금 (앞)',
    'Bottom Side L': '바닥 옆면 왼쪽', 'Bottom Side R': '바닥 옆면 오른쪽', 'Bottom Side': '바닥 옆면',
    'Base Bottom': '밑판 바닥', 'Base Front': '밑판 앞면', 'Base Back': '밑판 뒷면', 'Base Left': '밑판 왼쪽', 'Base Right': '밑판 오른쪽',
    'Lid Front': '덮개 앞면', 'Lid Back': '덮개 뒷면', 'Lid Left': '덮개 왼쪽', 'Lid Right': '덮개 오른쪽',
    'Tray Bottom': '트레이 바닥', 'Tray Front': '트레이 앞면', 'Tray Back': '트레이 뒷면', 'Tray Left': '트레이 왼쪽', 'Tray Right': '트레이 오른쪽',
    'Sleeve Bottom': '슬리브 바닥', 'Sleeve Side': '슬리브 옆면', 'Sleeve Side 2': '슬리브 옆면 2', 'Sleeve Top': '슬리브 윗면'
  };
  function panelNameKo(name) {
    var s = String(name || '');
    if (PANEL_KO[s]) return PANEL_KO[s];
    var m = /^(Base Wall|Lid Wall|Top Flap|Bottom Flap) (\d+)$/.exec(s);
    if (m) {
      var pre = { 'Base Wall': '밑판 옆면', 'Lid Wall': '덮개 옆면', 'Top Flap': '위 플랩', 'Bottom Flap': '아래 플랩' }[m[1]];
      return pre + ' ' + m[2];
    }
    return s;
  }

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
    if (LANG_KO) {
      var ko = panelNameKo(def.name);
      return side === 'outer' ? ko : ('안쪽 ' + ko);
    }
    if (side === 'outer') return def.name;
    if (def.name === 'Lid / Top') return 'Inside Lid';
    if (def.name === 'Top / Handle Front') return 'Inside Top Handle';
    if (def.name === 'Top / Handle Back') return 'Inside Top Handle Back';
    return 'Inside ' + def.name;
  }

  function newPanelState() {
    return {
      bg: null, text1: '', text2: '', textColor: '#1b2a33', size: 16, bold: true, align: 'center',
      img: null, url: null, name: '', imgTok: 0, scale: 100, ox: 0, oy: 0, rot: 0,
      bc: null   // vector barcode / QR: { type: 'ean13'|'qr', data, size } or null
    };
  }

  // Validated barcode spec for a panel side (null when none / invalid).
  function panelBcSpec(p) {
    if (!p || !p.bc || !p.bc.type || p.bc.type === 'none' || !window.PDBarcode) return null;
    var type = p.bc.type === 'qr' ? 'qr' : 'ean13';
    var size = +p.bc.size || (type === 'qr' ? 25 : 37);
    var lay = window.PDBarcode.layout(type, p.bc.data, size);
    if (!lay || !lay.ok) return null;
    return { type: type, data: lay.data || p.bc.data, size: size };
  }

  function selectedBcPanel() {
    var def = selectedDef();
    return def ? getPanel(def.faceId, state.design.editSide) : null;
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
    var bcSpec = panelBcSpec(p);
    if (!p || (!p.text1 && !p.text2 && !p.img && !bcSpec)) return null;
    var sig = [p.text1, p.text2, p.textColor, p.size, p.bold, p.align, p.imgTok, p.scale, p.ox, p.oy, p.rot,
      bcSpec ? (bcSpec.type + ':' + bcSpec.data + ':' + bcSpec.size) : '',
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
    // vector barcode / QR drawn last — bottom-centre of the panel, black on white, in mm units
    if (bcSpec && window.PDBarcode) {
      try { window.PDBarcode.drawCanvas(c, wmm, hmm, bcSpec); } catch (eBc) { /* ignore */ }
    }
    p._tex = { sig: sig, canvas: cv };
    return cv;
  }

  // Append the vector barcode group (in design-space mm, y down) inside a transformed <g>.
  function appendBarcodeSvg(g, wmm, hmm, spec, faceId) {
    if (!window.PDBarcode) return;
    var pl = window.PDBarcode.place(wmm, hmm, spec);
    if (!pl) return;
    var lay = pl.layout;
    var grp = svgEl('g', { 'data-barcode-2d': faceId, 'data-barcode-type': lay.kind, 'data-barcode-data': String(lay.data).slice(0, 120) });
    var pad = Math.max(0.6, lay.module * 1.2);
    grp.appendChild(svgEl('rect', { x: pl.x - pad, y: pl.y - pad, width: pl.w + 2 * pad, height: pl.h + 2 * pad, fill: '#ffffff' }));
    lay.rects.forEach(function (r) {
      grp.appendChild(svgEl('rect', { x: pl.x + r[0], y: pl.y + r[1], width: r[2], height: r[3], fill: '#000000' }));
    });
    lay.digits.forEach(function (dg) {
      var t = svgEl('text', { x: pl.x + dg.x, y: pl.y + dg.y, 'font-size': dg.size, 'text-anchor': 'middle', 'font-family': 'Helvetica, Arial, sans-serif', fill: '#000000' });
      t.textContent = dg.ch;
      grp.appendChild(t);
    });
    g.appendChild(grp);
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
      var bcSpec = panelBcSpec(p);
      if (tex || bcSpec) {
        var cid = 'pdclip-' + def.faceId;
        if (defsEl) {
          var cp = svgEl('clipPath', { id: cid, clipPathUnits: 'userSpaceOnUse' });
          cp.appendChild(svgEl('path', { d: dStr, 'clip-rule': 'evenodd' }));
          defsEl.appendChild(cp);
        }
        // Place the design through the panel basis. The dieline schematic never shows
        // mirrored lettering and prefers upright text: of the rotation-only placements that fit
        // the panel box, pick the one where the design's "down" points down the sheet.
        var pl = panelPlacement(def, side);
        var mat = [pl.a, pl.b, pl.c, pl.d, pl.tx, pl.ty].map(function (v) { return (+v.toFixed(5)); }).join(' ');
        var wrap = svgEl('g', { 'clip-path': 'url(#' + cid + ')', 'pointer-events': 'none', 'data-panel-wrap': def.faceId });
        var ig = svgEl('g', { transform: 'matrix(' + mat + ')' });
        if (tex) {
          var url = tex.toDataURL('image/png');
          var im = svgEl('image', {
            x: 0, y: 0, width: basis.dw, height: basis.dh,
            href: url, preserveAspectRatio: 'none', 'data-panel-tex': def.faceId
          });
          try { im.setAttributeNS('http://www.w3.org/1999/xlink', 'xlink:href', url); } catch (e) { /* older Safari */ }
          ig.appendChild(im);
        }
        if (bcSpec) appendBarcodeSvg(ig, basis.dw, basis.dh, bcSpec, def.faceId);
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
      b.textContent = LANG_KO ? panelNameKo(def.name) : def.name;
      b.setAttribute('aria-pressed', def.faceId === state.design.selectedFace ? 'true' : 'false');
      b.addEventListener('click', function () { selectFace(def.faceId); });
      els.panelChips.appendChild(b);
    });
  }

  function syncPanelForm() {
    var def = selectedDef();
    var side = state.design.editSide;
    if (els.panelEditHead) {
      els.panelEditHead.textContent = def ? (panelDisplayName(def, side) + ' · ' + (side === 'outer' ? T('Outside', '바깥면') : T('Inside', '안쪽면'))) : '';
    }
    var editable = !!def;
    if (els.panelForm) els.panelForm.hidden = !editable;
    if (!def) return;
    var p = getPanel(def.faceId, side);
    if (els.ppInheritHint) els.ppInheritHint.textContent = p.bg ? '' : T('(inherits ' + (side === 'outer' ? 'Outside' : 'Inside') + ' finish)', '(' + (side === 'outer' ? '바깥면' : '안쪽면') + ' 마감색 상속)');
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
    if (els.ppLogoName) els.ppLogoName.textContent = p.name ? (T('Loaded: ', '불러옴: ') + p.name) : '';
    if (els.ppLogoScale) els.ppLogoScale.value = String(p.scale || 100);
    if (els.ppLogoScaleVal) els.ppLogoScaleVal.textContent = Math.round(p.scale || 100) + '%';
    if (els.ppLogoX) els.ppLogoX.value = String(p.ox || 0);
    if (els.ppLogoXVal) els.ppLogoXVal.textContent = Math.round(p.ox || 0) + '%';
    if (els.ppLogoY) els.ppLogoY.value = String(p.oy || 0);
    if (els.ppLogoYVal) els.ppLogoYVal.textContent = Math.round(p.oy || 0) + '%';
    if (els.ppLogoRot) els.ppLogoRot.value = String(p.rot || 0);
    if (els.ppLogoRotVal) els.ppLogoRotVal.textContent = Math.round(p.rot || 0) + '°';
    syncBcForm(p);
  }

  // Panel Editor — vector Barcode / QR form (per selected panel side)
  function updateBcHint(p) {
    var el = els.bcHint;
    if (!el) return;
    el.classList.remove('is-error', 'is-ok');
    el.textContent = '';
    if (!p || !p.bc || !p.bc.type || p.bc.type === 'none' || !window.PDBarcode) return;
    var raw = String(p.bc.data == null ? '' : p.bc.data).trim();
    if (!raw) {
      el.textContent = p.bc.type === 'qr'
        ? T('Type a URL or text — drawn as a real, scannable QR on the panel.', 'URL이나 문구를 입력하면 패널에 실제로 스캔되는 QR로 그려집니다.')
        : T('Type 12 digits — the 13th check digit is added automatically.', '12자리를 입력하면 13번째 체크디지트를 자동으로 계산합니다.');
      return;
    }
    if (p.bc.type === 'ean13') {
      var nn = window.PDBarcode.normalizeEan13(raw);
      if (nn.ok) {
        el.classList.add('is-ok');
        el.textContent = nn.computed
          ? T('EAN-13 ' + nn.data + ' — check digit ' + nn.data.slice(-1) + ' added automatically.', 'EAN-13 ' + nn.data + ' — 체크디지트 ' + nn.data.slice(-1) + ' 자동 계산됨.')
          : T('EAN-13 ' + nn.data + ' — check digit valid, scannable.', 'EAN-13 ' + nn.data + ' — 체크디지트 정상, 스캔 가능.');
      } else if (nn.message === 'check_digit') {
        el.classList.add('is-error');
        el.textContent = T('Check digit should be ' + nn.expected + ' (not ' + raw.slice(-1) + ') — fix the 13th digit or enter 12 digits.', '체크디지트가 ' + nn.expected + '여야 합니다 (입력값 ' + raw.slice(-1) + ') — 13번째 자리를 고치거나 12자리만 입력하세요.');
      } else {
        el.classList.add('is-error');
        el.textContent = T('EAN-13 needs 12 digits (check digit added) or 13 digits.', 'EAN-13은 12자리(체크디지트 자동) 또는 13자리를 입력합니다.');
      }
    } else {
      var q = window.PDBarcode.qrMatrix(raw);
      if (q.ok) {
        el.classList.add('is-ok');
        el.textContent = T('QR v' + q.version + ' · ' + q.size + '×' + q.size + ' modules — scannable vector.', 'QR v' + q.version + ' · ' + q.size + '×' + q.size + ' 모듈 — 스캔 가능한 벡터.');
      } else {
        el.classList.add('is-error');
        el.textContent = T('QR text is too long — up to 213 bytes (UTF-8).', 'QR 내용이 너무 깁니다 — 최대 213바이트(UTF-8).');
      }
    }
  }

  function syncBcForm(p) {
    var b = (p && p.bc && p.bc.type) ? p.bc : { type: 'none', data: '', size: 0 };
    var isQr = b.type === 'qr', isEan = b.type === 'ean13';
    if (els.bcType) els.bcType.value = (isQr || isEan) ? b.type : 'none';
    if (els.bcDataWrap) els.bcDataWrap.hidden = !(isQr || isEan);
    if (els.bcDataLabel) els.bcDataLabel.textContent = isQr ? T('QR text or URL', 'QR 내용 (URL·텍스트)') : T('EAN-13 digits (12–13)', 'EAN-13 숫자 (12–13자리)');
    if (els.bcData) {
      els.bcData.value = b.data || '';
      els.bcData.setAttribute('inputmode', isQr ? 'text' : 'numeric');
      els.bcData.setAttribute('maxlength', isQr ? '213' : '17');
      els.bcData.placeholder = isQr ? T('e.g. https://yourshop.com/p/123', '예: https://yourshop.com/p/123') : T('e.g. 400638133393', '예: 400638133393');
    }
    var sz = Math.round(+b.size || (isQr ? 25 : 37));
    if (els.bcSize) els.bcSize.value = String(Math.max(12, Math.min(80, sz)));
    if (els.bcSizeVal) els.bcSizeVal.textContent = sz + ' mm';
    updateBcHint(p);
    if (els.bcFace && doc) {
      var defs = panelsFor(doc);
      var cur = state.design.selectedFace;
      els.bcFace.innerHTML = '';
      defs.forEach(function (dd) {
        var o = document.createElement('option');
        o.value = dd.faceId;
        o.textContent = LANG_KO ? panelNameKo(dd.name) : dd.name;
        o.selected = dd.faceId === cur;
        els.bcFace.appendChild(o);
      });
    }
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
    applyStudio();
  }

  // Board family of the current selection (corrugated → flute edge shading)
  function boardFamily() {
    if (state.board === 'custom') return currentThickness() >= 1.2 ? 'corrugated' : 'folding';
    var opt = els.board.querySelector('option[value="' + state.board + '"]');
    return opt && opt.dataset.family ? opt.dataset.family : (currentThickness() >= 1.2 ? 'corrugated' : 'folding');
  }

  function boardGsm() {
    if (state.board === 'custom') return null;
    var opt = els.board.querySelector('option[value="' + state.board + '"]');
    return opt && opt.dataset.gsm ? parseFloat(opt.dataset.gsm) : null;
  }

  // Push backdrop / lighting / texture / sheen / flute-edge settings into the 3D renderer
  function applyStudio() {
    if (!foldView) return;
    var st = state.studio || {};
    var mat = st.material || 'auto';
    var sheen = state.finish.sheen || 'matte';
    var foil = state.finish.foil || null;
    var texture = state.finish.texture || 'kraft';
    if (mat && mat !== 'auto') {
      if (mat === 'kraft_corrugated') { sheen = 'matte'; texture = 'kraft'; state.finish.sheen = 'matte'; state.finish.foil = null; state.finish.gloss = 0; }
      else if (mat === 'uncoated_matte') { sheen = 'matte'; state.finish.sheen = 'matte'; state.finish.foil = null; state.finish.gloss = 0; }
      else if (mat === 'silk_satin') { sheen = 'satin'; state.finish.sheen = 'satin'; state.finish.foil = null; state.finish.gloss = 0.45; }
      else if (mat === 'spot_gloss') { sheen = 'spot'; state.finish.sheen = 'spot'; state.finish.foil = null; state.finish.gloss = 1; }
      else if (mat === 'foil_gold') { sheen = 'foil_gold'; state.finish.sheen = 'foil_gold'; state.finish.foil = '#e2b857'; state.finish.gloss = 0.65; }
      else if (mat === 'foil_silver') { sheen = 'foil_silver'; state.finish.sheen = 'foil_silver'; state.finish.foil = '#cfd6dd'; state.finish.gloss = 0.6; }
    }
    var corr = boardFamily() === 'corrugated';
    foldView.setFinish({ outer: state.finish.outer, inner: state.finish.inner, gloss: state.finish.gloss });
    foldView.setStudio({
      backdrop: st.backdrop || 'warm', lighting: st.lighting || 'softbox',
      sheen: sheen, foil: foil, texture: texture,
      corrugated: corr,
      fluteEdge: state.finish.fluteEdge !== false
    });
    if (els.studioBackdrop) els.studioBackdrop.value = st.backdrop || 'warm';
    if (els.studioLighting) els.studioLighting.value = st.lighting || 'softbox';
    if (els.studioMaterial) els.studioMaterial.value = mat;
    if (els.view3d) els.view3d.setAttribute('data-backdrop', st.backdrop || 'warm');
    if (els.fluteEdgeChk) els.fluteEdgeChk.checked = state.finish.fluteEdge !== false;
    syncSheenButtons();
  }

  function syncSheenButtons() {
    if (!els.sheenSeg) return;
    els.sheenSeg.querySelectorAll('.chip-btn').forEach(function (b) {
      b.classList.toggle('is-active', b.dataset.sheen === (state.finish.sheen || 'matte'));
    });
    if (els.glossSeg) {
      els.glossSeg.querySelectorAll('.seg-btn').forEach(function (b) {
        b.classList.toggle('is-active', (parseFloat(b.dataset.gloss) || 0) === (state.finish.gloss >= 0.5 ? 1 : 0));
      });
    }
  }

  function markFinishRow(row, key, color) {
    if (!row) return;
    row.querySelectorAll('.swatch').forEach(function (b) {
      var bk = b.dataset.finish || b.dataset.preset || '';
      b.classList.toggle('is-active', key !== 'custom' && bk === key);
    });
    var pick = row.parentNode ? row.parentNode.querySelector('.color-pick') : null;
    if (pick) pick.classList.toggle('is-custom', key === 'custom');
  }

  function setFinishColor(side, color, key, texture) {
    state.finish[side] = color;
    state.finish[side + 'Key'] = key;
    if (texture) state.finish.texture = texture;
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
        var key = b.dataset.finish || b.dataset.preset || 'custom';
        setFinishColor(b.dataset.side, b.dataset.color, key, b.dataset.texture || null);
      });
    });
    if (els.outerColor) els.outerColor.addEventListener('input', function () { setFinishColor('outer', els.outerColor.value, 'custom', 'custom'); });
    if (els.innerColor) els.innerColor.addEventListener('input', function () { setFinishColor('inner', els.innerColor.value, 'custom', 'custom'); });
    if (els.glossSeg) {
      els.glossSeg.querySelectorAll('.seg-btn').forEach(function (b) {
        b.addEventListener('click', function () {
          state.finish.gloss = parseFloat(b.dataset.gloss) || 0;
          state.finish.sheen = state.finish.gloss >= 0.5 ? 'spot' : 'matte';
          state.finish.foil = null;
          if (state.studio && state.studio.material && state.studio.material !== 'auto') {
            state.studio.material = 'auto';
            if (els.studioMaterial) els.studioMaterial.value = 'auto';
          }
          applyFinish();
        });
      });
    }
    if (els.sheenSeg) {
      els.sheenSeg.querySelectorAll('.chip-btn').forEach(function (b) {
        b.addEventListener('click', function () {
          var sh = b.dataset.sheen;
          var table = { matte: 0, satin: 0.45, spot: 1, foil_gold: 0.65, foil_silver: 0.6 };
          state.finish.sheen = sh;
          state.finish.gloss = table[sh] != null ? table[sh] : 0;
          state.finish.foil = sh === 'foil_gold' ? '#e2b857' : (sh === 'foil_silver' ? '#cfd6dd' : null);
          if (state.studio) {
            state.studio.material = sh === 'matte' ? 'uncoated_matte' : (sh === 'satin' ? 'silk_satin' : (sh === 'spot' ? 'spot_gloss' : sh));
            if (els.studioMaterial) els.studioMaterial.value = state.studio.material;
          }
          applyFinish();
        });
      });
    }
    if (els.fluteEdgeChk) {
      els.fluteEdgeChk.addEventListener('change', function () {
        state.finish.fluteEdge = els.fluteEdgeChk.checked;
        applyStudio();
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
    // ---- vector Barcode / QR controls (edit the selected panel side)
    if (els.bcType) els.bcType.addEventListener('change', function () {
      editSelected(function (p) {
        var t = els.bcType.value === 'qr' ? 'qr' : (els.bcType.value === 'ean13' ? 'ean13' : 'none');
        if (t === 'none') { p.bc = null; return; }
        if (!p.bc || !p.bc.type || p.bc.type === 'none') p.bc = { type: t, data: '', size: t === 'qr' ? 25 : 37 };
        else { p.bc.type = t; if (!p.bc.size) p.bc.size = t === 'qr' ? 25 : 37; }
      });
      syncPanelForm(); refreshDesign();
    });
    if (els.bcData) els.bcData.addEventListener('input', function () {
      editSelected(function (p) {
        if (!p.bc || !p.bc.type || p.bc.type === 'none') p.bc = { type: 'ean13', data: '', size: 37 };
        p.bc.data = els.bcData.value;
      });
      updateBcHint(selectedBcPanel());
      refreshDesign();
    });
    if (els.bcSize) els.bcSize.addEventListener('input', function () {
      var v = parseFloat(els.bcSize.value) || 25;
      if (els.bcSizeVal) els.bcSizeVal.textContent = Math.round(v) + ' mm';
      editSelected(function (p) {
        if (!p.bc || !p.bc.type || p.bc.type === 'none') return;
        p.bc.size = v;
      });
      refreshDesign();
    });
    if (els.bcFace) els.bcFace.addEventListener('change', function () { selectFace(els.bcFace.value); });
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
      if (window.PD) window.PD.toast(T('Saved 3D mockup PNG (free).', '3D 목업 PNG를 저장했습니다 (무료).'));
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
    // Clean readout: at most 1 decimal place, trailing .0 stripped (518 × 296.3 mm, never 296.288).
    function fmtNum(v, dp) {
      var n = Number(v);
      if (!isFinite(n)) return String(v);
      var s = n.toFixed(dp == null ? 1 : dp);
      if (s.indexOf('.') >= 0) s = s.replace(/0+$/, '').replace(/\.$/, '');
      return s;
    }
    var inch = state.unit === 'in';
    function fmtLen(mm, dp) {
      // Phase 4 §6.3: 0.1 mm in mm mode, 0.001 in in inch mode (never 0.01 in)
      return inch ? fmtNum(mm / MM_PER_IN, 3) + ' in' : fmtNum(mm, dp == null ? 1 : dp) + ' mm';
    }
    function boxTxt(b) { return fmtLen(b.L, 1) + ' × ' + fmtLen(b.W, 1) + ' × ' + fmtLen(b.H, 1); }
    var flatTxt = inch
      ? fmtNum(st.flat_w / MM_PER_IN, 3) + ' × ' + fmtNum(st.flat_h / MM_PER_IN, 3) + ' in'
      : fmtNum(st.flat_w, 1) + ' × ' + fmtNum(st.flat_h, 1) + ' mm';
    var sheetW = (d.sheet && d.sheet.sheet_w != null) ? d.sheet.sheet_w : st.flat_w;
    var sheetH = (d.sheet && d.sheet.sheet_h != null) ? d.sheet.sheet_h : st.flat_h;
    var sheetTxt = inch
      ? fmtNum(sheetW / MM_PER_IN, 3) + ' × ' + fmtNum(sheetH / MM_PER_IN, 3) + ' in'
      : fmtNum(sheetW, 1) + ' × ' + fmtNum(sheetH, 1) + ' mm';
    var cells = [
      [T('Inside box', '내경'), boxTxt(dims.inner)],
      [T('Outside box', '외경'), boxTxt(dims.outer)],
      [T('Flat sheet', '전개 원지'), flatTxt],
      [T('Sheet size (blank + 2 × bleed)', '시트 크기 (원지 + 도련×2)'), sheetTxt],
      [T('Net board area', '순 원지 면적'), fmtNum(st.net_area_m2, 2) + ' m² · ' + fmtNum(st.net_area_sqin, 1) + ' sq in'],
      [T('Cut line', '재단선'), inch ? fmtNum(st.cut_length / MM_PER_IN, 1) + ' in' : Math.round(st.cut_length) + ' mm'],
      [T('Crease line', '접는선'), inch ? fmtNum(st.fold_length / MM_PER_IN, 1) + ' in' : Math.round(st.fold_length) + ' mm'],
      [T('Board', '원지'), (d.board.short || 'custom') + ' · ' + (inch ? fmtNum(d.params.t / MM_PER_IN, 2) + ' in' : fmtNum(d.params.t, 2) + ' mm')]
    ];
    if (isNgonSlug(d.structure)) {
      cells[1] = [T('Across flats', '마주보는 변'), fmtLen(dims.across_flats, 1)];
    }
    if (dims.gable) {
      cells.push([T('Height: body / roof / handle', '높이 구성: 몸통 / 지붕 / 손잡이'),
        fmtLen(dims.gable.body_H, 1) + ' + ' + fmtLen(dims.gable.roof_H, 1) + ' + ' + fmtLen(dims.gable.handle_H, 1)]);
      cells.push([T('Total height (DIM)', '총 높이 (DIM)'), fmtLen(dims.gable.total_H, 1)]);
    }
    els.stats.innerHTML = cells.map(function (c) {
      return '<div class="stat"><span>' + c[0] + '</span><strong>' + c[1] + '</strong></div>';
    }).join('');
  }

  // ------------------------------------------------------------------ exports

  // Free watermarked A4 test-fold PDF — preview-resolution raster, no vector layers, folding test only.
  function downloadTestFold() {
    if (!doc) return;
    var url = '/api/testfold/' + state.slug + '.pdf?' + qs();
    var a = document.createElement('a');
    a.href = url;
    a.download = '';
    document.body.appendChild(a);
    a.click();
    setTimeout(function () { a.remove(); }, 800);
    if (window.PD) window.PD.toast(T('Free A4 test-fold PDF downloaded — watermarked, preview resolution, no vector layers (folding test only).', '무료 A4 가접기 PDF를 받았습니다 — 워터마크 · 미리보기 해상도 · 벡터 레이어 없음 (접어보기 전용).'));
  }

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
      window.PD.toast(T('Downloaded ', '다운로드 완료: ') + fname + (note || '') + (passHdr === 'credit_spent' ? T(' · 1 credit used', ' · 크레딧 1건 사용') : ''));
      window.PD.refreshPass();
    }
  }

  function exportFile(fmt, isRetry) {
    if (!doc) return;
    if (BETA) {
      if (window.PD) window.PD.toast(T('Beta / preview only — paid download is disabled for this structure.', 'Beta / 미리보기 전용 — 이 구조는 유료 다운로드가 비활성화되어 있습니다.'), true);
      return;
    }
    if (productionBlocked()) {
      if (window.PD) window.PD.toast(T('Factory confirmation required for this size — paid download is locked. Free preview stays free.', '이 치수는 공장 확인이 필요해 유료 다운로드가 잠겨 있습니다. 무료 미리보기는 계속 무료입니다.'), true);
      return;
    }
    if (fmt === 'pdf') { exportPrintPdf(isRetry); return; }
    var url = '/api/export/' + state.slug + '/' + fmt + '?' + qs() + ((fmt === 'svg' || fmt === 'ai') ? barcodesQuery() : '');
    fetch(url, { credentials: 'same-origin' })
      .then(function (r) {
        if (r.status === 402 || r.status === 403) {
          return r.json().catch(function () { return {}; }).then(function (j) {
            if (!isRetry && window.PD) {
              window.PD.openDialog(null, { onSuccess: function () { exportFile(fmt, true); } });
            } else if (window.PD) {
              window.PD.toast(j.message || T('A pass is required.', '이용권이 필요합니다.'), true);
            }
          });
        }
        if (!r.ok) {
          return r.json().catch(function () { return {}; }).then(function (j) {
            if (window.PD) window.PD.toast(j.message || T('Export failed.', '내보내기에 실패했습니다.'), true);
          });
        }
        var fname = _fnameFromResp(r, fmt);
        var passHdr = r.headers.get('X-ParcelDie-Pass');
        return r.blob().then(function (blob) { _downloadBlob(blob, fname, passHdr); });
      })
      .catch(function () { if (window.PD) window.PD.toast(T('Network error during export.', '내보내기 중 네트워크 오류가 발생했습니다.'), true); });
  }

  // Print PDF: POSTs the Panel Editor design (artwork mode) so the server can render the
  // 1:1 artwork + dieline proof or the tiled A4 / Letter pages. Paywall (402) is identical.
  function exportPrintPdf(isRetry, override) {
    if (!doc) return;
    if (BETA) {
      if (window.PD) window.PD.toast(T('Beta / preview only — paid download is disabled for this structure.', 'Beta / 미리보기 전용 — 이 구조는 유료 다운로드가 비활성화되어 있습니다.'), true);
      return;
    }
    if (productionBlocked()) {
      if (window.PD) window.PD.toast(T('Factory confirmation required for this size — paid download is locked. Free preview stays free.', '이 치수는 공장 확인이 필요해 유료 다운로드가 잠겨 있습니다. 무료 미리보기는 계속 무료입니다.'), true);
      return;
    }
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
          var bn = parseInt(r.headers.get('X-ParcelDie-Artwork-Barcodes') || '0', 10) || 0;
          note = ' · artwork (' + pn + ' panel' + (pn === 1 ? '' : 's') + (ln ? ', ' + ln + ' logo' + (ln === 1 ? '' : 's') : '') + (bn ? ', ' + bn + ' barcode/QR' : '') + ')';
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
    if (LANG_KO) return tp.cols + '×' + tp.rows + ' = ' + tp.pages + '장 (' + tp.name + ')';
    return tp.cols + '×' + tp.rows + ' = ' + tp.pages + ' ' + tp.name + ' page' + (tp.pages === 1 ? '' : 's');
  }

  function updatePrintPlanBadge() {
    var el = els.printPlanBadge;
    if (!el) return;
    var p = state.plan;
    if (!p) { el.textContent = T('Free preview: tile count loads with the dieline.', '무료 미리보기: 타일 매수는 도면과 함께 계산됩니다.'); return; }
    var a4 = p.tiles.a4, lt = p.tiles.letter, sel = state.print.sheet || 'single';
    var over = (sel === 'a4' && a4.pages > p.max_pages) || (sel === 'letter' && lt.pages > p.max_pages);
    var html = LANG_KO
      ? ('무료 미리보기 · A4 분할: <b>' + _tileText(a4) + '</b> · US Letter 분할: <b>' + _tileText(lt) + '</b> · ' + p.overlap_mm + ' mm 겹침 · 50 mm 자')
      : ('Free preview · A4 tile: <b>' + _tileText(a4) + '</b> · US Letter tile: <b>' + _tileText(lt) + '</b> · ' + p.overlap_mm + ' mm overlap · 50 mm ruler');
    if (sel === 'a4') html += LANG_KO ? (' · 선택: <b>' + a4.pages + ' A4 페이지 (' + a4.cols + '×' + a4.rows + ', ' + a4.orientation + ')</b>') : (' · selected: <b>' + a4.pages + ' A4 pages (' + a4.cols + '×' + a4.rows + ', ' + a4.orientation + ')</b>');
    if (sel === 'letter') html += LANG_KO ? (' · 선택: <b>' + lt.pages + ' US Letter 페이지 (' + lt.cols + '×' + lt.rows + ', ' + lt.orientation + ')</b>') : (' · selected: <b>' + lt.pages + ' US Letter pages (' + lt.cols + '×' + lt.rows + ', ' + lt.orientation + ')</b>');
    if (over) html += LANG_KO ? (' · ' + p.max_pages + '페이지 타일 한도 초과 — 1:1 한 장을 사용하세요') : (' · over the ' + p.max_pages + '-page tile limit — use the 1:1 single sheet');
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
    var bcSpec = panelBcSpec(p);
    var hasContent = p.bg || (p.text1 && p.text1.trim()) || (p.text2 && p.text2.trim()) || p.img || bcSpec;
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
    if (bcSpec) item.barcode = { type: bcSpec.type, data: bcSpec.data, size: bcSpec.size };
    return item;
  }

  // Compact ?bc= list (base64url JSON) for the SVG / PDF / AI export URLs.
  function barcodesQuery() {
    if (!doc || !window.PDBarcode) return '';
    var list = [], seen = {};
    panelsFor(doc).forEach(function (def) {
      var f = state.design.panels[def.faceId];
      if (!f || seen[def.faceId]) return;
      ['outer', 'inner'].forEach(function (side) {
        if (seen[def.faceId]) return;
        var spec = panelBcSpec(f[side]);
        if (spec) { seen[def.faceId] = true; list.push({ f: def.faceId, t: spec.type, d: spec.data, s: spec.size }); }
      });
    });
    if (!list.length) return '';
    try { return '&bc=' + encodeURIComponent(utf8ToB64url(JSON.stringify(list))); } catch (e) { return ''; }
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
      f: { o: state.finish.outer, i: state.finish.inner, g: state.finish.gloss ? 1 : 0,
           sh: state.finish.sheen || 'matte', tx: state.finish.texture || 'kraft',
           fo: state.finish.foil || null },
      st: { b: state.studio.backdrop || 'warm', l: state.studio.lighting || 'softbox',
            m: state.studio.material || 'auto' },
      o: {}, p: {}
    };
    if (state.insert && state.insert.mode && state.insert.mode !== 'none') {
      cfg.ins = Object.assign({}, state.insert);
      delete cfg.ins.show3d;
    }
    if (state.board === 'custom') cfg.t = state.t != null ? state.t : currentThickness();
    OPT_KEYS.forEach(function (k) {
      var v = state.options[k];
      var def = OPT_SPEC[k] && OPT_SPEC[k].default;
      if (v != null && v !== def) cfg.o[k] = v;
    });
    NUM_KEYS.forEach(function (k) {
      var v = numOpt(state.options[k]);
      if (v !== null) cfg.o[k] = v;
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
    return window.location.origin + '/dieline/' + state.slug + '?' + qs() + '&unit=' + state.unit + '#cfg=' + utf8ToB64url(JSON.stringify(buildSharePayload()));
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
    // Older share links stored L/W/H in cfg.u (mm | cm | in); today everything is internal mm.
    var legF = cfg.u === 'in' ? MM_PER_IN : (cfg.u === 'cm' ? 10 : 1);
    if (numOk(cfg.L) && numOk(cfg.W) && numOk(cfg.H) && cfg.L > 0 && cfg.W > 0 && cfg.H > 0 && cfg.L <= 100000 && cfg.W <= 100000 && cfg.H <= 100000) {
      state.L = round4(cfg.L * legF); state.W = round4(cfg.W * legF); state.H = round4(cfg.H * legF); changed = true;
    }
    state.units = 'mm';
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
      NUM_KEYS.forEach(function (k) {
        var v = cfg.o[k];
        if (numOk(v) && Math.abs(v) <= 1000) { state.options[k] = v; changed = true; }
      });
    }
    var f = (cfg.f && typeof cfg.f === 'object') ? cfg.f : {};
    if (hexOk(f.o)) { state.finish.outer = f.o.toLowerCase(); state.finish.outerKey = keyForColor(state.finish.outer); changed = true; }
    if (hexOk(f.i)) { state.finish.inner = f.i.toLowerCase(); state.finish.innerKey = keyForColor(state.finish.inner); changed = true; }
    if (f.g === 1 || f.g === 0) { state.finish.gloss = f.g; changed = true; }
    if (typeof f.sh === 'string' && ['matte', 'satin', 'spot', 'foil_gold', 'foil_silver'].indexOf(f.sh) >= 0) {
      state.finish.sheen = f.sh;
      state.finish.foil = f.sh === 'foil_gold' ? '#e2b857' : (f.sh === 'foil_silver' ? '#cfd6dd' : null);
      changed = true;
    }
    if (hexOk(f.fo)) { state.finish.foil = f.fo.toLowerCase(); changed = true; }
    if (typeof f.tx === 'string' && f.tx) { state.finish.texture = f.tx; changed = true; }
    if (cfg.st && typeof cfg.st === 'object') {
      var st = cfg.st;
      if (['warm', 'white', 'gradient', 'dark', 'kraftdesk'].indexOf(st.b) >= 0) { state.studio.backdrop = st.b; changed = true; }
      if (['softbox', 'dramatic', 'topflatlay'].indexOf(st.l) >= 0) { state.studio.lighting = st.l; changed = true; }
      if (typeof st.m === 'string') { state.studio.material = st.m; changed = true; }
    }
    if (cfg.ins && typeof cfg.ins === 'object' && (cfg.ins.mode === 'cross' || cfg.ins.mode === 'tray')) {
      var si = state.insert;
      si.mode = cfg.ins.mode;
      ['rows', 'cols', 'height', 't', 'clearance', 'diameter', 'cw', 'ch', 'count'].forEach(function (k) {
        if (numOk(cfg.ins[k])) si[k] = cfg.ins[k];
      });
      if (cfg.ins.shape === 'circle' || cfg.ins.shape === 'rect') si.shape = cfg.ins.shape;
      si.rows = Math.max(1, Math.min(6, Math.round(si.rows)));
      si.cols = Math.max(1, Math.min(6, Math.round(si.cols)));
      si.count = Math.max(1, Math.min(12, Math.round(si.count)));
      changed = true;
    }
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
        if (ok) window.PD.toast(T('3D share link copied — opens this box in 3D, same colours & text, no login. (Logos stay private.)', '3D 공유 링크를 복사했습니다 — 같은 색·문구 그대로 3D로 열리고 로그인이 필요 없습니다. (로고는 공유되지 않습니다.)'));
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
        if (window.PD) window.PD.toast(T('Downloaded watermarked preview PNG (free).', '워터마크 미리보기 PNG를 받았습니다 (무료).'));
      })
      .catch(function () { if (window.PD) window.PD.toast('Could not create preview PNG.', true); });
  }

  // ------------------------------------------------------------------ structure options UI

  var OPT_PRESETS = [
    { id: 'gift', label: 'Gift Window', ko: '선물 창', need: 'window_style', set: { window_style: 'rect', window_size: 'medium' } },
    { id: 'handle', label: 'Carry Handles', ko: '캐리 손잡이', need: 'handle_style', set: null },
    { id: 'hang', label: 'Retail Hang', ko: '매장 걸이', need: 'hang_tab', set: { hang_tab: 'round' } },
    { id: 'tear', label: 'Tear Strip', ko: '뜯는 띠', need: 'tear_strip', set: { tear_strip: 'on' } }
  ];

  function optValid(key, val) {
    var sp = OPT_SPEC[key];
    return !sp || (sp.values || []).indexOf(val) >= 0;
  }

  function syncWindowSizeEnabled() {
    if (els.optWindowSize) els.optWindowSize.disabled = state.options.window_style === 'none' || !optValid('window_style', 'rect');
  }

  function syncOptionInputs() {
    if (state.options.handle_style !== 'top_slot') { state.options.carry_handle = 'none'; state.options.handle_mount = 'slot'; }
    if (els.optHandle) els.optHandle.value = state.options.handle_style;
    if (els.optWindow) els.optWindow.value = state.options.window_style;
    if (els.optWindowSize) els.optWindowSize.value = state.options.window_size;
    if (els.optHang) els.optHang.value = state.options.hang_tab;
    if (els.optCarry) els.optCarry.value = state.options.carry_handle || 'none';
    if (els.fCarry) els.fCarry.hidden = !(state.options.handle_style === 'top_slot' && optValid('carry_handle', 'white'));
    if (els.optMount) els.optMount.value = state.options.handle_mount || 'slot';
    if (els.fMount) els.fMount.hidden = !(state.options.handle_style === 'top_slot' && optValid('handle_mount', 'dual_lock'));
    if (els.optThumb) els.optThumb.checked = state.options.thumb_notch === 'on';
    if (els.optTear) els.optTear.checked = state.options.tear_strip === 'on';
    if (els.optLidMode) els.optLidMode.value = state.options.lid_mode || 'full';
    [['optHandleW', 'handle_w'], ['optHandleH', 'handle_h'], ['optHandleX', 'handle_x'], ['optHandleY', 'handle_y'],
      ['optWindowW', 'window_w'], ['optWindowH', 'window_h'], ['optWindowX', 'window_x'], ['optWindowY', 'window_y'],
      ['optHangW', 'hang_hole_w'], ['optHangX', 'hang_hole_x']].forEach(function (pair) {
      var el = els[pair[0]];
      if (!el) return;
      var v = numOpt(state.options[pair[1]]);
      el.value = v === null ? '' : dispVal(v);
    });
    if (els.handleCutoutControls) els.handleCutoutControls.hidden = state.options.handle_style === 'none';
    if (els.windowCutoutControls) els.windowCutoutControls.hidden = state.options.window_style === 'none';
    if (els.hangCutoutControls) els.hangCutoutControls.hidden = state.options.hang_tab === 'none';
    syncWindowSizeEnabled();
  }

  // Show the effective cutout size as the input placeholder + any server clamp note.
  function syncCutoutNotes() {
    var c = (doc && doc.cutouts) || {};
    function fmt(v) { return isInch() ? fmtDisplay(v, 2) + ' in' : (Math.round(v * 10) / 10) + ' mm'; }
    function ph(el, txt) { if (el) el.placeholder = txt; }
    var h = c.handle, w = c.window, g = c.hang;
    ph(els.optHandleW, h ? ('Auto ' + fmt(h.w)) : 'Auto');
    ph(els.optHandleH, h ? ('Auto ' + fmt(h.h)) : 'Auto');
    ph(els.optWindowW, w ? ('Auto ' + fmt(w.w)) : 'Auto');
    ph(els.optWindowH, w ? ('Auto ' + fmt(w.h)) : 'Auto');
    ph(els.optHangW, g ? ('Auto ' + fmt(g.w)) : 'Auto');
    var notes = (c.notes || []);
    function noteFor(prefix) { return notes.filter(function (n) { return String(n).indexOf(prefix) === 0; }).join(' '); }
    [['handleClampNote', 'Handle cutout'], ['windowClampNote', 'Window'], ['hangClampNote', 'Hang-tab hole']].forEach(function (pair) {
      var el = els[pair[0]];
      if (!el) return;
      var txt = noteFor(pair[1]);
      el.textContent = txt;
      el.hidden = !txt;
    });
  }

  function setupOptionsUI() {
    // read optional option values from the shareable URL
    try {
      var q = new URLSearchParams(window.location.search);
      OPT_KEYS.forEach(function (k) {
        var v = q.get(k);
        if (v != null && optValid(k, v)) state.options[k] = v;
      });
      NUM_KEYS.forEach(function (k) {
        var v = q.get(k);
        if (v != null && v !== '') { var n = parseFloat(v); if (isFinite(n)) state.options[k] = n; }
      });
    } catch (e) { /* ignore */ }

    function showField(key, el) {
      var sp = OPT_SPEC[key];
      var multi = !!(sp && (sp.values || []).length > 1);
      if (el) el.hidden = !multi;
      return multi;
    }
    showField('handle_style', els.fHandle);
    showField('carry_handle', els.fCarry);
    showField('handle_mount', els.fMount);
    showField('window_style', els.fWindow);
    showField('hang_tab', els.fHang);
    showField('thumb_notch', els.fThumb);
    showField('tear_strip', els.fTear);
    showField('lid_mode', els.fLidMode);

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
    filterSelect(els.optCarry, 'carry_handle');
    filterSelect(els.optMount, 'handle_mount');
    if (state.options.handle_style !== 'top_slot') { state.options.carry_handle = 'none'; state.options.handle_mount = 'slot'; }
    filterSelect(els.optWindow, 'window_style');
    filterSelect(els.optWindowSize, 'window_size');
    filterSelect(els.optHang, 'hang_tab');
    filterSelect(els.optLidMode, 'lid_mode');
    syncOptionInputs();

    if (els.optChips) {
      els.optChips.innerHTML = '';
      OPT_PRESETS.forEach(function (p) {
        var sp = OPT_SPEC[p.need];
        if (sp && (sp.values || []).length <= 1) return;
        var b = document.createElement('button');
        b.type = 'button';
        b.className = 'chip chip-btn';
        b.textContent = T(p.label, p.ko);
        b.dataset.optPreset = p.id;
        b.addEventListener('click', function () {
          var set = p.set;
          if (p.id === 'handle') set = { handle_style: state.slug === 'gable-box' ? 'top_slot' : 'side_oval' };
          Object.keys(set).forEach(function (k) { if (optValid(k, set[k])) state.options[k] = set[k]; });
          if (p.id === 'gift') KIND_NUM_KEYS.window.forEach(function (k) { state.options[k] = null; });
          if (p.id === 'handle') KIND_NUM_KEYS.handle.forEach(function (k) { state.options[k] = null; });
          if (p.id === 'hang') KIND_NUM_KEYS.hang.forEach(function (k) { state.options[k] = null; });
          syncOptionInputs();
          fetchDoc();
        });
        els.optChips.appendChild(b);
      });
      var rb = document.createElement('button');
      rb.type = 'button';
      rb.className = 'chip chip-btn';
      rb.textContent = T('Reset options', '옵션 초기화');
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
        syncOptionInputs();
        fetchDoc();
      });
    }
    if (els.optHandle) {
      els.optHandle.addEventListener('change', function () {
        state.options.handle_style = els.optHandle.value;
        // The plastic handle only fits a top slot: switching to a side oval clears it.
        if (state.options.handle_style !== 'top_slot') { state.options.carry_handle = 'none'; state.options.handle_mount = 'slot'; }
        syncOptionInputs();
        fetchDoc();
      });
    }
    onSel(els.optCarry, 'carry_handle');
    onSel(els.optMount, 'handle_mount');
    onSel(els.optWindow, 'window_style');
    onSel(els.optHang, 'hang_tab');
    onSel(els.optLidMode, 'lid_mode');
    if (els.optWindowSize) {
      els.optWindowSize.addEventListener('change', function () {
        state.options.window_size = els.optWindowSize.value;
        // a size preset populates W / H again (offset X / Y stay)
        state.options.window_w = null;
        state.options.window_h = null;
        syncWindowSizeEnabled();
        syncOptionInputs();
        fetchDoc();
      });
    }
    function bindCutoutNum(el, key) {
      if (!el) return;
      var isOffset = /_(x|y)$/.test(key);
      var tmr = null;
      function apply(final) {
        var raw = String(el.value == null ? '' : el.value).trim();
        if (raw === '') {
          if (!final) return;                 // ignore empty while typing
          state.options[key] = null;          // empty on commit = Auto
          syncOptionInputs();
          fetchDoc();
          return;
        }
        var n = parseFloat(raw);
        if (!isFinite(n)) { if (final) syncOptionInputs(); return; }   // partial / invalid
        if (isInch()) n = n * MM_PER_IN;   // typed in inches → internal mm
        if (n <= 0 && !isOffset) { if (final) syncOptionInputs(); return; }  // size must be > 0
        state.options[key] = n;
        if (final) syncOptionInputs();
        scheduleFetch();
      }
      // Live update while typing (~250 ms debounce), no Enter key needed.
      el.addEventListener('input', function () {
        clearTimeout(tmr);
        tmr = setTimeout(function () { apply(false); }, DEBOUNCE_MS);
      });
      el.addEventListener('change', function () {
        clearTimeout(tmr);
        apply(true);
      });
    }
    bindCutoutNum(els.optHandleW, 'handle_w'); bindCutoutNum(els.optHandleH, 'handle_h');
    bindCutoutNum(els.optHandleX, 'handle_x'); bindCutoutNum(els.optHandleY, 'handle_y');
    bindCutoutNum(els.optWindowW, 'window_w'); bindCutoutNum(els.optWindowH, 'window_h');
    bindCutoutNum(els.optWindowX, 'window_x'); bindCutoutNum(els.optWindowY, 'window_y');
    bindCutoutNum(els.optHangW, 'hang_hole_w'); bindCutoutNum(els.optHangX, 'hang_hole_x');
    function bindReset(el, kind) {
      if (!el) return;
      el.addEventListener('click', function () {
        KIND_NUM_KEYS[kind].forEach(function (k) { state.options[k] = null; });
        syncOptionInputs();
        fetchDoc();
      });
    }
    bindReset(els.optHandleReset, 'handle');
    bindReset(els.optWindowReset, 'window');
    bindReset(els.optHangReset, 'hang');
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
    document.querySelectorAll('.seg-btn[data-unit]').forEach(function (x) { x.classList.toggle('is-active', x.dataset.unit === state.unit); });
    document.querySelectorAll('.seg-btn[data-mode]').forEach(function (x) { x.classList.toggle('is-active', x.dataset.mode === state.mode); });
    ['L', 'W', 'H'].forEach(function (k) { if (els[k]) els[k].value = dispVal(state[k]); });
    if (state.board === 'custom') {
      els.board.value = 'custom';
      els.customTWrap.hidden = false;
      if (state.t != null) els.customT.value = dispVal(state.t);
    } else if (PAGE.boards.some(function (b) { return b.key === state.board; })) {
      els.board.value = state.board;
      els.customTWrap.hidden = true;
    } else {
      els.board.value = 'custom';
      state.board = 'custom';
      els.customTWrap.hidden = false;
      if (state.t == null) state.t = 1.5;
      els.customT.value = dispVal(state.t);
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
    syncInsertInputs();
    refreshLabels();
    showHexFields();
    updateThickLabel();
  }

  // ------------------------------------------------------------------ insert / divider UI

  function escHtml(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  function insertActive() { return !!(state.insert && state.insert.mode && state.insert.mode !== 'none'); }

  function syncInsertInputs() {
    var i = state.insert;
    if (!els.insertMode) return;
    els.insertMode.value = i.mode || 'none';
    var cross = i.mode === 'cross', tray = i.mode === 'tray';
    if (els.insertCrossFields) els.insertCrossFields.hidden = !cross;
    if (els.insertTrayFields) els.insertTrayFields.hidden = !tray;
    if (els.insertCommonFields) els.insertCommonFields.hidden = !(cross || tray);
    if (els.insertShow3dWrap) els.insertShow3dWrap.hidden = !(cross || tray);
    if (els.insertShow3d) els.insertShow3d.checked = i.show3d !== false;
    if (els.insRows) els.insRows.value = i.rows;
    if (els.insCols) els.insCols.value = i.cols;
    if (els.insShape) els.insShape.value = i.shape;
    if (els.insCount) els.insCount.value = i.count;
    if (els.insDiam) els.insDiam.value = i.diameter;
    if (els.insCw) els.insCw.value = i.cw;
    if (els.insCh) els.insCh.value = i.ch;
    if (els.insHeight) els.insHeight.value = i.height;
    if (els.insT) els.insT.value = i.t;
    if (els.insClear) els.insClear.value = i.clearance;
    if (els.insCircleRow) els.insCircleRow.hidden = i.shape !== 'circle';
    if (els.insRectRow) els.insRectRow.hidden = i.shape !== 'rect';
    if (els.insHeightUnit) els.insHeightUnit.textContent = tray ? '(% of H · skirt)' : '(% of H)';
  }

  function bindInsert() {
    if (!els.insertMode) return;
    els.insertMode.addEventListener('change', function () {
      state.insert.mode = els.insertMode.value;
      if (state.insert.mode === 'tray' && state.insert.height === 80) state.insert.height = 50;
      else if (state.insert.mode === 'cross' && state.insert.height === 50) state.insert.height = 80;
      syncInsertInputs();
      fetchDoc();
    });
    function bindNum(el, key, isInt) {
      if (!el) return;
      el.addEventListener('change', function () {
        var v = parseFloat(el.value);
        if (!isFinite(v)) { syncInsertInputs(); return; }
        state.insert[key] = isInt ? Math.round(v) : v;
        syncInsertInputs();
        fetchDoc();
      });
    }
    bindNum(els.insRows, 'rows', true); bindNum(els.insCols, 'cols', true);
    bindNum(els.insCount, 'count', true); bindNum(els.insDiam, 'diameter', false);
    bindNum(els.insCw, 'cw', false); bindNum(els.insCh, 'ch', false);
    bindNum(els.insHeight, 'height', false); bindNum(els.insT, 't', false); bindNum(els.insClear, 'clearance', false);
    if (els.insShape) els.insShape.addEventListener('change', function () {
      state.insert.shape = els.insShape.value; syncInsertInputs(); fetchDoc();
    });
    if (els.insertShow3d) els.insertShow3d.addEventListener('change', function () {
      state.insert.show3d = els.insertShow3d.checked;
      if (foldView) foldView.setShowInsertHint(state.insert.show3d);
    });
  }

  function renderInsertInfo() {
    var host = els.insertInfo;
    if (!host) return;
    var ins = doc && doc.insert;
    if (!ins || !ins.active) {
      host.innerHTML = LANG_KO
        ? '<span class="fine">인서트 없음 — 빈 박스로 출고됩니다. 칸막이나 제품 홈이 필요하면 십자 칸막이 또는 다이컷 트레이 인서트를 고르세요.</span>'
        : '<span class="fine">No insert — the box ships empty. Pick Cross-grid divider or Die-cut tray insert for a cut-ready divider on its own board.</span>';
      if (els.legendInsert) els.legendInsert.hidden = true;
      return;
    }
    var sm = ins.summary || {};
    var cells = sm.cells || {};
    var html = '<div class="insert-summary"><strong>' + escHtml(sm.label || '') + '</strong></div><div class="insert-facts">';
    if (ins.mode === 'cross') {
      html += '<span>' + T('Cell', '칸') + ' <b>' + cells.L + ' × ' + cells.W + ' mm</b></span>';
      html += '<span>' + T('Strips', '띠') + ' <b>' + (sm.strips_long || 0) + T(' long', '개(긴 것)') + ' + ' + (sm.strips_short || 0) + T(' short', '개(짧은 것)') + '</b></span>';
      html += '<span>' + T('Divider H', '칸막이 높이') + ' <b>' + sm.height + ' mm</b></span>';
    } else {
      var cavTxt = sm.shape === 'circle' ? ('Ø' + (sm.cavity || {}).diameter + ' mm') : ((sm.cavity || {}).w + ' × ' + (sm.cavity || {}).h + ' mm');
      html += '<span>' + T('Cavities', '홈') + ' <b>' + sm.cavities + ' × ' + cavTxt + '</b></span>';
      html += '<span>' + T('Cell', '칸') + ' <b>' + cells.L + ' × ' + cells.W + ' mm</b></span>';
      html += '<span>' + T('Skirt', '스커트') + ' <b>' + sm.skirt + ' mm</b></span>';
    }
    html += '<span>' + T('Parts', '파츠') + ' <b>' + ((ins.stats || {}).part_count || 0) + '</b></span></div>';
    (ins.warnings || []).forEach(function (w) { html += '<div class="insert-warn">⚠ ' + escHtml(w) + '</div>'; });
    host.innerHTML = html;
    if (els.legendInsert) els.legendInsert.hidden = false;
  }

  // ------------------------------------------------------------------ 3D studio + mockup sheet

  function bindStudio() {
    if (els.studioBackdrop) els.studioBackdrop.addEventListener('change', function () {
      state.studio.backdrop = els.studioBackdrop.value; applyStudio();
    });
    if (els.studioLighting) els.studioLighting.addEventListener('change', function () {
      state.studio.lighting = els.studioLighting.value; applyStudio();
    });
    if (els.studioMaterial) els.studioMaterial.addEventListener('change', function () {
      state.studio.material = els.studioMaterial.value;
      if (state.studio.material && state.studio.material !== 'auto') {
        var map = { kraft_corrugated: 'matte', uncoated_matte: 'matte', silk_satin: 'satin', spot_gloss: 'spot', foil_gold: 'foil_gold', foil_silver: 'foil_silver' };
        var sh = map[state.studio.material] || 'matte';
        state.finish.sheen = sh;
        var table = { matte: 0, satin: 0.45, spot: 1, foil_gold: 0.65, foil_silver: 0.6 };
        state.finish.gloss = table[sh] != null ? table[sh] : 0;
        state.finish.foil = sh === 'foil_gold' ? '#e2b857' : (sh === 'foil_silver' ? '#cfd6dd' : null);
        if (state.studio.material === 'kraft_corrugated') state.finish.texture = 'kraft';
      }
      applyStudio();
    });
    if (els.saveSheetPng) els.saveSheetPng.addEventListener('click', saveMockupSheet);
  }

  function saveMockupSheet() {
    if (!foldView) return;
    var title = (state.projects.name || '').trim();
    foldView.renderMockupSheet({ title: title ? ('ParcelDie · ' + title) : 'ParcelDie · Studio Mockup Sheet' }).then(function (blob) {
      if (!blob) { if (window.PD) window.PD.toast('Could not create the mockup sheet.', true); return; }
      var a = document.createElement('a');
      a.href = URL.createObjectURL(blob);
      a.download = 'parceldie-mockup-sheet-' + state.slug + '.png';
      document.body.appendChild(a);
      a.click();
      setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 800);
      window.PD_LAST_SHEET_BLOB = blob;
      if (window.PD) window.PD.toast(T('Downloaded 2×2 studio mockup sheet (free PNG — no internal dimensions).', '2×2 스튜디오 목업 시트를 받았습니다 (무료 PNG — 내부 치수 없음).'));
    });
  }

  // ------------------------------------------------------------------ sheet yield tab

  var yieldSeq = 0, yieldTimer = null, yieldRes = null;
  function syncYieldCustom() {
    if (els.yieldCustomRow && els.yieldSheet) els.yieldCustomRow.hidden = els.yieldSheet.value !== 'custom';
  }
  function collectYield() {
    var y = state.yieldCfg;
    return {
      blank_w: doc ? doc.stats.flat_w : 300, blank_h: doc ? doc.stats.flat_h : 200,
      sheet: y.sheet, sheet_w: y.sheetW, sheet_h: y.sheetH, margin: y.margin,
      gripper: y.gripper, gap: y.gap, qty: y.qty, makeready: y.makeready
    };
  }
  function yieldRefresh() {
    if (!window.PDNest || !els.yieldSvg) return;
    var q = collectYield();
    var my = ++yieldSeq;
    if (els.yieldBlankSize) els.yieldBlankSize.textContent = q.blank_w + ' × ' + q.blank_h + ' mm';
    if (els.yieldOpenPage) {
      els.yieldOpenPage.href = '/sheet-calculator?blank_w=' + encodeURIComponent(q.blank_w) + '&blank_h=' + encodeURIComponent(q.blank_h) +
        '&sheet=' + encodeURIComponent(q.sheet) + '&qty=' + encodeURIComponent(q.qty) + (LANG_KO ? '&lang=ko' : '');
    }
    window.PDNest.calculate(q).then(function (res) {
      if (my !== yieldSeq) return;
      yieldRes = res;
      if (els.yieldStats) {
        var yhtml = window.PDNest.statsHtml(res);
        if (LANG_KO) {
          yhtml = yhtml.replace('Boxes / sheet (ups)', '원지당 박스(업수)').replace('Utilisation', '활용률').replace('Waste', '폐지율')
            .replace('Sheets needed', '필요 원지 수').replace('Sheets (no buffer)', '버퍼 제외 원지').replace('Layout', '배치')
            .replace('Blank', '전개 원지').replace('Overage', '추가분');
        }
        els.yieldStats.innerHTML = yhtml;
      }
      window.PDNest.render(els.yieldSvg, res);
      if (els.yieldNote) els.yieldNote.textContent = (res && res.ok ? res.message : (res && res.message) || '') + T(' · Rotation, mixed rows and makeready are evaluated automatically.', ' · 회전·혼합 배열·셋업 손실은 자동으로 계산됩니다.');
    }).catch(function () { /* keep last diagram */ });
  }
  function scheduleYieldRefresh() { clearTimeout(yieldTimer); yieldTimer = setTimeout(yieldRefresh, 140); }
  function bindYield() {
    if (!els.yieldSheet) return;
    els.yieldSheet.addEventListener('change', function () {
      state.yieldCfg.sheet = els.yieldSheet.value;
      var opt = els.yieldSheet.options[els.yieldSheet.selectedIndex];
      if (opt && opt.dataset && opt.dataset.w) { state.yieldCfg.sheetW = parseFloat(opt.dataset.w); if (els.yieldSheetW) els.yieldSheetW.value = state.yieldCfg.sheetW; }
      if (opt && opt.dataset && opt.dataset.h) { state.yieldCfg.sheetH = parseFloat(opt.dataset.h); if (els.yieldSheetH) els.yieldSheetH.value = state.yieldCfg.sheetH; }
      syncYieldCustom();
      yieldRefresh();
    });
    [['yieldSheetW', 'sheetW'], ['yieldSheetH', 'sheetH'], ['yieldMargin', 'margin'], ['yieldGripper', 'gripper'],
      ['yieldGap', 'gap'], ['yieldQty', 'qty'], ['yieldMakeready', 'makeready']].forEach(function (pair) {
      var el = els[pair[0]];
      if (!el) return;
      el.addEventListener('input', function () {
        var v = parseFloat(el.value);
        if (!isFinite(v)) return;
        state.yieldCfg[pair[1]] = v;
        scheduleYieldRefresh();
      });
    });
    syncYieldCustom();
  }

  // ------------------------------------------------------------------ quick weight & cost estimator

  var costSeq = 0, costTimer = null, costArmed = false;

  // 2026-12-27 P1 #3: invalid geometry (client validation error, server error, or an invalid
  // pillow shape) clears every weight / cost number and cancels any pending fetch, so a stale
  // or bogus dollar figure can never sit beside the error message.
  function clearCostReadout(msg) {
    costSeq += 1;
    if (costTimer) { clearTimeout(costTimer); costTimer = null; }
    if (els.costReadout) {
      els.costReadout.innerHTML = '<p class="cost-empty">' + escHtml(msg || T(
        'No weight or cost estimate for these dimensions — fix the error above.',
        '이 치수로는 무게·원가 추정을 표시하지 않습니다 — 위 오류를 고치세요.')) + '</p>';
    }
    if (els.costShipReadout) els.costShipReadout.innerHTML = '';
  }

  // The estimator panel sits below the preview: only fetch once it is actually on screen, so a page
  // that is left before scrolling never sends a request.
  function armCostObserver() {
    if (!els.costPanel) { costArmed = true; return; }
    if (!("IntersectionObserver" in window)) {
      setTimeout(function () { costArmed = true; costRefresh(); }, 700);
      return;
    }
    try {
      var io = new IntersectionObserver(function (entries) {
        entries.forEach(function (en) {
          if (en.isIntersecting && !costArmed) {
            costArmed = true;
            costRefresh();
            io.disconnect();
          }
        });
      }, { rootMargin: '120px' });
      io.observe(els.costPanel);
    } catch (e) { costArmed = true; costRefresh(); }
  }

  function collectCost() {
    var c = state.cost;
    var payload = {
      product_weight_g: c.productG, qty: c.qty, print_usd_box: c.printBox,
      print_setup_usd: c.setup, die_plate_usd: c.die, shipping_pct: c.shipPct
    };
    if (c.paperM2 !== '' && isFinite(parseFloat(c.paperM2))) payload.paper_usd_m2 = parseFloat(c.paperM2);
    if (c.gsm !== '' && isFinite(parseFloat(c.gsm))) payload.gsm = parseFloat(c.gsm);
    return payload;
  }
  function costRefresh() {
    if (!doc || INVALID || invalidGeometry(doc) || !els.costReadout) { clearCostReadout(); return; }
    var my = ++costSeq;
    var body = collectCost();
    fetch('/api/costing/' + state.slug + '?' + qs(), {
      method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body)
    }).then(function (r) { return r.ok ? r.json() : null; }).then(function (res) {
      if (my !== costSeq) return;
      if (!res || !res.ok) {
        // Never keep an old estimate when the current dimensions have none.
        if (!INVALID) clearCostReadout(res && res.message ? res.message : null);
        return;
      }
      var w = res.weight, cs = res.cost, sh = res.shipping;
      els.costReadout.innerHTML =
        '<div class="cost-kv"><span>' + T('Blank area', '전개 원지 면적') + '</span><strong>' + res.area.blank_m2 + ' m²</strong></div>' +
        '<div class="cost-kv"><span>' + T('Net board area', '순 원지 면적') + '</span><strong>' + res.area.net_m2 + ' m²</strong></div>' +
        '<div class="cost-kv"><span>' + T('Empty box weight', '빈 박스 무게') + '</span><strong>' + w.empty_g + ' g · ' + w.empty_oz + ' oz</strong></div>' +
        '<div class="cost-kv"><span>' + T('Est. cost / box', '박스당 예상 원가') + '</span><strong>$' + Number(cs.unit_usd).toFixed(3) + '</strong></div>' +
        '<div class="cost-kv"><span>' + T('Est. batch cost', '배치 예상 원가') + '</span><strong>$' + Number(cs.batch_usd).toFixed(2) + ' <small>(' + cs.qty + T(' pcs', '개') + ')</small></strong></div>' +
        '<div class="cost-kv"><span>' + T('Board grammage', '원지 평량') + '</span><strong>' + w.gsm + ' gsm</strong></div>';
      if (els.costPaperM2 && els.costPaperM2.value === '') els.costPaperM2.placeholder = '$' + cs.paper_usd_m2 + '/m²';
      var rows = (sh.carriers || []).map(function (c) {
        return '<tr><td>' + escHtml(c.short) + '</td><td>' + c.actual_lb + ' lb</td><td>' + (c.dim_lb != null ? c.dim_lb + ' lb' : '—') + '</td><td><b>' + c.billable_lb + ' lb</b></td></tr>';
      }).join('');
      els.costShipReadout.innerHTML =
        '<div class="cost-ship-head"><span class="ctrl-label">' + T('Effective shipping weight (product ' + sh.product_g + ' g + empty box ' + w.empty_g + ' g)', '실효 배송 무게 (제품 ' + sh.product_g + ' g + 빈 박스 ' + w.empty_g + ' g)') + '</span><strong>' + sh.effective_g + ' g · ' + sh.effective_oz + ' oz</strong></div>' +
        (rows ? '<div class="table-scroll"><table class="div-table cost-dim-table"><thead><tr><th>' + T('Carrier', '택배사') + '</th><th>' + T('Actual', '실제') + '</th><th>DIM</th><th>' + T('Billable', '과금') + '</th></tr></thead><tbody>' + rows + '</tbody></table></div>' : '');
      if (els.costSheetLink && doc) els.costSheetLink.href = '/sheet-calculator?blank_w=' + encodeURIComponent(doc.stats.flat_w) + '&blank_h=' + encodeURIComponent(doc.stats.flat_h) + '&qty=' + encodeURIComponent(cs.qty) + (LANG_KO ? '&lang=ko' : '');
    }).catch(function () { /* keep last estimate */ });
  }
  function scheduleCostRefresh() {
    if (!costArmed) return;
    if (INVALID || !doc || invalidGeometry(doc)) { clearCostReadout(); return; }
    clearTimeout(costTimer); costTimer = setTimeout(costRefresh, 180);
  }
  function bindCost() {
    [['costProductG', 'productG'], ['costQty', 'qty'], ['costPrintBox', 'printBox'], ['costSetup', 'setup'],
      ['costDie', 'die'], ['costShipPct', 'shipPct']].forEach(function (pair) {
      var el = els[pair[0]];
      if (!el) return;
      el.addEventListener('input', function () {
        var v = parseFloat(el.value);
        if (!isFinite(v)) return;
        state.cost[pair[1]] = v;
        scheduleCostRefresh();
      });
    });
    [['costPaperM2', 'paperM2'], ['costGsm', 'gsm']].forEach(function (pair) {
      var el = els[pair[0]];
      if (!el) return;
      el.addEventListener('input', function () { state.cost[pair[1]] = el.value; scheduleCostRefresh(); });
    });
  }

  // ------------------------------------------------------------------ one-click design mockup examples

  // 2026-12-26: the four industry cards on / and /ko. Each one is a real design preset rendered by
  // the site's own 3D engine at ?example=<id> — same structure, size, colours and panel graphics.
  var EXAMPLES = {
    coffee_kraft: {
      label: 'E-commerce Mailer · Roast & Co.', structure: 'mailer-box',
      dims: { L: 220, W: 160, H: 70 }, units: 'mm', mode: 'inner', board: 'eflute', bleed: 3, options: {},
      finish: { outer: '#b08152', outerKey: 'kraft', inner: '#f3efe4', innerKey: 'white', gloss: 0, sheen: 'matte', foil: null, texture: 'uncoated_kraft' },
      studio: { backdrop: 'warm', lighting: 'softbox', material: 'uncoated_matte' },
      panels: {
        lid: { outer: { bg: null, text1: 'ROAST & CO.', text2: 'SINGLE ORIGIN ESPRESSO · 250 g', textColor: '#26160c', size: 15, bold: true, align: 'center' } },
        back: { outer: { bg: null, text1: 'Roasted in small batches', text2: 'roastandco.example', textColor: '#3d2a1c', size: 10, bold: false, align: 'center' } }
      }
    },
    bakery_window: {
      label: 'Café & Bakery · Golden Crumb', structure: 'flip-top-box',
      dims: { L: 260, W: 220, H: 70 }, units: 'mm', mode: 'inner', board: 'eflute', bleed: 3,
      options: { window_style: 'rect', window_w: 92, window_h: 56, window_y: -66 },
      finish: { outer: '#f4ead8', outerKey: 'custom', inner: '#ffffff', innerKey: 'white', gloss: 0, sheen: 'matte', foil: null, texture: 'coated_white' },
      studio: { backdrop: 'white', lighting: 'topflatlay', material: 'uncoated_matte' },
      panels: {
        lid: { outer: { bg: null, text1: 'Golden Crumb', text2: 'FRESH FROM THE OVEN · BUTTER CROISSANT', textColor: '#7a4a22', size: 12, bold: true, align: 'center' } },
        front: { outer: { bg: null, text1: 'Golden Crumb', text2: 'BAKERY', textColor: '#7a4a22', size: 8, bold: true, align: 'center' } }
      }
    },
    pastel_skincare: {
      label: 'Cosmetics & Skincare · LUNE', structure: 'tuck-end-carton',
      dims: { L: 70, W: 50, H: 150 }, units: 'mm', mode: 'inner', board: 'fc350', bleed: 3, options: {},
      finish: { outer: '#ead1ca', outerKey: 'custom', inner: '#dcebdf', innerKey: 'custom', gloss: 0.45, sheen: 'satin', foil: null, texture: 'coated_white' },
      studio: { backdrop: 'gradient', lighting: 'softbox', material: 'silk_satin' },
      panels: {
        back: { outer: { bg: '#ead1ca', text1: 'LUNE', text2: 'daily barrier serum · 30 ml', textColor: '#3f5a4c', size: 15, bold: true, align: 'center' } },
        side_l: { outer: { bg: '#dcebdf', text1: 'LUNE', text2: '30 ml', textColor: '#3f5a4c', size: 11, bold: true, align: 'center' } },
        side_r: { outer: { bg: '#dcebdf', text1: 'SERUM', text2: '30 ml', textColor: '#3f5a4c', size: 10, bold: true, align: 'center' } },
        front: { outer: { bg: '#ead1ca', text1: 'SAGE + HYALURONIC', text2: 'gentle formula · daily use', textColor: '#3f5a4c', size: 8, bold: true, align: 'center' } },
        top_closure: { outer: { bg: '#ead1ca', text1: 'LUNE', text2: '', textColor: '#3f5a4c', size: 16, bold: true, align: 'center' } }
      }
    },
    black_gold_candle: {
      label: 'Gift & Candle · Noir Atelier', structure: 'straight-tuck-end',
      dims: { L: 80, W: 60, H: 140 }, units: 'mm', mode: 'inner', board: 'fc350', bleed: 3, options: {},
      finish: { outer: '#16181c', outerKey: 'black', inner: '#121417', innerKey: 'black', gloss: 0.4, sheen: 'spot', foil: null, texture: 'matte_black' },
      studio: { backdrop: 'dark', lighting: 'dramatic', material: 'auto' },
      panels: {
        back: { outer: { bg: null, text1: 'NOIR ATELIER', text2: 'AMBER & OUD · 220 g', textColor: '#e3bd63', size: 13, bold: true, align: 'center' } },
        side_l: { outer: { bg: null, text1: 'Nº 07', text2: 'HAND-POURED', textColor: '#e3bd63', size: 12, bold: true, align: 'center' } },
        front: { outer: { bg: null, text1: 'HAND-POURED SOY WAX', text2: 'NOIR ATELIER · PARIS', textColor: '#e3bd63', size: 8, bold: true, align: 'center' } },
        top_closure: { outer: { bg: null, text1: 'NOIR', text2: 'ATELIER', textColor: '#e3bd63', size: 14, bold: true, align: 'center' } }
      }
    }
  };

  function applyExampleInPlace(ex, fromLoad) {
    state.L = ex.dims.L; state.W = ex.dims.W; state.H = ex.dims.H;
    state.units = 'mm'; state.mode = ex.mode || 'inner';
    state.board = ex.board || state.board; state.t = null;
    state.bleed = ex.bleed != null ? ex.bleed : 3;
    state.options = defaultOptions();
    OPT_KEYS.forEach(function (k) { if (ex.options && ex.options[k] != null) state.options[k] = ex.options[k]; });
    NUM_KEYS.forEach(function (k) { if (ex.options && ex.options[k] != null) state.options[k] = ex.options[k]; });
    var f = ex.finish || {};
    state.finish.outer = f.outer || state.finish.outer; state.finish.outerKey = f.outerKey || 'custom';
    state.finish.inner = f.inner || state.finish.inner; state.finish.innerKey = f.innerKey || 'custom';
    state.finish.gloss = f.gloss != null ? f.gloss : 0;
    state.finish.sheen = f.sheen || 'matte'; state.finish.foil = f.foil || null;
    state.finish.texture = f.texture || 'kraft';
    state.studio = {
      backdrop: (ex.studio && ex.studio.backdrop) || 'warm',
      lighting: (ex.studio && ex.studio.lighting) || 'softbox',
      material: (ex.studio && ex.studio.material) || 'auto'
    };
    state.design.panels = {};
    var panels = ex.panels || {};
    var logoToks = [];
    Object.keys(panels).forEach(function (fid) {
      ['outer', 'inner'].forEach(function (side) {
        var src = panels[fid][side];
        if (!src) return;
        var p = newPanelState();
        p.bg = src.bg || null; p.text1 = src.text1 || ''; p.text2 = src.text2 || '';
        p.textColor = src.textColor || '#1b2a33'; p.size = src.size || 16;
        p.bold = src.bold !== false; p.align = src.align || 'center';
        if (src.bc && (src.bc.type === 'ean13' || src.bc.type === 'qr')) {
          p.bc = { type: src.bc.type, data: String(src.bc.data || '').slice(0, 213), size: +src.bc.size || (src.bc.type === 'qr' ? 25 : 37) };
        }
        if (src.logo && typeof src.logo === 'string' && /^data:image\//.test(src.logo)) {
          p.scale = src.logoScale || 100; p.ox = src.logoX || 0; p.oy = src.logoY || 0; p.rot = src.logoRot || 0;
          p.name = src.logoName || 'graphic';
          logoToks.push(loadLogoIntoPanel(p, src.logo));
        }
        state.design.panels[fid] = state.design.panels[fid] || {};
        state.design.panels[fid][side] = p;
      });
    });
    if (logoToks.length) {
      Promise.all(logoToks).then(function () { refreshDesign(); });
    }
    state.projects.name = ex.label || '';
    if (els.projectName) els.projectName.value = state.projects.name;
    syncControlsFromState();
    applyFinish();
    syncDesignTo3D();
    if (fromLoad && doc) {
      // The server-rendered doc may still be the default size / options (e.g. ?example=id alone),
      // so refetch: the 3D box then matches the preset exactly (dims, board, window, …).
      fetchDoc({ after: function () { switchView('3d'); if (foldView) foldView.resize(); } });
    } else {
      fetchDoc({ after: function () { switchView('3d'); if (foldView) foldView.resize(); } });
      if (window.PD) window.PD.toast(T('Applied mockup example: ' + (ex.label || '') + ' — tweak any panel, colour or studio setting.', '목업 예시를 적용했습니다: ' + (ex.label || '') + ' — 패널·색·스튜디오 설정을 자유롭게 바꿔 보세요.'));
    }
  }

  function applyExample(id) {
    var ex = EXAMPLES[id];
    if (!ex) return;
    if (state.slug !== ex.structure) {
      var p = new URLSearchParams();
      p.set('L', ex.dims.L); p.set('W', ex.dims.W); p.set('H', ex.dims.H);
      p.set('units', ex.units || 'mm'); p.set('mode', ex.mode || 'inner');
      p.set('board', ex.board || 'eflute'); p.set('bleed', ex.bleed != null ? ex.bleed : 3);
      if (ex.options) Object.keys(ex.options).forEach(function (k) { p.set(k, ex.options[k]); });
      p.set('example', id);
      if (state.unit === 'in') p.set('unit', 'in');
      if (LANG_KO) p.set('lang', 'ko');
      window.location.href = '/dieline/' + ex.structure + '?' + p.toString();
      return;
    }
    applyExampleInPlace(ex, false);
  }

  function bindExamples() {
    document.querySelectorAll('.example-chip[data-example]').forEach(function (b) {
      b.addEventListener('click', function () { applyExample(b.dataset.example); });
    });
  }

  // ------------------------------------------------------------------ local projects (localStorage)

  var PROJECT_KEY = 'parceldie.projects.v1';

  function updateProjectsCount() {
    if (els.projectsCount) els.projectsCount.textContent = LANG_KO ? (state.projects.list.length + '개 저장') : (state.projects.list.length + ' saved');
    if (els.openProjectsBtn) els.openProjectsBtn.textContent = T('Saved Projects', '저장한 프로젝트') + ' (' + state.projects.list.length + ')';
  }

  function loadProjectsFromStorage() {
    var arr = [];
    try {
      var raw = localStorage.getItem(PROJECT_KEY);
      var parsed = raw ? JSON.parse(raw) : [];
      if (Array.isArray(parsed)) arr = parsed;
    } catch (e) { arr = []; }
    state.projects.list = arr.filter(function (p) { return p && typeof p === 'object' && p.config && p.config.slug; });
    if (els.projectName && !els.projectName.value) {
      // suggest the last used name for convenience
      els.projectName.value = state.projects.list.length ? '' : '';
    }
    updateProjectsCount();
    renderProjectsList();
  }

  function stripLogosFromConfig(cfg) {
    if (!cfg || !cfg.panels) return;
    Object.keys(cfg.panels).forEach(function (fid) {
      ['outer', 'inner'].forEach(function (side) {
        var o = cfg.panels[fid] && cfg.panels[fid][side];
        if (o && o.logo) { delete o.logo; o.logoStripped = true; }
      });
    });
  }

  function persistProjects() {
    try {
      localStorage.setItem(PROJECT_KEY, JSON.stringify(state.projects.list));
      return { ok: true };
    } catch (e) {
      var stripped = JSON.parse(JSON.stringify(state.projects.list));
      stripped.forEach(function (p) { stripLogosFromConfig(p.config); });
      try {
        localStorage.setItem(PROJECT_KEY, JSON.stringify(stripped));
        state.projects.list = stripped;
        return { ok: true, strippedLogos: true };
      } catch (e2) {
        return { ok: false, error: e2 };
      }
    }
  }

  function captureProjectConfig() {
    var panels = {};
    if (doc) {
      panelsFor(doc).forEach(function (def) {
        var f = state.design.panels[def.faceId];
        if (!f) return;
        var entry = {};
        ['outer', 'inner'].forEach(function (side) {
          var p = f[side];
          if (!p) return;
          var hasContent = p.bg || (p.text1 && p.text1.trim()) || (p.text2 && p.text2.trim()) || p.img || panelBcSpec(p);
          if (!hasContent) return;
          var o = { bg: p.bg || null, text1: (p.text1 || '').slice(0, 40), text2: (p.text2 || '').slice(0, 40),
            textColor: p.textColor || '#1b2a33', size: p.size || 16, bold: p.bold !== false, align: p.align || 'center' };
          if (p.url) {
            o.logo = p.url; o.logoName = p.name || 'logo'; o.logoScale = p.scale || 100;
            o.logoX = p.ox || 0; o.logoY = p.oy || 0; o.logoRot = p.rot || 0;
          }
          if (p.bc && (p.bc.type === 'ean13' || p.bc.type === 'qr')) {
            o.bc = { type: p.bc.type, data: String(p.bc.data || '').slice(0, 213), size: +p.bc.size || (p.bc.type === 'qr' ? 25 : 37) };
          }
          entry[side] = o;
        });
        if (entry.outer || entry.inner) panels[def.faceId] = entry;
      });
    }
    return {
      v: 1, slug: state.slug,
      L: state.L, W: state.W, H: state.H, units: state.units, mode: state.mode,
      board: state.board, t: state.t, bleed: state.bleed,
      options: JSON.parse(JSON.stringify(state.options)),
      finish: JSON.parse(JSON.stringify(state.finish)),
      studio: JSON.parse(JSON.stringify(state.studio)),
      insert: JSON.parse(JSON.stringify(state.insert)),
      designMode: state.design.mode,
      panels: panels,
      print: JSON.parse(JSON.stringify(state.print))
    };
  }

  function loadLogoIntoPanel(p, url) {
    return new Promise(function (resolve) {
      if (!url) return resolve(false);
      try {
        var img = new Image();
        img.onload = function () { p.img = img; p.url = url; p.imgTok = (p.imgTok || 0) + 1; resolve(true); };
        img.onerror = function () { resolve(false); };
        img.src = url;
      } catch (e) { resolve(false); }
    });
  }

  function loadProjectIntoState(cfg) {
    return new Promise(function (resolve) {
      if (!cfg || !cfg.slug) return resolve(false);
      var logoJobs = [];
      state.design.panels = {};
      var panelsSrc = cfg.panels || {};
      Object.keys(panelsSrc).forEach(function (fid) {
        if (!/^[a-z0-9_]{1,32}$/i.test(fid)) return;
        var e = panelsSrc[fid];
        if (!e || typeof e !== 'object') return;
        ['outer', 'inner'].forEach(function (side) {
          var src = e[side];
          if (!src || typeof src !== 'object') return;
          var p = newPanelState();
          if (hexOk(src.bg)) p.bg = src.bg;
          p.text1 = String(src.text1 || '').slice(0, 40);
          p.text2 = String(src.text2 || '').slice(0, 40);
          if (hexOk(src.textColor)) p.textColor = src.textColor;
          if (numOk(src.size)) p.size = Math.max(6, Math.min(36, src.size));
          if (src.bold === false) p.bold = false;
          if (src.align === 'left' || src.align === 'right' || src.align === 'center') p.align = src.align;
          if (src.bc && (src.bc.type === 'ean13' || src.bc.type === 'qr')) {
            p.bc = { type: src.bc.type, data: String(src.bc.data || '').slice(0, 213), size: numOk(src.bc.size) ? src.bc.size : (src.bc.type === 'qr' ? 25 : 37) };
          }
          if (typeof src.logo === 'string' && /^data:image\//.test(src.logo)) {
            p.scale = numOk(src.logoScale) ? src.logoScale : 100;
            p.ox = numOk(src.logoX) ? src.logoX : 0;
            p.oy = numOk(src.logoY) ? src.logoY : 0;
            p.rot = numOk(src.logoRot) ? src.logoRot : 0;
            p.name = src.logoName || 'logo';
            logoJobs.push(loadLogoIntoPanel(p, src.logo));
          }
          state.design.panels[fid] = state.design.panels[fid] || {};
          state.design.panels[fid][side] = p;
        });
      });
      if (numOk(cfg.L) && numOk(cfg.W) && numOk(cfg.H) && cfg.L > 0 && cfg.W > 0 && cfg.H > 0) {
        var legF = cfg.units === 'in' ? MM_PER_IN : (cfg.units === 'cm' ? 10 : 1);   // older projects may store cm/in
        state.L = round4(cfg.L * legF); state.W = round4(cfg.W * legF); state.H = round4(cfg.H * legF);
      }
      state.units = 'mm';
      if (cfg.mode === 'inner' || cfg.mode === 'outer') state.mode = cfg.mode;
      if (numOk(cfg.bleed)) state.bleed = Math.max(0, Math.min(20, cfg.bleed));
      var boards = {};
      (PAGE.boards || []).forEach(function (b) { boards[b.key] = b; });
      if (cfg.board === 'custom') {
        if (numOk(cfg.t) && cfg.t >= 0.1 && cfg.t <= 12) { state.board = 'custom'; state.t = cfg.t; }
      } else if (typeof cfg.board === 'string' && boards[cfg.board]) {
        state.board = cfg.board; state.t = null;
      }
      state.options = defaultOptions();
      if (cfg.options && typeof cfg.options === 'object') {
        OPT_KEYS.forEach(function (k) {
          if (typeof cfg.options[k] === 'string' && optValid(k, cfg.options[k])) state.options[k] = cfg.options[k];
        });
        NUM_KEYS.forEach(function (k) {
          var v = numOpt(cfg.options[k]);
          if (v !== null && Math.abs(v) <= 1000) state.options[k] = v;
        });
      }
      var f = cfg.finish || {};
      if (hexOk(f.outer)) { state.finish.outer = f.outer.toLowerCase(); state.finish.outerKey = keyForColor(state.finish.outer); }
      if (hexOk(f.inner)) { state.finish.inner = f.inner.toLowerCase(); state.finish.innerKey = keyForColor(state.finish.inner); }
      if (f.outerKey) state.finish.outerKey = f.outerKey;
      if (f.innerKey) state.finish.innerKey = f.innerKey;
      state.finish.gloss = numOk(f.gloss) ? f.gloss : 0;
      state.finish.sheen = (typeof f.sheen === 'string' && ['matte', 'satin', 'spot', 'foil_gold', 'foil_silver'].indexOf(f.sheen) >= 0) ? f.sheen : 'matte';
      state.finish.foil = hexOk(f.foil) ? f.foil.toLowerCase() : (state.finish.sheen === 'foil_gold' ? '#e2b857' : (state.finish.sheen === 'foil_silver' ? '#cfd6dd' : null));
      state.finish.texture = typeof f.texture === 'string' && f.texture ? f.texture : 'kraft';
      state.finish.fluteEdge = f.fluteEdge !== false;
      var st = cfg.studio || {};
      state.studio = {
        backdrop: ['warm', 'white', 'gradient', 'dark', 'kraftdesk'].indexOf(st.backdrop) >= 0 ? st.backdrop : 'warm',
        lighting: ['softbox', 'dramatic', 'topflatlay'].indexOf(st.lighting) >= 0 ? st.lighting : 'softbox',
        material: typeof st.material === 'string' ? st.material : 'auto'
      };
      var si = cfg.insert || {};
      state.insert = { mode: 'none', rows: 2, cols: 2, height: 80, t: 0.5, clearance: 1, shape: 'circle', diameter: 40, cw: 50, ch: 40, count: 4, show3d: true };
      if (si && (si.mode === 'cross' || si.mode === 'tray')) {
        state.insert.mode = si.mode;
        ['rows', 'cols', 'height', 't', 'clearance', 'diameter', 'cw', 'ch', 'count'].forEach(function (k) {
          if (numOk(si[k])) state.insert[k] = si[k];
        });
        state.insert.rows = Math.max(1, Math.min(6, Math.round(state.insert.rows)));
        state.insert.cols = Math.max(1, Math.min(6, Math.round(state.insert.cols)));
        state.insert.count = Math.max(1, Math.min(12, Math.round(state.insert.count)));
        if (si.shape === 'circle' || si.shape === 'rect') state.insert.shape = si.shape;
      }
      if (cfg.print && typeof cfg.print === 'object') {
        state.print.mode = cfg.print.mode === 'artwork' ? 'artwork' : 'dieline';
        state.print.sheet = (cfg.print.sheet === 'a4' || cfg.print.sheet === 'letter') ? cfg.print.sheet : 'single';
      }
      state.design.mode = cfg.designMode === 'full' ? 'full' : 'panel';
      Promise.all(logoJobs).then(function () { resolve(true); });
    });
  }

  function applyProject(proj) {
    if (!proj || !proj.config) return;
    var cfg = proj.config;
    if (cfg.slug !== state.slug) {
      try { sessionStorage.setItem('parceldie.pendingLoad', JSON.stringify(cfg)); } catch (e) { /* ignore */ }
      window.location.href = '/dieline/' + cfg.slug + (LANG_KO ? '?lang=ko' : '');
      return;
    }
    loadProjectIntoState(cfg).then(function () {
      state.projects.name = proj.name || '';
      state.projects.currentId = proj.id;
      if (els.projectName) els.projectName.value = state.projects.name;
      syncControlsFromState();
      syncInsertInputs();
      applyFinish();
      setDesignMode(state.design.mode);
      fetchDoc({ after: function () {
        if (els.projectsDialog && els.projectsDialog.open) els.projectsDialog.close();
        if (window.PD) window.PD.toast('Loaded "' + (proj.name || 'project') + '".');
      } });
    });
  }

  function saveDraft() {
    var name = (els.projectName && els.projectName.value || '').trim();
    if (!name) name = ((state.meta && state.meta.name) || state.slug) + ' ' + state.L + '×' + state.W + '×' + state.H;
    var cfg = captureProjectConfig();
    var now = new Date();
    var id = 'p' + now.getTime().toString(36) + Math.random().toString(36).slice(2, 6);
    var idx = -1;
    if (state.projects.currentId) {
      idx = state.projects.list.findIndex(function (p) { return p.id === state.projects.currentId; });
    }
    var entry = {
      id: idx >= 0 ? state.projects.currentId : id, name: name, savedAt: now.toISOString(),
      slug: state.slug, structureName: (state.meta && state.meta.name) || state.slug,
      dims: state.L + '×' + state.W + '×' + state.H + ' ' + state.units, config: cfg
    };
    if (idx >= 0) state.projects.list[idx] = entry; else state.projects.list.unshift(entry);
    var res = persistProjects();
    if (!res.ok) {
      if (window.PD) window.PD.toast('Could not save — browser storage is full. Export a .parceldie.json backup instead.', true);
      return;
    }
    state.projects.currentId = entry.id;
    state.projects.name = name;
    updateProjectsCount();
    renderProjectsList();
    if (window.PD) window.PD.toast('Saved draft "' + name + '" on this device' + (res.strippedLogos ? ' (large logos were left out to fit storage).' : '.'));
  }

  function duplicateProject(id) {
    var src = state.projects.list.filter(function (p) { return p.id === id; })[0];
    if (!src) return;
    var copy = JSON.parse(JSON.stringify(src));
    var now = new Date();
    copy.id = 'p' + now.getTime().toString(36) + Math.random().toString(36).slice(2, 6);
    copy.name = (src.name || 'Project') + ' copy';
    copy.savedAt = now.toISOString();
    state.projects.list.unshift(copy);
    persistProjects();
    updateProjectsCount();
    renderProjectsList();
    if (window.PD) window.PD.toast('Duplicated "' + (src.name || 'project') + '".');
  }

  function deleteProject(id) {
    var before = state.projects.list.length;
    state.projects.list = state.projects.list.filter(function (p) { return p.id !== id; });
    if (state.projects.list.length === before) return;
    if (state.projects.currentId === id) state.projects.currentId = null;
    persistProjects();
    updateProjectsCount();
    renderProjectsList();
    if (window.PD) window.PD.toast('Deleted a saved draft.');
  }

  function fmtProjectTime(iso) {
    try {
      var d = new Date(iso);
      if (isNaN(d.getTime())) return '';
      function pad(n) { return n < 10 ? '0' + n : '' + n; }
      return d.getFullYear() + '-' + pad(d.getMonth() + 1) + '-' + pad(d.getDate()) + ' ' + pad(d.getHours()) + ':' + pad(d.getMinutes());
    } catch (e) { return ''; }
  }

  function renderProjectsList() {
    if (!els.projectsList) return;
    var list = state.projects.list;
    if (!list.length) {
      els.projectsList.innerHTML = LANG_KO
        ? '<div class="project-empty">저장한 초안이 없습니다. 위에 이름을 넣고 <strong>임시 저장</strong>을 누르면 이 브라우저에만 저장됩니다 — 로그인 불필요.</div>'
        : '<div class="project-empty">No saved drafts yet. Set a name above and press <strong>Save Draft</strong> — it stays in this browser, no login needed.</div>';
      return;
    }
    els.projectsList.innerHTML = list.map(function (p) {
      var c = p.config || {};
      var fname = p.name || ((c.slug || 'box') + ' draft');
      var f = c.finish || {};
      var swatch = hexOk(f.outer) ? f.outer : '#ba8c62';
      return '<div class="project-item' + (p.id === state.projects.currentId ? ' is-current' : '') + '" data-project-id="' + escHtml(p.id) + '">' +
        '<span class="project-swatch" style="background:' + swatch + '"></span>' +
        '<div class="project-meta">' +
          '<strong>' + escHtml(fname) + '</strong>' +
          '<small>' + escHtml(p.structureName || c.slug || '') + ' · ' + escHtml(p.dims || (c.L + '×' + c.W + '×' + c.H)) + '</small>' +
          '<small>' + escHtml(fmtProjectTime(p.savedAt)) + (c.insert && c.insert.mode && c.insert.mode !== 'none' ? ' · insert: ' + escHtml(c.insert.mode) : '') + '</small>' +
        '</div>' +
        '<div class="project-item-actions">' +
          '<button type="button" class="mini-btn" data-project-action="load" data-id="' + escHtml(p.id) + '">Load</button>' +
          '<button type="button" class="mini-btn" data-project-action="duplicate" data-id="' + escHtml(p.id) + '">Duplicate</button>' +
          '<button type="button" class="mini-btn" data-project-action="delete" data-id="' + escHtml(p.id) + '">Delete</button>' +
        '</div></div>';
    }).join('');
  }

  function exportProjectsFile() {
    var payload = {
      format: 'parceldie.project', version: 1, app: 'ParcelDie', exportedAt: new Date().toISOString(),
      projects: state.projects.list.map(function (p) {
        return { name: p.name, savedAt: p.savedAt, slug: p.slug, structureName: p.structureName, dims: p.dims, config: p.config };
      })
    };
    if (!payload.projects.length) {
      var nm = (els.projectName && els.projectName.value || '').trim() || (((state.meta && state.meta.name) || state.slug) + ' ' + state.L + '×' + state.W + '×' + state.H);
      payload.projects.push({ name: nm, savedAt: new Date().toISOString(), slug: state.slug,
        structureName: (state.meta && state.meta.name) || state.slug,
        dims: state.L + '×' + state.W + '×' + state.H + ' ' + state.units, config: captureProjectConfig() });
    }
    var blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' });
    var a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = 'parceldie-projects.parceldie.json';
    document.body.appendChild(a);
    a.click();
    setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 800);
    if (window.PD) window.PD.toast('Exported ' + payload.projects.length + ' project(s) as .parceldie.json.');
  }

  function importProjectsText(text) {
    var data = null;
    try { data = JSON.parse(text); } catch (e) { data = null; }
    if (!data || typeof data !== 'object') {
      if (window.PD) window.PD.toast('Import failed — this is not a .parceldie.json file.', true);
      return;
    }
    var items = [];
    if (Array.isArray(data.projects)) items = data.projects;
    else if (data.config && data.config.slug) items = [data];
    else if (data.slug && data.L) items = [{ name: 'Imported project', config: data }];
    var added = 0;
    items.forEach(function (it) {
      if (!it || typeof it !== 'object') return;
      var cfg = it.config && it.config.slug ? it.config : (it.slug ? it : null);
      if (!cfg || !cfg.slug) return;
      var now = new Date();
      state.projects.list.unshift({
        id: 'p' + now.getTime().toString(36) + Math.random().toString(36).slice(2, 6) + (added || ''),
        name: String(it.name || ('Imported ' + (cfg.slug || 'box'))).slice(0, 60),
        savedAt: it.savedAt || now.toISOString(), slug: cfg.slug,
        structureName: it.structureName || cfg.slug, dims: it.dims || (cfg.L + '×' + cfg.W + '×' + cfg.H), config: cfg
      });
      added++;
    });
    if (!added) {
      if (window.PD) window.PD.toast('Import failed — no ParcelDie project found in that file.', true);
      return;
    }
    var res = persistProjects();
    if (!res.ok) { if (window.PD) window.PD.toast('Imported but could not be stored — browser storage is full.', true); return; }
    updateProjectsCount();
    renderProjectsList();
    if (window.PD) window.PD.toast('Imported ' + added + ' project(s) into Saved Projects.' + (res.strippedLogos ? ' (large logos were left out to fit storage.)' : ''));
  }

  function bindProjects() {
    loadProjectsFromStorage();
    if (els.saveDraftBtn) els.saveDraftBtn.addEventListener('click', saveDraft);
    if (els.openProjectsBtn) els.openProjectsBtn.addEventListener('click', function () {
      renderProjectsList();
      if (els.projectsDialog && els.projectsDialog.showModal) {
        if (!els.projectsDialog.open) els.projectsDialog.showModal();
      } else if (els.projectsDialog) {
        els.projectsDialog.setAttribute('open', 'open');
      }
    });
    function closeDlg() { if (els.projectsDialog && els.projectsDialog.open) els.projectsDialog.close(); }
    if (els.projectsClose) els.projectsClose.addEventListener('click', closeDlg);
    if (els.projectsDoneBtn) els.projectsDoneBtn.addEventListener('click', closeDlg);
    if (els.projectsDialog) els.projectsDialog.addEventListener('click', function (e) { if (e.target === els.projectsDialog) closeDlg(); });
    if (els.projectsList) els.projectsList.addEventListener('click', function (e) {
      var b = e.target.closest ? e.target.closest('[data-project-action]') : null;
      if (!b) return;
      var id = b.dataset.id;
      var act = b.dataset.projectAction;
      if (act === 'load') {
        var proj = state.projects.list.filter(function (p) { return p.id === id; })[0];
        if (proj) applyProject(proj);
      } else if (act === 'duplicate') duplicateProject(id);
      else if (act === 'delete') deleteProject(id);
    });
    if (els.exportProjectsBtn) els.exportProjectsBtn.addEventListener('click', exportProjectsFile);
    if (els.importProjectsBtn && els.projectImportInput) {
      els.importProjectsBtn.addEventListener('click', function () { els.projectImportInput.value = ''; els.projectImportInput.click(); });
      els.projectImportInput.addEventListener('change', function () {
        var file = els.projectImportInput.files && els.projectImportInput.files[0];
        if (!file) return;
        var reader = new FileReader();
        reader.onload = function () { importProjectsText(String(reader.result || '')); };
        reader.onerror = function () { if (window.PD) window.PD.toast('Could not read that file.', true); };
        reader.readAsText(file);
      });
    }
  }

  // ------------------------------------------------------------------ visual 3D structure picker
  // Replaces the text-only native <select> with a searchable modal of 3D thumbnails.
  // (#structureSelect stays in the DOM, hidden and synced, for legacy select_option / no-JS flows.)
  function bindStructurePicker() {
    var btn = $('structurePickerBtn'), dlg = $('structurePicker');
    if (!btn || !dlg) return;
    var closeBtn = $('structurePickerClose'), search = $('structurePickerSearch');
    var grid = $('structurePickerGrid'), body = $('structurePickerBody');
    var countEl = $('structurePickerCount'), emptyEl = $('structurePickerEmpty');
    var tabs = Array.prototype.slice.call(dlg.querySelectorAll('.sp-tab'));
    var cards = Array.prototype.slice.call(dlg.querySelectorAll('.sp-card'));
    if (!grid || !cards.length) return;
    var total = cards.length;
    var curCat = 'all', curQ = '';
    // Keep the chosen mm | in unit when jumping to another structure from the picker.
    cards.forEach(function (c) {
      c.addEventListener('click', function (e) {
        if (state.unit !== 'in') return;
        if (e.metaKey || e.ctrlKey || e.shiftKey || e.button === 1) return;
        e.preventDefault();
        window.location.href = structUrl(c.dataset.slug);
      });
    });

    function applyFilter() {
      var tokens = curQ ? curQ.split(/\s+/).filter(Boolean) : [];
      var shown = 0;
      cards.forEach(function (c) {
        var okCat = curCat === 'all' || c.dataset.cat === curCat;
        var hay = (c.dataset.search || c.textContent || '').toLowerCase();
        var okQ = !tokens.length || tokens.every(function (t) { return hay.indexOf(t) >= 0; });
        var vis = okCat && okQ;
        if (vis) c.removeAttribute('hidden'); else c.setAttribute('hidden', '');
        if (vis) shown++;
      });
      if (emptyEl) emptyEl.hidden = shown > 0;
      if (countEl) {
        countEl.textContent = (shown === total && !curQ && curCat === 'all')
          ? T('Showing all ' + total + ' structures', '전체 ' + total + '종 구조 표시 중')
          : T('Showing ' + shown + ' of ' + total + ' structures' + (curQ ? ' for “' + curQ + '”' : ''),
              shown + ' / ' + total + '종 구조 표시 중' + (curQ ? ' · “' + curQ + '” 검색' : ''));
      }
      if (body) body.scrollTop = 0;
    }

    function setCat(cat) {
      curCat = cat || 'all';
      tabs.forEach(function (t) {
        var on = t.dataset.cat === curCat;
        t.classList.toggle('is-active', on);
        t.setAttribute('aria-pressed', on ? 'true' : 'false');
      });
      applyFilter();
    }

    tabs.forEach(function (t) {
      t.addEventListener('click', function () { setCat(t.dataset.cat); });
    });
    if (search) {
      search.addEventListener('input', function () { curQ = (search.value || '').trim().toLowerCase(); applyFilter(); });
      search.addEventListener('search', function () { curQ = (search.value || '').trim().toLowerCase(); applyFilter(); });
    }

    // Escape in a non-empty search box clears the query first; a second Escape closes the dialog.
    dlg.addEventListener('cancel', function (e) {
      if (search && document.activeElement === search && search.value) {
        e.preventDefault();
        search.value = '';
        curQ = '';
        applyFilter();
      }
    });

    var downOnBackdrop = false;
    dlg.addEventListener('pointerdown', function (e) { downOnBackdrop = e.target === dlg; });
    dlg.addEventListener('click', function (e) { if (e.target === dlg && downOnBackdrop) closePicker(); });

    function openPicker() {
      if (dlg.open) return;
      if (search) search.value = '';
      curQ = '';
      setCat('all');
      if (typeof dlg.showModal === 'function') dlg.showModal(); else dlg.setAttribute('open', 'open');
      btn.setAttribute('aria-expanded', 'true');
      document.documentElement.classList.add('sp-open');
      // Bring the current structure into view, then put focus on the best control for the pointer type.
      var active = dlg.querySelector('.sp-card.is-active');
      if (active && active.scrollIntoView) {
        try { active.scrollIntoView({ block: 'center' }); } catch (e) { active.scrollIntoView(); }
      }
      var coarse = false;
      try { coarse = !!(window.matchMedia && window.matchMedia('(pointer: coarse)').matches); } catch (e) { coarse = false; }
      var focusTarget = coarse ? (active || closeBtn) : (search || closeBtn);
      if (focusTarget && focusTarget.focus) {
        try { focusTarget.focus({ preventScroll: true }); } catch (e) { focusTarget.focus(); }
      }
    }

    function closePicker() {
      if (!dlg.open) return;
      if (typeof dlg.close === 'function') dlg.close(); else {
        dlg.removeAttribute('open');
        btn.setAttribute('aria-expanded', 'false');
        document.documentElement.classList.remove('sp-open');
        try { btn.focus({ preventScroll: true }); } catch (e) { btn.focus(); }
      }
    }

    dlg.addEventListener('close', function () {
      btn.setAttribute('aria-expanded', 'false');
      document.documentElement.classList.remove('sp-open');
      try { btn.focus({ preventScroll: true }); } catch (e) { btn.focus(); }
    });

    btn.addEventListener('click', openPicker);
    if (closeBtn) closeBtn.addEventListener('click', closePicker);
    applyFilter();
  }

  function tryPendingLoad() {
    var raw = null;
    try { raw = sessionStorage.getItem('parceldie.pendingLoad'); } catch (e) { raw = null; }
    if (!raw) return false;
    try { sessionStorage.removeItem('parceldie.pendingLoad'); } catch (e) { /* ignore */ }
    try {
      var cfg = JSON.parse(raw);
      if (!cfg || cfg.slug !== state.slug) return false;
      loadProjectIntoState(cfg).then(function () {
        syncControlsFromState(); syncInsertInputs(); applyFinish(); setDesignMode(state.design.mode);
        fetchDoc({ after: function () { if (window.PD) window.PD.toast('Project loaded from your local vault.'); } });
      });
      return true;
    } catch (e) { return false; }
  }

  // ------------------------------------------------------------------ events

  function switchView(v) {
    state.view = v;
    els.view2d.hidden = v !== '2d';
    els.view3d.hidden = v !== '3d';
    if (els.viewYield) els.viewYield.hidden = v !== 'yield';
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
    if (v === 'yield') yieldRefresh();
  }

  // URL of another structure, keeping the Korean mode and the chosen mm | in unit.
  function structUrl(slug) {
    var base = '/dieline/' + slug + (LANG_KO ? '?lang=ko' : '');
    if (state.unit !== 'in') return base;
    return base + (base.indexOf('?') >= 0 ? '&' : '?') + 'unit=in';
  }

  function bind() {
    els.structure.addEventListener('change', function () {
      window.location.href = structUrl(els.structure.value);
    });

    document.querySelectorAll('.seg-btn[data-unit]').forEach(function (b) {
      b.addEventListener('click', function () {
        var nu = b.dataset.unit === 'in' ? 'in' : 'mm';
        if (nu === state.unit) return;
        // Internal values stay in mm — only the display (inputs, stats, labels) switches.
        state.unit = nu;
        saveUnitPref();
        applyUnitMode();
        syncControlsFromState();
        updateThickLabel();
        syncCutoutNotes();
        if (doc) renderStats(doc);
        syncUrl();
      });
    });
    document.querySelectorAll('.seg-btn[data-mode]').forEach(function (b) {
      b.addEventListener('click', function () {
        var next = b.dataset.mode === 'outer' ? 'outer' : 'inner';
        if (next === state.mode) return;
        // Keep the SAME physical box when switching Inside ↔ Outside: take the doc's own inside / outer
        // pair (server production_spec inner_to_outer / outer_to_inner — gable H includes roof + handle).
        if (doc && doc.dims && doc.dims.inner && doc.dims.outer) {
          var src = next === 'outer' ? doc.dims.outer : doc.dims.inner;
          if (src && isFinite(src.L) && isFinite(src.W) && isFinite(src.H)) {
            state.L = Number(src.L); state.W = Number(src.W); state.H = Number(src.H);
            els.L.value = dispVal(state.L); els.W.value = dispVal(state.W); els.H.value = dispVal(state.H);
          }
        }
        state.mode = next;
        document.querySelectorAll('.seg-btn[data-mode]').forEach(function (x) { x.classList.toggle('is-active', x.dataset.mode === state.mode); });
        fetchDoc();
      });
    });
    ['L', 'W', 'H'].forEach(function (k) {
      els[k].addEventListener('input', function () {
        var raw = String(els[k].value == null ? '' : els[k].value).trim();
        if (raw === '') {
          // Phase 2 T14: an empty dimension is an immediate error — never leave the old summary.
          var msgE = T(k + ' is required — enter a value between ' + DIM_MIN_MM + ' and ' + DIM_MAX_MM + ' mm.',
                       k + ' 값이 비어 있습니다 — ' + DIM_MIN_MM + '–' + DIM_MAX_MM + ' mm 사이의 값을 입력하세요.');
          showError(msgE);
          invalidateSummary(msgE);
          return;
        }
        var v = parseFloat(raw);
        if (!isFinite(v)) return;
        state[k] = displayToMm(v);
        // Immediate validation (no debounce): 0 / negative / out-of-range errors clear the summary now.
        var bad = validateInputsClient();
        if (bad) { showError(bad); invalidateSummary(bad); return; }
        hideError();
        scheduleFetch();
      });
    });
    els.board.addEventListener('change', function () {
      if (els.board.value === 'custom') {
        state.board = 'custom';
        els.customTWrap.hidden = false;
        if (state.t == null) state.t = 1.5;
        els.customT.value = dispVal(state.t);
      } else {
        state.board = els.board.value;
        els.customTWrap.hidden = true;
      }
      updateThickLabel();
      fetchDoc();
    });
    els.customT.addEventListener('input', function () {
      var raw = parseFloat(els.customT.value);
      if (els.customT.value === '' || !isFinite(raw)) return;   // still typing
      var v = isInch() ? raw * MM_PER_IN : raw;
      if (v < CUSTOM_T_MIN || v > CUSTOM_T_MAX) {
        // Phase 2 T12: out-of-range thickness is an explicit error with the allowed range —
        // never silently clamped or swapped back to another thickness.
        showError(T('Custom board thickness must be between 0.3 and 8.0 mm (you entered ' + fmtDisplay(v, 1) + ').',
                    '직접 입력 원지 두께는 0.3–8.0 mm 범위여야 합니다 (입력값: ' + fmtDisplay(v, 1) + ').'));
        setExportsEnabled(false);
        return;
      }
      state.t = v;
      updateThickLabel();
      scheduleFetch();
    });
    els.customT.addEventListener('change', function () {
      var raw = parseFloat(els.customT.value);
      if (els.customT.value === '' || !isFinite(raw)) return;
      var v = isInch() ? raw * MM_PER_IN : raw;
      if (v < CUSTOM_T_MIN || v > CUSTOM_T_MAX) {
        showError(T('Custom board thickness must be between 0.3 and 8.0 mm (you entered ' + fmtDisplay(v, 1) + ').',
                    '직접 입력 원지 두께는 0.3–8.0 mm 범위여야 합니다 (입력값: ' + fmtDisplay(v, 1) + ').'));
        setExportsEnabled(false);
        return;
      }
      state.t = v;
      updateThickLabel();
      fetchDoc();
    });
    els.bleed.addEventListener('input', function () {
      state.bleed = parseFloat(els.bleed.value);
      var bad = validateInputsClient();
      if (bad) { showError(bad); invalidateSummary(bad); return; }
      hideError();
      updateThickLabel();
      scheduleFetch();
    });
    document.querySelectorAll('#presetChips .chip-btn').forEach(function (b) {
      b.addEventListener('click', function () {
        var p = b.dataset.preset.split(',').map(Number);
        // Presets are exact millimetre sizes — keep them exact internally, display in the current unit.
        state.L = p[0]; state.W = p[1]; state.H = p[2];
        els.L.value = dispVal(state.L); els.W.value = dispVal(state.W); els.H.value = dispVal(state.H);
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
    var tfBtn = document.getElementById('btnTestFold');
    if (tfBtn) tfBtn.addEventListener('click', downloadTestFold);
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
    var exampleId = null;
    try { exampleId = new URLSearchParams(window.location.search).get('example'); } catch (e) { exampleId = null; }
    // reflect state in the controls
    applyUnitMode();
    syncControlsFromState();
    setupOptionsUI();
    bindOptions();
    bindPanelEditor();
    bindArtwork();
    bindCamera();
    bindPrintOptions();
    bindShare();
    bindInsert();
    bindStudio();
    bindYield();
    bindCost();
    bindProjects();
    bindStructurePicker();
    bindExamples();
    armCostObserver();
    syncInsertInputs();
    updateArtwork();
    bind();
    // Sync the finish / design controls with the initial state
    applyFinish();
    setDesignMode(state.design.mode);
    function afterFirstPaint() {
      if (exampleId && EXAMPLES[exampleId] && EXAMPLES[exampleId].structure === state.slug && !shared) {
        applyExampleInPlace(EXAMPLES[exampleId], true);
        return;
      }
      if (!shared) tryPendingLoad();
    }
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
    if (BETA) setExportsEnabled(false);
    if (PAGE.preError) {
      // Phase 2 / T28: the server rejected these URL values (e.g. bleed=100, L=10000) — show the
      // explicit error and an invalidated summary; never fall back to a stale box.
      showError(PAGE.preError);
      invalidateSummary(PAGE.preError);
      return;
    }
    if (PAGE.doc && PAGE.doc.sheet && PAGE.doc.layers) {
      doc = PAGE.doc;
      INVALID = false;
      var pbInit = productionBlocked(doc);
      setFreeExportsEnabled(true);
      setExportsEnabled(!pbInit);
      setBuyEnabled(!pbInit);
      applyProductionBlockUI(doc);
      renderAll();
      afterFirstPaint();
    } else {
      fetchDoc(afterFirstPaint);
    }
  }

  // 2026-12-26 P0: after any checkout ends (closed / failed / timeout) main.js releases its
  // busy lock and fires this — re-apply the generator's OWN rules (invalid input, Beta, production
  // block) so the paid export + Buy buttons are enabled only when they legitimately should be.
  document.addEventListener('pd:checkout-end', function () {
    if (INVALID || !doc) return;
    var blockedNow = productionBlocked(doc);
    setExportsEnabled(!BETA && !blockedNow);
    setFreeExportsEnabled(true);
    setBuyEnabled(!blockedNow);
  });

  if (window.PD) window.PD.onPassChange(function () { /* badge updated in main.js */ });
  init();
})();
