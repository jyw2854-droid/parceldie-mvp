/* ParcelDie shared UI: pass badge, toast, one-time checkout dialog (Paddle / Stripe / explicit sandbox). */
(function () {
  'use strict';
  var PD = window.PD = window.PD || {};
  PD.listeners = [];
  PD.pass = null;
  PD.payment = PD.payment || { provider: null, demo: true, mode_label: 'Demo / Sandbox Checkout' };

  function isKo() { return !!(PD.payment && PD.payment.lang_ko); }
  function M(en, ko) { return isKo() ? ko : en; }
  // One price per locale (2026-12-26 #13070): KR views show the actual KR amount $4 (VAT included) only;
  // EN shows $5 — no $7 regular price, no won conversion, no second price.
  PD.priceSmall = function () { return isKo() ? '$4 (VAT 포함)' : '$5 pass'; };

  PD.onPassChange = function (fn) { PD.listeners.push(fn); };
  PD.emitPass = function (p) {
    PD.listeners.forEach(function (f) { try { f(p); } catch (e) { /* ignore */ } });
  };

  // 2026-12-27 P1 #4: every toast auto-dismisses (4.5 s) and clears its text after the fade so
  // repeated close / reopen never stacks timers or leaves an old "Checkout closed" message behind.
  var TOAST_MS = 4500;
  var toastTimer = null, toastClearTimer = null;
  PD.hideToast = function () {
    var el = document.getElementById('toast');
    clearTimeout(toastTimer); toastTimer = null;
    clearTimeout(toastClearTimer); toastClearTimer = null;
    if (!el) return;
    el.classList.remove('is-on');
    toastClearTimer = setTimeout(function () {
      if (!el.classList.contains('is-on')) el.textContent = '';
      toastClearTimer = null;
    }, 250);
  };
  PD.toast = function (msg, isErr) {
    var el = document.getElementById('toast');
    if (!el) return;
    clearTimeout(toastTimer); clearTimeout(toastClearTimer);
    toastTimer = null; toastClearTimer = null;
    el.textContent = msg;
    el.classList.toggle('is-error', !!isErr);
    el.classList.add('is-on');
    toastTimer = setTimeout(function () {
      toastTimer = null;
      el.classList.remove('is-on');
      toastClearTimer = setTimeout(function () {
        if (!el.classList.contains('is-on')) el.textContent = '';
        toastClearTimer = null;
      }, 250);
    }, TOAST_MS);
  };

  PD.formatPass = function (p) {
    if (!p || !p.active) {
      if (p && p.status === 'used') return isKo() ? '이용권 사용 완료 · 크레딧 0건' : 'Pass used · 0 credits';
      if (p && p.status === 'expired') return isKo() ? '이용권 만료' : 'Pass expired';
      return isKo() ? '무료 미리보기' : 'Free preview';
    }
    if (p.unlimited) {
      var d = p.expires_at ? String(p.expires_at).slice(0, 10) : '';
      return isKo() ? ('무제한 이용권' + (d ? ' · ' + d + '까지' : '')) : ('Unlimited pass' + (d ? ' · to ' + d : ''));
    }
    var c = p.credits_remaining || 0;
    if (isKo()) return '크레딧 ' + c + '건 남음';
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
        if (isKo()) {
          ep.textContent = '이용권 사용 중' + (p.unlimited ? ' · 무제한' : ' · 크레딧 ' + (p.credits_remaining || 0) + '건 남음');
        } else {
          ep.textContent = 'Pass active' + (p.unlimited ? ' · unlimited' : ' · ' + (p.credits_remaining || 0) + ' credit' + ((p.credits_remaining || 0) === 1 ? '' : 's') + ' left');
        }
      } else if (p && p.status === 'used') {
        ep.textContent = isKo() ? '이용권 사용 완료 · 크레딧 0건' : 'Pass used up · 0 credits';
      } else if (p && p.status === 'expired') {
        ep.textContent = isKo() ? '이용권 만료' : 'Pass expired';
      } else {
        ep.textContent = isKo() ? '무료 미리보기 · 이용권 없음' : 'Free preview · no pass yet';
      }
    }
    document.querySelectorAll('[data-export]').forEach(function (btn) {
      var small = btn.querySelector('small');
      if (small) small.textContent = (p && p.active) ? (isKo() ? '크레딧 사용' : 'use pass / credit') : PD.priceSmall();
    });
  };

  PD.refreshPass = function () {
    // `/api/pass` returns the shared payment config (no locale fields). Merging it blindly used
    // to wipe the page-rendered `lang_ko` flag, flipping the Korean UI ("$4 (VAT 포함)") back to
    // the English "$5 pass" right after load. Keep the page's locale fields and pass lang=ko.
    var url = '/api/pass' + (isKo() ? '?lang=ko' : '');
    return fetch(url, { credentials: 'same-origin' })
      .then(function (r) { return r.json(); })
      .then(function (d) {
        PD.pass = d.pass;
        if (d.payment) {
          var prev = PD.payment || {};
          var next = {};
          Object.keys(d.payment).forEach(function (k) { next[k] = d.payment[k]; });
          ['lang_ko', 'single_display'].forEach(function (k) {
            if (next[k] === undefined && prev[k] !== undefined) next[k] = prev[k];
          });
          PD.payment = next;
        }
        PD.updateBadge(d.pass);
        PD.emitPass(d.pass);
        return d;
      })
      .catch(function () { return null; });
  };

  // ---------------------------------------------------------------- first-party metrics
  // Allow-listed engagement counters only (see POST /api/metrics/event). No cookies, no IDs.
  // Optional props.page ("home" | "calculator" | "sheet") lets the admin metrics tell the home
  // hero wedge apart from /dim-weight-calculator (dim_funnel.calc_by_page).
  PD.track = function (event, props) {
    try {
      var body = { event: event };
      if (props && typeof props === 'object') {
        if (typeof props.page === 'string' && props.page) body.page = props.page;
        if (typeof props.source === 'string' && props.source) body.source = props.source;
      }
      var payload = JSON.stringify(body);
      // fetch keepalive survives navigation (same role as sendBeacon) and keeps a plain JSON body.
      if (window.fetch) {
        fetch('/api/metrics/event', { method: 'POST', credentials: 'same-origin',
          headers: { 'Content-Type': 'application/json' }, body: payload, keepalive: true }).catch(function () {});
        return;
      }
      if (navigator.sendBeacon) {
        navigator.sendBeacon('/api/metrics/event', new Blob([payload], { type: 'application/json' }));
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
        checkout: { settings: { displayMode: 'overlay', theme: 'light' } },
        eventCallback: function (evt) { try { PD.handlePaddleEvent(evt); } catch (e) { /* ignore */ } }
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

  // ---------------------------------------------------------------- checkout wait state
  // One live overlay checkout at a time. EVERY way a checkout can end — Paddle's
  // checkout.closed / payment.failed / checkout.error, our dialog closing, the claim poll timing
  // out, the tab coming back from the background / bfcache, or the Paddle overlay iframe
  // disappearing without an event — must go through resetCheckoutState, so the Buy and paid
  // export buttons are never left disabled (2026-12-26 P0: buttons stayed locked after closing).
  PD._checkout = { active: false, starting: false, orderId: null, claimCode: null, gen: 0, timer: null,
                   busy: false, paddleOpen: false, completed: false, openedAt: 0,
                   sawPaddle: false, watchdog: null };

  var CHECKOUT_BUTTONS = '.pay-tier, .js-buy, [data-export]';

  function setBusy(busy) {
    PD._checkout.busy = !!busy;
    document.querySelectorAll(CHECKOUT_BUTTONS).forEach(function (b) {
      if (busy) {
        if (b.dataset.pdBusyWas === undefined) b.dataset.pdBusyWas = b.disabled ? '1' : '0';
        b.disabled = true;
        b.setAttribute('aria-busy', 'true');
      } else {
        if (b.dataset.pdBusyWas !== undefined) {
          b.disabled = (b.dataset.pdBusyWas === '1');
          delete b.dataset.pdBusyWas;
        }
        b.removeAttribute('aria-busy');
      }
    });
    if (!busy) {
      // Pages that own the button rules (generator: invalid input / Beta / production block)
      // re-assert their own enabled state after the checkout lock is released.
      try { document.dispatchEvent(new CustomEvent('pd:checkout-end')); } catch (e) { /* ignore */ }
    }
  }

  function stopOverlayWatch() {
    var st = PD._checkout;
    if (st.watchdog) { clearInterval(st.watchdog); st.watchdog = null; }
  }

  function stopCheckoutWatch() {
    var st = PD._checkout;
    st.gen += 1;
    st.active = false;
    st.starting = false;
    st.completed = false;
    if (st.timer) { clearTimeout(st.timer); st.timer = null; }
    stopOverlayWatch();
  }

  function resetCheckoutState(msg) {
    stopCheckoutWatch();
    PD._checkout.orderId = null;
    PD._checkout.claimCode = null;
    PD._checkout.paddleOpen = false;
    PD._checkout.sawPaddle = false;
    PD._checkout.openedAt = 0;
    setBusy(false);
    if (msg !== undefined) setMsg(msg || '');
  }
  PD.cancelCheckoutWait = function (msg) { resetCheckoutState(msg); };

  // Is a live Paddle checkout iframe in the page right now? Paddle.js mounts its
  // https://buy.paddle.com/... iframe while the overlay is shown and removes it on close. Used
  // only as a recovery signal when Paddle's own close event never reaches us.
  function paddleFramePresent() {
    try {
      return !!document.querySelector('iframe[src*="buy.paddle.com"], iframe[src*="checkout.paddle.com"]');
    } catch (e) { return true; }
  }
  var OVERLAY_WAIT_MS = 12000;   // overlay never appeared (blocked script / lost event) → stop waiting

  function checkOverlayGone() {
    var st = PD._checkout;
    if (!st || !st.active) return;
    if (paddleFramePresent()) { st.sawPaddle = true; return; }
    if (st.sawPaddle || (st.openedAt && Date.now() - st.openedAt > OVERLAY_WAIT_MS)) {
      onCheckoutClosed();
    }
  }

  function startOverlayWatch() {
    stopOverlayWatch();
    var st = PD._checkout;
    st.sawPaddle = paddleFramePresent();
    st.watchdog = setInterval(function () {
      if (!st.active) { stopOverlayWatch(); return; }
      if (paddleFramePresent()) { st.sawPaddle = true; return; }
      if (st.sawPaddle) {
        // The overlay we saw is gone → the visitor closed it. Give checkout.closed one beat to
        // arrive on its own, then end the wait ourselves.
        stopOverlayWatch();
        setTimeout(function () { if (st.active && !paddleFramePresent()) onCheckoutClosed(); }, 400);
        return;
      }
      if (st.openedAt && Date.now() - st.openedAt > OVERLAY_WAIT_MS) {
        stopOverlayWatch();
        onCheckoutClosed();
      }
    }, 1000);
  }
  function absoluteUrl(u) {
    if (!u) return '';
    if (/^https?:\/\//i.test(u)) return u;
    return window.location.origin + (u.charAt(0) === '/' ? u : '/' + u);
  }

  PD.showRedownloadLink = function (url) {
    var abs = absoluteUrl(url);
    if (!abs) return;
    try { sessionStorage.setItem('pd_redownload_last', abs); } catch (e) { /* ignore */ }
    var bar = document.getElementById('pdRedownloadBar');
    if (!bar) {
      bar = document.createElement('div');
      bar.id = 'pdRedownloadBar';
      bar.className = 'redownload-bar';
      bar.setAttribute('role', 'status');
      var main = document.querySelector('main') || document.body;
      if (main.firstChild) main.insertBefore(bar, main.firstChild); else main.appendChild(bar);
    }
    bar.innerHTML = isKo()
      ? ('<div class="wrap"><strong>결제 완료 — 이용권이 활성화되었습니다.</strong> ' +
        (PD.redownloadDays || 90) + '일 재다운로드 링크를 저장해 두세요 (계정 불필요): ' +
        '<a class="redownload-bar-link" href="' + abs + '" rel="nofollow">' + abs + '</a></div>')
      : ('<div class="wrap"><strong>Payment received — your pass is active.</strong> ' +
        'Save your ' + (PD.redownloadDays || 90) + '-day re-download link (no account needed): ' +
        '<a class="redownload-bar-link" href="' + abs + '" rel="nofollow">' + abs + '</a></div>');
  };

  PD.finishPaid = function (j) {
    resetCheckoutState('');
    setMsg(M('Payment received — pass activated.', '결제가 완료되었습니다 — 이용권이 활성화되었습니다.'));
    if (j && j.redownload_url) {
      PD.showRedownloadLink(j.redownload_url);
      try { sessionStorage.setItem('pd_redownload_last', absoluteUrl(j.redownload_url)); } catch (e) { /* ignore */ }
    }
    PD.toast(M('Payment received — your pass is active.', '결제 완료 — 이용권이 활성화되었습니다.'));
    var done = function () {
      PD.closeDialog();
      if (PD._after) { var f = PD._after; PD._after = null; try { f(); } catch (e) { /* ignore */ } }
    };
    if (window.fetch && PD.refreshPass) PD.refreshPass().then(done, done); else done();
  };

  // Poll until the payment webhook marks the order paid (or the attempts run out).
  // Generation-guarded: closing the checkout (or the dialog) cancels every pending tick.
  function pollClaim(orderId, claimCode) {
    var st = PD._checkout;
    var myGen = st.gen;
    var attempts = 0;
    var maxAttempts = 20;
    function tick() {
      if (myGen !== st.gen || !st.active) return;
      attempts += 1;
      st.timer = null;
      claimPass(orderId, claimCode).then(function (res) {
        if (myGen !== st.gen) return;
        var j = res.body || {};
        if (res.status === 200 && j.ready && j.pass_token) { PD.finishPaid(j); return; }
        if (res.status >= 400 && res.status !== 404) {
          resetCheckoutState(j.message || 'Could not activate your pass yet.');
          return;
        }
        if (attempts < maxAttempts) {
          st.timer = setTimeout(tick, 2500);
        } else {
          resetCheckoutState('Payment is still being confirmed. If you completed payment, your pass activates at /thanks?order=' +
            encodeURIComponent(orderId) + ' — or email ParcelDie Support. You will not be charged twice.');
        }
      }).catch(function () {
        if (myGen !== st.gen) return;
        if (attempts < maxAttempts) st.timer = setTimeout(tick, 2500);
      });
    }
    st.timer = setTimeout(tick, 1500);
  }

  // Paddle Billing event names: checkout.loaded | checkout.closed | checkout.completed |
  // checkout.payment.failed | checkout.payment.error | checkout.error | checkout.updated …
  PD.handlePaddleEvent = function (evt) {
    var name = String((evt && (evt.name || evt.event || evt.type)) || '').toLowerCase();
    var data = (evt && evt.data) || {};
    try { window.dispatchEvent(new CustomEvent('pd:paddle-event', { detail: { name: name, data: data } })); } catch (e) { /* ignore */ }
    // 2026-12-26: as soon as the Paddle overlay is up, our own top-layer <dialog> ("Waiting for
    // checkout…") must get out of the way — a showModal() dialog paints above every z-index.
    if (name === 'checkout.loaded' || name === 'checkout.opened' || name === 'checkout.open') {
      PD._checkout.paddleOpen = true;
      PD.hideDialogForPaddle();
      return;
    }
    if (name === 'checkout.completed' || name.indexOf('payment.success') >= 0) {
      // webhook may lag a moment; the poll picks it up. Ask for one quick confirm if watching.
      PD._checkout.completed = true;
      confirmOnce(PD._checkout.orderId, PD._checkout.claimCode);
      return;
    }
    if (name === 'checkout.closed' || name === 'checkout.close' || name.indexOf('closed') >= 0) {
      var status = String(data.status || '').toLowerCase();
      if (status === 'completed' || status === 'paid' || status === 'billed') {
        PD._checkout.completed = true;
        confirmOnce(PD._checkout.orderId, PD._checkout.claimCode);
        return;
      }
      onCheckoutClosed();
      return;
    }
    if (name === 'checkout.payment.failed' || name === 'checkout.payment.error' || name === 'checkout.error') {
      if (PD._checkout.active || PD._checkout.starting || PD._checkout.busy) {
        resetCheckoutState(M('Payment did not go through — no charge was taken. You can try again.', '결제가 취소되었습니다 — 청구되지 않았습니다. 다시 시도해 주세요.'));
        PD.hideDialogForPaddle();
        PD.toast(M('Payment did not go through — no charge was taken.', '결제가 취소되었습니다 — 청구되지 않았습니다.'), true);
      }
    }
  };

  function confirmOnce(orderId, claimCode) {
    var st = PD._checkout;
    if (!st.active || !orderId || !claimCode) return;
    var myGen = st.gen;
    claimPass(orderId, claimCode).then(function (res) {
      if (myGen !== st.gen) return;
      var j = res.body || {};
      if (res.status === 200 && j.ready && j.pass_token) PD.finishPaid(j);
    }).catch(function () { /* the poll timer keeps trying */ });
  }

  function onCheckoutClosed() {
    var st = PD._checkout;
    var orderId = st.orderId, claimCode = st.claimCode;
    st.paddleOpen = false;
    if (st.completed) {
      // Paddle already confirmed the payment — keep polling for the webhook instead of telling
      // the visitor "no payment was taken". The claim poll still ends the wait on its timeout.
      if (orderId && claimCode) confirmOnce(orderId, claimCode);
      return;
    }
    if (!st.active && !st.busy && !st.starting && !orderId) return;
    stopCheckoutWatch();
    // Phase 5 / T30: closing the Paddle window without paying keeps the visitor on the page
    // (no redirect), clears the "Starting checkout…" modal completely and leaves every
    // dimension / board / structure input untouched.
    var clear = function () {
      resetCheckoutState(M('Checkout window closed — no payment was taken. You can try again anytime.', '결제 창을 닫았습니다 — 결제가 이루어지지 않았습니다. 언제든 다시 시도할 수 있습니다.'));
      PD._after = null;
      PD.closeDialog();
      PD.hideToast();
      PD.toast(M('Checkout closed — no payment was taken.', '결제 창이 닫혔어요 — 결제되지 않았습니다.'));
    };
    if (orderId && claimCode) {
      // One last check: the webhook may have marked the order paid right as the window closed.
      claimPass(orderId, claimCode).then(function (res) {
        var j = res.body || {};
        if (res.status === 200 && j.ready && j.pass_token) { PD.finishPaid(j); }
        else { clear(); }
      }).catch(function () { clear(); });
    } else { clear(); }
  }

  // ---------------------------------------------------------------- dialog

  function dialogEl() { return document.getElementById('payDialog'); }

  // Close OUR dialog without cancelling the Paddle wait (the overlay is on top and owns the flow).
  // The waiting state stays active in the background so checkout.closed / checkout.completed
  // still arrive; a swallowed close would leave nobody listening.
  PD.hideDialogForPaddle = function () {
    var d = dialogEl();
    if (d && d.open) {
      try { d.close(); } catch (e) { d.removeAttribute('open'); }
    }
  };

  PD.closeDialog = function () {
    // Closing our dialog while a checkout is still being started / waited on cancels it
    // cleanly (no stuck “Checking payment…” state, every Buy button re-enabled, and an in-flight
    // /api/checkout answer is ignored because the generation token moved on).
    if (PD._checkout && (PD._checkout.active || PD._checkout.starting || PD._checkout.busy)) resetCheckoutState('');
    var d = dialogEl();
    if (d && d.open) d.close();
  };

  PD.openDialog = function (tier, opts) {
    var d = dialogEl();
    if (!d) return;
    if (PD._checkout && (PD._checkout.active || PD._checkout.starting || PD._checkout.busy)) resetCheckoutState('');
    PD.hideToast();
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
    var st = PD._checkout;
    if (st && (st.active || st.starting)) return;   // one checkout at a time
    PD.hideToast();
    // Remember the locale + page this checkout started from: Paddle redirects back to
    // /thanks?order=… without the query, so /thanks reads these to stay in the Korean flow.
    try {
      sessionStorage.setItem('pd_lang', isKo() ? 'ko' : 'en');
      sessionStorage.setItem('pd_return_url', window.location.pathname + window.location.search);
    } catch (e) { /* ignore */ }
    setMsg('');
    var panel = document.getElementById('sandboxPanel');
    if (panel) panel.hidden = true;
    setMsg(M('Starting checkout…', '결제를 시작하는 중…'));
    // Generation token: if the dialog is closed / openDialog resets the wait while
    // /api/checkout is still in flight, the late answer is ignored and never re-locks the UI.
    st.starting = true;
    st.gen += 1;
    var myGen = st.gen;
    setBusy(true);
    fetch('/api/checkout', {
      method: 'POST', credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ tier: tier, sandbox: true })
    }).then(function (r) { return r.json().then(function (j) { return { status: r.status, body: j }; }); })
      .then(function (res) {
        if (myGen !== st.gen) return;   // cancelled while in flight — the state was already reset
        var j = res.body || {};
        st.starting = false;
        if (!res.status || res.status >= 400 || !j.ok) {
          setBusy(false);
          setMsg(j.message || 'Checkout is not available right now.');
          return;
        }
        if (j.mode === 'sandbox') {
          setBusy(false);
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
                // Arm the waiter BEFORE opening the overlay so an instant close is caught too.
                st.orderId = j.order_id;
                st.claimCode = j.claim_code;
                st.active = true;
                st.paddleOpen = false;
                st.completed = false;
                st.openedAt = Date.now();
                P.Checkout.open({ transactionId: txn });
                PD.hideDialogForPaddle();
              } catch (e) {
                resetCheckoutState(M('Checkout could not be opened — please try again.', '결제 창을 열지 못했습니다 — 다시 시도해 주세요.'));
                return;
              }
              setMsg(M('Waiting for payment confirmation in the Paddle window… Closing the window cancels with no charge.', 'Paddle 결제 창에서 결제를 확인하는 중… 창을 닫으면 청구 없이 취소됩니다.'));
              // 2026-12-26: the Paddle overlay opens right away — hide our top-layer dialog at
              // once so the checkout window is never covered by "Waiting for checkout…".
              // (checkout.loaded also does this in case the overlay is still loading.)
              startOverlayWatch();
              pollClaim(j.order_id, j.claim_code);
              return;
            }
            setBusy(false);
            setMsg('Paddle checkout created (transaction ' + txn + '). Paddle.js overlay is not loaded on this deployment — open Paddle with this transaction id.');
            return;
          }
          window.location.href = j.checkout_url;
          return;
        }
        setBusy(false);
        setMsg('Unexpected checkout response.');
      })
      .catch(function () {
        if (myGen !== st.gen) return;
        st.starting = false;
        setBusy(false);
        setMsg('Network error — please try again.');
      });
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
        if (j.redownload_url) PD.showRedownloadLink(j.redownload_url);
        PD.toast('Sandbox pass active — no real charge was made (demo mode).');
        resetCheckoutState('');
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
    try {
      if (window.location.pathname.indexOf('/thanks') !== 0) {
        sessionStorage.setItem('pd_lang', isKo() ? 'ko' : 'en');
      }
    } catch (e) { /* ignore */ }
    try { ensurePaddle(); } catch (e) { /* ignore */ }
    if (window.fetch) PD.refreshPass();

    // 2026-12-26 P0 recovery: returning to this page must never leave the checkout lock on.
    // - bfcache restore (mobile Paddle checkout opened as its own page) → reset immediately
    // - tab switch / window focus back while the Paddle iframe is gone → end the wait
    window.addEventListener('pageshow', function (e) {
      if (e && e.persisted && PD._checkout && (PD._checkout.busy || PD._checkout.active || PD._checkout.starting)) {
        resetCheckoutState('');
      }
    });
    var recheckOverlay = function () {
      setTimeout(checkOverlayGone, 500);
    };
    document.addEventListener('visibilitychange', function () {
      if (document.visibilityState === 'visible') recheckOverlay();
    });
    window.addEventListener('focus', recheckOverlay);
  });
})();
