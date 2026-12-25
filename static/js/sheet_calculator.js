/* ParcelDie /sheet-calculator page: live press-sheet nesting yield + SVG diagram. */
(function () {
  'use strict';
  var dataEl = document.getElementById('sheetPageData');
  if (!dataEl || !window.PDNest) return;
  var PAGE = JSON.parse(dataEl.textContent);
  var KO = !!(PAGE && PAGE.langKo) || (window.PD && window.PD.lang === 'ko') || (document.documentElement.lang || '').toLowerCase() === 'ko';
  function T(en, ko) { return KO ? ko : en; }
  function withLang(q) { if (!KO) return q; return q + (q.indexOf('lang=') >= 0 ? '' : '&lang=ko'); }
  var $ = function (id) { return document.getElementById(id); };
  var els = {
    structure: $('scStructure'), blankW: $('scBlankW'), blankH: $('scBlankH'),
    sheet: $('scSheet'), customRow: $('scCustomRow'), sheetW: $('scSheetW'), sheetH: $('scSheetH'),
    margin: $('scMargin'), gripper: $('scGripper'), gap: $('scGap'),
    qty: $('scQty'), makeready: $('scMakeready'),
    stats: $('scStats'), svg: $('scSvg'), note: $('scNote'), msg: $('scMessage'),
    useGen: $('scUseInGenerator')
  };
  var seq = 0, timer = null, last = null;

  function collect() {
    return {
      blank_w: els.blankW.value, blank_h: els.blankH.value,
      sheet: els.sheet.value,
      sheet_w: els.sheetW.value, sheet_h: els.sheetH.value,
      margin: els.margin.value, gripper: els.gripper.value, gap: els.gap.value,
      qty: els.qty.value, makeready: els.makeready.value
    };
  }
  function syncCustom() {
    var custom = els.sheet.value === 'custom';
    els.customRow.hidden = !custom;
  }
  function syncUrl(q) {
    try {
      var p = new URLSearchParams();
      Object.keys(q).forEach(function (k) {
        if (q[k] !== '' && q[k] != null) p.set(k, q[k]);
      });
      if (KO) p.set('lang', 'ko');
      window.history.replaceState(null, '', '/sheet-calculator?' + p.toString());
    } catch (e) { /* ignore */ }
  }
  function refresh() {
    var q = collect();
    var my = ++seq;
    syncUrl(q);
    if (els.msg) els.msg.textContent = '';
    window.PDNest.calculate(q).then(function (res) {
      if (my !== seq) return;
      if (!res || !res.ok) {
        last = null;
        els.stats.innerHTML = '';
        window.PDNest.render(els.svg, res);
        if (els.msg) els.msg.textContent = T((res && res.message) || 'Check the inputs.', '입력값을 확인해 주세요.');
        return;
      }
      last = res;
      els.stats.innerHTML = window.PDNest.statsHtml(res);
      window.PDNest.render(els.svg, res);
      if (els.note) els.note.textContent = KO
        ? (res.feasible
          ? ('원지 1장에 ' + res.ups + '개 · ' + res.qty + '개 주문에 원지 ' + res.sheets + '장 (준비 손실 ' + res.makeready_pct + '% 포함)')
          : '이 전개도는 선택한 원지의 사용 가능 영역에 회전해도 들어가지 않습니다 — 더 큰 원지를 고르거나 여백을 줄여 보세요.')
        : (res.message + ' · blank bounding box ' + res.blank.w + ' × ' + res.blank.h + ' mm · ' +
        '0°: ' + res.orientations['0'].ups + ' ups · 90°: ' + res.orientations['90'].ups + ' ups · mixed: ' + res.orientations.mixed.ups + ' ups');
      if (els.useGen) {
        var href = withLang('/dieline/' + (PAGE.pre && PAGE.pre.structure ? PAGE.pre.structure : 'mailer-box') +
          '?blank_w=' + encodeURIComponent(res.blank.w) + '&blank_h=' + encodeURIComponent(res.blank.h));
        els.useGen.href = href;
      }
    }).catch(function () {
      if (my !== seq) return;
      if (els.msg) els.msg.textContent = T('Network error — could not calculate nesting.', '네트워크 오류 — 수율을 계산하지 못했습니다.');
    });
  }
  function schedule() { clearTimeout(timer); timer = setTimeout(refresh, 160); }

  function bind() {
    if (els.sheet) els.sheet.addEventListener('change', function () {
      syncCustom();
      var opt = els.sheet.options[els.sheet.selectedIndex];
      if (opt && opt.dataset.w && opt.dataset.h) { els.sheetW.value = opt.dataset.w; els.sheetH.value = opt.dataset.h; }
      schedule();
    });
    [els.blankW, els.blankH, els.sheetW, els.sheetH, els.margin, els.gripper, els.gap, els.qty, els.makeready].forEach(function (el) {
      if (el) el.addEventListener('input', schedule);
    });
    if (els.structure) els.structure.addEventListener('change', function () {
      var slug = els.structure.value;
      if (!slug) return;
      var opt = els.structure.options[els.structure.selectedIndex];
      var ds = (opt && opt.dataset) || {};
      // derive the exact blank bounding box from the generator API for the structure's default size
      var url = '/api/dieline/' + slug + '?units=mm&mode=inner';
      if (ds.l) url += '&L=' + encodeURIComponent(ds.l) + '&W=' + encodeURIComponent(ds.w) + '&H=' + encodeURIComponent(ds.h);
      if (ds.board) url += '&board=' + encodeURIComponent(ds.board);
      fetch(url, { credentials: 'same-origin' })
        .then(function (r) { return r.json(); })
        .then(function (doc) {
          if (doc && doc.ok) {
            els.blankW.value = Math.round(doc.stats.flat_w * 10) / 10;
            els.blankH.value = Math.round(doc.stats.flat_h * 10) / 10;
            refresh();
          } else { refresh(); }
        }).catch(function () { refresh(); });
    });
    [els.blankW, els.blankH].forEach(function (el) {
      if (el) el.addEventListener('change', function () { if (els.structure) els.structure.value = ''; });
    });
  }

  bind();
  syncCustom();
  refresh();
})();
