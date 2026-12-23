/* ParcelDie 3D fold preview — a dependency-free canvas renderer.
   Rig models: flat panels + hinge tree (exact same math as the server geometry engine).
   Pillow model: procedural lens-profile mesh driven by L / W / H.
   v2: mobile pinch-zoom + camera presets, punched handle/window cutouts, perforation lines
   and client-side artwork wrapping onto every face. */
(function () {
  'use strict';

  var MATERIALS = {
    kraft: [186, 140, 98],
    white: [243, 239, 228],
    charcoal: [47, 53, 59]
  };

  var CAM_PRESETS = {
    iso: { yaw: -0.72, pitch: 0.52 },
    front: { yaw: -Math.PI / 2, pitch: 0.10 },
    back: { yaw: Math.PI / 2, pitch: 0.10 },
    top: { yaw: -Math.PI / 2, pitch: 1.45 },
    side: { yaw: 0.0, pitch: 0.10 },
    reset: { yaw: -0.72, pitch: 0.52, zoom: 1 }
  };

  function clamp(v, a, b) { return Math.max(a, Math.min(b, v)); }
  function nowMs() { return (typeof performance !== 'undefined' && performance.now) ? performance.now() : Date.now(); }

  var PITCH_MIN = 0.06, PITCH_MAX = 1.52;
  var MAX_YAW_V = 3.2;      // rad/s — cap on flick velocity (~55° max glide)
  var MAX_PITCH_V = 1.6;    // rad/s
  var INERTIA_TAU = 0.30;   // s — exponential glide decay
  var AUTOSPIN_SPEED = 0.62; // rad/s (~10 s per full turn)

  function rotHinge(p, a, b, th) {
    var ux = b[0] - a[0], uy = b[1] - a[1];
    var L = Math.sqrt(ux * ux + uy * uy) || 1;
    var Ux = ux / L, Uy = uy / L;
    var rx = p[0] - a[0], ry = p[1] - a[1], rz = p[2];
    var c = Math.cos(th), s = Math.sin(th);
    var cx = Uy * rz, cy = -Ux * rz, cz = Ux * ry - Uy * rx;
    var dot = Ux * rx + Uy * ry;
    return [
      a[0] + rx * c + cx * s + Ux * dot * (1 - c),
      a[1] + ry * c + cy * s + Uy * dot * (1 - c),
      rz * c + cz * s
    ];
  }

  function newellNormal(pts) {
    var nx = 0, ny = 0, nz = 0, n = pts.length;
    for (var i = 0; i < n; i++) {
      var a = pts[i], b = pts[(i + 1) % n];
      nx += (a[1] - b[1]) * (a[2] + b[2]);
      ny += (a[2] - b[2]) * (a[0] + b[0]);
      nz += (a[0] - b[0]) * (a[1] + b[1]);
    }
    var l = Math.sqrt(nx * nx + ny * ny + nz * nz) || 1;
    return [nx / l, ny / l, nz / l];
  }

  function hexToRgb(hex) {
    var h = String(hex || '').replace('#', '');
    if (h.length === 3) h = h[0] + h[0] + h[1] + h[1] + h[2] + h[2];
    return [parseInt(h.substr(0, 2), 16) || 0, parseInt(h.substr(2, 2), 16) || 0, parseInt(h.substr(4, 2), 16) || 0];
  }

  function mixRgb(a, b, t) {
    return [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t];
  }

  function FoldView(canvas) {
    this.canvas = canvas;
    this.ctx = canvas.getContext('2d');
    this.model = null;
    this.chains = null;
    this.fold = 1;
    this.yaw = CAM_PRESETS.iso.yaw;
    this.pitch = CAM_PRESETS.iso.pitch;
    this.zoom = 1;
    this.material = 'kraft';
    this.accent = null;
    this.labelImg = null;
    this.artwork = null;
    this.sheet = null;
    this.radius = 100;
    this.center = [0, 0, 0];
    this._anim = null;
    this._drawRaf = 0;
    this._dirty = false;
    this._motionRaf = 0;
    this._lastTick = 0;
    this._inertia = null;
    this._foldAnim = 0;
    this.autoSpin = false;
    this.autoSpinSpeed = AUTOSPIN_SPEED;
    this.onZoom = null;
    this.onAutoSpinChange = null;
    this.onOrbit = null;
    this._bind();
  }

  FoldView.prototype._emitZoom = function () {
    if (typeof this.onZoom === 'function') {
      try { this.onZoom(this.zoom); } catch (e) { /* ignore */ }
    }
  };

  // Coalesce high-frequency input (drag, inertia, auto-spin) into one draw per animation frame.
  FoldView.prototype._requestDraw = function () {
    var self = this;
    this._dirty = true;
    if (this._drawRaf) return;
    this._drawRaf = requestAnimationFrame(function () {
      self._drawRaf = 0;
      if (self._dirty) { self._dirty = false; self.draw(); }
    });
  };

  // Drag sensitivity scales with canvas size so the same thumb swipe feels the same on every phone.
  FoldView.prototype._orbitSensitivity = function () {
    var w = this._w || this.canvas.clientWidth || 356;
    var h = this._h || this.canvas.clientHeight || 320;
    var yawPerPx = (Math.PI * 1.6) / clamp(w, 300, 720);        // ~60% width swipe = 180°
    var pitchPerPx = (PITCH_MAX - PITCH_MIN) / Math.max(180, h * 0.78);
    return { yaw: yawPerPx, pitch: pitchPerPx };
  };

  FoldView.prototype._bind = function () {
    var self = this;
    var pointers = {};
    var pointerCount = 0;
    var lastPinch = 0;
    var drag = { id: null, t: 0, moved: false, vyaw: 0, vpitch: 0, x: 0, y: 0 };

    function pinchDist() {
      var ids = Object.keys(pointers);
      if (ids.length < 2) return 0;
      var a = pointers[ids[0]], b = pointers[ids[1]];
      return Math.sqrt((a.x - b.x) * (a.x - b.x) + (a.y - b.y) * (a.y - b.y));
    }

    function stopForTouch() {
      self._stopAnim();
      self._inertia = null;
      if (self.autoSpin) self.setAutoSpin(false);
    }

    this.canvas.addEventListener('pointerdown', function (e) {
      stopForTouch();
      if (e.pointerType === 'mouse' && e.button != null && e.button !== 0) return;
      pointers[e.pointerId] = { x: e.clientX, y: e.clientY };
      pointerCount = Object.keys(pointers).length;
      try { self.canvas.setPointerCapture(e.pointerId); } catch (err) { /* ignore */ }
      if (pointerCount === 1) {
        drag.id = e.pointerId;
        drag.x = e.clientX; drag.y = e.clientY;
        drag.t = nowMs(); drag.moved = false;
        drag.vyaw = 0; drag.vpitch = 0;
        self.canvas.classList.add('is-dragging');
      } else if (pointerCount === 2) {
        drag.id = null;           // second finger switches to pinch zoom
        drag.moved = false;
        lastPinch = pinchDist();
      }
    });

    this.canvas.addEventListener('pointermove', function (e) {
      var prev = pointers[e.pointerId];
      if (!prev) return;
      var dx = e.clientX - prev.x, dy = e.clientY - prev.y;
      pointers[e.pointerId] = { x: e.clientX, y: e.clientY };
      pointerCount = Object.keys(pointers).length;
      if (pointerCount === 1 && drag.id === e.pointerId) {
        // Single finger / mouse: the box follows the finger (natural "grab" direction).
        var s = self._orbitSensitivity();
        var dYaw = -dx * s.yaw;
        var dPitch = dy * s.pitch;
        self.yaw += dYaw;
        var np = self.pitch + dPitch;
        if (np < PITCH_MIN || np > PITCH_MAX) {
          np = clamp(np, PITCH_MIN, PITCH_MAX);
          dPitch = 0;               // hit the horizon / top limit: no vertical fling
        }
        self.pitch = np;
        // Remember a smoothed flick velocity for the release glide.
        var now = nowMs();
        var dt = clamp(now - drag.t, 8, 80) / 1000;
        drag.vyaw = drag.vyaw * 0.55 + (dYaw / dt) * 0.45;
        drag.vpitch = drag.vpitch * 0.55 + (dPitch / dt) * 0.45;
        drag.t = now;
        if (Math.abs(dx) + Math.abs(dy) > 0.4) drag.moved = true;
        self._requestDraw();
        if (drag.moved && typeof self.onOrbit === 'function') {
          try { self.onOrbit(); } catch (err) { /* ignore */ }
        }
      } else if (pointerCount >= 2) {
        // Two fingers: pinch zoom
        var d = pinchDist();
        if (lastPinch > 0 && d > 0) {
          self.zoom = clamp(self.zoom * (d / lastPinch), 0.4, 3.5);
          self._emitZoom();
          self._requestDraw();
        }
        lastPinch = d;
      }
    });

    function endPointer(e) {
      if (pointers[e.pointerId]) {
        delete pointers[e.pointerId];
        pointerCount = Object.keys(pointers).length;
        if (pointerCount < 2) lastPinch = 0;
      }
      if (drag.id === e.pointerId) {
        var moved = drag.moved;
        var vy = drag.vyaw, vp = drag.vpitch;
        var fresh = (nowMs() - drag.t) < 90;   // finger was still moving when lifted
        drag.id = null;
        self.canvas.classList.remove('is-dragging');
        if (e.type === 'pointerup' && moved && fresh && !self.autoSpin) {
          vy = clamp(vy, -MAX_YAW_V, MAX_YAW_V);
          vp = clamp(vp, -MAX_PITCH_V, MAX_PITCH_V);
          if (Math.abs(vy) > 0.25 || Math.abs(vp) > 0.25) {
            self._inertia = { vyaw: vy, vpitch: vp };
            self._startMotion();
          }
        }
      }
    }
    this.canvas.addEventListener('pointerup', endPointer);
    this.canvas.addEventListener('pointercancel', endPointer);

    // Belt & braces for iOS Safari: never let a drag on the 3D canvas scroll the page.
    this.canvas.addEventListener('touchstart', function (e) { stopForTouch(); }, { passive: true });
    this.canvas.addEventListener('touchmove', function (e) {
      if (e.cancelable) e.preventDefault();
    }, { passive: false });

    this.canvas.addEventListener('wheel', function (e) {
      e.preventDefault();
      self._stopAnim();
      self.zoom = clamp(self.zoom * (e.deltaY < 0 ? 1.1 : 0.9), 0.4, 3.5);
      self._emitZoom();
      self._requestDraw();
    }, { passive: false });

    // Keyboard orbit for accessibility (arrows = orbit, +/- = zoom, space = auto-spin).
    this.canvas.addEventListener('keydown', function (e) {
      var k = e.key;
      if (k === 'ArrowLeft' || k === 'ArrowRight') {
        stopForTouch();
        self.yaw += (k === 'ArrowLeft' ? 1 : -1) * 0.2 * (e.shiftKey ? 3 : 1);
        self._requestDraw(); e.preventDefault();
      } else if (k === 'ArrowUp' || k === 'ArrowDown') {
        stopForTouch();
        self.pitch = clamp(self.pitch + (k === 'ArrowUp' ? 1 : -1) * 0.12 * (e.shiftKey ? 2 : 1), PITCH_MIN, PITCH_MAX);
        self._requestDraw(); e.preventDefault();
      } else if (k === '+' || k === '=' || k === '-' || k === '_') {
        self.zoomBy(k === '+' || k === '=' ? 1.15 : 1 / 1.15);
        e.preventDefault();
      } else if (k === ' ' || k === 'Spacebar') {
        self.toggleAutoSpin(); e.preventDefault();
      }
    });
  };

  // One continuous rAF loop for inertia glide + auto-spin; draws once per frame.
  FoldView.prototype._startMotion = function () {
    if (this._motionRaf) return;
    var self = this;
    this._lastTick = 0;
    function tick(now) {
      self._motionRaf = 0;
      var dt = self._lastTick ? Math.min(0.05, Math.max(0.001, (now - self._lastTick) / 1000)) : 1 / 60;
      self._lastTick = now;
      if (self._inertia) {
        var ix = self._inertia;
        self.yaw += ix.vyaw * dt;
        if (ix.vpitch) {
          var np = self.pitch + ix.vpitch * dt;
          if (np <= PITCH_MIN || np >= PITCH_MAX) { np = clamp(np, PITCH_MIN, PITCH_MAX); ix.vpitch = 0; }
          self.pitch = np;
        }
        var decay = Math.exp(-dt / INERTIA_TAU);
        ix.vyaw *= decay; ix.vpitch *= decay;
        if (Math.abs(ix.vyaw) < 0.025 && Math.abs(ix.vpitch) < 0.025) self._inertia = null;
      }
      if (self.autoSpin) self.yaw += self.autoSpinSpeed * dt;
      if (self._inertia || self.autoSpin) {
        self.draw();
        self._motionRaf = requestAnimationFrame(tick);
      } else {
        self._lastTick = 0;
      }
    }
    this._motionRaf = requestAnimationFrame(tick);
  };

  FoldView.prototype._stopMotion = function () {
    this._inertia = null;
    this._lastTick = 0;
    if (this._motionRaf) { cancelAnimationFrame(this._motionRaf); this._motionRaf = 0; }
  };

  FoldView.prototype.setAutoSpin = function (on) {
    on = !!on;
    if (this.autoSpin === on) return;
    this.autoSpin = on;
    if (on) {
      this._stopAnim();
      this._inertia = null;
      this._lastTick = 0;
      this._startMotion();
    } else {
      this._stopMotion();
    }
    if (typeof this.onAutoSpinChange === 'function') {
      try { this.onAutoSpinChange(on); } catch (e) { /* ignore */ }
    }
  };
  FoldView.prototype.toggleAutoSpin = function () { this.setAutoSpin(!this.autoSpin); };

  // Smoothly animate the fold amount (used by the Flat / Half / Closed buttons).
  FoldView.prototype.animateFold = function (v, dur) {
    var target = clamp(v, 0, 1);
    if (this._foldAnim) { cancelAnimationFrame(this._foldAnim); this._foldAnim = 0; }
    if (Math.abs(target - this.fold) < 1e-4) { this.fold = target; this.draw(); return; }
    var self = this, f0 = this.fold, t0 = nowMs(), d = dur || 200;
    function step(now) {
      var k = Math.min(1, Math.max(0, (now - t0) / d));
      var e = 1 - Math.pow(1 - k, 3);
      self.fold = f0 + (target - f0) * e;
      self.draw();
      if (k < 1) { self._foldAnim = requestAnimationFrame(step); }
      else { self._foldAnim = 0; self.fold = target; self.draw(); }
    }
    this._foldAnim = requestAnimationFrame(step);
  };

  FoldView.prototype.setModel = function (model) {
    this.model = model;
    this.radius = 100;
    this.center = [0, 0, 0];
    this.centerFlat = [0, 0, 0];
    this.radiusFlat = 100;
    this.radiusClosed = 100;
    this.floorZ = 0;
    this.sheet = (model && model.sheet) ? model.sheet : null;
    if (!model) { this.chains = null; return; }
    if (model.type === 'pillow') {
      var L = model.L, W = model.W, H = model.H, P = model.P;
      this.tube = false;
      this.T = function (p) { return p; };
      this.center = [0, 0, 0];
      this.centerFlat = [0, 0, 0];
      this.radiusClosed = Math.sqrt(L * L + W * W + H * H) / 2;
      this.radiusFlat = Math.sqrt(L * L + (2 * P) * (2 * P)) / 2;
      this.radius = this.radiusClosed;
      this.floorZ = -H / 2;
      this.chains = null;
    } else {
      // upAxis 'y': the box height runs along the flat sheet's y axis (panels strung along x),
      // so _toWorld turns the blank upright while it closes. 'z' models already fold with their
      // base on the floor and lid/top facing up.
      this.tube = model.upAxis === 'y';
      this.T = function (p) { return p; };
      var byId = {};
      model.faces.forEach(function (f) { byId[f.id] = f; });
      this.chains = model.faces.map(function (f) {
        var chain = [];
        var cur = f, guard = 0;
        while (cur && cur.hinge && cur.parent && byId[cur.parent] && guard < 64) {
          chain.push({ a: cur.hinge.a, b: cur.hinge.b, angle: cur.hinge.angle * Math.PI / 180 });
          cur = byId[cur.parent];
          guard++;
        }
        return chain;
      });
      this.byPart = {};
      (model.parts || []).forEach(function (p) { this.byPart[p.id] = p.offset || [0, 0, 0]; }, this);
      var T = this.T;
      var c = T(model.center || [0, 0, 0]);
      this.center = c;
      var self = this;
      var fminx = Infinity, fmaxx = -Infinity, fminy = Infinity, fmaxy = -Infinity;
      model.faces.forEach(function (f) {
        f.poly.forEach(function (pt) {
          var q = T([pt[0], pt[1], 0]);
          if (q[0] < fminx) fminx = q[0]; if (q[0] > fmaxx) fmaxx = q[0];
          if (q[1] < fminy) fminy = q[1]; if (q[1] > fmaxy) fmaxy = q[1];
        });
      });
      var flatC = [(fminx + fmaxx) / 2, (fminy + fmaxy) / 2, 0];
      this.centerFlat = flatC;
      var rf = 0;
      model.faces.forEach(function (f) {
        f.poly.forEach(function (pt) {
          var q = T([pt[0], pt[1], 0]);
          var dx = q[0] - flatC[0], dy = q[1] - flatC[1];
          rf = Math.max(rf, Math.sqrt(dx * dx + dy * dy));
        });
      });
      this.radiusFlat = rf;
      var rc = 0, floorZ = Infinity;
      model.faces.forEach(function (f, fi) {
        var chain = self.chains[fi];
        var off = self.byPart[f.part] || [0, 0, 0];
        f.poly.forEach(function (pt) {
          var p = [pt[0], pt[1], 0];
          for (var i = 0; i < chain.length; i++) {
            p = rotHinge(p, chain[i].a, chain[i].b, chain[i].angle);
          }
          p[0] += off[0]; p[1] += off[1]; p[2] += off[2];
          var q = T(p);
          var dx = q[0] - c[0], dy = q[1] - c[1], dz = q[2] - c[2];
          rc = Math.max(rc, Math.sqrt(dx * dx + dy * dy + dz * dz));
          if (q[2] < floorZ) floorZ = q[2];
        });
      });
      this.radiusClosed = Math.max(10, rc);
      this.floorZ = Math.min(0, floorZ);
      this.radius = this.radiusClosed;
    }
    this.draw();
  };

  FoldView.prototype.setFold = function (v) {
    if (this._foldAnim) { cancelAnimationFrame(this._foldAnim); this._foldAnim = 0; }
    this.fold = Math.max(0, Math.min(1, v)); this.draw();
  };
  FoldView.prototype.setMaterial = function (m) { this.material = m; this.draw(); };
  FoldView.prototype.setAccent = function (hex) { this.accent = hex; this.draw(); };
  FoldView.prototype.setLabel = function (img) { this.labelImg = img; this.draw(); };

  // Full-dieline artwork wrapping: { img, opacity (0..1), scale (1 = sheet fit), ox, oy (mm), flip (bool) }
  FoldView.prototype.setArtwork = function (art) { this.artwork = art || null; this.draw(); };

  FoldView.prototype.setZoom = function (z) {
    this.zoom = clamp(z, 0.4, 3.5);
    this._emitZoom();
    this.draw();
  };
  FoldView.prototype.zoomBy = function (f) { this.setZoom(this.zoom * f); };

  FoldView.prototype._stopAnim = function () {
    if (this._anim && this._anim.raf) { cancelAnimationFrame(this._anim.raf); }
    this._anim = null;
  };

  // Camera presets: jump (or smoothly glide) to Iso / Front / Back / Top / Side / Reset.
  FoldView.prototype.setPreset = function (name, animate) {
    var p = CAM_PRESETS[name] || CAM_PRESETS.iso;
    var tz = p.zoom != null ? p.zoom : this.zoom;
    this._stopMotion();
    if (this.autoSpin) this.setAutoSpin(false);
    if (animate === false) {
      this._stopAnim();
      this.yaw = p.yaw; this.pitch = p.pitch; this.zoom = tz;
      this._emitZoom(); this.draw();
      return;
    }
    this.setCamera(p.yaw, p.pitch, tz, 260);
  };

  FoldView.prototype.setCamera = function (yaw, pitch, zoom, dur) {
    this._stopAnim();
    this._stopMotion();
    if (this.autoSpin) this.setAutoSpin(false);
    var self = this;
    var y0 = this.yaw, p0 = this.pitch, z0 = this.zoom;
    // take the shortest way around for yaw
    var dy = yaw - y0;
    while (dy > Math.PI) dy -= Math.PI * 2;
    while (dy < -Math.PI) dy += Math.PI * 2;
    var ty = y0 + dy;
    var tp = pitch, tz = zoom != null ? zoom : z0;
    var t0 = (typeof performance !== 'undefined' && performance.now) ? performance.now() : Date.now();
    var durMs = dur || 240;
    function frame(now) {
      var k = Math.min(1, (now - t0) / durMs);
      var e = 1 - Math.pow(1 - k, 3);
      self.yaw = y0 + (ty - y0) * e;
      self.pitch = p0 + (tp - p0) * e;
      self.zoom = z0 + (tz - z0) * e;
      self._emitZoom();
      self.draw();
      if (k < 1) {
        self._anim = { raf: requestAnimationFrame(frame) };
      } else {
        self._anim = null;
        self.yaw = ty;
      }
    }
    this._anim = { raf: requestAnimationFrame(frame) };
  };

  FoldView.prototype.resize = function () {
    var dpr = Math.min(2, window.devicePixelRatio || 1);
    var w = this.canvas.clientWidth || 800, h = this.canvas.clientHeight || 440;
    this.canvas.width = Math.max(200, Math.round(w * dpr));
    this.canvas.height = Math.max(160, Math.round(h * dpr));
    this.ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    this._w = w; this._h = h;
    this.draw();
  };

  // Fold a point given in a face's flat (y-up) coordinates into raw world space
  // (hinge chain rotated by the current fold, part offset applied).
  FoldView.prototype._rawPoint = function (fi, pt) {
    var f = this.model.faces[fi];
    var chain = this.chains[fi];
    var off = (this.byPart && this.byPart[f.part]) || [0, 0, 0];
    var s = this.fold;
    var p = [pt[0], pt[1], 0];
    for (var i = 0; i < chain.length; i++) {
      var hg = chain[i];
      p = rotHinge(p, hg.a, hg.b, hg.angle * s);
    }
    p[0] += off[0] * s; p[1] += off[1] * s; p[2] += off[2] * s;
    return p;
  };

  // Presentation transform: base on the floor (z = 0), lid/top facing up (+z) and the printed
  // FRONT panel toward -y (the Front camera). Flat-ready models pass through untouched.
  // Tube models (upAxis 'y') are laid out with the box height along the flat sheet's y axis:
  // the blank lies flat at 0%, stands upright as soon as folding starts (first 6% of the
  // slider), and then folds like a real box with its lid / top flaps opening upward.
  FoldView.prototype._toWorld = function (p) {
    if (!this.tube) return p;
    var s = this.fold;
    var u = Math.min(1, Math.max(0, s / 0.06));
    var e = u * u * (3 - 2 * u);
    var th = (Math.PI / 2) * e;
    var c = Math.cos(th), sn = Math.sin(th);
    var y1 = p[1] * c - p[2] * sn;
    var z1 = p[1] * sn + p[2] * c;
    return [-p[0], -y1, z1];
  };

  // Board-direction offsets of a face at the current fold: lift along its own normal plus the
  // model's `nudge` (tiny layer gap that keeps double walls / flap stacks from z-fighting).
  FoldView.prototype._faceOffsets = function (fi) {
    var f = this.model.faces[fi];
    var s = this.fold;
    var out = [0, 0, 0];
    if (f.lift) {
      var self = this;
      var pts = f.poly.map(function (pt) { return self._rawPoint(fi, pt); });
      var n = newellNormal(pts);
      out[0] += n[0] * f.lift * s; out[1] += n[1] * f.lift * s; out[2] += n[2] * f.lift * s;
    }
    if (f.nudge) {
      out[0] += f.nudge[0] * s; out[1] += f.nudge[1] * s; out[2] += f.nudge[2] * s;
    }
    return out;
  };

  // Fold a point given in a face's flat (y-up) coordinates into world space at the current fold state.
  FoldView.prototype._faceProjector = function (fi) {
    var self = this;
    var o = this._faceOffsets(fi);
    return function (pt) {
      var p = self._rawPoint(fi, pt);
      p[0] += o[0]; p[1] += o[1]; p[2] += o[2];
      return self._toWorld(p);
    };
  };

  // Build every polygon for the current fold state in world space (x right, y depth, z up).
  FoldView.prototype._buildPolys = function () {
    var self = this, s = this.fold, out = [];
    if (!this.model) return out;
    if (this.model.type === 'pillow') {
      this._pillowPolys(out);
      return out;
    }
    var model = this.model;
    model.faces.forEach(function (f, fi) {
      var pts = f.poly.map(function (pt) { return self._rawPoint(fi, pt); });
      var n = newellNormal(pts);
      if (f.lift) {
        for (var k = 0; k < pts.length; k++) {
          pts[k] = [pts[k][0] + n[0] * f.lift * s, pts[k][1] + n[1] * f.lift * s, pts[k][2] + n[2] * f.lift * s];
        }
      }
      if (f.nudge) {
        var nx = f.nudge[0] * s, ny = f.nudge[1] * s, nz = f.nudge[2] * s;
        for (var kn = 0; kn < pts.length; kn++) {
          pts[kn] = [pts[kn][0] + nx, pts[kn][1] + ny, pts[kn][2] + nz];
        }
      }
      var wpts = pts.map(function (p) { return self._toWorld(p); });
      out.push({ pts: wpts, normal: newellNormal(wpts), face: f, part: f.part, fi: fi });
    });
    return out;
  };

  // Auto-centre and auto-fit the camera to the actual vertices of the current fold state,
  // so flat (0%), half (50%) and closed (100%) all sit comfortably inside the canvas.
  FoldView.prototype._camera = function (polys) {
    var w = this._w || 800, h = this._h || 440;
    var cy = Math.cos(this.yaw), sy = Math.sin(this.yaw);
    var cp = Math.cos(this.pitch), sp = Math.sin(this.pitch);
    var d = [cp * cy, cp * sy, sp];
    var r = [-sy, cy, 0];
    var u = [-sp * cy, -sp * sy, cp];

    var minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity, minZ = Infinity, maxZ = -Infinity;
    var verts = [];
    (polys || []).forEach(function (pl) {
      pl.pts.forEach(function (p) {
        var X = p[0] * r[0] + p[1] * r[1] + p[2] * r[2];
        var Y = p[0] * u[0] + p[1] * u[1] + p[2] * u[2];
        var Z = p[0] * d[0] + p[1] * d[1] + p[2] * d[2];
        verts.push([X, Y, Z]);
        if (X < minX) minX = X; if (X > maxX) maxX = X;
        if (Y < minY) minY = Y; if (Y > maxY) maxY = Y;
        if (Z < minZ) minZ = Z; if (Z > maxZ) maxZ = Z;
      });
    });
    if (!verts.length) {
      return {
        project: function (p) { return [w / 2, h / 2, 0]; },
        d: d, D: 1, f: 1, w: w, h: h, R: 100, cx: 0, cy: 0, cz: 0, verts: []
      };
    }
    var cx = (minX + maxX) / 2, cyy = (minY + maxY) / 2, cz = (minZ + maxZ) / 2;
    var halfX = Math.max(1, (maxX - minX) / 2), halfY = Math.max(1, (maxY - minY) / 2), halfZ = Math.max(1, (maxZ - minZ) / 2);
    var R = Math.sqrt(halfX * halfX + halfY * halfY + halfZ * halfZ);
    var D = R * 4.2 + halfZ;
    var padX = Math.max(14, w * 0.08);
    var padY = Math.max(16, h * 0.10);
    var availX = Math.max(10, w / 2 - padX);
    var availY = Math.max(10, h / 2 - padY);
    var f = Infinity;
    for (var i = 0; i < verts.length; i++) {
      var v = verts[i];
      var denom = Math.max(1, D - (v[2] - cz));
      var ax = Math.abs(v[0] - cx), ay = Math.abs(v[1] - cyy);
      if (ax > 1e-6) f = Math.min(f, availX * denom / ax);
      if (ay > 1e-6) f = Math.min(f, availY * denom / ay);
    }
    if (!isFinite(f)) f = Math.min(w, h) * 1.5;
    f *= this.zoom;
    return {
      project: function (p) {
        var X = p[0] * r[0] + p[1] * r[1] + p[2] * r[2];
        var Y = p[0] * u[0] + p[1] * u[1] + p[2] * u[2];
        var Z = p[0] * d[0] + p[1] * d[1] + p[2] * d[2];
        var k = f / Math.max(1, D - (Z - cz));
        return [w / 2 + (X - cx) * k, h / 2 - (Y - cyy) * k, Z];
      },
      d: d, D: D, f: f, w: w, h: h, R: R, cx: cx, cy: cyy, cz: cz, verts: verts,
      eye: [cx * r[0] + cyy * u[0] + (cz + D) * d[0], cx * r[1] + cyy * u[1] + (cz + D) * d[1], cx * r[2] + cyy * u[2] + (cz + D) * d[2]]
    };
  };

  function tracePoly(ctx, pts) {
    if (!pts || pts.length < 3) return;
    ctx.moveTo(pts[0][0], pts[0][1]);
    for (var i = 1; i < pts.length; i++) ctx.lineTo(pts[i][0], pts[i][1]);
    ctx.closePath();
  }

  // Draw the uploaded artwork onto one face by mapping flat-sheet UV cells through the fold transform
  // (affine per cell -> fast, perspective-correct enough, pure Canvas 2D).
  FoldView.prototype._drawArtworkFace = function (ctx, cam, d) {
    var art = this.artwork;
    if (!art || !art.img || !this.sheet || !d.face) return;
    var img = art.img;
    var iw = img.naturalWidth || img.width || 0, ih = img.naturalHeight || img.height || 0;
    if (!iw || !ih) return;
    var sh = this.sheet;
    var SW = Math.max(1e-6, sh.maxx - sh.minx), SH = Math.max(1e-6, sh.maxy - sh.miny);
    var cxS = (sh.minx + sh.maxx) / 2, cyS = (sh.miny + sh.maxy) / 2;
    var scale = art.scale || 1, ox = art.ox || 0, oy = art.oy || 0, flip = art.flip ? -1 : 1;
    var self = this;

    function uv(x, yDown) {
      return [((x - (cxS + ox)) / (SW * scale)) * flip + 0.5, (yDown - (cyS + oy)) / (SH * scale) + 0.5];
    }
    function flatFromUV(u, v) {
      return [(u - 0.5) * (SW * scale) / flip + cxS + ox, -((v - 0.5) * (SH * scale) + cyS + oy)];
    }

    var fpts = d.face.poly;
    var u0 = Infinity, u1 = -Infinity, v0 = Infinity, v1 = -Infinity;
    for (var i = 0; i < fpts.length; i++) {
      var q = uv(fpts[i][0], -fpts[i][1]);
      if (q[0] < u0) u0 = q[0]; if (q[0] > u1) u1 = q[0];
      if (q[1] < v0) v0 = q[1]; if (q[1] > v1) v1 = q[1];
    }
    u0 = Math.max(0, u0); v0 = Math.max(0, v0); u1 = Math.min(1, u1); v1 = Math.min(1, v1);
    if (u1 - u0 < 1e-4 || v1 - v0 < 1e-4) return;

    var fp = self._faceProjector(d.fi);
    var nu = clamp(Math.round((u1 - u0) * 5), 1, 4);
    var nv = clamp(Math.round((v1 - v0) * 5), 1, 4);
    ctx.save();
    ctx.imageSmoothingEnabled = true;
    ctx.globalAlpha = art.opacity == null ? 0.85 : art.opacity;
    for (var iu = 0; iu < nu; iu++) {
      for (var iv = 0; iv < nv; iv++) {
        var ua = u0 + (u1 - u0) * iu / nu, ub = u0 + (u1 - u0) * (iu + 1) / nu;
        var va = v0 + (v1 - v0) * iv / nv, vb = v0 + (v1 - v0) * (iv + 1) / nv;
        var A = flatFromUV(ua, va), B = flatFromUV(ub, va), C = flatFromUV(ua, vb);
        var PA = cam.project(fp(A)), PB = cam.project(fp(B)), PC = cam.project(fp(C));
        var sx = ua * iw, sy = va * ih, sw = (ub - ua) * iw, shh = (vb - va) * ih;
        if (sw <= 0.01 || shh <= 0.01) continue;
        ctx.save();
        ctx.transform(1, 0, 0, 1, PA[0], PA[1]);
        ctx.transform((PB[0] - PA[0]) / sw, (PB[1] - PA[1]) / sw,
                      (PC[0] - PA[0]) / shh, (PC[1] - PA[1]) / shh, 0, 0);
        try { ctx.drawImage(img, sx, sy, sw, shh, 0, 0, sw, shh); } catch (err) { /* ignore */ }
        ctx.restore();
      }
    }
    ctx.restore();
  };

  // Painter's order (far -> near) from pairwise plane tests instead of centroid depth alone.
  // Centroid sorting flips long panels and layered flap stacks (double walls, dust flaps under a
  // closure, major/minor flaps) that overlap on screen but sit a fraction of a millimetre apart,
  // so build a "must be drawn before" graph and topologically sort it.
  FoldView.prototype._sortDrawList = function (list, cam) {
    var n = list.length;
    if (n < 2) return list;
    // dense smooth meshes (pillow) are a single curved surface: centroid depth is enough there
    if (n > 160) { list.sort(function (a, b) { return a.depth - b.depth; }); return list; }
    var i, j;
    for (i = 0; i < n; i++) {
      var p = list[i].proj, minx = Infinity, maxx = -Infinity, miny = Infinity, maxy = -Infinity;
      for (j = 0; j < p.length; j++) {
        if (p[j][0] < minx) minx = p[j][0];
        if (p[j][0] > maxx) maxx = p[j][0];
        if (p[j][1] < miny) miny = p[j][1];
        if (p[j][1] > maxy) maxy = p[j][1];
      }
      list[i]._bb = [minx, maxx, miny, maxy];
    }
    var d = cam.d;
    // true pinhole eye point (camera centre): grazing planes must be sided against it, not "+d x big"
    var camP = cam.eye || [cam.cx + d[0] * 1e7, cam.cy + d[1] * 1e7, cam.cz + d[2] * 1e7];

    function inFront(A, B) {
      // +1: B lies completely on the camera side of A's plane (B is in front of A)
      // -1: B lies completely behind A's plane | 0: straddling or edge-on
      var na = A.pn;
      var vd = na[0] * d[0] + na[1] * d[1] + na[2] * d[2];
      if (Math.abs(vd) < 0.03) return 0;
      var a0 = A.wp[0];
      var sc = (camP[0] - a0[0]) * na[0] + (camP[1] - a0[1]) * na[1] + (camP[2] - a0[2]) * na[2];
      var pos = 0, neg = 0, eps = 1e-4;
      var pts = B.wp;
      for (var k = 0; k < pts.length; k++) {
        var s = (pts[k][0] - a0[0]) * na[0] + (pts[k][1] - a0[1]) * na[1] + (pts[k][2] - a0[2]) * na[2];
        if (s > eps) pos++; else if (s < -eps) neg++;
      }
      if (pos > 0 && neg > 0) return 0;
      if (pos === 0 && neg === 0) return 0;
      var camSign = sc > 0 ? 1 : -1;
      var bSign = pos > 0 ? 1 : -1;
      return bSign === camSign ? 1 : -1;
    }

    var adj = new Array(n), inDeg = new Array(n);
    for (i = 0; i < n; i++) { adj[i] = []; inDeg[i] = 0; }
    for (i = 0; i < n; i++) {
      for (j = i + 1; j < n; j++) {
        var A = list[i], B = list[j];
        if (A._bb[1] < B._bb[0] || B._bb[1] < A._bb[0] || A._bb[3] < B._bb[2] || B._bb[3] < A._bb[2]) continue;
        var r = inFront(A, B);
        if (r === 0) r = -inFront(B, A);
        if (r === 0) r = (B.depth - A.depth) > 0 ? 1 : -1;   // fallback: nearer centroid in front
        if (r > 0) { adj[i].push(j); inDeg[j]++; }
        else { adj[j].push(i); inDeg[i]++; }
      }
    }
    var out = [], done = new Array(n);
    for (var step = 0; step < n; step++) {
      var pick = -1;
      for (i = 0; i < n; i++) {
        if (done[i] || inDeg[i] > 0) continue;
        if (pick < 0 || list[i].depth < list[pick].depth) pick = i;
      }
      if (pick < 0) {        // cycle: break it with the farthest remaining polygon
        for (i = 0; i < n; i++) {
          if (done[i]) continue;
          if (pick < 0 || list[i].depth < list[pick].depth) pick = i;
        }
      }
      done[pick] = true;
      out.push(list[pick]);
      for (j = 0; j < adj[pick].length; j++) inDeg[adj[pick][j]]--;
    }
    return out;
  };

  FoldView.prototype.draw = function () {
    this._dirty = false;
    var ctx = this.ctx, w = this._w || 800, h = this._h || 440;
    ctx.clearRect(0, 0, w, h);
    if (!this.model) return;
    var self = this;
    var base = MATERIALS[this.material] || MATERIALS.kraft;
    var col = base;
    if (this.accent) col = mixRgb(base, hexToRgb(this.accent), 0.42);
    var polys = this._buildPolys();
    var cam = this._camera(polys);

    var light = [-0.38, -0.52, 0.76];
    var ll = Math.sqrt(light[0] * light[0] + light[1] * light[1] + light[2] * light[2]);
    light = [light[0] / ll, light[1] / ll, light[2] / ll];
    var maxScreenY = -Infinity;
    var drawList = polys.map(function (pl) {
      var proj = pl.pts.map(function (p) {
        var q = cam.project(p);
        if (q[1] > maxScreenY) maxScreenY = q[1];
        return q;
      });
      var zsum = 0;
      proj.forEach(function (p) { zsum += p[2]; });
      var n = pl.normal;
      var facing = n[0] * cam.d[0] + n[1] * cam.d[1] + n[2] * cam.d[2];
      var shadeN = facing < 0 ? [-n[0], -n[1], -n[2]] : n;
      var sh = 0.5 + 0.5 * Math.max(0, shadeN[0] * light[0] + shadeN[1] * light[1] + shadeN[2] * light[2]);
      sh = Math.max(0.42, Math.min(1.08, sh));
      var holes = [];
      if (pl.face && pl.face.holes && pl.face.holes.length) {
        var fp = self._faceProjector(pl.fi);
        pl.face.holes.forEach(function (hole) {
          if (!hole.points || hole.points.length < 3) return;
          holes.push({ kind: hole.kind || '', pts: hole.points.map(function (pt) { return cam.project(fp(pt)); }) });
        });
      }
      var perf = [];
      if (pl.face && pl.face.perf && pl.face.perf.length) {
        var fpp = self._faceProjector(pl.fi);
        pl.face.perf.forEach(function (ln) {
          if (ln && ln.length >= 2) perf.push(ln.map(function (pt) { return cam.project(fpp(pt)); }));
        });
      }
      return {
        proj: proj, holes: holes, perf: perf, depth: zsum / proj.length,
        wp: pl.pts, pn: pl.normal,
        rgb: [col[0] * sh, col[1] * sh, col[2] * sh], shade: sh, face: pl.face, part: pl.part, fi: pl.fi
      };
    });
    drawList = this._sortDrawList(drawList, cam);

    // ground shadow directly under the box's footprint
    var minWorldZ = Infinity, maxWorldZ = -Infinity;
    polys.forEach(function (pl) {
      pl.pts.forEach(function (p) {
        if (p[2] < minWorldZ) minWorldZ = p[2];
        if (p[2] > maxWorldZ) maxWorldZ = p[2];
      });
    });
    var zCut = minWorldZ + Math.max(1e-6, (maxWorldZ - minWorldZ) * 0.18);
    var baseMinX = Infinity, baseMaxX = -Infinity;
    polys.forEach(function (pl) {
      pl.pts.forEach(function (p) {
        if (p[2] <= zCut) {
          var q = cam.project(p);
          if (q[0] < baseMinX) baseMinX = q[0];
          if (q[0] > baseMaxX) baseMaxX = q[0];
        }
      });
    });
    if (isFinite(maxScreenY) && isFinite(baseMinX)) {
      var scx = (baseMinX + baseMaxX) / 2;
      var scy = maxScreenY;
      var srx = Math.max(14, (baseMaxX - baseMinX) / 2 * 1.06);
      var sry = Math.min(srx * 0.30, Math.max(5, h - scy - 3));
      var grad = ctx.createRadialGradient(scx, scy, srx * 0.08, scx, scy, srx);
      grad.addColorStop(0, 'rgba(27,32,38,0.18)');
      grad.addColorStop(1, 'rgba(27,32,38,0)');
      ctx.save();
      ctx.fillStyle = grad;
      ctx.beginPath();
      ctx.ellipse(scx, scy, srx, sry, 0, 0, Math.PI * 2);
      ctx.fill();
      ctx.restore();
    }

    var printProj = null;
    var hasArt = !!(this.artwork && this.artwork.img);
    drawList.forEach(function (d) {
      var p = d.proj;
      ctx.beginPath();
      tracePoly(ctx, p);
      for (var hi = 0; hi < d.holes.length; hi++) tracePoly(ctx, d.holes[hi].pts);
      ctx.fillStyle = 'rgb(' + Math.round(d.rgb[0]) + ',' + Math.round(d.rgb[1]) + ',' + Math.round(d.rgb[2]) + ')';
      try { ctx.fill('evenodd'); } catch (err) { ctx.fill(); }

      if (hasArt && d.face) {
        ctx.save();
        ctx.beginPath();
        tracePoly(ctx, p);
        for (var hj = 0; hj < d.holes.length; hj++) tracePoly(ctx, d.holes[hj].pts);
        try { ctx.clip('evenodd'); } catch (err) { /* ignore */ }
        self._drawArtworkFace(ctx, cam, d);
        // keep the 3D shading over the flat artwork
        if (d.shade < 1) {
          ctx.fillStyle = 'rgba(14,18,22,' + ((1 - d.shade) * 0.85).toFixed(3) + ')';
          ctx.fillRect(0, 0, w, h);
        } else if (d.shade > 1) {
          ctx.fillStyle = 'rgba(255,250,240,' + ((d.shade - 1) * 0.8).toFixed(3) + ')';
          ctx.fillRect(0, 0, w, h);
        }
        ctx.restore();
      }

      // face + cut-hole outlines (pillow mesh quads only seal seams: no grid lines)
      ctx.beginPath();
      tracePoly(ctx, p);
      for (var hk = 0; hk < d.holes.length; hk++) tracePoly(ctx, d.holes[hk].pts);
      ctx.lineWidth = 1;
      if (d.face) {
        ctx.strokeStyle = 'rgba(20,26,30,0.22)';
        ctx.stroke();
      } else {
        ctx.strokeStyle = ctx.fillStyle;
        ctx.stroke();
      }

      // translucent window panes
      for (var hw = 0; hw < d.holes.length; hw++) {
        var hole = d.holes[hw];
        if (hole.kind !== 'window') continue;
        ctx.beginPath();
        tracePoly(ctx, hole.pts);
        ctx.fillStyle = 'rgba(196,228,244,0.42)';
        ctx.fill();
        ctx.lineWidth = 1.2;
        ctx.strokeStyle = 'rgba(244,252,255,0.85)';
        ctx.stroke();
      }

      // perforation / tear strip lines on the face
      if (d.perf.length) {
        ctx.save();
        ctx.setLineDash([4, 3]);
        ctx.lineWidth = 1.4;
        ctx.strokeStyle = 'rgba(255,255,255,0.92)';
        for (var pi = 0; pi < d.perf.length; pi++) {
          var seg = d.perf[pi];
          ctx.beginPath();
          ctx.moveTo(seg[0][0], seg[0][1]);
          for (var si = 1; si < seg.length; si++) ctx.lineTo(seg[si][0], seg[si][1]);
          ctx.stroke();
        }
        ctx.restore();
      }

      if (d.face && d.face.print) printProj = p;
    });

    // simple top-face label mode (kept alongside the full artwork wrap)
    if (this.labelImg && printProj && printProj.length >= 4) {
      try {
        var img = this.labelImg;
        var p0 = printProj[0], p1 = printProj[1], p3 = printProj[printProj.length - 1];
        var iw = img.width || 300, ih = img.height || 300;
        ctx.save();
        ctx.beginPath();
        ctx.moveTo(printProj[0][0], printProj[0][1]);
        for (var k = 1; k < printProj.length; k++) ctx.lineTo(printProj[k][0], printProj[k][1]);
        ctx.closePath();
        ctx.clip();
        ctx.globalAlpha = 0.92;
        ctx.setTransform((p1[0] - p0[0]) / iw, (p1[1] - p0[1]) / iw, (p3[0] - p0[0]) / ih, (p3[1] - p0[1]) / ih, p0[0], p0[1]);
        ctx.drawImage(img, 0, 0);
        ctx.restore();
      } catch (err) { /* ignore */ }
    }
  };

  FoldView.prototype._pillowPolys = function (out) {
    var m = this.model, L = m.L, W = m.W, H = m.H, P = m.P;
    var s = this.fold;
    var se = s * s * (3 - 2 * s);
    var nU = 16, nX = 18;
    var halfW = W / 2;
    function vert(u, xi, sign) {
      var x = (xi / nX - 0.5) * L;
      var y = (P * u) * (1 - se) + halfW * u * se;
      var prof = Math.pow(Math.max(0, 1 - u * u), 0.72);
      var taper = Math.sqrt(Math.max(0, 1 - Math.pow(Math.abs(x) / (L / 2), 6)));
      var z = (H / 2) * prof * taper * s * sign;
      return [x, y, z];
    }
    for (var side = 0; side < 2; side++) {
      var sign = side === 0 ? 1 : -1;
      for (var i = 0; i < nX; i++) {
        for (var j = 0; j < nU; j++) {
          var u0 = -1 + 2 * j / nU, u1 = -1 + 2 * (j + 1) / nU;
          var quad = [vert(u0, i, sign), vert(u1, i, sign), vert(u1, i + 1, sign), vert(u0, i + 1, sign)];
          if (sign < 0) quad.reverse();
          out.push({ pts: quad, normal: newellNormal(quad), face: null, part: 'main' });
        }
      }
    }
  };

  window.PDFold = {
    create: function (canvas) { return new FoldView(canvas); },
    MATERIALS: MATERIALS,
    CAM_PRESETS: CAM_PRESETS
  };
})();
