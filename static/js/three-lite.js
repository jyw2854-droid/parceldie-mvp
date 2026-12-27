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
    iso: { yaw: -0.95, pitch: 0.52 },
    front: { yaw: -Math.PI / 2, pitch: 0.10 },
    back: { yaw: Math.PI / 2, pitch: 0.10 },
    top: { yaw: -Math.PI / 2, pitch: 1.45 },
    side: { yaw: 0.0, pitch: 0.10 },
    reset: { yaw: -0.95, pitch: 0.52, zoom: 1 }
  };

  // Studio lighting presets: light direction, ambient base, diffuse gain and clamp range.
  var LIGHTING = {
    softbox: { dir: [-0.38, -0.52, 0.76], base: 0.50, gain: 0.50, min: 0.42, max: 1.08 },
    dramatic: { dir: [0.88, -0.34, 0.34], base: 0.24, gain: 0.88, min: 0.20, max: 1.14 },
    topflatlay: { dir: [0.04, 0.10, 0.99], base: 0.58, gain: 0.48, min: 0.52, max: 1.10 }
  };

  // Studio backdrops: name -> gradient stops (top, mid, bottom) + floor/wall tint.
  var BACKDROPS = {
    warm: { stops: [[0, '#fffdf8'], [0.55, '#f7f2e8'], [1, '#e9e1d2']], dark: false, text: '#334155' },
    white: { stops: [[0, '#ffffff'], [0.62, '#fbfcfd'], [1, '#edf0f4']], dark: false, text: '#334155' },
    gradient: { stops: [[0, '#f2f7f5'], [0.5, '#e6edf3'], [1, '#f6ece8']], dark: false, text: '#334155' },
    dark: { stops: [[0, '#323942'], [0.55, '#1b2026'], [1, '#0b0e12']], dark: true, text: '#e8d7bf' },
    kraftdesk: { stops: [[0, '#d8b98e'], [0.6, '#c9a374'], [1, '#b48a58']], dark: false, text: '#4b3708' }
  };

  // Finish / sheen presets: numeric gloss + metallic foil accent colour.
  var SHEENS = {
    matte: { gloss: 0.0, foil: null },
    satin: { gloss: 0.45, foil: null },
    spot: { gloss: 1.0, foil: null },
    foil_gold: { gloss: 0.65, foil: '#e2b857' },
    foil_silver: { gloss: 0.6, foil: '#cfd6dd' }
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

  // Linear part of rotHinge: rotate a free vector about the hinge axis a->b by th.
  function rotVec(v, a, b, th) {
    var ux = b[0] - a[0], uy = b[1] - a[1];
    var L = Math.sqrt(ux * ux + uy * uy) || 1;
    var Ux = ux / L, Uy = uy / L;
    var c = Math.cos(th), s = Math.sin(th);
    var cx = Uy * v[2], cy = -Ux * v[2], cz = Ux * v[1] - Uy * v[0];
    var dot = Ux * v[0] + Uy * v[1];
    return [
      v[0] * c + cx * s + Ux * dot * (1 - c),
      v[1] * c + cy * s + Uy * dot * (1 - c),
      v[2] * c + cz * s
    ];
  }

  // Separate blanks (lid, tray, dividers) slide home over the last part of the slider so a
  // part never pushes sideways through a half-folded wall at 50%.
  function partProgress(s) {
    var a = 0.45;
    if (s <= a) return 0;
    var u = Math.min(1, (s - a) / (1 - a));
    return u * u * (3 - 2 * u);
  }

  // Part translation offset at fold s. Default parts slide straight to their assembled offset with
  // partProgress(s) (0.45 -> 1.0). A part that carries `waypoints` follows a multi-stage path
  // inside its [fs, fe] window, each segment smoothstep-eased: 0 -> wp[0] -> ... -> offset.
  // (e.g. cake-carrier-tall hood: rise straight up -> hover above the tray -> settle straight down)
  function partOffsetAt(p, s) {
    var off = (p && p.offset) || [0, 0, 0];
    var wps = p && p.waypoints;
    if (!wps || !wps.length) {
      var pu = partProgress(s);
      return [off[0] * pu, off[1] * pu, off[2] * pu];
    }
    var fs = (p.fs != null) ? p.fs : 0.45;
    var fe = (p.fe != null) ? p.fe : 1.0;
    var u = (fe <= fs) ? (s <= fs ? 0 : 1) : Math.max(0, Math.min(1, (s - fs) / (fe - fs)));
    var nseg = wps.length + 1;
    var t = u * nseg;
    var i = Math.min(nseg - 1, Math.floor(t));
    var l = Math.max(0, Math.min(1, t - i));
    var e = l * l * (3 - 2 * l);
    var a = (i === 0) ? [0, 0, 0] : wps[i - 1];
    var b = (i === nseg - 1) ? off : wps[i];
    return [a[0] + (b[0] - a[0]) * e, a[1] + (b[1] - a[1]) * e, a[2] + (b[2] - a[2]) * e];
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

  // Tiny 3D vector helpers used by the board-thickness slab and the plastic carry handle.
  function vSub(a, b) { return [a[0] - b[0], a[1] - b[1], a[2] - b[2]]; }
  function vAdd(a, b) { return [a[0] + b[0], a[1] + b[1], a[2] + b[2]]; }
  function vScale(a, s) { return [a[0] * s, a[1] * s, a[2] * s]; }
  function vDot(a, b) { return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]; }
  function vCross(a, b) { return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]; }
  function vLen(a) { return Math.sqrt(a[0] * a[0] + a[1] * a[1] + a[2] * a[2]); }
  function vNorm(a) { var l = vLen(a) || 1; return [a[0] / l, a[1] / l, a[2] / l]; }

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
    this.openYaw = -Math.PI / 2;   // world yaw of the box's opening (front) side; set per model
    this.material = 'kraft';
    this.accent = null;
    this.labelImg = null;
    this.artwork = null;
    // Outside / inside finish (hex -> rgb arrays) + surface gloss (0 matte .. 1 gloss)
    this.outerColor = MATERIALS.kraft.slice();
    this.innerColor = MATERIALS.kraft.slice();
    this.gloss = 0;
    // Studio: backdrop, lighting, finish/sheen, foil accent, procedural board texture, flute edge hint
    this.backdrop = 'warm';
    this.lighting = 'softbox';
    this.sheen = 'matte';
    this.foil = null;
    this.texture = 'kraft';
    this.corrugated = false;
    this.fluteEdge = true;
    // Real board thickness (mm) + family: extruded panel slabs, corrugated flute / paper core edges
    this.boardT = 3.0;
    this.boardFamily = 'corrugated';
    // Snap-in plastic carry handle colour: 'none' | 'white' | 'black' | 'clear'
    this.carryHandle = 'none';
    // Insert / divider 3D hint (world-space polygons computed by the server from the closed box)
    this.insertHint = null;
    this.showInsertHint = true;
    this._texTiles = {};
    // Per-panel design: { panels: { faceId: { outer: {bg, tex}, inner: {bg, tex} } } }
    this.design = null;
    this.faceOuterSign = {};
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
      this.faceOuterSign = {};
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
      this.tiltX = (model.tiltX || 0) * Math.PI / 180;
      this.T = function (p) { return p; };
      var byId = {};
      model.faces.forEach(function (f) { byId[f.id] = f; });
      this.chains = model.faces.map(function (f) {
        var chain = [];
        var cur = f, guard = 0;
        while (cur && cur.hinge && cur.parent && byId[cur.parent] && guard < 64) {
          chain.push({ a: cur.hinge.a, b: cur.hinge.b, angle: cur.hinge.angle * Math.PI / 180,
            fs: (cur.fold_s != null ? cur.fold_s : 0), fe: (cur.fold_e != null ? cur.fold_e : 1) });
          cur = byId[cur.parent];
          guard++;
        }
        return chain;
      });
      this.byPart = {};
      (model.parts || []).forEach(function (p) { this.byPart[p.id] = p; }, this);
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
        var off = partOffsetAt(self.byPart[f.part], 1);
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

      // Which side of each board face is its OUTER side? Decide it once at the closed state:
      // the side whose normal points away from the box centre is the outside of the box.
      // Also build each panel's "upright on the folded box" design basis: a 2×2 orthogonal matrix
      // M (design right/down -> flat-sheet x/y) so text typed in the Panel Editor reads upright on
      // the assembled box (and the 2D dieline shows how it sits on the flat sheet).
      var prevFold = this.fold;
      var signs = {};
      var basis = {};
      var openYaw = null;
      try {
        this.fold = 1;
        var closed = this._buildPolys();
        var cminx = Infinity, cmaxx = -Infinity, cminy = Infinity, cmaxy = -Infinity, cminz = Infinity, cmaxz = -Infinity;
        closed.forEach(function (pl) {
          pl.pts.forEach(function (q) {
            if (q[0] < cminx) cminx = q[0]; if (q[0] > cmaxx) cmaxx = q[0];
            if (q[1] < cminy) cminy = q[1]; if (q[1] > cmaxy) cmaxy = q[1];
            if (q[2] < cminz) cminz = q[2]; if (q[2] > cmaxz) cmaxz = q[2];
          });
        });
        var cc = [(cminx + cmaxx) / 2, (cminy + cmaxy) / 2, (cminz + cmaxz) / 2];
        closed.forEach(function (pl) {
          if (!pl.face) return;
          var c = [0, 0, 0];
          pl.pts.forEach(function (q) { c[0] += q[0]; c[1] += q[1]; c[2] += q[2]; });
          c[0] /= pl.pts.length; c[1] /= pl.pts.length; c[2] /= pl.pts.length;
          var dot = pl.normal[0] * (c[0] - cc[0]) + pl.normal[1] * (c[1] - cc[1]) + pl.normal[2] * (c[2] - cc[2]);
          signs[pl.fi] = dot >= 0 ? 1 : -1;
          var b = self._buildPanelBasis(pl, c, signs[pl.fi]);
          if (b) basis[pl.face.id] = b;
        });
        // opening-side detection (same rule as fold-pbr.js _computeOpenYaw)
        try {
          // interior reference (area-weighted centroid of the closed shell): the bbox centre
          // lies ON the sloped panel of a wedge box (sandwich-wedge), which flipped the printed
          // face's outward sign and aimed the camera at the blank back wall (2026-12-27 batch-2)
          var iref = (function () {
            var w = 0, ix = 0, iy = 0, iz = 0;
            closed.forEach(function (pl) {
              var pts = pl.pts || [], n = pts.length; if (n < 3) return;
              var nx = 0, ny = 0, nz = 0, cx = 0, cy = 0, cz = 0;
              for (var q = 0; q < n; q++) {
                var a = pts[q], b = pts[(q + 1) % n];
                nx += (a[1] - b[1]) * (a[2] + b[2]); ny += (a[2] - b[2]) * (a[0] + b[0]); nz += (a[0] - b[0]) * (a[1] + b[1]);
                cx += a[0]; cy += a[1]; cz += a[2];
              }
              var ar = 0.5 * Math.sqrt(nx * nx + ny * ny + nz * nz);
              if (!(ar > 0)) return;
              w += ar; ix += ar * cx / n; iy += ar * cy / n; iz += ar * cz / n;
            });
            return w > 0 ? [ix / w, iy / w, iz / w] : cc;
          })();
          var tucks = [], printed = [];
          closed.forEach(function (pl) {
            if (!pl.face) return;
            var sgn = signs[pl.fi] || 1;
            var n = [pl.normal[0] * sgn, pl.normal[1] * sgn, pl.normal[2] * sgn];
            if (Math.sqrt(n[0] * n[0] + n[1] * n[1]) <= 0.5) return;
            var fid = String(pl.face.id || '').toLowerCase(), lab = String(pl.face.label || '').toLowerCase();
            if (fid.indexOf('tuck') >= 0 || lab.indexOf('tuck') >= 0) {
              var cz = 0; pl.pts.forEach(function (q) { cz += q[2]; }); cz /= (pl.pts.length || 1);
              tucks.push({ n: n, z: cz });
            }
            if (pl.face.print) {
              var pc = [0, 0, 0];
              pl.pts.forEach(function (q) { pc[0] += q[0]; pc[1] += q[1]; pc[2] += q[2]; });
              pc[0] /= pl.pts.length; pc[1] /= pl.pts.length; pc[2] /= pl.pts.length;
              var aw = pl.normal[0] * (pc[0] - iref[0]) + pl.normal[1] * (pc[1] - iref[1]) + pl.normal[2] * (pc[2] - iref[2]);
              printed.push(aw < 0 ? [-n[0], -n[1], -n[2]] : n);
            }
          });
          if (tucks.length) {
            tucks.sort(function (a, b) { return b.z - a.z; });
            openYaw = Math.atan2(tucks[0].n[1], tucks[0].n[0]);
          } else if (printed.length) {
            openYaw = Math.atan2(printed[0][1], printed[0][0]);
          }
        } catch (e0) { openYaw = null; }
      } catch (e) { /* keep empty signs */ }
      this.fold = prevFold;
      this.faceOuterSign = signs;
      this.panelBasis = basis;
      var prevOpen = (this.openYaw == null) ? -Math.PI / 2 : this.openYaw;
      this.openYaw = (openYaw == null) ? -Math.PI / 2 : openYaw;
      this.yaw += (this.openYaw - prevOpen);
    }
    this.draw();
  };

  // Panel design basis for one closed-state face: for both sides (outer / inner) compute the 2×2
  // matrix M so that design (right, down) -> flat-sheet (x, y) and the design reads upright when
  // that side is viewed in its natural pose (outside, box upright).
  FoldView.prototype._buildPanelBasis = function (pl, centroid, osign) {
    var f = pl.face;
    if (!f || !f.poly || f.poly.length < 3) return null;
    var fi = pl.fi;
    var fp = this._faceProjector(fi);
    var poly = f.poly;
    // flat-sheet polygon (sheet y = -model y)
    var sheet = poly.map(function (pt) { return [pt[0], -pt[1]]; });
    // reference point = sheet bbox centre (NOT the vertex average: a notched / rounded face has
    // many vertices clustered on the cut edge, which would skew the design frame off the panel)
    var sref = [0, 0];
    var sx0 = Infinity, sx1 = -Infinity, sy0 = Infinity, sy1 = -Infinity;
    sheet.forEach(function (p) {
      if (p[0] < sx0) sx0 = p[0]; if (p[0] > sx1) sx1 = p[0];
      if (p[1] < sy0) sy0 = p[1]; if (p[1] > sy1) sy1 = p[1];
    });
    sref[0] = (sx0 + sx1) / 2; sref[1] = (sy0 + sy1) / 2;
    // sheet -> world axes from three non-collinear polygon vertices (affine face map)
    var i1 = -1, i2 = -1;
    for (var i = 1; i < poly.length; i++) {
      if (Math.abs(poly[i][0] - poly[0][0]) + Math.abs(poly[i][1] - poly[0][1]) > 1e-6) { i1 = i; break; }
    }
    if (i1 < 0) return null;
    for (var j = 1; j < poly.length; j++) {
      if (j === i1) continue;
      var detp = (poly[i1][0] - poly[0][0]) * (poly[j][1] - poly[0][1]) - (poly[i1][1] - poly[0][1]) * (poly[j][0] - poly[0][0]);
      if (Math.abs(detp) > 1e-6) { i2 = j; break; }
    }
    if (i2 < 0) return null;
    var W0 = fp(poly[0]), W1 = fp(poly[i1]), W2 = fp(poly[i2]);
    var u0 = poly[i1][0] - poly[0][0], u1 = poly[i1][1] - poly[0][1];
    var v0 = poly[i2][0] - poly[0][0], v1 = poly[i2][1] - poly[0][1];
    var det = u0 * v1 - u1 * v0;
    var eX = [], eYm = [];
    for (var k = 0; k < 3; k++) {
      var U = W1[k] - W0[k], V = W2[k] - W0[k];
      eX.push((U * v1 - V * u1) / det);
      eYm.push((V * u0 - U * v0) / det);
    }
    var eY = [-eYm[0], -eYm[1], -eYm[2]];  // sheet +y (down) direction in world at the closed state
    var nOut = [pl.normal[0] * osign, pl.normal[1] * osign, pl.normal[2] * osign];
    function cross(a, b) { return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]; }
    function dot(a, b) { return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]; }
    function norm(a) { var l = Math.sqrt(dot(a, a)) || 1; return [a[0] / l, a[1] / l, a[2] / l]; }
    var out = {};
    var sides = ['outer', 'inner'];
    for (var si = 0; si < 2; si++) {
      var side = sides[si];
      var right, up;
      if (Math.abs(nOut[2]) < 0.75) {
        // wall-like: box upright = +z; the viewer looks along -nOut (outer) or +nOut (inner)
        var fwd = side === 'outer' ? [-nOut[0], -nOut[1], -nOut[2]] : [nOut[0], nOut[1], nOut[2]];
        right = norm(cross(fwd, [0, 0, 1]));
        up = norm(cross(right, fwd));
      } else if (nOut[2] > 0) {
        if (side === 'outer') { right = [1, 0, 0]; up = [0, 1, 0]; }
        else {
          // inside of the lid/top: design top points from the hinge toward the free edge, so it
          // reads upright when the lid swings open toward the viewer.
          up = [0, -1, 0];
          if (f.hinge) {
            var hm = [(f.hinge.a[0] + f.hinge.b[0]) / 2, (f.hinge.a[1] + f.hinge.b[1]) / 2];
            var hw = fp(hm);
            var dir = [centroid[0] - hw[0], centroid[1] - hw[1], 0];
            var dl = Math.sqrt(dot(dir, dir));
            if (dl > 1e-6) up = [dir[0] / dl, dir[1] / dl, 0];
          }
          right = norm(cross([0, 0, 1], up));
        }
      } else {
        right = [1, 0, 0]; up = [0, 1, 0];
      }
      var down = [-up[0], -up[1], -up[2]];
      var a1 = dot(eX, right), a2 = dot(eX, down), b1 = dot(eY, right), b2 = dot(eY, down);
      // M (design -> sheet): sheet_x = a1*u + a2*v ; sheet_y = b1*u + b2*v
      var M = [a1, a2, b1, b2];
      // design bbox of this face polygon (design = M^T · (sheet - sref))
      var u0d = Infinity, u1d = -Infinity, v0d = Infinity, v1d = -Infinity;
      sheet.forEach(function (p) {
        var rx = p[0] - sref[0], ry = p[1] - sref[1];
        var du = a1 * rx + b1 * ry, dv = a2 * rx + b2 * ry;
        if (du < u0d) u0d = du; if (du > u1d) u1d = du;
        if (dv < v0d) v0d = dv; if (dv > v1d) v1d = dv;
      });
      out[side] = {
        M: M, ref: sref, u0: u0d, v0: v0d,
        dw: Math.max(1e-6, u1d - u0d), dh: Math.max(1e-6, v1d - v0d)
      };
    }
    return out;
  }; 

  FoldView.prototype.setFold = function (v) {
    if (this._foldAnim) { cancelAnimationFrame(this._foldAnim); this._foldAnim = 0; }
    this.fold = Math.max(0, Math.min(1, v)); this.draw();
  };
  FoldView.prototype.setMaterial = function (m) {
    this.material = m;
    if (MATERIALS[m]) { this.outerColor = MATERIALS[m].slice(); this.innerColor = MATERIALS[m].slice(); }
    this.draw();
  };
  // Outside / inside finish + gloss: { outer: '#hex', inner: '#hex', gloss: 0..1 }
  FoldView.prototype.setFinish = function (f) {
    if (!f) return;
    if (f.outer) this.outerColor = hexToRgb(f.outer);
    if (f.inner) this.innerColor = hexToRgb(f.inner);
    if (f.gloss != null) this.gloss = clamp(f.gloss, 0, 1);
    this.draw();
  };
  FoldView.prototype.setPanelDesign = function (d) { this.design = d || null; this.draw(); };
  FoldView.prototype.setAccent = function (hex) { this.accent = hex; this.draw(); };
  FoldView.prototype.setLabel = function (img) { this.labelImg = img; this.draw(); };

  // Studio controls: { backdrop, lighting, sheen, foil, texture, corrugated, fluteEdge }
  FoldView.prototype.setStudio = function (o) {
    if (!o) return;
    if (o.backdrop && BACKDROPS[o.backdrop]) this.backdrop = o.backdrop;
    if (o.lighting && LIGHTING[o.lighting]) this.lighting = o.lighting;
    if (o.texture) this.texture = o.texture;
    if (o.sheen && SHEENS[o.sheen]) {
      this.sheen = o.sheen;
      this.gloss = SHEENS[o.sheen].gloss;
      this.foil = SHEENS[o.sheen].foil;
    }
    if (o.foil !== undefined) this.foil = o.foil || null;
    if (o.gloss != null && !o.sheen) this.gloss = clamp(o.gloss, 0, 1);
    if (o.corrugated != null) this.corrugated = !!o.corrugated;
    if (o.fluteEdge != null) this.fluteEdge = !!o.fluteEdge;
    this.draw();
  };

  // Board thickness / family from the server doc (doc.board): drives the extruded panel slab.
  FoldView.prototype.setBoard = function (b) {
    if (!b) return;
    var t = Number(b.t);
    if (isFinite(t) && t > 0) this.boardT = clamp(t, 0.1, 12);
    if (b.family) this.boardFamily = String(b.family);
    this.draw();
  };
  // Snap-in plastic carry handle mounted through the top slot cutout (3D mockup only).
  FoldView.prototype.setCarryHandle = function (v) {
    var nv = (v === 'white' || v === 'black' || v === 'clear') ? v : 'none';
    if (this.carryHandle === nv) return;
    this.carryHandle = nv;
    this.draw();
  };

  // Insert / divider hint: server-built polygons in the closed-box world frame.
  FoldView.prototype.setInsertHint = function (hint) { this.insertHint = hint || null; this.draw(); };
  FoldView.prototype.setShowInsertHint = function (on) { this.showInsertHint = !!on; this.draw(); };

  // Procedural board texture tiles (128 px, cached): fibres / pulp flecks / crisp coated white.
  FoldView.prototype._textureTile = function (kind) {
    if (!kind || kind === 'custom') return null;
    if (this._texTiles[kind]) return this._texTiles[kind];
    var sz = 128;
    var cv = document.createElement('canvas');
    cv.width = sz; cv.height = sz;
    var x = cv.getContext('2d');
    if (kind === 'coated_white') {
      x.fillStyle = 'rgba(255,255,255,0.05)'; x.fillRect(0, 0, sz, sz);
      for (var i = 0; i < 26; i++) {
        x.fillStyle = 'rgba(170,182,196,0.05)';
        x.fillRect((i * 53) % sz, (i * 29) % sz, 2, 2);
      }
    } else if (kind === 'recycled') {
      for (var r = 0; r < 240; r++) {
        var rx = (r * 37 + 11) % sz, ry = (r * 61 + 7) % sz;
        var dark = r % 3 !== 0;
        x.fillStyle = dark ? 'rgba(84,72,56,' + (0.14 + (r % 5) * 0.035).toFixed(3) + ')' : 'rgba(245,238,224,0.32)';
        var w = r % 7 === 0 ? 3 : (r % 3 === 0 ? 2 : 1);
        x.fillRect(rx, ry, w, w);
      }
      for (var f = 0; f < 40; f++) {
        x.strokeStyle = 'rgba(96,78,54,0.18)'; x.lineWidth = 0.7;
        var fx = (f * 47) % sz, fy = (f * 73) % sz;
        x.beginPath(); x.moveTo(fx, fy); x.lineTo(fx + 5 + (f % 5), fy + (f % 3) - 1); x.stroke();
      }
    } else if (kind === 'matte_black') {
      for (var b = 0; b < 160; b++) {
        x.fillStyle = 'rgba(255,255,255,' + (0.018 + (b % 4) * 0.006).toFixed(3) + ')';
        x.fillRect((b * 43 + 3) % sz, (b * 71 + 5) % sz, 1, 1);
      }
    } else {
      // kraft / uncoated_kraft: warm fibrous grain + pulp flecks (tasteful, never speckled)
      var strong = kind === 'uncoated_kraft';
      var nFib = strong ? 150 : 104;
      for (var k = 0; k < nFib; k++) {
        var px = (k * 41 + 9) % sz, py = (k * 67 + 3) % sz;
        x.strokeStyle = (k % 4 === 0 ? 'rgba(255,246,228,' : 'rgba(104,70,38,') + (strong ? 0.11 : 0.075) + ')';
        x.lineWidth = k % 5 === 0 ? 1.05 : 0.6;
        var ang = (k % 3 === 0) ? 0.22 : ((k % 3 === 1) ? -0.28 : 0.04);
        var len = 4.5 + (k % 7);
        x.beginPath(); x.moveTo(px, py);
        x.lineTo(px + Math.cos(ang) * len, py + Math.sin(ang) * len); x.stroke();
      }
      // soft pulp specks (low contrast, rounded) keep the cardboard matte and tactile
      for (var sp = 0; sp < 26; sp++) {
        var sx = (sp * 57 + 21) % sz, sy = (sp * 29 + 17) % sz;
        x.fillStyle = sp % 2 ? 'rgba(92,62,34,0.06)' : 'rgba(255,240,214,0.055)';
        x.beginPath(); x.ellipse(sx, sy, 1.4 + (sp % 3) * 0.5, 0.75 + (sp % 2) * 0.4, (sp % 5) * 0.4, 0, Math.PI * 2); x.fill();
      }
    }
    this._texTiles[kind] = cv;
    return cv;
  };

  FoldView.prototype._drawBackdrop = function (ctx, w, h) {
    var bd = BACKDROPS[this.backdrop] || BACKDROPS.warm;
    var g = ctx.createLinearGradient(0, 0, w * 0.25, h);
    for (var i = 0; i < bd.stops.length; i++) g.addColorStop(bd.stops[i][0], bd.stops[i][1]);
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, w, h);
    if (this.backdrop === 'dark') {
      var rg = ctx.createRadialGradient(w * 0.5, h * 0.42, Math.min(w, h) * 0.08, w * 0.5, h * 0.45, Math.max(w, h) * 0.72);
      rg.addColorStop(0, 'rgba(92,104,120,0.42)');
      rg.addColorStop(0.55, 'rgba(32,38,46,0.18)');
      rg.addColorStop(1, 'rgba(0,0,0,0.45)');
      ctx.fillStyle = rg; ctx.fillRect(0, 0, w, h);
    } else if (this.backdrop === 'kraftdesk') {
      ctx.save();
      for (var k = 0; k < 46; k++) {
        ctx.strokeStyle = (k % 3 === 0) ? 'rgba(255,240,212,0.10)' : 'rgba(90,58,24,0.08)';
        ctx.lineWidth = 0.8;
        var yy = (k * 37) % h;
        ctx.beginPath(); ctx.moveTo(0, yy); ctx.lineTo(w, yy + ((k % 5) - 2)); ctx.stroke();
      }
      ctx.restore();
    } else if (this.backdrop === 'white') {
      ctx.strokeStyle = 'rgba(190,198,208,0.35)'; ctx.lineWidth = 1;
      ctx.beginPath(); ctx.moveTo(0, h * 0.72); ctx.lineTo(w, h * 0.72); ctx.stroke();
    }
  };

  // Subtle ribbed flute edges for corrugated board: short inward ticks along every face edge.
  FoldView.prototype._drawFluteEdges = function (ctx, pts, isOuter) {
    if (!pts || pts.length < 3) return;
    var cx = 0, cy = 0;
    for (var i = 0; i < pts.length; i++) { cx += pts[i][0]; cy += pts[i][1]; }
    cx /= pts.length; cy /= pts.length;
    ctx.save();
    ctx.strokeStyle = isOuter ? 'rgba(74,48,20,0.20)' : 'rgba(74,48,20,0.13)';
    ctx.lineWidth = 0.8;
    ctx.lineCap = 'round';
    for (var e = 0; e < pts.length; e++) {
      var a = pts[e], b = pts[(e + 1) % pts.length];
      var dx = b[0] - a[0], dy = b[1] - a[1];
      var len = Math.sqrt(dx * dx + dy * dy);
      if (len < 10) continue;
      var mx = (a[0] + b[0]) / 2 - cx, my = (a[1] + b[1]) / 2 - cy;
      // inward normal: perpendicular to the edge, pointing toward the face centroid
      var nx = -dy / len, ny = dx / len;
      if (nx * mx + ny * my < 0) { nx = -nx; ny = -ny; }
      var step = 5.2;
      var tick = Math.min(4.2, step * 0.72);
      ctx.beginPath();
      for (var d = step * 0.5; d < len; d += step) {
        var px = a[0] + dx * d / len, py = a[1] + dy * d / len;
        ctx.moveTo(px, py); ctx.lineTo(px + nx * tick, py + ny * tick);
      }
      ctx.stroke();
    }
    ctx.restore();
  };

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

  // Camera presets are anchored to the model's opening side (openYaw): Front = opening side,
  // Iso = opening side swung 35° for a three-quarter view, Back/Side/Top follow the same frame.
  FoldView.prototype._presetAngles = function (name) {
    var base = (this.openYaw == null) ? -Math.PI / 2 : this.openYaw;
    if (name === 'front') return { yaw: base, pitch: 0.10 };
    if (name === 'back') return { yaw: base + Math.PI, pitch: 0.10 };
    if (name === 'side') return { yaw: base + Math.PI / 2, pitch: 0.10 };
    if (name === 'top') return { yaw: base, pitch: 1.45 };
    if (name === 'reset') return { yaw: base + 0.62, pitch: 0.52, zoom: 1 };
    if (name === 'iso') return { yaw: base + 0.62, pitch: 0.52 };
    return null;
  };

  // Camera presets: jump (or smoothly glide) to Iso / Front / Back / Top / Side / Reset.
  FoldView.prototype.setPreset = function (name, animate) {
    var p = this._presetAngles(name) || CAM_PRESETS[name] || CAM_PRESETS.iso;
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

  // Free 3D mockup PNG: re-render the current angle / fold / finish / panel design into a fresh 2×
  // canvas with a clean paper background, then hand back a PNG blob. Nothing leaves the browser.
  FoldView.prototype.exportPNG = function () {
    var cw = Math.max(480, Math.round(this._w || this.canvas.clientWidth || 800));
    var ch = Math.max(360, Math.round(this._h || this.canvas.clientHeight || 470));
    var sc = 2;
    var off = document.createElement('canvas');
    off.width = Math.round(cw * sc);
    off.height = Math.round(ch * sc);
    var octx = off.getContext('2d');
    var saveCtx = this.ctx, saveW = this._w, saveH = this._h;
    octx.setTransform(sc, 0, 0, sc, 0, 0);
    this.ctx = octx; this._w = cw; this._h = ch;
    try {
      this.draw();
      octx.save();
      octx.globalCompositeOperation = 'destination-over';
      this._drawBackdrop(octx, cw, ch);
      octx.restore();
      octx.save();
      octx.font = '600 11px -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Arial, sans-serif';
      octx.fillStyle = 'rgba(27,42,51,0.55)';
      octx.textAlign = 'right';
      octx.fillText('ParcelDie · 3D mockup', cw - 12, ch - 10);
      octx.restore();
    } finally {
      this.ctx = saveCtx; this._w = saveW; this._h = saveH;
    }
    this.draw();
    var self = this;
    // Hold a reference to the off-screen canvas until the PNG is encoded.
    this._exportKeep = off;
    return canvasToPngBlob(off).then(function (blob) { self._exportKeep = null; return blob; });
  };

  // Deterministic PNG encoding: toDataURL is synchronous (no async encoder queue that can stall
  // when called from a click handler); toBlob stays as a fallback for very large canvases.
  function canvasToPngBlob(cv) {
    try {
      var url = cv.toDataURL('image/png');
      var b64 = url.slice(url.indexOf(',') + 1);
      var bin = atob(b64);
      var len = bin.length;
      var bytes = new Uint8Array(len);
      for (var i = 0; i < len; i++) bytes[i] = bin.charCodeAt(i);
      return Promise.resolve(new Blob([bytes], { type: 'image/png' }));
    } catch (e) {
      return new Promise(function (resolve) {
        if (cv.toBlob) cv.toBlob(function (blob) { resolve(blob); }, 'image/png');
        else resolve(null);
      });
    }
  }

  function roundRectPath(ctx, x, y, w, h, r) {
    ctx.beginPath();
    ctx.moveTo(x + r, y);
    ctx.arcTo(x + w, y, x + w, y + h, r);
    ctx.arcTo(x + w, y + h, x, y + h, r);
    ctx.arcTo(x, y + h, x, y, r);
    ctx.arcTo(x, y, x + w, y, r);
    ctx.closePath();
  }

  // Render one tile with temporary camera / fold state into an off-screen canvas.
  FoldView.prototype._renderTile = function (tw, th, yaw, pitch, foldV, zoom) {
    var off = document.createElement('canvas');
    off.width = tw; off.height = th;
    var octx = off.getContext('2d');
    var saveCtx = this.ctx, saveW = this._w, saveH = this._h;
    var sYaw = this.yaw, sPitch = this.pitch, sFold = this.fold, sZoom = this.zoom;
    this.ctx = octx; this._w = tw; this._h = th;
    this.yaw = yaw; this.pitch = pitch; this.fold = foldV; this.zoom = zoom;
    try {
      this.draw();
      // composite the studio backdrop behind the transparent render (the live canvas stays clear)
      var bg = document.createElement('canvas'); bg.width = tw; bg.height = th;
      var bctx = bg.getContext('2d');
      this._drawBackdrop(bctx, tw, th);
      octx.save();
      octx.globalCompositeOperation = 'destination-over';
      octx.drawImage(bg, 0, 0);
      octx.restore();
    } finally {
      this.ctx = saveCtx; this._w = saveW; this._h = saveH;
      this.yaw = sYaw; this.pitch = sPitch; this.fold = sFold; this.zoom = sZoom;
    }
    return off;
  };

  // Free 2×2 studio presentation sheet: Iso Closed · Open 55% · Front · Top (no internal dimensions).
  FoldView.prototype.renderMockupSheet = function (opts) {
    opts = opts || {};
    var TW = 760, TH = 520, PAD = 24, GAP = 16, HEAD = 58, FOOT = 30;
    var W = PAD * 2 + TW * 2 + GAP, H = PAD + HEAD + TH * 2 + GAP + FOOT;
    var out = document.createElement('canvas');
    out.width = W; out.height = H;
    var ctx = out.getContext('2d');
    ctx.fillStyle = '#f6f2e9'; ctx.fillRect(0, 0, W, H);
    ctx.fillStyle = '#1b2a33';
    ctx.font = '800 26px -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Arial, sans-serif';
    ctx.textAlign = 'left'; ctx.textBaseline = 'middle';
    ctx.fillText(opts.title || 'ParcelDie · Studio Mockup Sheet', PAD, PAD + 20);
    ctx.font = '600 13px -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Arial, sans-serif';
    ctx.fillStyle = '#5d6b75';
    ctx.textAlign = 'right';
    ctx.fillText(opts.subtitle || 'Free preview · procedural mockup', W - PAD, PAD + 22);
    var tiles = [
      { label: 'Iso Closed', yaw: -0.72, pitch: 0.52, fold: 1 },
      { label: 'Open 55%', yaw: -0.62, pitch: 0.62, fold: 0.55 },
      { label: 'Front', yaw: -Math.PI / 2, pitch: 0.10, fold: 1 },
      { label: 'Top', yaw: -Math.PI / 2, pitch: 1.45, fold: 1 }
    ];
    var self = this;
    tiles.forEach(function (t, i) {
      var col = i % 2, row = Math.floor(i / 2);
      var x = PAD + col * (TW + GAP), y = PAD + HEAD + row * (TH + GAP);
      var tile = self._renderTile(TW, TH, t.yaw, t.pitch, t.fold, 1);
      ctx.save();
      roundRectPath(ctx, x, y, TW, TH, 14);
      ctx.clip();
      ctx.drawImage(tile, x, y, TW, TH);
      ctx.restore();
      ctx.save();
      var label = t.label;
      ctx.font = '700 14px -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Arial, sans-serif';
      var tw = ctx.measureText(label).width + 22;
      ctx.fillStyle = 'rgba(27,42,51,0.78)';
      roundRectPath(ctx, x + 16, y + 16, tw, 28, 14); ctx.fill();
      ctx.fillStyle = '#fff'; ctx.textAlign = 'left'; ctx.textBaseline = 'middle';
      ctx.fillText(label, x + 27, y + 31);
      ctx.restore();
    });
    ctx.fillStyle = '#5d6b75';
    ctx.font = '500 12px -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Arial, sans-serif';
    ctx.textAlign = 'left'; ctx.textBaseline = 'middle';
    ctx.fillText('ParcelDie · right-sized boxes, folded in your browser · no dimensions drawn on mockups', PAD, H - PAD - 4);
    this._sheetKeep = out;
    var keepSelf = this;
    return canvasToPngBlob(out).then(function (blob) { keepSelf._sheetKeep = null; return blob; });
  };

  // Fold a point given in a face's flat (y-up) coordinates into raw world space
  // (hinge chain rotated by the current fold, part offset applied).
  FoldView.prototype._rawPoint = function (fi, pt) {
    var f = this.model.faces[fi];
    var chain = this.chains[fi];
    var s = this.fold;
    var off = partOffsetAt(this.byPart && this.byPart[f.part], s);
    var p = [pt[0], pt[1], 0];
    for (var i = 0; i < chain.length; i++) {
      var hg = chain[i];
      // staggered hinge windows give a sequential fold (side flaps -> walls -> lid -> tuck);
      // hinges without fold_s / fold_e keep local = s
      var local = (hg.fe <= hg.fs) ? s : Math.max(0, Math.min(1, (s - hg.fs) / (hg.fe - hg.fs)));
      p = rotHinge(p, hg.a, hg.b, hg.angle * local);
    }
    p[0] += off[0]; p[1] += off[1]; p[2] += off[2];
    return p;
  };

  // The stored `nudge` is authored for the fully folded face. Carry it rigidly with the face's
  // hinge chain at every fold state so it stays on the panel's thickness axis instead of
  // sliding sideways into its neighbour while the face is still rotating.
  FoldView.prototype._nudgeVec = function (fi) {
    var f = this.model.faces[fi];
    if (!f.nudge) return [0, 0, 0];
    var chain = this.chains[fi] || [];
    var v = [f.nudge[0], f.nudge[1], f.nudge[2]];
    var i;
    for (i = chain.length - 1; i >= 0; i--) v = rotVec(v, chain[i].a, chain[i].b, -chain[i].angle);
    var s = this.fold;
    for (i = 0; i < chain.length; i++) {
      var hg = chain[i];
      var local = (hg.fe <= hg.fs) ? s : Math.max(0, Math.min(1, (s - hg.fs) / (hg.fe - hg.fs)));
      v = rotVec(v, hg.a, hg.b, hg.angle * local);
    }
    return [v[0] * s, v[1] * s, v[2] * s];
  };

  // Presentation transform: base on the floor (z = 0), lid/top facing up (+z) and the printed
  // FRONT panel toward -y (the Front camera). Flat-ready models pass through untouched.
  // Tube models (upAxis 'y') are laid out with the box height along the flat sheet's y axis:
  // the blank lies flat at 0%, stands upright as soon as folding starts (first 6% of the
  // slider), and then folds like a real box with its lid / top flaps opening upward.
  FoldView.prototype._toWorld = function (p) {
    var tilt = this.tiltX || 0;
    if (tilt) {
      // tapered / wrapped shapes: level the rim plane about the model x axis first
      var ct = Math.cos(tilt), st = Math.sin(tilt);
      p = [p[0], p[1] * ct - p[2] * st, p[1] * st + p[2] * ct];
    }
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
      var nv = this._nudgeVec(fi);
      out[0] += nv[0]; out[1] += nv[1]; out[2] += nv[2];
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
        var nv = self._nudgeVec(fi);
        for (var kn = 0; kn < pts.length; kn++) {
          pts[kn] = [pts[kn][0] + nv[0], pts[kn][1] + nv[1], pts[kn][2] + nv[2]];
        }
      }
      var wpts = pts.map(function (p) { return self._toWorld(p); });
      out.push({ pts: wpts, normal: newellNormal(wpts), face: f, part: f.part, fi: fi });
    });
    return out;
  };

  // Auto-centre and auto-fit the camera to the actual vertices of the current fold state,
  // so flat (0%), half (50%) and closed (100%) all sit comfortably inside the canvas.
  FoldView.prototype._camera = function (polys, extraPts) {
    var w = this._w || 800, h = this._h || 440;
    var cy = Math.cos(this.yaw), sy = Math.sin(this.yaw);
    var cp = Math.cos(this.pitch), sp = Math.sin(this.pitch);
    var d = [cp * cy, cp * sy, sp];
    var r = [-sy, cy, 0];
    var u = [-sp * cy, -sp * sy, cp];

    var minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity, minZ = Infinity, maxZ = -Infinity;
    var verts = [];
    var vpolys = (polys || []).slice();
    if (extraPts && extraPts.length) vpolys.push({ pts: extraPts });
    vpolys.forEach(function (pl) {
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

  // Map a per-panel texture (transparent canvas with the panel's text + logo, authored upright for
  // the folded box) onto one rig face through the face's design basis, subdividing it into affine
  // cells (same idea as the artwork wrap).
  FoldView.prototype._drawPanelTexture = function (ctx, cam, d, tex) {
    var f = d.face;
    if (!f || !f.poly || f.poly.length < 3) return;
    var fp = this._faceProjector(d.fi);
    var iw = tex.width || 1, ih = tex.height || 1;
    var basis = this.panelBasis && this.panelBasis[f.id] && this.panelBasis[f.id][d.sideKey];
    var offv = d.nVis ? vScale(d.nVis, d.slabH || 0) : [0, 0, 0];
    function project(t, v) {
      if (basis) {
        var M = basis.M, u = basis.u0 + t * basis.dw, vv = basis.v0 + v * basis.dh;
        var sx = basis.ref[0] + M[0] * u + M[1] * vv;
        var sy = basis.ref[1] + M[2] * u + M[3] * vv;
        return cam.project(vAdd(fp([sx, -sy]), offv));
      }
      // fallback (no basis): flat-sheet coordinates, mirrored when the sheet winding faces the camera
      var x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
      for (var i = 0; i < f.poly.length; i++) {
        var x = f.poly[i][0], y = -f.poly[i][1];
        if (x < x0) x0 = x; if (x > x1) x1 = x;
        if (y < y0) y0 = y; if (y > y1) y1 = y;
      }
      return cam.project(vAdd(fp([x0 + t * (x1 - x0), -(y0 + v * (y1 - y0))]), offv));
    }
    var nu = 3, nv = 3;
    ctx.save();
    ctx.imageSmoothingEnabled = true;
    for (var iu = 0; iu < nu; iu++) {
      for (var iv = 0; iv < nv; iv++) {
        var ta = iu / nu, tb = (iu + 1) / nu, va = iv / nv, vb = (iv + 1) / nv;
        var PA = project(ta, va), PB = project(tb, va), PC = project(ta, vb);
        var sx = ta * iw, sy = va * ih, sw = (tb - ta) * iw, sh = (vb - va) * ih;
        if (sw <= 0.01 || sh <= 0.01) continue;
        ctx.save();
        ctx.transform(1, 0, 0, 1, PA[0], PA[1]);
        ctx.transform((PB[0] - PA[0]) / sw, (PB[1] - PA[1]) / sw,
                      (PC[0] - PA[0]) / sh, (PC[1] - PA[1]) / sh, 0, 0);
        try { ctx.drawImage(tex, sx, sy, sw, sh, 0, 0, sw, sh); } catch (err) { /* ignore */ }
        ctx.restore();
      }
    }
    ctx.restore();
  };

  // Pillow boxes are a curved mesh of quads with no rigid faces: stretch the panel texture over each
  // quad using its (p, q) grid coordinates.
  FoldView.prototype._drawPillowTexture = function (ctx, cam, d, tex) {
    var q = d.pillow;
    if (!q || !d.proj || d.proj.length < 4) return;
    var sign = q.sign;
    var iw = tex.width || 1, ih = tex.height || 1;
    // quad corners: C00(p0,q0), C10(p1,q0), C01(p0,q1), C11(p1,q1)
    var C00, C10, C01, C11;
    if (sign > 0) { C00 = d.proj[0]; C01 = d.proj[1]; C11 = d.proj[2]; C10 = d.proj[3]; }
    else { C10 = d.proj[0]; C11 = d.proj[1]; C01 = d.proj[2]; C00 = d.proj[3]; }
    function adet(A, B, C) { return (B[0] - A[0]) * (C[1] - A[1]) - (B[1] - A[1]) * (C[0] - A[0]); }
    // candidate 1: texture left -> right runs p0 -> p1 ; candidate 2: mirrored (p1 -> p0)
    var cands = [
      { A: C00, B: C10, C: C01, flip: false },
      { A: C10, B: C00, C: C11, flip: true }
    ];
    var pick = cands[0];
    if (adet(cands[0].A, cands[0].B, cands[0].C) < 0) pick = cands[1];
    var ta = q.p0, tb = q.p1;
    var va = q.q0, vb = q.q1;
    var sx = ta * iw, sy = va * ih, sw = (tb - ta) * iw, sh = (vb - va) * ih;
    if (sw <= 0.01 || sh <= 0.01) return;
    ctx.save();
    ctx.imageSmoothingEnabled = true;
    ctx.transform(1, 0, 0, 1, pick.A[0], pick.A[1]);
    ctx.transform((pick.B[0] - pick.A[0]) / sw, (pick.B[1] - pick.A[1]) / sw,
                  (pick.C[0] - pick.A[0]) / sh, (pick.C[1] - pick.A[1]) / sh, 0, 0);
    try { ctx.drawImage(tex, sx, sy, sw, sh, 0, 0, sw, sh); } catch (err) { /* ignore */ }
    ctx.restore();
  };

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
    var offA = d.nVis ? vScale(d.nVis, d.slabH || 0) : [0, 0, 0];
    function wmap(pt) { return cam.project(vAdd(fp(pt), offA)); }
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
        var PA = wmap(A), PB = wmap(B), PC = wmap(C);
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

  // ---- Realism: board-thickness slab geometry & tactile shading helpers ----------------

  // Snap-in plastic carry handle anchor (server model.carryHandle) for the current fold state.
  FoldView.prototype._carryHandleInfo = function () {
    if (!this.model || this.model.type !== 'rig') return null;
    if (this.carryHandle === 'none') return null;
    var ch = this.model.carryHandle;
    if (!ch) return null;
    if (ch.style && ch.style !== this.carryHandle) return null;
    var fi = -1, fi2 = -1;
    for (var i = 0; i < this.model.faces.length; i++) {
      if (this.model.faces[i].id === ch.face) fi = i;
      if (ch.face2 && this.model.faces[i].id === ch.face2) fi2 = i;
    }
    if (fi < 0) return null;
    return { fi: fi, fi2: fi2, faceId: ch.face, face2Id: ch.face2 || null,
      cx: ch.cx, cy: ch.cy, w: ch.w, h: ch.h, style: this.carryHandle,
      cx2: ch.cx2, cy2: ch.cy2, w2: ch.w2, h2: ch.h2,
      mount: ch.mount || 'slot', span: ch.span, holeW: ch.hole_w, barH: ch.bar_h,
      slotW: ch.slot_w, slotH: ch.slot_h, drop: ch.drop, exitFace: ch.exit_face };
  };

  // World-space frame of the handle's host panel: origin at the slot centre, ex along the slot
  // long axis (face local +x), ey across it, nOut the panel's outer normal. Everything is mapped
  // through _faceProjector so the handle folds with the lid and follows handle_x / handle_y / W.
  // When the model carries a vertical twin (face2: lid slot + front-wall lock hole directly below),
  // the frame also holds the second foot and the arch axis (ax) between the two feet.
  FoldView.prototype._carryHandleFrame = function (info) {
    var fi = info.fi, face = this.model.faces[fi];
    if (!face) return null;
    var fp = this._faceProjector(fi);
    var C = fp([info.cx, info.cy]);
    var ex = vNorm(vSub(fp([info.cx + 1, info.cy]), C));
    var ey = vNorm(vSub(fp([info.cx, info.cy + 1]), C));
    var n = newellNormal(face.poly.map(function (pt) { return fp(pt); }));
    var os = (this.faceOuterSign && this.faceOuterSign[fi]) || 1;
    var nOut = vScale(n, os);
    if (info.fi2 >= 0 && info.cx2 != null) {
      var face2 = this.model.faces[info.fi2];
      if (!face2) return null;
      var fp2 = this._faceProjector(info.fi2);
      var C2 = fp2([info.cx2, info.cy2]);
      var ex2 = vNorm(vSub(fp2([info.cx2 + 1, info.cy2]), C2));
      var ey2 = vNorm(vSub(fp2([info.cx2, info.cy2 + 1]), C2));
      var n2 = newellNormal(face2.poly.map(function (pt) { return fp2(pt); }));
      var os2 = (this.faceOuterSign && this.faceOuterSign[info.fi2]) || 1;
      var nOut2 = vScale(n2, os2);
      var eAB = vSub(C2, C);
      var dist = vLen(eAB);
      if (dist < 0.5) return null;
      var ax = vScale(eAB, 1 / dist);
      var avgN = vNorm(vAdd(nOut, nOut2));
      var wid = vNorm(vCross(avgN, ax));
      return { cross: true, fi: fi, fi2: info.fi2, C: C, ex: ex, ey: ey, nOut: nOut,
        C2: C2, ex2: ex2, ey2: ey2, nOut2: nOut2, ax: ax, wid: wid, avgN: avgN, dist: dist,
        w: info.w, h: info.h, barH: info.barH, w2: info.w2, h2: info.h2, style: info.style,
        mount: info.mount || 'slot' };
    }
    return { fi: fi, C: C, ex: ex, ey: ey, nOut: nOut, w: info.w, h: info.h, barH: info.barH, style: info.style,
      mount: info.mount || 'slot', span: info.span, holeW: info.holeW,
      slotW: info.slotW, slotH: info.slotH, drop: info.drop || 0,
      exitFi: (info.exitFace ? this.model.faces.findIndex(function (f) { return f.id === info.exitFace; }) : -1) };
  };

  // Dimensions of the 5-panel double-lid handle: two locking feet in the inner-lid pin slots and
  // the strap legs rising straight up through the outer-lid euro dog-bone opening to an arch.
  FoldView.prototype._pinHandleDims = function (fr) {
    var span = (fr.span != null && fr.span > 0) ? fr.span : 55.5;
    var slotW = fr.slotW || 13.0, slotH = fr.slotH || 22.5;
    var barH = fr.barH || 22.0;
    return {
      span: span,
      footLen: clamp(slotW * 0.80, 5, 18),        // along the box length (ex)
      footWid: clamp(slotH * 0.76, 8, 26),        // across the depth (ey)
      sw: clamp(barH * 0.66, 8, 16),              // strap width — clears the dog-bone bar opening
      st: 2.6,                                     // strap thickness
      archH: clamp(span * 0.78, 22, 46),
      footTh: 2.2
    };
  };

  FoldView.prototype._carryHandleDims = function (w, holeH, holeW, spanOverride, mount, barH) {
    var bH = barH || holeH;
    var tabLen = clamp(w * 0.16, 10, 20);
    var tabW = clamp(bH + 5.4, 14, 34);
    if (mount === 'dual_lock') {
      // tabs seat into the two real lock holes: slightly smaller than the cut hole so the
      // pierced board rim stays visible around each locking foot
      if (holeW) tabLen = clamp(holeW * 0.74, 8, 24);
      tabW = clamp(holeH * 0.74, 8, 24);
    }
    var tabTh = 2.4;
    var span = (spanOverride != null) ? spanOverride : Math.max(8, w / 2 - tabLen * 0.52);
    var archH = clamp(w * 0.29, 20, 36);
    var sw = clamp(bH * 0.58, 8, 16);
    var st = 2.6;
    return { tabLen: tabLen, tabW: tabW, tabTh: tabTh, span: span, archH: archH, sw: sw, st: st };
  };

  // Extra world points fed to the camera fit so the rising arch is never clipped at the top.
  FoldView.prototype._carryHandleBounds = function (fr, hT) {
    var pts = [];
    if (fr.cross) {
      var archHc = clamp(fr.dist * 0.42, 16, 42);
      var swc = clamp((fr.barH || fr.h) * 0.6, 7, 12);
      for (var j = 0; j <= 8; j++) {
        var t = j / 8;
        var mid = vAdd(vScale(fr.C, 1 - t), vScale(fr.C2, t));
        var bulge = Math.pow(Math.max(0, Math.sin(Math.PI * t)), 0.62);
        var c = vAdd(mid, vScale(fr.avgN, hT + 2.0 + archHc * bulge + 2.6));
        pts.push(c);
        pts.push(vAdd(c, vScale(fr.wid, swc)));
        pts.push(vAdd(c, vScale(fr.wid, -swc)));
      }
      pts.push(fr.C); pts.push(fr.C2);
      return pts;
    }
    var dims = this._carryHandleDims(fr.w, fr.h, fr.holeW, fr.mount === 'dual_lock' ? fr.span : null, fr.mount, fr.barH);
    if (fr.mount === 'pin_slots') {
      var dp = this._pinHandleDims(fr);
      var z0p = (fr.drop || 0) + hT;
      for (var jp = 0; jp <= 8; jp++) {
        var uj = -1 + 2 * jp / 8;
        var zj = z0p + dp.archH * Math.pow(Math.max(0, 1 - uj * uj), 0.62);
        var xj = uj * dp.span;
        pts.push(vAdd(fr.C, vAdd(vAdd(vScale(fr.ex, xj), vScale(fr.ey, dp.sw / 2)), vScale(fr.nOut, zj + dp.st / 2))));
        pts.push(vAdd(fr.C, vAdd(vAdd(vScale(fr.ex, xj), vScale(fr.ey, -dp.sw / 2)), vScale(fr.nOut, zj + dp.st / 2))));
        pts.push(vAdd(fr.C, vAdd(vScale(fr.ex, xj), vScale(fr.nOut, 0.0))));
      }
      return pts;
    }
    var baseZ = hT + 0.18;
    for (var i = 0; i <= 6; i++) {
      var u = -1 + 2 * i / 6;
      var z = dims.archH * Math.pow(Math.max(0, 1 - u * u), 0.62);
      var cx = u * dims.span;
      pts.push(vAdd(fr.C, vAdd(vAdd(vScale(fr.ex, cx), vScale(fr.ey, dims.tabW / 2)), vScale(fr.nOut, baseZ + z + dims.st / 2))));
      pts.push(vAdd(fr.C, vAdd(vAdd(vScale(fr.ex, cx), vScale(fr.ey, -dims.tabW / 2)), vScale(fr.nOut, baseZ + z + dims.st / 2))));
      pts.push(vAdd(fr.C, vAdd(vScale(fr.ex, cx), vScale(fr.nOut, 0.05))));
    }
    return pts;
  };

  // Crease / fold ambient occlusion + a crisp scored groove along the shared hinge seam.
  FoldView.prototype._drawCreaseShade = function (ctx, cam, d, pxPerMm) {
    var f = d.face;
    if (!f || !f.hinge || !f.hinge.a || !f.hinge.b) return;
    var fp = this._faceProjector(d.fi);
    var nVis = d.nVis, off = d.slabH;
    function W(pt) {
      var q = fp(pt);
      return [q[0] + nVis[0] * off, q[1] + nVis[1] * off, q[2] + nVis[2] * off];
    }
    var A = cam.project(W(f.hinge.a)), B = cam.project(W(f.hinge.b));
    var dx = B[0] - A[0], dy = B[1] - A[1];
    var len = Math.sqrt(dx * dx + dy * dy);
    if (len < 1) return;
    ctx.save();
    ctx.beginPath();
    tracePoly(ctx, d.proj);
    for (var i = 0; i < d.holes.length; i++) tracePoly(ctx, d.holes[i].pts);
    try { ctx.clip('evenodd'); } catch (e) { ctx.beginPath(); tracePoly(ctx, d.proj); ctx.clip(); }
    var folded = this.fold > 0.015;
    var wPx = Math.max(1.5, (d.isOuter ? 2.4 : 3.4) * pxPerMm);
    for (var k = 1; k <= 4; k++) {
      ctx.beginPath(); ctx.moveTo(A[0], A[1]); ctx.lineTo(B[0], B[1]);
      ctx.lineWidth = wPx * 2 * k / 4;
      ctx.strokeStyle = 'rgba(20,15,10,' + ((d.isOuter ? 0.035 : 0.05) * k).toFixed(3) + ')';
      ctx.stroke();
    }
    ctx.beginPath(); ctx.moveTo(A[0], A[1]); ctx.lineTo(B[0], B[1]);
    ctx.lineWidth = folded ? 1.25 : 1.0;
    ctx.strokeStyle = folded ? 'rgba(16,12,8,0.42)' : 'rgba(40,30,20,0.20)';
    ctx.stroke();
    if (folded && d.isOuter) {
      var nx = -dy / len, ny = dx / len;
      ctx.beginPath();
      ctx.moveTo(A[0] + nx * 1.1, A[1] + ny * 1.1); ctx.lineTo(B[0] + nx * 1.1, B[1] + ny * 1.1);
      ctx.lineWidth = 0.8; ctx.strokeStyle = 'rgba(255,248,234,0.22)'; ctx.stroke();
    }
    ctx.restore();
  };

  // Extruded outer side-edge faces + inner cutout wall rims for one panel slab.
  // Corrugated boards show a fluted cross-section (alternating shadow/light ribs);
  // paperboard shows a clean raw paper-core edge.
  FoldView.prototype._drawSlabEdges = function (ctx, cam, d, LP, light, corr) {
    if (!d.face || d.slabH <= 0) return;
    var outerCol = this.outerColor || MATERIALS[this.material] || MATERIALS.kraft;
    var core = corr ? mixRgb(outerCol, [226, 198, 158], 0.62) : mixRgb(outerCol, [250, 245, 233], 0.66);
    var self = this;
    var nVis = d.nVis;
    var ribOK = corr && this.fluteEdge !== false;
    function shadeOf(en) {
      var s = LP.base + LP.gain * Math.max(0, vDot(en, light));
      return Math.max(LP.min, Math.min(LP.max, s));
    }
    function rgbStr(col, sh) {
      return 'rgb(' + Math.round(Math.min(255, col[0] * sh)) + ',' + Math.round(Math.min(255, col[1] * sh)) + ',' + Math.round(Math.min(255, col[2] * sh)) + ')';
    }
    function quadPath(pa, pb, pc, pd) {
      ctx.beginPath();
      ctx.moveTo(pa[0], pa[1]); ctx.lineTo(pb[0], pb[1]); ctx.lineTo(pc[0], pc[1]); ctx.lineTo(pd[0], pd[1]); ctx.closePath();
    }
    function ribs(aV, bV, aF, bF, len, strength) {
      var pitch = clamp((self.boardT || 3) * 1.75, 1.9, 7.5);
      var count = Math.floor(len / pitch);
      if (count > 44) { count = 44; pitch = len / count; }
      if (count < 1) return;
      for (var k = 0; k < count; k++) {
        var f = (k + 0.5) / count;
        var pV = [aV[0] + (bV[0] - aV[0]) * f, aV[1] + (bV[1] - aV[1]) * f, aV[2] + (bV[2] - aV[2]) * f];
        var pF = [aF[0] + (bF[0] - aF[0]) * f, aF[1] + (bF[1] - aF[1]) * f, aF[2] + (bF[2] - aF[2]) * f];
        var sV = cam.project(pV), sF = cam.project(pF);
        ctx.beginPath(); ctx.moveTo(sV[0], sV[1]); ctx.lineTo(sF[0], sF[1]);
        if (k % 2 === 0) { ctx.strokeStyle = 'rgba(70,45,20,' + (0.36 * strength).toFixed(3) + ')'; ctx.lineWidth = 0.9; }
        else { ctx.strokeStyle = 'rgba(255,240,214,' + (0.34 * strength).toFixed(3) + ')'; ctx.lineWidth = 0.7; }
        ctx.stroke();
      }
    }

    var n = d.surf.length, i;
    if (n < 3) return;
    var cent = [0, 0, 0];
    for (i = 0; i < n; i++) { cent[0] += d.surf[i][0]; cent[1] += d.surf[i][1]; cent[2] += d.surf[i][2]; }
    cent = vScale(cent, 1 / n);

    // ---- perimeter cut edges (outer side walls of the slab)
    for (i = 0; i < n; i++) {
      var aV = d.surf[i], bV = d.surf[(i + 1) % n], aF = d.far[i], bF = d.far[(i + 1) % n];
      var e = vSub(bV, aV);
      var el = vLen(e);
      if (el < 1e-5) continue;
      var mid = vScale(vAdd(aV, bV), 0.5);
      var en = vNorm(vCross(vNorm(e), nVis));
      if (vDot(en, vSub(mid, cent)) < 0) en = vScale(en, -1);
      var ndc = vDot(en, cam.d);
      if (ndc <= 0.015) continue;
      var pa = cam.project(aV), pb = cam.project(bV), pc = cam.project(bF), pd = cam.project(aF);
      var sh = shadeOf(en) * 0.98;
      quadPath(pa, pb, pc, pd);
      ctx.fillStyle = rgbStr(core, sh);
      ctx.fill();
      if (ribOK) {
        ctx.save();
        quadPath(pa, pb, pc, pd);
        ctx.clip();
        ribs(aV, bV, aF, bF, el, 1.0);
        ctx.restore();
      }
      // silhouette hairline + crisp catch-light along the corner
      ctx.beginPath(); ctx.moveTo(pa[0], pa[1]); ctx.lineTo(pb[0], pb[1]);
      ctx.lineWidth = 0.7; ctx.strokeStyle = 'rgba(18,14,10,0.22)'; ctx.stroke();
      ctx.beginPath(); ctx.moveTo(pa[0], pa[1]); ctx.lineTo(pb[0], pb[1]);
      ctx.lineWidth = 0.9; ctx.strokeStyle = 'rgba(255,248,234,' + (0.26 * Math.min(1, ndc * 1.4)).toFixed(3) + ')'; ctx.stroke();
    }

    // ---- inner cutout wall rims (thickness visible around every pierced hole)
    for (var hi = 0; hi < d.holes.length; hi++) {
      var hole = d.holes[hi];
      var rv = hole.ringV, rf = hole.ringF;
      if (!rv || !rf) continue;
      var m = rv.length;
      if (m < 3) continue;
      var hc = [0, 0, 0];
      for (i = 0; i < m; i++) { hc[0] += rv[i][0]; hc[1] += rv[i][1]; hc[2] += rv[i][2]; }
      hc = vScale(hc, 1 / m);
      var strength = hole.kind === 'window' ? 0.9 : 1.0;
      for (i = 0; i < m; i++) {
        var a2V = rv[i], b2V = rv[(i + 1) % m], a2F = rf[i], b2F = rf[(i + 1) % m];
        var e2 = vSub(b2V, a2V);
        var l2 = vLen(e2);
        if (l2 < 0.05) continue;
        var mid2 = vScale(vAdd(a2V, b2V), 0.5);
        var toC = vSub(hc, mid2);
        var en2 = vSub(toC, vScale(nVis, vDot(toC, nVis)));
        var el2 = vLen(en2);
        if (el2 < 1e-6) continue;
        en2 = vScale(en2, 1 / el2);
        if (vDot(en2, cam.d) <= 0.02) continue;
        var qa = cam.project(a2V), qb = cam.project(b2V), qc = cam.project(b2F), qd = cam.project(a2F);
        var sh2 = Math.min(1.02, shadeOf(en2) * 0.82);   // the tunnel sits in shade
        quadPath(qa, qb, qc, qd);
        ctx.fillStyle = rgbStr(core, sh2);
        ctx.fill();
        if (ribOK) {
          ctx.save();
          quadPath(qa, qb, qc, qd);
          ctx.clip();
          ribs(a2V, b2V, a2F, b2F, l2, strength);
          ctx.restore();
        }
        // far lip of the cut catches a faint warm line -> reads as board thickness
        ctx.beginPath(); ctx.moveTo(qd[0], qd[1]); ctx.lineTo(qc[0], qc[1]);
        ctx.lineWidth = 0.7; ctx.strokeStyle = 'rgba(255,240,220,0.18)'; ctx.stroke();
      }
      // inner lip highlight: every pierced opening catches a light line on its cut edge
      ctx.beginPath(); tracePoly(ctx, hole.pts);
      ctx.lineWidth = 0.9; ctx.strokeStyle = 'rgba(255,236,210,0.34)'; ctx.stroke();
    }
  };

  // Snap-in plastic carry handle: arched strap rising above the lid from two flat locking tabs
  // seated at the ends of the pierced top slot. Folds with the lid (world frame at draw time).
  FoldView.prototype._drawCarryHandle = function (ctx, cam, d, LP, light, fr) {
    if (fr.cross) {
      try { this._drawCarryHandleCross(ctx, cam, d, LP, light, fr); } catch (eC) { /* ignore */ }
      return;
    }
    if (fr.mount === 'pin_slots') {
      try { this._drawCarryHandlePins(ctx, cam, d, LP, light, fr); } catch (eP) { /* ignore */ }
      return;
    }
    var tH = d.slabH;
    var dims = this._carryHandleDims(fr.w, fr.h, fr.holeW, fr.mount === 'dual_lock' ? fr.span : null, fr.mount, fr.barH);
    var nOut = fr.nOut, ex = fr.ex, ey = fr.ey, C0 = fr.C;
    var baseZ = tH + 0.18;   // lid outer surface
    var style = fr.style;
    var pal = style === 'white' ? { base: [247, 248, 250], spec: [255, 255, 255], ks: 0.9, alpha: 1, rim: 'rgba(84,96,110,' }
      : style === 'black' ? { base: [31, 33, 38], spec: [198, 210, 228], ks: 0.55, alpha: 1, rim: 'rgba(255,255,255,' }
      : { base: [200, 228, 242], spec: [255, 255, 255], ks: 0.8, alpha: 0.58, rim: 'rgba(255,255,255,' };
    function W(x, y, z) {
      return vAdd(C0, vAdd(vAdd(vScale(ex, x), vScale(ey, y)), vScale(nOut, baseZ + z)));
    }
    function P(x, y, z) { return cam.project(W(x, y, z)); }

    // ---- soft contact shadow on the lid beneath the arch and tabs
    try {
      var S0 = P(0, 0, 0.06), Sx = P(1, 0, 0.06), Sy = P(0, 1, 0.06);
      ctx.save();
      ctx.transform(Sx[0] - S0[0], Sx[1] - S0[1], Sy[0] - S0[0], Sy[1] - S0[1], S0[0], S0[1]);
      if (fr.mount === 'dual_lock' && fr.span != null) {
        // two separate foot shadows right under the two lock holes (never a slot-like band)
        [-fr.span, fr.span].forEach(function (cx) {
          var rx0 = Math.max(dims.tabLen * 1.15, 6), ry0 = Math.max(dims.tabW * 1.05, 6);
          var g0 = ctx.createRadialGradient(cx, 0, 0, cx, 0, rx0);
          g0.addColorStop(0, 'rgba(12,9,6,0.30)');
          g0.addColorStop(0.6, 'rgba(12,9,6,0.12)');
          g0.addColorStop(1, 'rgba(12,9,6,0)');
          ctx.fillStyle = g0;
          ctx.beginPath(); ctx.ellipse(cx, 0, rx0, ry0, 0, 0, Math.PI * 2); ctx.fill();
        });
      } else {
        var rx = dims.span * 1.08, ry = dims.sw * 1.25;
        var g1 = ctx.createRadialGradient(0, 0, 0, 0, 0, rx);
        g1.addColorStop(0, 'rgba(16,12,8,0.20)');
        g1.addColorStop(0.62, 'rgba(16,12,8,0.10)');
        g1.addColorStop(1, 'rgba(16,12,8,0)');
        ctx.fillStyle = g1;
        ctx.beginPath(); ctx.ellipse(0, 0, rx, ry, 0, 0, Math.PI * 2); ctx.fill();
        var g2 = ctx.createRadialGradient(0, 0, 0, 0, 0, Math.max(rx * 0.55, 1));
        g2.addColorStop(0, 'rgba(12,9,6,0.24)');
        g2.addColorStop(1, 'rgba(12,9,6,0)');
        ctx.fillStyle = g2;
        ctx.beginPath(); ctx.ellipse(0, 0, rx * 0.62, ry * 0.6, 0, 0, Math.PI * 2); ctx.fill();
      }
      ctx.restore();
    } catch (e) { /* ignore */ }

    // ---- satin / glossy plastic shading
    var hx = light[0] + cam.d[0], hy = light[1] + cam.d[1], hz = light[2] + cam.d[2];
    var hl = Math.sqrt(hx * hx + hy * hy + hz * hz) || 1;
    var Hv = [hx / hl, hy / hl, hz / hl];
    function plasticRgb(n, boost) {
      var shN = vDot(n, cam.d) < 0 ? vScale(n, -1) : n;
      var sh = LP.base + LP.gain * Math.max(0, vDot(shN, light));
      sh = Math.max(LP.min * 0.8, Math.min(LP.max + 0.08, sh));
      var nh = Math.max(0, vDot(shN, Hv));
      var spec = (Math.pow(nh, 14) * 0.35 + Math.pow(nh, 60) * 0.75) * pal.ks * (boost || 1);
      var ndc = Math.max(0, vDot(n, cam.d));
      var fres = Math.pow(1 - ndc, 2.2) * 0.18 * pal.ks;
      return [
        Math.min(255, pal.base[0] * sh + pal.spec[0] * (spec + fres)),
        Math.min(255, pal.base[1] * sh + pal.spec[1] * (spec + fres)),
        Math.min(255, pal.base[2] * sh + pal.spec[2] * (spec + fres))
      ];
    }
    function fillQuad3(pts, normal, boost, strokeRim) {
      var pr = pts.map(function (q) { return cam.project(q); });
      var c = plasticRgb(normal, boost);
      ctx.beginPath();
      ctx.moveTo(pr[0][0], pr[0][1]);
      for (var i = 1; i < pr.length; i++) ctx.lineTo(pr[i][0], pr[i][1]);
      ctx.closePath();
      ctx.globalAlpha = pal.alpha;
      ctx.fillStyle = 'rgb(' + Math.round(c[0]) + ',' + Math.round(c[1]) + ',' + Math.round(c[2]) + ')';
      ctx.fill();
      ctx.globalAlpha = 1;
      if (style === 'clear' || strokeRim) {
        ctx.lineWidth = 0.7;
        ctx.strokeStyle = pal.rim + (style === 'clear' ? '0.55)' : '0.26)');
        ctx.stroke();
      }
    }

    function rrect(cx, cy, hw, hh, r, seg) {
      var pts = [];
      var corners = [[cx + hw - r, cy - hh + r, -Math.PI / 2], [cx + hw - r, cy + hh - r, 0],
        [cx - hw + r, cy + hh - r, Math.PI / 2], [cx - hw + r, cy - hh + r, Math.PI]];
      for (var ci = 0; ci < 4; ci++) {
        var cc = corners[ci];
        for (var k = 0; k <= seg; k++) {
          var a = cc[2] + (Math.PI / 2) * k / seg;
          pts.push([cc[0] + Math.cos(a) * r, cc[1] + Math.sin(a) * r]);
        }
      }
      return pts;
    }

    // ---- two flat locking tabs seated on the slot ends
    function drawTab(cx) {
      var poly = rrect(cx, 0, dims.tabLen / 2, dims.tabW / 2, Math.min(4.2, dims.tabW * 0.32), 3);
      var z0 = 0.02, z1 = dims.tabTh;
      var sides = [];
      for (var i = 0; i < poly.length; i++) {
        var a = poly[i], b = poly[(i + 1) % poly.length];
        var dxe = b[0] - a[0], dye = b[1] - a[1];
        var el = Math.sqrt(dxe * dxe + dye * dye);
        if (el < 1e-4) continue;
        var nx = dye / el, ny = -dxe / el;
        var en = vNorm(vAdd(vScale(ex, nx), vScale(ey, ny)));
        if (vDot(en, cam.d) <= 0.02) continue;
        var q = [W(a[0], a[1], z1), W(b[0], b[1], z1), W(b[0], b[1], z0), W(a[0], a[1], z0)];
        var depth = 0;
        for (var qi = 0; qi < 4; qi++) depth += cam.project(q[qi])[2];
        sides.push({ q: q, n: en, depth: depth });
      }
      sides.sort(function (a, b) { return a.depth - b.depth; });
      sides.forEach(function (s) { fillQuad3(s.q, s.n, 0.85, false); });
      var top = poly.map(function (pt) { return W(pt[0], pt[1], z1); });
      fillQuad3(top, nOut, 1.0, true);
      // dark seating seam under the tab so it reads as snapped onto the card
      ctx.beginPath();
      var sp0 = cam.project(W(cx - dims.tabLen / 2 - 0.2, 0, 0.0)), sp1 = cam.project(W(cx + dims.tabLen / 2 + 0.2, 0, 0.0));
      ctx.moveTo(sp0[0], sp0[1]); ctx.lineTo(sp1[0], sp1[1]);
      ctx.strokeStyle = 'rgba(12,9,6,0.30)'; ctx.lineWidth = 1.1; ctx.stroke();
    }
    if (fr.mount === 'dual_lock' && fr.span != null) {
      drawTab(-fr.span);
      drawTab(fr.span);
    } else {
      drawTab(-(fr.w / 2 - dims.tabLen / 2));
      drawTab(fr.w / 2 - dims.tabLen / 2);
    }

    // ---- arched strap rising from tab to tab
    var N = 14;
    var samples = [];
    var z0arch = dims.tabTh - 0.4;
    for (var i = 0; i <= N; i++) {
      var u = -1 + 2 * i / N;
      var x = u * dims.span;
      var z = z0arch + dims.archH * Math.pow(Math.max(0, 1 - u * u), 0.62);
      samples.push({ x: x, z: z });
    }
    function corner(s, signM, signY) {
      return vAdd(C0, vAdd(vAdd(vScale(ex, s.x), vScale(ey, signY * dims.sw / 2)),
        vScale(nOut, baseZ + s.z + signM * dims.st / 2)));
    }
    var quads = [];
    function pushQuad(pts, boost, strokeRim) {
      var nrm = newellNormal(pts);
      if (vDot(nrm, cam.d) <= 0) nrm = vScale(nrm, -1);
      var depth = 0;
      for (var qi = 0; qi < pts.length; qi++) depth += cam.project(pts[qi])[2];
      quads.push({ pts: pts, n: nrm, depth: depth / pts.length, boost: boost, rim: strokeRim });
    }
    for (i = 0; i < N; i++) {
      var s0 = samples[i], s1 = samples[i + 1];
      var oL0 = corner(s0, 1, -1), oR0 = corner(s0, 1, 1), iL0 = corner(s0, -1, -1), iR0 = corner(s0, -1, 1);
      var oL1 = corner(s1, 1, -1), oR1 = corner(s1, 1, 1), iL1 = corner(s1, -1, -1), iR1 = corner(s1, -1, 1);
      pushQuad([oL0, oR0, oR1, oL1], 1.15, false);   // outer face of the strap
      pushQuad([iR0, iL0, iL1, iR1], 0.85, false);   // underside
      pushQuad([oR0, iR0, iR1, oR1], 0.92, false);   // +ey edge
      pushQuad([iL0, oL0, oL1, iL1], 0.92, false);   // -ey edge
    }
    quads.sort(function (a, b) { return a.depth - b.depth; });
    quads.forEach(function (q) { fillQuad3(q.pts, q.n, q.boost, q.rim); });

    // glossy crest streak along the top of the arch
    ctx.beginPath();
    for (i = 1; i < N; i++) {
      var sp = cam.project(corner(samples[i], 1, 0));
      if (i === 1) ctx.moveTo(sp[0], sp[1]); else ctx.lineTo(sp[0], sp[1]);
    }
    ctx.strokeStyle = style === 'black' ? 'rgba(220,232,248,0.30)' : 'rgba(255,255,255,0.56)';
    ctx.lineWidth = 1.6; ctx.lineCap = 'round'; ctx.stroke();
  };

  // Vertical twin snap-in handle (lid dog-bone slot on top + the front-wall lock hole directly
  // below it): one locking foot per hole, the strap arching across the front-top edge.
  FoldView.prototype._drawCarryHandleCross = function (ctx, cam, d, LP, light, fr) {
    var hT = d.slabH || 0;
    var style = fr.style;
    var pal = style === 'white' ? { base: [247, 248, 250], spec: [255, 255, 255], ks: 0.9, alpha: 1, rim: 'rgba(84,96,110,' }
      : style === 'black' ? { base: [31, 33, 38], spec: [198, 210, 228], ks: 0.55, alpha: 1, rim: 'rgba(255,255,255,' }
      : { base: [200, 228, 242], spec: [255, 255, 255], ks: 0.8, alpha: 0.58, rim: 'rgba(255,255,255,' };
    var archH = clamp(fr.dist * 0.42, 16, 42);
    var sw = clamp((fr.barH || fr.h) * 0.60, 7, 12);
    var st = 2.6, tabTh = 2.4;
    var avgN = fr.avgN, wid = fr.wid;
    var A = vAdd(fr.C, vScale(fr.nOut, hT));
    var B = vAdd(fr.C2, vScale(fr.nOut2, hT));
    var hx = light[0] + cam.d[0], hy = light[1] + cam.d[1], hz = light[2] + cam.d[2];
    var hl = Math.sqrt(hx * hx + hy * hy + hz * hz) || 1;
    var Hv = [hx / hl, hy / hl, hz / hl];
    function plasticRgb(n, boost) {
      var shN = vDot(n, cam.d) < 0 ? vScale(n, -1) : n;
      var sh = LP.base + LP.gain * Math.max(0, vDot(shN, light));
      sh = Math.max(LP.min * 0.8, Math.min(LP.max + 0.08, sh));
      var nh = Math.max(0, vDot(shN, Hv));
      var spec = (Math.pow(nh, 14) * 0.35 + Math.pow(nh, 60) * 0.75) * pal.ks * (boost || 1);
      var ndc = Math.max(0, vDot(n, cam.d));
      var fres = Math.pow(1 - ndc, 2.2) * 0.18 * pal.ks;
      return [
        Math.min(255, pal.base[0] * sh + pal.spec[0] * (spec + fres)),
        Math.min(255, pal.base[1] * sh + pal.spec[1] * (spec + fres)),
        Math.min(255, pal.base[2] * sh + pal.spec[2] * (spec + fres))
      ];
    }
    function fillPoly3(pts, normal, boost, strokeRim) {
      var pr = pts.map(function (q) { return cam.project(q); });
      var c = plasticRgb(normal, boost);
      ctx.beginPath();
      ctx.moveTo(pr[0][0], pr[0][1]);
      for (var i = 1; i < pr.length; i++) ctx.lineTo(pr[i][0], pr[i][1]);
      ctx.closePath();
      ctx.globalAlpha = pal.alpha;
      ctx.fillStyle = 'rgb(' + Math.round(c[0]) + ',' + Math.round(c[1]) + ',' + Math.round(c[2]) + ')';
      ctx.fill();
      ctx.globalAlpha = 1;
      if (style === 'clear' || strokeRim) {
        ctx.lineWidth = 0.7;
        ctx.strokeStyle = pal.rim + (style === 'clear' ? '0.55)' : '0.26)');
        ctx.stroke();
      }
    }
    function rrect2(cu, cv, hu, hv, r, seg) {
      var pts = [];
      r = Math.min(r, hu, hv);
      var corners = [[cu + hu - r, cv - hv + r, -Math.PI / 2], [cu + hu - r, cv + hv - r, 0],
        [cu - hu + r, cv + hv - r, Math.PI / 2], [cu - hu + r, cv - hv + r, Math.PI]];
      for (var ci = 0; ci < 4; ci++) {
        var cc = corners[ci];
        for (var k = 0; k <= seg; k++) {
          var a = cc[2] + (Math.PI / 2) * k / seg;
          pts.push([cc[0] + Math.cos(a) * r, cc[1] + Math.sin(a) * r]);
        }
      }
      return pts;
    }
    // ---- one flat locking foot seated on its own hole (own panel frame)
    function drawFoot(C, ex, ey, nOut, cu, hu, hv) {
      var poly = rrect2(cu, 0, hu, hv, Math.min(4.0, hv * 0.45), 3);
      function W(u, v, z) {
        return vAdd(C, vAdd(vAdd(vScale(ex, u), vScale(ey, v)), vScale(nOut, hT + z)));
      }
      var z0 = 0.02, z1 = tabTh;
      // soft contact shadow ring on the panel under the foot
      try {
        var S0 = cam.project(W(cu, 0, 0.03)), Sx = cam.project(W(cu + 1, 0, 0.03)), Sy = cam.project(W(cu, 1, 0.03));
        ctx.save();
        ctx.transform(Sx[0] - S0[0], Sx[1] - S0[1], Sy[0] - S0[0], Sy[1] - S0[1], S0[0], S0[1]);
        var rx0 = Math.max(hu * 1.5, 5), ry0 = Math.max(hv * 1.35, 5);
        var g0 = ctx.createRadialGradient(0, 0, 0, 0, 0, rx0);
        g0.addColorStop(0, 'rgba(12,9,6,0.30)');
        g0.addColorStop(0.6, 'rgba(12,9,6,0.12)');
        g0.addColorStop(1, 'rgba(12,9,6,0)');
        ctx.fillStyle = g0;
        ctx.beginPath(); ctx.ellipse(0, 0, rx0, ry0, 0, 0, Math.PI * 2); ctx.fill();
        ctx.restore();
      } catch (eS) { /* ignore */ }
      var sides = [];
      for (var i = 0; i < poly.length; i++) {
        var a = poly[i], b = poly[(i + 1) % poly.length];
        var du = b[0] - a[0], dv = b[1] - a[1];
        var el = Math.sqrt(du * du + dv * dv);
        if (el < 1e-4) continue;
        var nu = dv / el, nv = -du / el;
        var en = vNorm(vAdd(vScale(ex, nu), vScale(ey, nv)));
        if (vDot(en, cam.d) <= 0.02) continue;
        var q = [W(a[0], a[1], z1), W(b[0], b[1], z1), W(b[0], b[1], z0), W(a[0], a[1], z0)];
        var depth = 0;
        for (var qi = 0; qi < 4; qi++) depth += cam.project(q[qi])[2];
        sides.push({ q: q, n: en, depth: depth });
      }
      sides.sort(function (a, b) { return a.depth - b.depth; });
      sides.forEach(function (s) { fillPoly3(s.q, s.n, 0.85, false); });
      var top = poly.map(function (pt) { return W(pt[0], pt[1], z1); });
      fillPoly3(top, nOut, 1.0, true);
    }
    // ---- two locking feet: one centred in the lid dog-bone slot (top) + one in the front lock hole (bottom)
    var footLA = clamp((fr.h || 20) * 0.95, 10, 26), footWA = clamp((fr.h || 20) * 0.90, 9, 24);
    drawFoot(fr.C, fr.ex, fr.ey, fr.nOut, 0, footLA / 2, footWA / 2);
    var tabLB = clamp((fr.w2 || 20) * 0.42, 9, 16), tabWB = clamp((fr.h2 || 12) * 0.62, 7, 12);
    drawFoot(fr.C2, fr.ex2, fr.ey2, fr.nOut2, 0, tabLB / 2, tabWB / 2);

    // ---- arched strap bridging the two feet across the front-top edge
    var N = 16, samples = [];
    for (var i2 = 0; i2 <= N; i2++) {
      var t = i2 / N;
      var nT = vNorm(vAdd(vScale(fr.nOut, 1 - t), vScale(fr.nOut2, t)));
      var bulge = Math.pow(Math.max(0, Math.sin(Math.PI * t)), 0.62);
      var Pc = vAdd(vAdd(vScale(A, 1 - t), vScale(B, t)), vScale(nT, tabTh - 0.4));
      Pc = vAdd(Pc, vScale(avgN, archH * bulge));
      samples.push({ P: Pc, n: nT });
    }
    var quads = [];
    function pushQuad(pts, boost, strokeRim) {
      var nrm = newellNormal(pts);
      if (vDot(nrm, cam.d) <= 0) nrm = vScale(nrm, -1);
      var depth = 0;
      for (var qi = 0; qi < pts.length; qi++) depth += cam.project(pts[qi])[2];
      quads.push({ pts: pts, n: nrm, depth: depth / pts.length, boost: boost, rim: strokeRim });
    }
    function corner(s, signM, signW) {
      return vAdd(s.P, vAdd(vScale(wid, signW * sw), vScale(s.n, signM * st / 2)));
    }
    for (var i3 = 0; i3 < N; i3++) {
      var s0 = samples[i3], s1 = samples[i3 + 1];
      var oL0 = corner(s0, 1, -1), oR0 = corner(s0, 1, 1), iL0 = corner(s0, -1, -1), iR0 = corner(s0, -1, 1);
      var oL1 = corner(s1, 1, -1), oR1 = corner(s1, 1, 1), iL1 = corner(s1, -1, -1), iR1 = corner(s1, -1, 1);
      pushQuad([oL0, oR0, oR1, oL1], 1.15, false);
      pushQuad([iR0, iL0, iL1, iR1], 0.85, false);
      pushQuad([oR0, iR0, iR1, oR1], 0.92, false);
      pushQuad([iL0, oL0, oL1, iL1], 0.92, false);
    }
    quads.sort(function (a, b) { return a.depth - b.depth; });
    quads.forEach(function (q) { fillPoly3(q.pts, q.n, q.boost, q.rim); });
    // glossy crest streak
    ctx.beginPath();
    for (var i4 = 1; i4 < N; i4++) {
      var sp = cam.project(corner(samples[i4], 1, 0));
      if (i4 === 1) ctx.moveTo(sp[0], sp[1]); else ctx.lineTo(sp[0], sp[1]);
    }
    ctx.strokeStyle = style === 'black' ? 'rgba(220,232,248,0.30)' : 'rgba(255,255,255,0.56)';
    ctx.lineWidth = 1.6; ctx.lineCap = 'round'; ctx.stroke();
  };

  // 5-panel double-lid carry box snap-in handle: two locking feet seated in the two small
  // vertical pin slots on the INNER lid (Panel 5); the strap legs rise straight up through the
  // OUTER lid's (Panel 1) euro dog-bone cutout and arch over the closed top.
  FoldView.prototype._drawCarryHandlePins = function (ctx, cam, d, LP, light, fr) {
    var hT = d.slabH || 0;
    var style = fr.style;
    var pal = style === 'white' ? { base: [247, 248, 250], spec: [255, 255, 255], ks: 0.9, alpha: 1, rim: 'rgba(84,96,110,' }
      : style === 'black' ? { base: [31, 33, 38], spec: [198, 210, 228], ks: 0.55, alpha: 1, rim: 'rgba(255,255,255,' }
      : { base: [200, 228, 242], spec: [255, 255, 255], ks: 0.8, alpha: 0.58, rim: 'rgba(255,255,255,' };
    var dims = this._pinHandleDims(fr);
    var nOut = fr.nOut, ex = fr.ex, ey = fr.ey, C0 = fr.C;
    var zIn = hT + 0.02;                    // inner-lid outer surface: the feet seat here
    var zOut = (fr.drop || 0) + hT;         // outer-lid outer surface: the arch starts here
    function W(x, y, z) { return vAdd(C0, vAdd(vAdd(vScale(ex, x), vScale(ey, y)), vScale(nOut, z))); }
    var hx = light[0] + cam.d[0], hy = light[1] + cam.d[1], hz = light[2] + cam.d[2];
    var hl = Math.sqrt(hx * hx + hy * hy + hz * hz) || 1;
    var Hv = [hx / hl, hy / hl, hz / hl];
    function plasticRgb(n, boost) {
      var shN = vDot(n, cam.d) < 0 ? vScale(n, -1) : n;
      var sh = LP.base + LP.gain * Math.max(0, vDot(shN, light));
      sh = Math.max(LP.min * 0.8, Math.min(LP.max + 0.08, sh));
      var nh = Math.max(0, vDot(shN, Hv));
      var spec = (Math.pow(nh, 14) * 0.35 + Math.pow(nh, 60) * 0.75) * pal.ks * (boost || 1);
      var ndc = Math.max(0, vDot(n, cam.d));
      var fres = Math.pow(1 - ndc, 2.2) * 0.18 * pal.ks;
      return [
        Math.min(255, pal.base[0] * sh + pal.spec[0] * (spec + fres)),
        Math.min(255, pal.base[1] * sh + pal.spec[1] * (spec + fres)),
        Math.min(255, pal.base[2] * sh + pal.spec[2] * (spec + fres))
      ];
    }
    function fillPoly3(pts, normal, boost, strokeRim) {
      var pr = pts.map(function (q) { return cam.project(q); });
      var c = plasticRgb(normal, boost);
      ctx.beginPath();
      ctx.moveTo(pr[0][0], pr[0][1]);
      for (var i = 1; i < pr.length; i++) ctx.lineTo(pr[i][0], pr[i][1]);
      ctx.closePath();
      ctx.globalAlpha = pal.alpha;
      ctx.fillStyle = 'rgb(' + Math.round(c[0]) + ',' + Math.round(c[1]) + ',' + Math.round(c[2]) + ')';
      ctx.fill();
      ctx.globalAlpha = 1;
      if (style === 'clear' || strokeRim) {
        ctx.lineWidth = 0.7;
        ctx.strokeStyle = pal.rim + (style === 'clear' ? '0.55)' : '0.26)');
        ctx.stroke();
      }
    }
    function rrect3(cu, cv, hu, hv, r, seg) {
      var pts = [];
      r = Math.min(r, hu, hv);
      var corners = [[cu + hu - r, cv - hv + r, -Math.PI / 2], [cu + hu - r, cv + hv - r, 0],
        [cu - hu + r, cv + hv - r, Math.PI / 2], [cu - hu + r, cv - hv + r, Math.PI]];
      for (var ci = 0; ci < 4; ci++) {
        var cc = corners[ci];
        for (var k = 0; k <= seg; k++) {
          var a = cc[2] + (Math.PI / 2) * k / seg;
          pts.push([cc[0] + Math.cos(a) * r, cc[1] + Math.sin(a) * r]);
        }
      }
      return pts;
    }
    // ---- soft contact shadows under the two locking feet on the inner-lid surface
    try {
      [-dims.span, dims.span].forEach(function (cx) {
        var S0 = cam.project(W(cx, 0, zIn + 0.03)), Sx = cam.project(W(cx + 1, 0, zIn + 0.03)), Sy = cam.project(W(cx, 1, zIn + 0.03));
        ctx.save();
        ctx.transform(Sx[0] - S0[0], Sx[1] - S0[1], Sy[0] - S0[0], Sy[1] - S0[1], S0[0], S0[1]);
        var rx0 = Math.max(dims.footLen * 1.7, 6), ry0 = Math.max(dims.footWid * 1.3, 6);
        var g0 = ctx.createRadialGradient(0, 0, 0, 0, 0, rx0);
        g0.addColorStop(0, 'rgba(12,9,6,0.34)');
        g0.addColorStop(0.6, 'rgba(12,9,6,0.14)');
        g0.addColorStop(1, 'rgba(12,9,6,0)');
        ctx.fillStyle = g0;
        ctx.beginPath(); ctx.ellipse(0, 0, rx0, ry0, 0, 0, Math.PI * 2); ctx.fill();
        ctx.restore();
      });
    } catch (eS) { /* ignore */ }
    // ---- two flat locking feet seated in the inner-lid pin slots
    function drawFoot(cx) {
      var poly = rrect3(cx, 0, dims.footLen / 2, dims.footWid / 2, Math.min(4.0, dims.footWid * 0.40), 3);
      var z0 = zIn, z1 = zIn + dims.footTh;
      var sides = [];
      for (var i = 0; i < poly.length; i++) {
        var a = poly[i], b = poly[(i + 1) % poly.length];
        var du = b[0] - a[0], dv = b[1] - a[1];
        var el = Math.sqrt(du * du + dv * dv);
        if (el < 1e-4) continue;
        var nu = dv / el, nv = -du / el;
        var en = vNorm(vAdd(vScale(ex, nu), vScale(ey, nv)));
        if (vDot(en, cam.d) <= 0.02) continue;
        var q = [W(a[0], a[1], z1), W(b[0], b[1], z1), W(b[0], b[1], z0), W(a[0], a[1], z0)];
        var depth = 0;
        for (var qi = 0; qi < 4; qi++) depth += cam.project(q[qi])[2];
        sides.push({ q: q, n: en, depth: depth });
      }
      sides.sort(function (a, b) { return a.depth - b.depth; });
      sides.forEach(function (s) { fillPoly3(s.q, s.n, 0.85, false); });
      var top = poly.map(function (pt) { return W(pt[0], pt[1], z1); });
      fillPoly3(top, nOut, 1.0, true);
      // dark seating ring so the foot reads as snapped into its pin slot
      ctx.beginPath();
      var sp0 = cam.project(W(cx - dims.footLen / 2 - 0.4, 0, z0 + 0.01)), sp1 = cam.project(W(cx + dims.footLen / 2 + 0.4, 0, z0 + 0.01));
      ctx.moveTo(sp0[0], sp0[1]); ctx.lineTo(sp1[0], sp1[1]);
      ctx.strokeStyle = 'rgba(12,9,6,0.34)'; ctx.lineWidth = 1.2; ctx.stroke();
    }
    drawFoot(-dims.span);
    drawFoot(dims.span);

    // ---- strap: two vertical legs (through the outer-lid euro opening) + the arch above the lid
    var N = 16;
    var quads = [];
    function pushQuad(pts, boost, strokeRim) {
      var nrm = newellNormal(pts);
      if (vDot(nrm, cam.d) <= 0) nrm = vScale(nrm, -1);
      var depth = 0;
      for (var qi = 0; qi < pts.length; qi++) depth += cam.project(pts[qi])[2];
      quads.push({ pts: pts, n: nrm, depth: depth / pts.length, boost: boost, rim: strokeRim });
    }
    var zLeg0 = zIn + dims.footTh - 0.5;
    var zLeg1 = zOut + 0.4;
    [-dims.span, dims.span].forEach(function (cx) {
      var x0 = cx - dims.st / 2, x1 = cx + dims.st / 2;
      var y0 = -dims.sw / 2, y1 = dims.sw / 2;
      pushQuad([W(x1, y0, zLeg0), W(x1, y1, zLeg0), W(x1, y1, zLeg1), W(x1, y0, zLeg1)], 0.95, false);
      pushQuad([W(x0, y1, zLeg0), W(x0, y0, zLeg0), W(x0, y0, zLeg1), W(x0, y1, zLeg1)], 0.95, false);
      pushQuad([W(x0, y1, zLeg0), W(x1, y1, zLeg0), W(x1, y1, zLeg1), W(x0, y1, zLeg1)], 0.92, false);
      pushQuad([W(x1, y0, zLeg0), W(x0, y0, zLeg0), W(x0, y0, zLeg1), W(x1, y0, zLeg1)], 0.92, false);
    });
    var samples = [];
    for (var i = 0; i <= N; i++) {
      var u = -1 + 2 * i / N;
      samples.push({ x: u * dims.span, z: zOut + dims.archH * Math.pow(Math.max(0, 1 - u * u), 0.62) });
    }
    function corner(s, signM, signY) {
      return W(s.x, signY * dims.sw / 2, s.z + signM * dims.st / 2);
    }
    for (i = 0; i < N; i++) {
      var s0 = samples[i], s1 = samples[i + 1];
      var oL0 = corner(s0, 1, -1), oR0 = corner(s0, 1, 1), iL0 = corner(s0, -1, -1), iR0 = corner(s0, -1, 1);
      var oL1 = corner(s1, 1, -1), oR1 = corner(s1, 1, 1), iL1 = corner(s1, -1, -1), iR1 = corner(s1, -1, 1);
      pushQuad([oL0, oR0, oR1, oL1], 1.15, false);   // outer face of the strap
      pushQuad([iR0, iL0, iL1, iR1], 0.85, false);   // underside
      pushQuad([oR0, iR0, iR1, oR1], 0.92, false);   // +ey edge
      pushQuad([iL0, oL0, oL1, iL1], 0.92, false);   // -ey edge
    }
    quads.sort(function (a, b) { return a.depth - b.depth; });
    quads.forEach(function (q) { fillPoly3(q.pts, q.n, q.boost, q.rim); });
    // glossy crest streak along the top of the arch
    ctx.beginPath();
    for (i = 1; i < N; i++) {
      var sp = cam.project(corner(samples[i], 1, 0));
      if (i === 1) ctx.moveTo(sp[0], sp[1]); else ctx.lineTo(sp[0], sp[1]);
    }
    ctx.strokeStyle = style === 'black' ? 'rgba(220,232,248,0.30)' : 'rgba(255,255,255,0.56)';
    ctx.lineWidth = 1.6; ctx.lineCap = 'round'; ctx.stroke();
  };

  FoldView.prototype.draw = function () {
    this._dirty = false;
    var ctx = this.ctx, w = this._w || 800, h = this._h || 440;
    ctx.clearRect(0, 0, w, h);
    if (!this.model) return;
    var self = this;
    var outerCol = this.outerColor || MATERIALS[this.material] || MATERIALS.kraft;
    var innerCol = this.innerColor || MATERIALS[this.material] || MATERIALS.kraft;
    var gloss = this.gloss || 0;
    var foilRgb = this.foil ? hexToRgb(this.foil) : null;
    var polys = this._buildPolys();
    var isRig = this.model.type === 'rig';
    // Physical board thickness: visual floor 0.45 mm (thin paperboard still catches light),
    // while E / B / C / BC flutes keep their true 1.5 / 3 / 4 / 6 mm so differences read clearly.
    var tVis = isRig ? Math.max(0.45, this.boardT || 3.0) : 0;
    var hT = tVis / 2;

    // Plastic carry handle frame must exist before the camera fit so the arch is not clipped.
    var chInfo = this._carryHandleInfo();
    var chFrame = null, chExtra = [];
    if (chInfo) {
      chFrame = this._carryHandleFrame(chInfo);
      if (chFrame) chExtra = this._carryHandleBounds(chFrame, hT);
    }
    var cam = this._camera(polys, chExtra);

    // Insert / divider hint polygons sit in the closed-box world frame (camera stays on the box).
    var hintPolys = [];
    if (this.insertHint && this.insertHint.polys && this.showInsertHint !== false) {
      this.insertHint.polys.forEach(function (hp) {
        if (hp.pts && hp.pts.length >= 3) hintPolys.push({ pts: hp.pts, normal: newellNormal(hp.pts), hint: hp, face: null, part: 'insert' });
      });
    }
    var drawPolys = hintPolys.length ? polys.concat(hintPolys) : polys;

    var LP = LIGHTING[this.lighting] || LIGHTING.softbox;
    var isDarkBackdrop = this.backdrop === 'dark';
    var light = LP.dir;    var ll = Math.sqrt(light[0] * light[0] + light[1] * light[1] + light[2] * light[2]) || 1;
    light = [light[0] / ll, light[1] / ll, light[2] / ll];
    var maxScreenY = -Infinity;
    var drawList = drawPolys.map(function (pl) {
      var face = pl.face;
      var osign = 1, isOuter = true, nOut = pl.normal, nVis = pl.normal, facing = 0;
      if (face) {
        osign = (self.faceOuterSign && self.faceOuterSign[pl.fi]) || 1;
        facing = vDot(pl.normal, cam.d);
        isOuter = (facing * osign) > 0;
        nOut = vScale(pl.normal, osign);
        nVis = isOuter ? nOut : vScale(nOut, -1);
      }
      var slabH = face ? hT : 0;
      var surf = pl.pts.map(function (p) { return vAdd(p, vScale(nVis, slabH)); });
      var far = pl.pts.map(function (p) { return vAdd(p, vScale(nVis, -slabH)); });
      var proj = surf.map(function (p) {
        var q = cam.project(p);
        if (q[1] > maxScreenY) maxScreenY = q[1];
        return q;
      });
      var zsum = 0;
      proj.forEach(function (q) { zsum += q[2]; });
      var n = pl.normal;
      var shadeN = facing < 0 ? [-n[0], -n[1], -n[2]] : n;
      var sh = LP.base + LP.gain * Math.max(0, shadeN[0] * light[0] + shadeN[1] * light[1] + shadeN[2] * light[2]);
      sh = Math.max(LP.min, Math.min(LP.max, sh));
      var holes = [];
      if (face && face.holes && face.holes.length) {
        var fp = self._faceProjector(pl.fi);
        face.holes.forEach(function (hole) {
          if (!hole.points || hole.points.length < 3) return;
          var ringBase = hole.points.map(function (pt) { return fp(pt); });
          var ringV = ringBase.map(function (p) { return vAdd(p, vScale(nVis, slabH)); });
          var ringF = ringBase.map(function (p) { return vAdd(p, vScale(nVis, -slabH)); });
          holes.push({
            kind: hole.kind || '',
            pts: ringV.map(function (p) { return cam.project(p); }),
            ringV: ringV, ringF: ringF
          });
        });
      }
      var perf = [];
      if (face && face.perf && face.perf.length) {
        var fpp = self._faceProjector(pl.fi);
        face.perf.forEach(function (ln) {
          if (ln && ln.length >= 2) perf.push(ln.map(function (pt) {
            return cam.project(vAdd(fpp(pt), vScale(nVis, slabH)));
          }));
        });
      }
      var sideKey = isOuter ? 'outer' : 'inner';
      var faceId = face ? face.id : pl.panel;
      var pdesign = (self.design && self.design.panels && faceId) ? self.design.panels[faceId] : null;
      var pd = (pdesign && pdesign[sideKey]) || null;
      var faceCol = pd && pd.bg ? hexToRgb(pd.bg) : (isOuter ? [outerCol[0], outerCol[1], outerCol[2]] : [innerCol[0], innerCol[1], innerCol[2]]);
      if (pl.hint) {
        if (pl.hint.kind === 'cavity') faceCol = mixRgb(innerCol, [26, 22, 18], 0.55);
        else if (pl.hint.kind === 'tray') faceCol = mixRgb(innerCol, [255, 248, 236], 0.24);
        else faceCol = mixRgb(innerCol, [255, 246, 230], 0.32);
      }
      if (self.accent) faceCol = mixRgb(faceCol, hexToRgb(self.accent), 0.42);
      // Box interior reads deeper: inner walls/floor sit in ambient shade so cut openings feel hollow.
      if (face && !isOuter) {
        faceCol = mixRgb(faceCol, [24, 20, 16], 0.20);
        sh *= 0.88;
      }
      var spec = 0;
      if (gloss > 0) {
        var hx = light[0] + cam.d[0], hy = light[1] + cam.d[1], hz = light[2] + cam.d[2];
        var hl = Math.sqrt(hx * hx + hy * hy + hz * hz) || 1;
        var nh = Math.max(0, (shadeN[0] * hx + shadeN[1] * hy + shadeN[2] * hz) / hl);
        if (foilRgb) spec = (Math.pow(nh, 7) * 0.55 + Math.pow(nh, 46) * 0.45) * gloss * 0.78;
        else spec = (Math.pow(nh, 5) * 0.5 + Math.pow(nh, 36) * 0.5) * gloss * 0.62;
        sh = sh + (sh - 0.75) * 0.22 * gloss;
        sh = Math.max(0.36, Math.min(1.12, sh));
      }
      var hiRgb = foilRgb || [235, 235, 235];
      return {
        proj: proj, holes: holes, perf: perf, depth: zsum / proj.length,
        wp: pl.pts, pn: pl.normal,
        rgb: [Math.min(255, faceCol[0] * sh + hiRgb[0] * spec), Math.min(255, faceCol[1] * sh + hiRgb[1] * spec), Math.min(255, faceCol[2] * sh + hiRgb[2] * spec)],
        shade: sh, spec: spec, face: face, part: pl.part, fi: pl.fi, panel: pl.panel, pillow: pl.pillow,
        isOuter: isOuter, sideKey: sideKey, pd: pd, hint: pl.hint || null, baseCol: faceCol,
        surf: surf, far: far, nVis: nVis, nOut: nOut, osign: osign, slabH: slabH
      };
    });
    drawList = this._sortDrawList(drawList, cam);
    if (chFrame && chFrame.cross) {
      // vertical twin handle: draw after the later of its two host panels (lid + front wall)
      var chLast = -1;
      drawList.forEach(function (dd, di) {
        if (dd.face && dd.isOuter && (dd.fi === chFrame.fi || dd.fi === chFrame.fi2)) chLast = di;
      });
      chFrame.drawAfterFi = chLast >= 0 ? drawList[chLast].fi : chFrame.fi;
    }
    if (chFrame && chFrame.mount === 'pin_slots') {
      // the pin-slot handle stands on the inner lid: draw it right after the later of its two host
      // lid panels (inner lid + outer lid) in the painter order, so the closing outer lid covers /
      // uncovers the strap arch correctly
      var pinLast = -1;
      drawList.forEach(function (dd, di) {
        if (dd.face && (dd.fi === chFrame.fi || (chFrame.exitFi != null && dd.fi === chFrame.exitFi))) pinLast = di;
      });
      chFrame.drawAfterDi = pinLast;
      chFrame.drawPending = true;
    }

    // ground contact shadow: footprint-hugging studio shadow (tight dark core + soft penumbra).
    // Drawn in the floor plane through the same perspective transform as the box, so it sits
    // directly under the base. A nearly flat (0%) blank falls back to a soft screen-space shadow.
    var minWorldZ = Infinity, maxWorldZ = -Infinity;
    polys.forEach(function (pl) {
      pl.pts.forEach(function (p) {
        if (p[2] < minWorldZ) minWorldZ = p[2];
        if (p[2] > maxWorldZ) maxWorldZ = p[2];
      });
    });
    var zSpan = maxWorldZ - minWorldZ;
    if (zSpan < 2.5) {
      // flat or barely folded blank: gentle soft shadow beneath the sheet silhouette
      if (isFinite(maxScreenY) && polys.length) {
        var sminX = Infinity, smaxX = -Infinity;
        polys.forEach(function (pl) {
          pl.pts.forEach(function (p) {
            var q = cam.project(p);
            if (q[0] < sminX) sminX = q[0];
            if (q[0] > smaxX) smaxX = q[0];
          });
        });
        if (isFinite(sminX) && isFinite(smaxX)) {
          var fcx = (sminX + smaxX) / 2, fcy = maxScreenY;
          var frx = Math.max(20, (smaxX - sminX) / 2 * 1.04);
          var fry = Math.min(frx * 0.34, Math.max(5, h - fcy - 2));
          var fg = ctx.createRadialGradient(fcx, fcy, frx * 0.05, fcx, fcy, frx);
          fg.addColorStop(0, 'rgba(20,24,30,0.22)');
          fg.addColorStop(0.55, 'rgba(20,24,30,0.10)');
          fg.addColorStop(1, 'rgba(20,24,30,0)');
          ctx.save();
          ctx.fillStyle = fg;
          ctx.beginPath();
          ctx.ellipse(fcx, fcy, frx, fry, 0, 0, Math.PI * 2);
          ctx.fill();
          ctx.restore();
        }
      }
    } else {
      var zCut = minWorldZ + zSpan * 0.18;
      var fx0 = Infinity, fx1 = -Infinity, fy0 = Infinity, fy1 = -Infinity;
      polys.forEach(function (pl) {
        pl.pts.forEach(function (p) {
          if (p[2] <= zCut) {
            if (p[0] < fx0) fx0 = p[0];
            if (p[0] > fx1) fx1 = p[0];
            if (p[1] < fy0) fy0 = p[1];
            if (p[1] > fy1) fy1 = p[1];
          }
        });
      });
      if (isFinite(fx0) && isFinite(fx1) && (fx1 - fx0) > 1e-3 && (fy1 - fy0) > 1e-3) {
        var gz = minWorldZ - Math.max(0.04, tVis * 0.22);
        var gcx = (fx0 + fx1) / 2, gcy = (fy0 + fy1) / 2;
        var ghx = Math.max(2, (fx1 - fx0) / 2), ghy = Math.max(2, (fy1 - fy0) / 2);
        var SO = cam.project([gcx, gcy, gz]);
        var SX = cam.project([gcx + 1, gcy, gz]);
        var SY = cam.project([gcx, gcy + 1, gz]);
        var sax = SX[0] - SO[0], say = SX[1] - SO[1];
        var sbx = SY[0] - SO[0], sby = SY[1] - SO[1];
        if (Math.abs(sax * sby - say * sbx) > 1e-5) {
          try {
            var gShadow = function (scale, alpha, core) {
              // unit circle -> floor-plane ellipse (scale * footprint) so the gradient hits zero at its rim
              ctx.save();
              ctx.transform(sax * ghx * scale, say * ghx * scale, sbx * ghy * scale, sby * ghy * scale, SO[0], SO[1]);
              var g = ctx.createRadialGradient(0, 0, 0, 0, 0, 1);
              g.addColorStop(0, 'rgba(18,22,28,' + alpha.toFixed(3) + ')');
              g.addColorStop(core ? 0.55 : 0.42, 'rgba(18,22,28,' + (alpha * (core ? 0.66 : 0.45)).toFixed(3) + ')');
              g.addColorStop(1, 'rgba(18,22,28,0)');
              ctx.fillStyle = g;
              ctx.beginPath();
              ctx.arc(0, 0, 1, 0, Math.PI * 2);
              ctx.fill();
              ctx.restore();
            };
            gShadow(1.24, 0.17, false);   // wide soft penumbra
            gShadow(1.06, 0.24, false);   // mid falloff
            gShadow(0.94, 0.42, true);    // tight contact core hugging the base
          } catch (eSh) { /* ignore */ }
        }
      }
    }

    var printProj = null;
    var hasArt = !!(this.artwork && this.artwork.img);
    var corr = !!(this.corrugated || this.boardFamily === 'corrugated');
    drawList.forEach(function (d, di) {
      var p = d.proj;
      // face fill (pierced: cut holes are excluded with even-odd, so the interior shows through)
      ctx.beginPath();
      tracePoly(ctx, p);
      for (var hi = 0; hi < d.holes.length; hi++) tracePoly(ctx, d.holes[hi].pts);
      ctx.fillStyle = 'rgb(' + Math.round(d.rgb[0]) + ',' + Math.round(d.rgb[1]) + ',' + Math.round(d.rgb[2]) + ')';
      try { ctx.fill('evenodd'); } catch (err) { ctx.fill(); }

      // Procedural board grain / pulp flecks clipped to the face (cached 128 px tile)
      var tile = (!d.hint && self.texture && self.texture !== 'custom') ? self._textureTile(self.texture) : null;
      if (tile && !d.pd) {
        try {
          ctx.save();
          ctx.beginPath();
          tracePoly(ctx, p);
          for (var th = 0; th < d.holes.length; th++) tracePoly(ctx, d.holes[th].pts);
          try { ctx.clip('evenodd'); } catch (err2) { ctx.beginPath(); tracePoly(ctx, p); ctx.clip(); }
          ctx.fillStyle = ctx.createPattern(tile, 'repeat');
          ctx.globalAlpha = isDarkBackdrop && d.isOuter ? 0.85 : 0.95;
          ctx.fillRect(0, 0, w, h);
          ctx.restore();
        } catch (err3) { /* ignore pattern failure */ }
      }

      // Corrugated flute edge hint: subtle ribbed ticks along the board edges, clipped to
      // the face polygon so no tick ever pokes outside the silhouette.
      if (d.face && self.corrugated && self.fluteEdge !== false) {
        try {
          ctx.save();
          ctx.beginPath();
          tracePoly(ctx, p);
          for (var fe = 0; fe < d.holes.length; fe++) tracePoly(ctx, d.holes[fe].pts);
          try { ctx.clip('evenodd'); } catch (errFe) { ctx.beginPath(); tracePoly(ctx, p); ctx.clip(); }
          self._drawFluteEdges(ctx, p, d.isOuter);
          ctx.restore();
        } catch (errFe2) { /* ignore */ }
      }

      // Metallic foil accent: warm/cool sheen wash over the face highlight
      if (d.spec > 0.02 && d.baseCol) {
        try {
          var hiRgb2 = foilRgb || [235, 235, 235];
          ctx.save();
          ctx.beginPath();
          tracePoly(ctx, p);
          for (var fh = 0; fh < d.holes.length; fh++) tracePoly(ctx, d.holes[fh].pts);
          try { ctx.clip('evenodd'); } catch (err4) { ctx.beginPath(); tracePoly(ctx, p); ctx.clip(); }
          var sheenCol = foilRgb ? 'rgba(' + hiRgb2[0] + ',' + hiRgb2[1] + ',' + hiRgb2[2] + ',' : 'rgba(255,255,255,';
          ctx.fillStyle = sheenCol + Math.min(0.62, d.spec * 0.55).toFixed(3) + ')';
          ctx.fillRect(0, 0, w, h);
          ctx.restore();
        } catch (err5) { /* ignore */ }
      }

      // Per-panel text / logo texture (Panel Editor)
      var ptex = d.pd && d.pd.tex;
      if (ptex && (d.face || d.pillow)) {
        ctx.save();
        ctx.beginPath();
        tracePoly(ctx, p);
        for (var hk2 = 0; hk2 < d.holes.length; hk2++) tracePoly(ctx, d.holes[hk2].pts);
        try { ctx.clip('evenodd'); } catch (err) { ctx.beginPath(); tracePoly(ctx, p); ctx.clip(); }
        if (d.face) self._drawPanelTexture(ctx, cam, d, ptex);
        else self._drawPillowTexture(ctx, cam, d, ptex);
        if (d.shade < 1) {
          ctx.fillStyle = 'rgba(14,18,22,' + ((1 - d.shade) * 0.85).toFixed(3) + ')';
          ctx.fillRect(0, 0, w, h);
        } else if (d.shade > 1) {
          ctx.fillStyle = 'rgba(255,250,240,' + ((d.shade - 1) * 0.8).toFixed(3) + ')';
          ctx.fillRect(0, 0, w, h);
        }
        if (d.spec > 0.015) {
          ctx.fillStyle = 'rgba(255,255,255,' + Math.min(0.7, d.spec * 0.5).toFixed(3) + ')';
          ctx.fillRect(0, 0, w, h);
        }
        ctx.restore();
      }

      if (hasArt && d.face) {
        ctx.save();
        ctx.beginPath();
        tracePoly(ctx, p);
        for (var hj = 0; hj < d.holes.length; hj++) tracePoly(ctx, d.holes[hj].pts);
        try { ctx.clip('evenodd'); } catch (err) { /* ignore */ }
        self._drawArtworkFace(ctx, cam, d);
        if (d.shade < 1) {
          ctx.fillStyle = 'rgba(14,18,22,' + ((1 - d.shade) * 0.85).toFixed(3) + ')';
          ctx.fillRect(0, 0, w, h);
        } else if (d.shade > 1) {
          ctx.fillStyle = 'rgba(255,250,240,' + ((d.shade - 1) * 0.8).toFixed(3) + ')';
          ctx.fillRect(0, 0, w, h);
        }
        ctx.restore();
      }

      // Crease / fold ambient occlusion + scored groove along shared hinge seams
      if (d.face && d.face.hinge) {
        var pxPerMm = cam.f / Math.max(1, cam.D - ((d.depth || 0) - cam.cz));
        try { self._drawCreaseShade(ctx, cam, d, pxPerMm); } catch (eCs) { /* ignore */ }
      }

      // recessed cutout shadow: every pierced opening sits one board thickness below the face, so
      // whatever shows through it reads slightly shaded — keeps a slot / dog-bone / pin hole legible
      // even when the face below is the same kraft colour
      if (d.face && d.holes.length) {
        for (var hv = 0; hv < d.holes.length; hv++) {
          var hvp = d.holes[hv].pts;
          if (!hvp || hvp.length < 3) continue;
          ctx.beginPath(); tracePoly(ctx, hvp);
          ctx.fillStyle = 'rgba(18,12,6,0.13)';
          ctx.fill();
        }
      }

      // face + cut-hole outlines
      ctx.beginPath();
      tracePoly(ctx, p);
      for (var hk = 0; hk < d.holes.length; hk++) tracePoly(ctx, d.holes[hk].pts);
      ctx.lineWidth = 1;
      if (d.face) {
        ctx.strokeStyle = 'rgba(20,26,30,0.20)';
        ctx.stroke();
      } else {
        ctx.strokeStyle = ctx.fillStyle;
        ctx.stroke();
      }

      // Extruded board thickness: outer side-edge faces + inner cutout wall rims
      if (d.face && d.slabH > 0) {
        try { self._drawSlabEdges(ctx, cam, d, LP, light, corr); } catch (eSl) { /* ignore */ }
      }

      // translucent glossy acetate film over window cutouts (subtle tint, never opaque)
      for (var hw = 0; hw < d.holes.length; hw++) {
        var hole = d.holes[hw];
        if (hole.kind !== 'window') continue;
        try {
          var bx0 = Infinity, by0 = Infinity, bx1 = -Infinity, by1 = -Infinity;
          for (var bp = 0; bp < hole.pts.length; bp++) {
            if (hole.pts[bp][0] < bx0) bx0 = hole.pts[bp][0];
            if (hole.pts[bp][0] > bx1) bx1 = hole.pts[bp][0];
            if (hole.pts[bp][1] < by0) by0 = hole.pts[bp][1];
            if (hole.pts[bp][1] > by1) by1 = hole.pts[bp][1];
          }
          ctx.save();
          ctx.beginPath();
          tracePoly(ctx, hole.pts);
          ctx.clip();
          ctx.fillStyle = 'rgba(214,236,248,0.08)';
          ctx.fillRect(bx0, by0, bx1 - bx0, by1 - by0);
          var lg = ctx.createLinearGradient(bx0, by0, bx1, by1);
          lg.addColorStop(0, 'rgba(255,255,255,0)');
          lg.addColorStop(0.38, 'rgba(255,255,255,0)');
          lg.addColorStop(0.46, 'rgba(255,255,255,0.22)');
          lg.addColorStop(0.52, 'rgba(255,255,255,0.05)');
          lg.addColorStop(0.60, 'rgba(255,255,255,0.16)');
          lg.addColorStop(0.7, 'rgba(255,255,255,0)');
          lg.addColorStop(1, 'rgba(255,255,255,0)');
          ctx.fillStyle = lg;
          ctx.fillRect(bx0, by0, bx1 - bx0, by1 - by0);
          ctx.restore();
          ctx.beginPath();
          tracePoly(ctx, hole.pts);
          ctx.lineWidth = 1;
          ctx.strokeStyle = 'rgba(236,248,255,0.62)';
          ctx.stroke();
        } catch (eW) { /* ignore */ }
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

      // snap-in plastic carry handle seated in the top slot (drawn right after its host panel;
      // the vertical twin pair + the 5-panel double-lid pin-slot handle are drawn after the
      // whole face pass so the strap stays in front)
      if (chFrame && !chFrame.cross && chFrame.mount !== 'pin_slots' && d.face && d.isOuter && d.fi === chFrame.fi) {
        try { self._drawCarryHandle(ctx, cam, d, LP, light, chFrame); } catch (eCh) { /* ignore */ }
      }

      if (d.face && d.face.print) printProj = p;
      if (chFrame && chFrame.mount === 'pin_slots' && chFrame.drawPending && chFrame.drawAfterDi === di) {
        chFrame.drawPending = false;
        try { self._drawCarryHandle(ctx, cam, { slabH: hT }, LP, light, chFrame); } catch (eChP) { /* ignore */ }
      }
    });

    if (chFrame && (chFrame.cross || (chFrame.mount === 'pin_slots' && chFrame.drawPending))) {
      try { self._drawCarryHandle(ctx, cam, { slabH: hT }, LP, light, chFrame); } catch (eCh2) { /* ignore */ }
    }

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

    // PET window film patch on the lid underside (model.filmPatches): translucent glossy sheet
    // clipped to the lid openings left by the lifted handle wings; hidden on the 0 % flat blank.
    try { this._drawFilmPatches(ctx, cam); } catch (eFilm) { /* ignore */ }
  };

  FoldView.prototype._drawFilmPatches = function (ctx, cam) {
    var m = this.model, films = (m && m.filmPatches) || [];
    if (!films.length) return;
    var s = this.fold;
    var byId = {};
    m.faces.forEach(function (f, fi) { byId[f.id] = fi; });
    for (var k = 0; k < films.length; k++) {
      var fp = films[k];
      var fi = byId[fp.face];
      if (fi == null) continue;
      var a0 = (fp.show_s != null) ? fp.show_s : 0.40;
      var a1 = (fp.full_s != null) ? fp.full_s : 0.50;
      var alpha = (a1 > a0) ? Math.max(0, Math.min(1, (s - a0) / (a1 - a0))) : (s >= a1 ? 1 : 0);
      if (alpha <= 0.002) continue;
      var proj = this._faceProjector(fi);
      var rectP = (fp.points || []).map(function (p) { var q = cam.project(proj(p)); return [q[0], q[1]]; });
      if (rectP.length < 3) continue;
      var bx0 = Infinity, by0 = Infinity, bx1 = -Infinity, by1 = -Infinity;
      rectP.forEach(function (q) {
        if (q[0] < bx0) bx0 = q[0]; if (q[0] > bx1) bx1 = q[0];
        if (q[1] < by0) by0 = q[1]; if (q[1] > by1) by1 = q[1];
      });
      var ops = fp.openings || [];
      for (var oi = 0; oi < ops.length; oi++) {
        var op = ops[oi].map(function (p) { var q = cam.project(proj(p)); return [q[0], q[1]]; });
        if (op.length < 3) continue;
        ctx.save();
        ctx.beginPath(); tracePoly(ctx, op); ctx.clip();
        ctx.fillStyle = 'rgba(214,236,250,' + (0.20 * alpha).toFixed(3) + ')';
        ctx.fillRect(bx0, by0, bx1 - bx0, by1 - by0);
        try {
          var lg = ctx.createLinearGradient(bx0, by0, bx1, by1);
          lg.addColorStop(0.00, 'rgba(255,255,255,0)');
          lg.addColorStop(0.32, 'rgba(255,255,255,0)');
          lg.addColorStop(0.44, 'rgba(255,255,255,' + (0.30 * alpha).toFixed(3) + ')');
          lg.addColorStop(0.52, 'rgba(255,255,255,' + (0.06 * alpha).toFixed(3) + ')');
          lg.addColorStop(0.62, 'rgba(255,255,255,' + (0.20 * alpha).toFixed(3) + ')');
          lg.addColorStop(0.76, 'rgba(255,255,255,0)');
          lg.addColorStop(1.00, 'rgba(255,255,255,0)');
          ctx.fillStyle = lg; ctx.fillRect(bx0, by0, bx1 - bx0, by1 - by0);
        } catch (eG) { /* ignore */ }
        ctx.restore();
        ctx.beginPath(); tracePoly(ctx, op);
        ctx.lineWidth = 1.1;
        ctx.strokeStyle = 'rgba(232,248,255,' + (0.55 * alpha).toFixed(3) + ')';
        ctx.stroke();
      }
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
          out.push({
            pts: quad, normal: newellNormal(quad), face: null, part: 'main',
            panel: sign > 0 ? 'front' : 'back',
            pillow: { sign: sign, p0: i / nX, p1: (i + 1) / nX, q0: (u0 + 1) / 2, q1: (u1 + 1) / 2 }
          });
        }
      }
    }
  };

  window.PDFold = {
    create: function (canvas) { return new FoldView(canvas); },
    MATERIALS: MATERIALS,
    CAM_PRESETS: CAM_PRESETS,
    BACKDROPS: BACKDROPS,
    LIGHTING: LIGHTING,
    SHEENS: SHEENS
  };
})();
