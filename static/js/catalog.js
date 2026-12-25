/* Catalog: category filter tabs + instant search for the unique box structures, the 100-template view and the home structure grid. */
(function () {
  'use strict';
  var tabs = Array.prototype.slice.call(document.querySelectorAll('.cat-tab'));
  var cards = Array.prototype.slice.call(document.querySelectorAll('#structGrid .struct-card'));
  var empty = document.getElementById('catalogEmpty');
  var search = document.getElementById('catalogSearch');
  var countEl = document.getElementById('catalogCount');
  var catalogEl = document.getElementById('catalog');
  var KO = !!(catalogEl && catalogEl.dataset.lang === 'ko') || (document.documentElement.lang || '').toLowerCase() === 'ko';
  var noun = (catalogEl && catalogEl.dataset.view === 'templates') ? (KO ? '템플릿' : 'templates') : (KO ? '구조' : 'structures');
  var total = cards.length;
  var curCat = 'all';
  var curQ = search ? (search.value || '').trim().toLowerCase() : '';

  function apply(cat, push) {
    curCat = cat || 'all';
    tabs.forEach(function (t) {
      var on = t.dataset.cat === curCat;
      t.classList.toggle('is-active', on);
      t.setAttribute('aria-selected', on ? 'true' : 'false');
    });
    var shown = 0;
    cards.forEach(function (c) {
      var okCat = curCat === 'all' || c.dataset.cat === curCat;
      var hay = (c.dataset.search || c.textContent || '').toLowerCase();
      var okQ = !curQ || hay.indexOf(curQ) >= 0;
      var vis = okCat && okQ;
      c.classList.toggle('is-hidden', !vis);
      if (vis) shown++;
    });
    if (empty) empty.hidden = shown > 0;
    if (countEl && countEl.dataset.dynamic !== '0') {
      var base = countEl.dataset.base || '';
      if (!base) { base = countEl.innerHTML; countEl.dataset.base = base; }
      countEl.innerHTML = (curCat === 'all' && !curQ)
        ? base
        : KO
          ? '<strong>' + shown + '</strong> / ' + total + ' ' + noun + ' 표시 중' + (curQ ? ' — “' + escapeHtml(curQ) + '”' : '')
          : '<strong>' + shown + '</strong> of ' + total + ' ' + noun + ' shown' + (curQ ? ' for “' + escapeHtml(curQ) + '”' : '');
    }
    if (push) {
      try {
        var u = new URL(window.location.href);
        if (curCat === 'all') u.searchParams.delete('category'); else u.searchParams.set('category', curCat);
        if (curQ) u.searchParams.set('q', curQ); else u.searchParams.delete('q');
        window.history.replaceState(null, '', u.pathname + (u.search || '') + u.hash);
      } catch (e) { /* ignore */ }
    }
  }

  function escapeHtml(s) {
    return String(s).replace(/[&<>"']/g, function (ch) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch];
    });
  }

  if (tabs.length) {
    tabs.forEach(function (t) {
      t.addEventListener('click', function () { apply(t.dataset.cat, true); });
    });
    var active = tabs.filter(function (t) { return t.classList.contains('is-active'); })[0];
    apply(active ? active.dataset.cat : 'all', false);
  }
  if (search) {
    search.addEventListener('input', function () {
      curQ = (search.value || '').trim().toLowerCase();
      apply(curCat, true);
    });
    search.addEventListener('search', function () {
      curQ = (search.value || '').trim().toLowerCase();
      apply(curCat, true);
    });
  }

  // Gallery view toggle: 2D + 3D (default) <-> 3D Grid (big clean 3D-only cards).
  // URL ?layout=3d|both is authoritative for shared links; otherwise the last choice is remembered.
  var layoutBtns = Array.prototype.slice.call(document.querySelectorAll('.layout-btn'));
  var LAYOUT_KEY = 'parceldie.catalogLayout';

  function setLayout(layout, push) {
    if (!catalogEl) return;
    var next = layout === '3d' ? '3d' : 'both';
    catalogEl.dataset.layout = next;
    layoutBtns.forEach(function (b) {
      var on = b.dataset.layout === next;
      b.classList.toggle('is-active', on);
      b.setAttribute('aria-pressed', on ? 'true' : 'false');
    });
    cards.forEach(function (c) {
      var thumb = c.querySelector('.struct-thumb');
      if (thumb) thumb.classList.toggle('is-split', next === 'both');
      var img = c.querySelector('img.thumb-img');
      if (!img) return;
      var want = next === '3d' ? img.getAttribute('data-src-3d') : img.getAttribute('data-src-both');
      if (want && img.getAttribute('src') !== want) img.setAttribute('src', want);
      var alt = next === '3d' ? img.getAttribute('data-alt-3d') : img.getAttribute('data-alt-both');
      if (alt) img.setAttribute('alt', alt);
    });
    if (push) {
      try { window.localStorage.setItem(LAYOUT_KEY, next); } catch (e) { /* ignore */ }
      try {
        var u = new URL(window.location.href);
        u.searchParams.set('layout', next);
        window.history.replaceState(null, '', u.pathname + (u.search || '') + u.hash);
      } catch (e) { /* ignore */ }
    }
  }

  if (layoutBtns.length && catalogEl) {
    layoutBtns.forEach(function (b) {
      b.addEventListener('click', function () { setLayout(b.dataset.layout, true); });
    });
    var urlHasLayout = false;
    try { urlHasLayout = new URL(window.location.href).searchParams.has('layout'); } catch (e) { /* ignore */ }
    if (!urlHasLayout) {
      var storedLayout = null;
      try { storedLayout = window.localStorage.getItem(LAYOUT_KEY); } catch (e) { /* ignore */ }
      if (storedLayout === '3d' || storedLayout === 'both') setLayout(storedLayout, false);
    }
  }

  // Pricing page buttons (also bound in main.js for pages that do not load catalog.js)
  document.querySelectorAll('.js-buy').forEach(function (b) {
    if (b.dataset.bound) return;
    b.dataset.bound = '1';
    b.addEventListener('click', function () {
      if (window.PD && window.PD.openDialog) window.PD.openDialog(b.dataset.tier);
    });
  });
})();
