/* ParcelDie shared UI: pass badge, toast, one-time checkout dialog (Paddle / Stripe / explicit sandbox). */
(function () {
  'use strict';
  var PD = window.PD = window.PD || {};
  PD.listeners = [];
  PD.pass = null;
  PD.payment = PD.payment || { provider: null, demo: true, mode_label: 'Demo / Sandbox Checkout' };

  PD.onPassChange = function (fn) { PD.listeners.push(fn); };
  PD.emitPass = function (p) {
    PD.listeners.forEach(function (f) { try { f(p); } catch (e) { /* ignore */ } });
  };

  var toastTimer = null;
  PD.toast = function (msg, isErr) {
    var el = document.getElementById('toast');
    if (!el) return;
    el.textContent = msg;
    el.classList.toggle('is-error', !!isErr);
    el.classList.add('is-on');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { el.classList.remove('is-on'); }, 3600);
  };

  PD.formatPass = function (p) {
    if (!p || !p.active) {
      if (p && p.status === 'used') return 'Pass used · 0 credits';
      if (p && p.status === 'expired') return 'Pass expired';
      return 'Free preview';
    }
    if (p.unlimited) {
      var d = p.expires_at ? String(p.expires_at).slice(0, 10) : '';
      return 'Unlimited pass' + (d ? ' · to ' + d : '');
    }
    var c = p.credits_remaining || 0;
    return c + ' credit' + (c === 1 ? '' : 's') + ' left';
  };

  PD.updateBadge = function (p) {
    var b = document.getElementById('passBadge');
    if (b) {
      b.textContent = PD.formatPass(p);
      b.classList.toggle('is-active', !!(p && p.active));
    }
    var ep = document.getElementById('exportPass');
    if (ep) {
      if (p && p.active) {
        ep.textContent = 'Pass active' + (p.unlimited ? ' · unlimited' : ' · ' + (p.credits_remaining || 0) + ' credit' + ((p.credits_remaining || 0) === 1 ? '' : 's') + ' left');
      } else if (p && p.status === 'used') {
        ep.textContent = 'Pass used up · 0 credits';
      } else if (p && p.status === 'expired') {
        ep.textContent = 'Pass expired';
      } else {
        ep.textContent = 'Free preview · no pass yet';
      }
    }
    document.querySelectorAll('[data-export]').forEach(function (btn) {
      var small = btn.querySelector('small');
      if (small) small.textContent = (p && p.active) ? 'use pass / credit' : '$5 pass';
    });
  };

  PD.refreshPass = function () {
    return fetch('/api/pass', { credentials: 'same-origin' })
      .then(function (r) { return r.json(); })
      .then(function (d) {
        PD.pass = d.pass;
        if (d.payment) PD.payment = d.payment;
        PD.updateBadge(d.pass);
        PD.emitPass(d.pass);
        return d;
      })
      .catch(function () { return null; });
  };

  // ---------------------------------------------------------------- first-party metrics
  // Allow-listed engagement counters only (see POST /api/metrics/event). No cookies, no IDs.
  PD.track = function (event) {
    try {
      var payload = JSON.stringify({ event: event });
      if (navigator.sendBeacon) {
        navigator.sendBeacon('/api/metrics/event', new Blob([payload], { type: 'application/json' }));
        return;
      }
      if (window.fetch) {
        fetch('/api/metrics/event', { method: 'POST', credentials: 'same-origin',
          headers: { 'Content-Type': 'application/json' }, body: payload, keepalive: true }).catch(function () {});
      }
    } catch (e) { /* analytics must never break the UI */ }
  };

  // ---------------------------------------------------------------- Paddle.js (live overlay)
  function ensurePaddle() {
    var P = window.Paddle;
    if (!P || !P.Checkout || !PD.payment || !PD.payment.paddle_client_token) return null;
    if (PD._paddleReady) return P;
    try {
      if (P.Environment && String(PD.payment.paddle_environment || '').toLowerCase() === 'sandbox') {
        P.Environment.set('sandbox');
      }
      P.Initialize({
        token: PD.payment.paddle_client_token,
        checkout: { settings: { displayMode: 'overlay', theme: 'light' } }
      });
      PD._paddleReady = true;
      return P;
    } catch (e) { return null; }
  }

  function claimPass(orderId, claimCode) {
    if (!orderId || !claimCode) return Promise.resolve({ ok: false });
    return fetch('/api/checkout/claim', {
      method: 'POST', credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ order_id: orderId, claim_code: claimCode })
    }).then(function (r) { return r.json().then(function (j) { return { status: r.status, body: j }; }); });
  }

  // Poll until the payment webhook marks the order paid (or the attempts run out).
  function pollClaim(orderId, claimCode) {
    var attempts = 0;
    var maxAttempts = 20;
    function tick() {
      attempts += 1;
      claimPass(orderId, claimCode).then(function (res) {
        var j = res.body || {};
        if (res.status === 200 && j.ready && j.pass_token) {
          setMsg('Payment received — pass activated.');
          PD.toast('Payment received — your pass is active.');
          PD.refreshPass().then(function () {
            PD.closeDialog();
            if (PD._after) { var f = PD._after; PD._after = null; try { f(); } catch (e) { /* ignore */ } }
          });
          return;
        }
        if (res.status >= 400 && res.status !== 404) {
          setMsg(j.message || 'Could not activate your pass yet.');
          return;
        }
        if (attempts < maxAttempts) {
          setTimeout(tick, 2500);
        } else {
          setMsg('Payment is still being confirmed. Open /thanks?order=' + encodeURIComponent(orderId) + ' in a moment if your pass is not active yet.');
        }
      }).catch(function () {
        if (attempts < maxAttempts) setTimeout(tick, 2500);
      });
    }
    setTimeout(tick, 1500);
  }

  // ---------------------------------------------------------------- dialog

  function dialogEl() { return document.getElementById('payDialog'); }

  PD.closeDialog = function () {
    var d = dialogEl();
    if (d && d.open) d.close();
  };

  PD.openDialog = function (tier, opts) {
    var d = dialogEl();
    if (!d) return;
    PD._after = (opts && opts.onSuccess) || null;
    var panel = document.getElementById('sandboxPanel');
    var msg = document.getElementById('payMessage');
    if (panel) panel.hidden = true;
    if (msg) msg.textContent = '';
    if (!d.open) {
      if (typeof d.showModal === 'function') d.showModal(); else d.setAttribute('open', 'open');
      if (PD.track) PD.track('paywall_open');
    }
    if (tier) PD.buy(tier);
  };

  function setMsg(t) {
    var msg = document.getElementById('payMessage');
    if (msg) msg.textContent = t || '';
  }

  PD.buy = function (tier) {
    setMsg('');
    var panel = document.getElementById('sandboxPanel');
    if (panel) panel.hidden = true;
    setMsg('Starting checkout…');
    fetch('/api/checkout', {
      method: 'POST', credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ tier: tier, sandbox: true })
    }).then(function (r) { return r.json().then(function (j) { return { status: r.status, body: j }; }); })
      .then(function (res) {
        var j = res.body || {};
        if (!res.status || res.status >= 400 || !j.ok) {
          setMsg(j.message || 'Checkout is not available right now.');
          return;
        }
        if (j.mode === 'sandbox') {
          PD._sandboxOrder = j.order_id;
          var detail = document.getElementById('sandboxDetail');
          if (detail) detail.textContent = j.order_id + ' · ' + tier + ' · $' + (j.amount_cents / 100).toFixed(2) + ' USD · status pending';
          setMsg('');
          if (panel) panel.hidden = false;
          PD._sandboxTier = tier;
          return;
        }
        if (j.mode === 'live' && j.checkout_url) {
          if (j.claim_code) {
            PD._claimOrder = j.order_id;
            PD._claimCode = j.claim_code;
            try { sessionStorage.setItem('pd_claim_' + j.order_id, j.claim_code); } catch (e) { /* ignore */ }
          }
          if (String(j.checkout_url).indexOf('paddle-overlay:') === 0) {
            var txn = String(j.checkout_url).split(':')[1];
            var P = ensurePaddle();
            if (P && P.Checkout && P.Checkout.open) {
              try {
                P.Checkout.open({ transactionId: txn });
                setMsg('Complete the payment in the Paddle window — your pass activates automatically.');
                pollClaim(j.order_id, j.claim_code);
                return;
              } catch (e) { /* fall through */ }
            }
            setMsg('Paddle checkout created (transaction ' + txn + '). Paddle.js overlay is not loaded on this deployment — open Paddle with this transaction id.');
            return;
          }
          window.location.href = j.checkout_url;
          return;
        }
        setMsg('Unexpected checkout response.');
      })
      .catch(function () { setMsg('Network error — please try again.'); });
  };

  function completeSandbox() {
    var order = PD._sandboxOrder;
    if (!order) return;
    var btn = document.getElementById('sandboxConfirm');
    if (btn) btn.disabled = true;
    fetch('/api/checkout/sandbox-complete', {
      method: 'POST', credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ order_id: order })
    }).then(function (r) { return r.json().then(function (j) { return { status: r.status, body: j }; }); })
      .then(function (res) {
        if (btn) btn.disabled = false;
        var j = res.body || {};
        if (res.status >= 400 || !j.ok) { setMsg(j.message || 'Sandbox checkout failed.'); return; }
        PD.toast('Sandbox pass active — no real charge was made (demo mode).');
        PD.closeDialog();
        PD.refreshPass().then(function () {
          if (PD._after) { var f = PD._after; PD._after = null; try { f(); } catch (e) { /* ignore */ } }
        });
      })
      .catch(function () { if (btn) btn.disabled = false; setMsg('Network error — please try again.'); });
  }

  document.addEventListener('DOMContentLoaded', function () {
    var d = dialogEl();
    if (d) {
      d.querySelectorAll('[data-close-dialog]').forEach(function (b) { b.addEventListener('click', PD.closeDialog); });
      d.addEventListener('click', function (e) { if (e.target === d) PD.closeDialog(); });
      d.querySelectorAll('.pay-tier').forEach(function (b) { b.addEventListener('click', function () { PD.buy(b.dataset.tier); }); });
    }
    var sb = document.getElementById('sandboxConfirm');
    if (sb) sb.addEventListener('click', completeSandbox);
    document.querySelectorAll('.js-buy').forEach(function (b) {
      if (b.dataset.bound) return;   // catalog.js may already have bound this button
      b.dataset.bound = '1';
      b.addEventListener('click', function () { PD.openDialog(b.dataset.tier); });
    });
    // Live Paddle: initialise Paddle.js on every page so checkout payment links
    // (…?_ptxn=txn_…) — including the /thanks redirect right after /api/checkout —
    // auto-open the Paddle overlay for that transaction.
    try { ensurePaddle(); } catch (e) { /* ignore */ }
    if (window.fetch) PD.refreshPass();
  });
})();
