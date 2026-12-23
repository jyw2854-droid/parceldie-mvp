/* Category filter tabs for the dieline catalog + pricing page buy buttons. */
(function () {
  'use strict';
  var tabs = Array.prototype.slice.call(document.querySelectorAll('.cat-tab'));
  var cards = Array.prototype.slice.call(document.querySelectorAll('#structGrid .struct-card'));
  var empty = document.getElementById('catalogEmpty');

  function apply(cat, push) {
    tabs.forEach(function (t) {
      var on = t.dataset.cat === cat;
      t.classList.toggle('is-active', on);
      t.setAttribute('aria-selected', on ? 'true' : 'false');
    });
    var shown = 0;
    cards.forEach(function (c) {
      var vis = cat === 'all' || c.dataset.cat === cat;
      c.classList.toggle('is-hidden', !vis);
      if (vis) shown++;
    });
    if (empty) empty.hidden = shown > 0;
    if (push) {
      try {
        var u = new URL(window.location.href);
        if (cat === 'all') u.searchParams.delete('category'); else u.searchParams.set('category', cat);
        window.history.replaceState(null, '', u.pathname + (u.search || '') + u.hash);
      } catch (e) { /* ignore */ }
    }
  }

  if (tabs.length) {
    tabs.forEach(function (t) {
      t.addEventListener('click', function () { apply(t.dataset.cat, true); });
    });
    var active = tabs.filter(function (t) { return t.classList.contains('is-active'); })[0];
    if (active) apply(active.dataset.cat, false);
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
