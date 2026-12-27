/* ParcelDie 3D fold preview — real Three.js PBR WebGL renderer (v2 Phase 2).
 *
 * Drop-in upgrade for three-lite.js: wraps window.PDFold so the generator keeps the exact same
 * API. A page starts on three-lite.js (Canvas 2D) synchronously, and as soon as the self-hosted
 * three.module.min.js module loads this file swaps in a Three.js WebGL PBR view on the same
 * canvas spot with every recorded state call replayed. If WebGL2 is missing or anything throws,
 * the three-lite view simply stays — graceful fallback, zero external CDN (CSP 'self' clean).
 *
 * PBR pipeline: MeshPhysicalMaterial (kraft fibre map/bump/roughness, coated clearcoat, foil
 * metalness, matte black), extruded board thickness + real cut-hole walls + corrugated flute
 * edge strips, per-panel design + full-sheet artwork + plastic carry handles, studio PMREM
 * environment + key/fill/rim directional lights, PCFSoft shadow map, soft contact shadow,
 * ACESFilmic tone mapping, antialiased WebGL2, fold_s/fold_e choreography honoured per hinge.
 */
(function () {
  'use strict';

  var LITE = window.PDFold;
  if (!LITE || LITE.__pbrWrapped) return;

  var scriptEl = document.currentScript;
  var baseUrl = (scriptEl && scriptEl.src) ? scriptEl.src : (location.origin + '/static/js/fold-pbr.js');
  var THREE_URL = new URL('vendor/three.module.min.js', baseUrl).href;

  // ============================================================ shared math (same as three-lite)
  function clamp(v, a, b) { return Math.max(a, Math.min(b, v)); }
  function nowMs() { return (typeof performance !== 'undefined' && performance.now) ? performance.now() : Date.now(); }

  var PITCH_MIN = 0.06, PITCH_MAX = 1.52;
  var MAX_YAW_V = 3.2, MAX_PITCH_V = 1.6, INERTIA_TAU = 0.30, AUTOSPIN_SPEED = 0.62;

  var CAM_PRESETS = {
    iso: { yaw: -0.95, pitch: 0.52 },
    front: { yaw: -Math.PI / 2, pitch: 0.10 },
    back: { yaw: Math.PI / 2, pitch: 0.10 },
    top: { yaw: -Math.PI / 2, pitch: 1.45 },
    side: { yaw: 0.0, pitch: 0.10 },
    reset: { yaw: -0.95, pitch: 0.52, zoom: 1 }
  };

  var MATERIALS = { kraft: [186, 140, 98], white: [243, 239, 228], charcoal: [47, 53, 59] };

  var BACKDROPS = {
    warm: { stops: [[0, '#fffdf8'], [0.55, '#f7f2e8'], [1, '#e9e1d2']] },
    white: { stops: [[0, '#ffffff'], [0.62, '#fbfcfd'], [1, '#edf0f4']] },
    gradient: { stops: [[0, '#f2f7f5'], [0.5, '#e6edf3'], [1, '#f6ece8']] },
    dark: { stops: [[0, '#323942'], [0.55, '#1b2026'], [1, '#0b0e12']] },
    kraftdesk: { stops: [[0, '#d8b98e'], [0.6, '#c9a374'], [1, '#b48a58']] }
  };

  var SHEENS = {
    matte: { gloss: 0.0, foil: null },
    satin: { gloss: 0.45, foil: null },
    spot: { gloss: 1.0, foil: null },
    foil_gold: { gloss: 0.65, foil: '#e2b857' },
    foil_silver: { gloss: 0.6, foil: '#cfd6dd' }
  };

  // Translucent PET window film patch (cake-popup-handle-box lid underside): glossy, slightly
  // blue-white clear sheet — visible through the wing opening once the wings lift off the lid.
  var PET_FILM_OPACITY = 0.30;

  var LIGHTING = {
    softbox: { dir: [-0.36, -0.47, 0.82], key: 1.25, fill: 0.28, rim: 0.48, env: 0.42, exposure: 0.93 },
    dramatic: { dir: [0.85, -0.30, 0.44], key: 1.95, fill: 0.14, rim: 0.8, env: 0.26, exposure: 0.9 },
    topflatlay: { dir: [0.04, 0.10, 0.99], key: 1.1, fill: 0.42, rim: 0.34, env: 0.5, exposure: 0.92 }
  };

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

  // Part translation offset at fold s (same contract as three-lite.js partOffsetAt): default parts
  // slide straight with partProgress(s); parts with `waypoints` follow a multi-stage eased path
  // inside their [fs, fe] window: 0 -> wp[0] -> ... -> offset.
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
  function rgbToHex(r, g, b) {
    function hh(v) { v = clamp(Math.round(v), 0, 255).toString(16); return v.length < 2 ? '0' + v : v; }
    return '#' + hh(r) + hh(g) + hh(b);
  }
  function mixRgb(a, b, t) { return [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t]; }
  function mixHex(h1, h2, t) {
    var a = hexToRgb(h1), b = hexToRgb(h2);
    return rgbToHex(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t);
  }

  // ============================================================ Three.js PBR implementation
  function buildPBR(THREE) {
    var TEX = {};   // procedural textures shared across views
    var panelTexIds = new WeakMap();
    var panelTexSeq = 0;

    function makeTex(size, draw, srgb) {
      var cv = document.createElement('canvas');
      cv.width = size; cv.height = size;
      var c = cv.getContext('2d');
      draw(c, size);
      var t = new THREE.CanvasTexture(cv);
      t.wrapS = t.wrapT = THREE.RepeatWrapping;
      if (srgb) t.colorSpace = THREE.SRGBColorSpace;
      t.anisotropy = 4;
      return t;
    }

    // Subtle tone-on-tone "ParcelDie" studio proof mark baked into the default blank stock texture
    // (diagonal, repeating, ~0.06 visible contrast). Never applied to custom artwork/panel-text
    // faces (those use their own composite map) and never to the paid 2D exports.
    function drawProofMark(c, sz, kind) {
      c.save();
      c.translate(sz / 2, sz / 2);
      c.rotate(-Math.PI / 6);
      c.font = '700 20px -apple-system, "Segoe UI", Roboto, Arial, sans-serif';
      c.textAlign = 'center';
      c.textBaseline = 'middle';
      c.fillStyle = kind === 'matte_black' ? 'rgba(255,255,255,0.085)' : 'rgba(92,62,34,0.085)';
      c.fillText('ParcelDie', 0, -sz * 0.24);
      c.fillText('ParcelDie', sz, -sz * 0.24);
      c.fillText('ParcelDie', -sz, -sz * 0.24);
      c.fillText('ParcelDie', sz * 0.5, sz * 0.26);
      c.fillText('ParcelDie', -sz * 0.5, sz * 0.26);
      c.fillText('ParcelDie', sz * 1.5, sz * 0.26);
      c.restore();
    }

    // Procedural board textures: luminance map (tinted by material.color) + bump + roughness.
    // `map` carries the subtle ParcelDie proof mark; `mapClean` is the same stock without it
    // (used when the face carries custom artwork / logo).
    function fiberTextures(kind) {
      kind = kind || 'kraft';
      if (kind === 'custom') return null;
      if (TEX[kind]) return TEX[kind];
      var strong = kind === 'uncoated_kraft';
      var recycled = kind === 'recycled';
      var coated = kind === 'coated_white';
      function drawFiber(c, sz, withMark) {
        if (coated) {
          c.fillStyle = '#fdfdfc'; c.fillRect(0, 0, sz, sz);
          for (var i = 0; i < 30; i++) { c.fillStyle = 'rgba(190,198,208,0.05)'; c.fillRect((i * 53) % sz, (i * 29) % sz, 2, 2); }
        } else if (kind === 'matte_black') {
          c.fillStyle = '#f4f4f4'; c.fillRect(0, 0, sz, sz);
          for (var b = 0; b < 240; b++) { c.fillStyle = 'rgba(255,255,255,' + (0.04 + (b % 4) * 0.02).toFixed(3) + ')'; c.fillRect((b * 43 + 3) % sz, (b * 71 + 5) % sz, 1, 1); }
        } else {
          c.fillStyle = recycled ? '#f1ece2' : '#f8f3ea'; c.fillRect(0, 0, sz, sz);
          var nFib = strong ? 220 : recycled ? 180 : 150;
          for (var k = 0; k < nFib; k++) {
            var px = (k * 41 + 9) % sz, py = (k * 67 + 3) % sz;
            c.strokeStyle = (k % 4 === 0 ? 'rgba(255,250,240,' : 'rgba(116,80,44,') + (strong ? 0.24 : 0.15) + ')';
            c.lineWidth = k % 5 === 0 ? 1.1 : 0.65;
            var ang = (k % 3 === 0) ? 0.22 : ((k % 3 === 1) ? -0.28 : 0.04);
            var len = 4.5 + (k % 8);
            c.beginPath(); c.moveTo(px, py);
            c.lineTo(px + Math.cos(ang) * len, py + Math.sin(ang) * len); c.stroke();
          }
          var nSpeck = recycled ? 70 : 28;
          for (var sp = 0; sp < nSpeck; sp++) {
            var sx = (sp * 57 + 21) % sz, sy = (sp * 29 + 17) % sz;
            c.fillStyle = sp % 2 ? 'rgba(98,66,36,0.13)' : 'rgba(255,244,222,0.14)';
            c.beginPath(); c.ellipse(sx, sy, 1.4 + (sp % 3) * 0.5, 0.75 + (sp % 2) * 0.4, (sp % 5) * 0.4, 0, Math.PI * 2); c.fill();
          }
        }
        if (withMark) drawProofMark(c, sz, kind);
      }
      var map = makeTex(256, function (c, sz) { drawFiber(c, sz, true); }, true);
      var mapClean = makeTex(256, function (c, sz) { drawFiber(c, sz, false); }, true);
      var bump = makeTex(256, function (c, sz) {
        c.fillStyle = '#808080'; c.fillRect(0, 0, sz, sz);
        if (coated) return;
        for (var k = 0; k < 200; k++) {
          var px = (k * 37 + 11) % sz, py = (k * 71 + 5) % sz;
          c.strokeStyle = k % 2 ? 'rgba(255,255,255,0.28)' : 'rgba(0,0,0,0.24)';
          c.lineWidth = 0.7;
          var ang = (k % 3 === 0) ? 0.2 : -0.22;
          c.beginPath(); c.moveTo(px, py); c.lineTo(px + Math.cos(ang) * (3 + k % 6), py + Math.sin(ang) * (3 + k % 6)); c.stroke();
        }
        for (var d = 0; d < 220; d++) { c.fillStyle = d % 2 ? 'rgba(255,255,255,0.10)' : 'rgba(0,0,0,0.10)'; c.fillRect((d * 53) % sz, (d * 31) % sz, 2, 1); }
      }, false);
      var rough = makeTex(128, function (c, sz) {
        c.fillStyle = '#e4e4e4'; c.fillRect(0, 0, sz, sz);
        for (var k = 0; k < 90; k++) {
          c.fillStyle = k % 2 ? 'rgba(255,255,255,0.22)' : 'rgba(0,0,0,0.16)';
          c.beginPath(); c.ellipse((k * 47) % sz, (k * 23) % sz, 3 + k % 5, 2 + k % 3, 0, 0, Math.PI * 2); c.fill();
        }
      }, false);
      TEX[kind] = { map: map, mapClean: mapClean, bump: bump, rough: rough };
      return TEX[kind];
    }

    function edgeTextures(corrugated) {
      var key = corrugated ? 'edge_corr' : 'edge_plain';
      if (TEX[key]) return TEX[key];
      var cv = document.createElement('canvas'); cv.width = 64; cv.height = 16;
      var c = cv.getContext('2d');
      if (corrugated) {
        c.fillStyle = '#e7cda6'; c.fillRect(0, 0, 64, 16);
        for (var x = 0; x < 64; x += 8) {
          var g = c.createLinearGradient(x, 0, x + 8, 0);
          g.addColorStop(0, '#f3e2c4'); g.addColorStop(0.42, '#c79b65'); g.addColorStop(0.55, '#a67a48'); g.addColorStop(0.68, '#c9a06c'); g.addColorStop(1, '#f3e2c4');
          c.fillStyle = g; c.fillRect(x, 0, 8, 16);
        }
        for (var y = 3; y < 16; y += 5) { c.fillStyle = 'rgba(255,255,255,0.16)'; c.fillRect(0, y, 64, 1.2); }
      } else {
        c.fillStyle = '#f2ecdf'; c.fillRect(0, 0, 64, 16);
        for (var k = 0; k < 26; k++) { c.fillStyle = 'rgba(120,96,64,0.10)'; c.fillRect((k * 13) % 64, (k * 7) % 16, 5, 1); }
      }
      var t = new THREE.CanvasTexture(cv);
      t.colorSpace = THREE.SRGBColorSpace;
      t.wrapS = t.wrapT = THREE.RepeatWrapping;
      t.repeat.set(1 / 3.4, 1);
      t.anisotropy = 4;
      TEX[key] = t;
      return t;
    }

    function blobTexture() {
      if (TEX.blob) return TEX.blob;
      var cv = document.createElement('canvas'); cv.width = 128; cv.height = 128;
      var c = cv.getContext('2d');
      var g = c.createRadialGradient(64, 64, 2, 64, 64, 62);
      g.addColorStop(0, 'rgba(16,20,26,0.50)');
      g.addColorStop(0.5, 'rgba(16,20,26,0.26)');
      g.addColorStop(1, 'rgba(16,20,26,0)');
      c.fillStyle = g; c.fillRect(0, 0, 128, 128);
      var t = new THREE.CanvasTexture(cv);
      t.colorSpace = THREE.SRGBColorSpace;
      TEX.blob = t;
      return t;
    }

    // Studio environment (RoomEnvironment-like): warm key softbox, cool fill, rim, bounce floor.
    function makeEnvMap(renderer) {
      if (TEX.env) return TEX.env;
      var pm = new THREE.PMREMGenerator(renderer);
      var es = new THREE.Scene();
      var room = new THREE.Mesh(new THREE.BoxGeometry(24, 24, 14), new THREE.MeshBasicMaterial({ color: 0x8f8a82, side: THREE.BackSide }));
      es.add(room);
      function panel(w, h, pos, rot, col) {
        var m = new THREE.Mesh(new THREE.PlaneGeometry(w, h), new THREE.MeshBasicMaterial({ color: new THREE.Color(col[0], col[1], col[2]) }));
        m.position.set(pos[0], pos[1], pos[2]); m.rotation.set(rot[0], rot[1], rot[2]); es.add(m); return m;
      }
      // three.js env space is y-up: y = ceiling
      panel(11, 8, [0, 11.5, 0.5], [Math.PI / 2, 0, 0], [9, 9, 9]);            // big top softbox
      panel(7, 6, [-10.5, 3.5, 1.5], [0, Math.PI / 2, 0], [7.5, 5.4, 3.6]);    // warm key panel (left)
      panel(6, 5, [10.5, 4.5, 0.5], [0, -Math.PI / 2, 0], [3.2, 4.4, 6.0]);     // cool fill panel (right)
      panel(5, 4, [2.5, 6.5, -10.5], [0, 0, 0], [5.5, 5.2, 4.6]);               // rim panel (back)
      panel(10, 8, [0, -9.5, 0], [-Math.PI / 2, 0, 0], [1.3, 1.1, 0.9]);       // floor bounce
      var rt = pm.fromScene(es, 0.04);
      es.traverse(function (o) { if (o.geometry) o.geometry.dispose(); if (o.material) o.material.dispose(); });
      pm.dispose();
      TEX.env = rt.texture;
      return rt.texture;
    }

    function shapeFromPoly(poly, holes, holeFilter) {
      var shape = new THREE.Shape();
      for (var i = 0; i < poly.length; i++) {
        if (i === 0) shape.moveTo(poly[i][0], poly[i][1]); else shape.lineTo(poly[i][0], poly[i][1]);
      }
      shape.closePath();
      if (holes && holes.length) {
        for (var hi = 0; hi < holes.length; hi++) {
          var hole = holes[hi];
          if (!hole || !hole.points || hole.points.length < 3) continue;
          if (holeFilter && !holeFilter(hole)) continue;
          var path = new THREE.Path();
          for (var pi = 0; pi < hole.points.length; pi++) {
            if (pi === 0) path.moveTo(hole.points[pi][0], hole.points[pi][1]); else path.lineTo(hole.points[pi][0], hole.points[pi][1]);
          }
          path.closePath();
          shape.holes.push(path);
        }
      }
      return shape;
    }

    function PBRView(canvas) {
      this.rendererName = 'pbr';
      this.canvas = canvas;
      var r = new THREE.WebGLRenderer({ canvas: canvas, antialias: true, alpha: true, preserveDrawingBuffer: true, powerPreference: 'high-performance' });
      r.setPixelRatio(Math.min(2, window.devicePixelRatio || 1));
      r.outputColorSpace = THREE.SRGBColorSpace;
      r.toneMapping = THREE.ACESFilmicToneMapping;
      r.toneMappingExposure = 1.06;
      r.shadowMap.enabled = true;
      r.shadowMap.type = THREE.VSMShadowMap;
      r.setClearColor(0x000000, 0);
      this.renderer = r;
      this.scene = new THREE.Scene();
      this.scene.environment = makeEnvMap(r);
      this.camera = new THREE.PerspectiveCamera(26, 1, 1, 20000);
      this.camera.up.set(0, 0, 1);

      // state mirror of three-lite FoldView
      this.model = null;
      this.chains = null;
      this.fold = 1;
      this.openYaw = -Math.PI / 2;   // world yaw of the box's opening (front) side; set per model
      this.yaw = CAM_PRESETS.iso.yaw;
      this.pitch = CAM_PRESETS.iso.pitch;
      this.zoom = 1;
      this.material = 'kraft';
      this.accent = null;
      this.labelImg = null;
      this.artwork = null;
      this.outerColor = MATERIALS.kraft.slice();
      this.innerColor = MATERIALS.kraft.slice();
      this._outerHex = '#ba8c62';
      this._innerHex = '#ba8c62';
      this.gloss = 0;
      this.backdrop = 'warm';
      this.lighting = 'softbox';
      this.sheen = 'matte';
      this.foil = null;
      this.texture = 'kraft';
      this.corrugated = false;
      this.fluteEdge = true;
      this.boardT = 3.0;
      this.boardFamily = 'corrugated';
      this.carryHandle = 'none';
      this.insertHint = null;
      this.showInsertHint = true;
      this.design = null;
      this.faceOuterSign = {};
      this.panelBasis = {};
      this.sheet = null;
      this.radius = 100;
      this.center = [0, 0, 0];
      this.autoSpin = false;
      this.autoSpinSpeed = AUTOSPIN_SPEED;
      this.onZoom = null;
      this.onAutoSpinChange = null;
      this.onOrbit = null;
      this._w = 0; this._h = 0;
      this._drawRaf = 0; this._dirty = false; this._motionRaf = 0; this._lastTick = 0;
      this._inertia = null; this._foldAnim = 0; this._anim = null;
      this._faces = [];          // per-face geometry records
      this._films = [];          // PET window film patch meshes (model.filmPatches)
      this._matCache = {};       // material cache
      this._artGroup = null; this._arts = []; this._artTex = null; this._artKey = '';
      this._assetRoot = new THREE.Group();
      this.scene.add(this._assetRoot);
      this._worldRoot = new THREE.Group();
      this._worldRoot.matrixAutoUpdate = false;
      this._assetRoot.add(this._worldRoot);
      this._handleGroup = null;
      this._hintGroup = null;
      this._pillow = null;
      this._bbox = null;
      this._buildStage();
      this._bind();
    }

    // ---- stage: lights, shadow catcher floor, contact shadow blob
    PBRView.prototype._buildStage = function () {
      var key = new THREE.DirectionalLight(0xfff1dc, 2.6);
      key.castShadow = true;
      key.shadow.mapSize.set(1024, 1024);
      key.shadow.bias = -0.0008;
      key.shadow.normalBias = 1.4;
      key.shadow.radius = 22;
      key.shadow.blurSamples = 24;
      var fill = new THREE.DirectionalLight(0xcfe0ff, 0.85);
      var rim = new THREE.DirectionalLight(0xffe7c8, 0.9);
      var hemi = new THREE.HemisphereLight(0xffffff, 0x9a8a76, 0.35);
      this.scene.add(key); this.scene.add(key.target);
      this.scene.add(fill); this.scene.add(fill.target);
      this.scene.add(rim); this.scene.add(rim.target);
      this.scene.add(hemi);
      this._lights = { key: key, fill: fill, rim: rim, hemi: hemi };

      var catcher = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), new THREE.ShadowMaterial({ color: 0x241a12, opacity: 0.17, transparent: true, depthWrite: false }));
      catcher.receiveShadow = true;
      catcher.matrixAutoUpdate = false;
      this.scene.add(catcher);
      this._catcher = catcher;

      var blob = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), new THREE.MeshBasicMaterial({ map: blobTexture(), transparent: true, depthWrite: false, toneMapped: false, opacity: 0.9 }));
      blob.matrixAutoUpdate = false;
      blob.renderOrder = 1;
      this.scene.add(blob);
      this._blob = blob;
    };

    // ---- fold math (ports of three-lite)
    PBRView.prototype._rawPoint = function (fi, pt) {
      var f = this.model.faces[fi];
      var chain = this.chains[fi];
      var s = this.fold;
      var off = partOffsetAt(this.byPart && this.byPart[f.part], s);
      var p = [pt[0], pt[1], 0];
      for (var i = 0; i < chain.length; i++) {
        var hg = chain[i];
        var local = (hg.fe <= hg.fs) ? s : Math.max(0, Math.min(1, (s - hg.fs) / (hg.fe - hg.fs)));
        p = rotHinge(p, hg.a, hg.b, hg.angle * local);
      }
      p[0] += off[0]; p[1] += off[1]; p[2] += off[2];
      return p;
    };

    // The stored `nudge` is authored for the fully folded face. Carry it rigidly with the face's
    // hinge chain at every fold state so it stays on the panel's thickness axis instead of
    // sliding sideways into its neighbour while the face is still rotating.
    PBRView.prototype._nudgeVec = function (fi) {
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

    PBRView.prototype._toWorld = function (p) {
      var tilt = this.tiltX || 0;
      if (tilt) {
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

    PBRView.prototype._faceOffsets = function (fi) {
      var f = this.model.faces[fi];
      var s = this.fold;
      var out = [0, 0, 0];
      if (f.lift) {
        var self = this;
        var pts = f.poly.map(function (pt) { return self._rawPoint(fi, pt); });
        var n = newellNormal(pts);
        out[0] += n[0] * f.lift * s; out[1] += n[1] * f.lift * s; out[2] += n[2] * f.lift * s;
      }
      if (f.nudge) { var nv = this._nudgeVec(fi); out[0] += nv[0]; out[1] += nv[1]; out[2] += nv[2]; }
      return out;
    };

    PBRView.prototype._faceProjector = function (fi) {
      var self = this;
      var o = this._faceOffsets(fi);
      return function (pt) {
        var p = self._rawPoint(fi, pt);
        p[0] += o[0]; p[1] += o[1]; p[2] += o[2];
        return self._toWorld(p);
      };
    };

    PBRView.prototype._buildPolys = function () {
      var self = this, s = this.fold, out = [];
      if (!this.model) return out;
      if (this.model.type === 'pillow') return out;
      this.model.faces.forEach(function (f, fi) {
        var pts = f.poly.map(function (pt) { return self._rawPoint(fi, pt); });
        var n = newellNormal(pts);
        if (f.lift) {
          for (var k = 0; k < pts.length; k++) pts[k] = [pts[k][0] + n[0] * f.lift * s, pts[k][1] + n[1] * f.lift * s, pts[k][2] + n[2] * f.lift * s];
        }
        if (f.nudge) {
          var nv = self._nudgeVec(fi);
          for (var kn = 0; kn < pts.length; kn++) pts[kn] = [pts[kn][0] + nv[0], pts[kn][1] + nv[1], pts[kn][2] + nv[2]];
        }
        var wpts = pts.map(function (p) { return self._toWorld(p); });
        out.push({ pts: wpts, normal: newellNormal(wpts), face: f, part: f.part, fi: fi });
      });
      return out;
    };

    // Panel design basis — exact port of three-lite (design frame -> flat sheet, upright on the closed box).
    PBRView.prototype._buildPanelBasis = function (pl, centroid, osign) {
      var f = pl.face;
      if (!f || !f.poly || f.poly.length < 3) return null;
      var fi = pl.fi;
      var fp = this._faceProjector(fi);
      var poly = f.poly;
      var sheet = poly.map(function (pt) { return [pt[0], -pt[1]]; });
      var sref = [0, 0];
      var sx0 = Infinity, sx1 = -Infinity, sy0 = Infinity, sy1 = -Infinity;
      sheet.forEach(function (p) {
        if (p[0] < sx0) sx0 = p[0]; if (p[0] > sx1) sx1 = p[0];
        if (p[1] < sy0) sy0 = p[1]; if (p[1] > sy1) sy1 = p[1];
      });
      sref[0] = (sx0 + sx1) / 2; sref[1] = (sy0 + sy1) / 2;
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
      var eY = [-eYm[0], -eYm[1], -eYm[2]];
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
          var fwd = side === 'outer' ? [-nOut[0], -nOut[1], -nOut[2]] : [nOut[0], nOut[1], nOut[2]];
          right = norm(cross(fwd, [0, 0, 1]));
          up = norm(cross(right, fwd));
        } else if (nOut[2] > 0) {
          if (side === 'outer') { right = [1, 0, 0]; up = [0, 1, 0]; }
          else {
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
        } else { right = [1, 0, 0]; up = [0, 1, 0]; }
        var down = [-up[0], -up[1], -up[2]];
        var a1 = dot(eX, right), a2 = dot(eX, down), b1 = dot(eY, right), b2 = dot(eY, down);
        var M = [a1, a2, b1, b2];
        var u0d = Infinity, u1d = -Infinity, v0d = Infinity, v1d = -Infinity;
        sheet.forEach(function (p) {
          var rx = p[0] - sref[0], ry = p[1] - sref[1];
          var du = a1 * rx + b1 * ry, dv = a2 * rx + b2 * ry;
          if (du < u0d) u0d = du; if (du > u1d) u1d = du;
          if (dv < v0d) v0d = dv; if (dv > v1d) v1d = dv;
        });
        out[side] = { M: M, ref: sref, u0: u0d, v0: v0d, dw: Math.max(1e-6, u1d - u0d), dh: Math.max(1e-6, v1d - v0d) };
      }
      return out;
    };

    // ---- setModel: analyse chains, outer signs, panel basis, build extruded PBR geometry
    PBRView.prototype.setModel = function (model) {
      this._disposeModel();
      this.model = model;
      this._handleKey = '';
      this.faceOuterSign = {};
      this.panelBasis = {};
      this._faces = [];
      this._pillow = null;
      this.sheet = (model && model.sheet) ? model.sheet : null;
      this.radius = 100; this.center = [0, 0, 0];
      if (!model) { this.chains = null; this.draw(); return; }
      if (model.type === 'pillow') {
        this.tube = false; this.tiltX = 0;
        this.chains = null;
        this._buildPillow();
        this.draw();
        return;
      }
      this.tube = model.upAxis === 'y';
      this.tiltX = (model.tiltX || 0) * Math.PI / 180;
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
      this.center = model.center || [0, 0, 0];

      // outer-side sign + panel design basis at the closed state (same as three-lite)
      var prevFold = this.fold;
      var signs = {}, basis = {};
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
        var self = this;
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
        // opening-side detection (front / tuck / lock / lid) in the closed-state world frame
        try { openYaw = this._computeOpenYaw(closed, cc, signs); } catch (e0) { openYaw = null; }
      } catch (e) { /* keep empty signs */ }
      this.fold = prevFold;
      this.faceOuterSign = signs;
      this.panelBasis = basis;
      var prevOpen = this.openYaw || -Math.PI / 2;
      this.openYaw = (openYaw == null) ? -Math.PI / 2 : openYaw;
      this.yaw += (this.openYaw - prevOpen);   // re-anchor camera to the new opening side, keep user orbit offset

      this._buildFaces(model);
      this._applyMaterials();
      this.draw();
    };

    PBRView.prototype._disposeModel = function () {
      if (this._worldRoot) {
        while (this._worldRoot.children.length) {
          var ch = this._worldRoot.children.pop();
          this._disposeObject(ch);
        }
      }
      if (this._pillow) { this._disposeObject(this._pillow); this._pillow = null; }
      if (this._handleGroup) { this._disposeObject(this._handleGroup); this._handleGroup = null; }
      if (this._hintGroup) { this._disposeObject(this._hintGroup); this._hintGroup = null; }
      if (this._arts) { this._arts.forEach(function (m) { if (m) m.removeFromParent && m.removeFromParent(); }); this._arts = []; }
      if (this._artTex) { this._artTex.dispose(); this._artTex = null; }
      this._faces = [];
      this._films = [];
    };

    PBRView.prototype._disposeObject = function (obj) {
      var self = this;
      obj.traverse(function (o) {
        if (o.geometry) o.geometry.dispose();
        // materials are cached in _matCache (shared) or per-view special; dispose only non-cached
        if (o.material && o.material.userData && o.material.userData.__temp) o.material.dispose();
      });
      if (obj.parent) obj.parent.remove(obj);
    };

    PBRView.prototype._tVis = function () {
      return (this.model && this.model.type === 'rig') ? Math.max(0.45, this.boardT || 1.5) : 0;
    };

    // Which side of the folded box is its opening / front (the side the user should see first)?
    // Priority: a wall-like face called FRONT -> *front* -> tuck / lock / clasp -> the printed face.
    // For lid-print boxes (hexagon, tube...) the lid opens away from its hinge line; for flat
    // envelopes the opening flap sits away from the centre. Returns world yaw in radians or null.
    PBRView.prototype._computeOpenYaw = function (closed, cc, signs) {
      var self = this;
      var list = [];
      closed.forEach(function (pl) {
        if (!pl.face) return;
        list.push({ fi: pl.fi, face: pl.face, n: pl.normal, pts: pl.pts, sign: signs[pl.fi] || 1 });
      });
      function centroid(pts) {
        var c = [0, 0, 0];
        pts.forEach(function (p) { c[0] += p[0]; c[1] += p[1]; c[2] += p[2]; });
        var n = pts.length || 1;
        return [c[0] / n, c[1] / n, c[2] / n];
      }
      function outN(e) { return [e.n[0] * e.sign, e.n[1] * e.sign, e.n[2] * e.sign]; }
      function priOf(f) {
        var fid = String(f.id || '').toLowerCase(), lab = String(f.label || '').toLowerCase();
        if (fid === 'front' || lab === 'front' || lab.indexOf('front ') === 0 || lab.indexOf('front(') === 0) return 0;
        if (fid.indexOf('front') >= 0 || lab.indexOf('front') >= 0) return 1;
        if (fid.indexOf('tuck') >= 0 || lab.indexOf('tuck') >= 0 || fid.indexOf('lock') >= 0 || lab.indexOf('lock') >= 0 ||
            fid.indexOf('clasp') >= 0 || lab.indexOf('clasp') >= 0) return 2;
        if (f.print) return 3;
        return -1;
      }
      var cands = list.filter(function (e) { return priOf(e.face) >= 0; })
        .sort(function (a, b) { return priOf(a.face) - priOf(b.face); });
      // 0) OPENING SIDE (2026-12-26): a TUCK flap that hangs against a wall when closed marks the
      // side the box OPENS from.  Tuck-end / straight-tuck / snap-lock / auto-lock cartons hinge
      // their lid on the FRONT panel and the tuck lands inside the BACK wall — the camera must see
      // the tuck / opening side, not the hinge side (highest tuck = the top closure the user opens).
      var tucks = list.filter(function (e) {
        var fid = String(e.face.id || '').toLowerCase(), lab = String(e.face.label || '').toLowerCase();
        if (fid.indexOf('tuck') < 0 && lab.indexOf('tuck') < 0) return false;
        var n = outN(e);
        return Math.sqrt(n[0] * n[0] + n[1] * n[1]) > 0.5;
      });
      if (tucks.length) {
        tucks.sort(function (a, b) { return centroid(b.pts)[2] - centroid(a.pts)[2]; });
        var tn = outN(tucks[0]);
        return Math.atan2(tn[1], tn[0]);
      }
      // 0b) PRINTED outer face on a wall: show the design face first (e.g. five-panel folder
      // prints on its TOP cover panel, which is a broad face, not the FRONT spine).
      // The printed face's outward direction is judged from the closed shell's area-weighted
      // centroid (interior ref): the bbox centre lies ON the sloped panel of a wedge box
      // (sandwich-wedge: dot = -3.7), which flipped the sign and aimed the camera at the blank
      // back wall (2026-12-27 batch-2 audit).
      var iref = (function () {
        var w = 0, ix = 0, iy = 0, iz = 0;
        list.forEach(function (e) {
          var pts = e.pts || [], n = pts.length; if (n < 3) return;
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
      for (var pi = 0; pi < list.length; pi++) {
        if (!list[pi].face.print) continue;
        var pn = outN(list[pi]);
        var pc = centroid(list[pi].pts);
        var away = list[pi].n[0] * (pc[0] - iref[0]) + list[pi].n[1] * (pc[1] - iref[1]) + list[pi].n[2] * (pc[2] - iref[2]);
        if (away < 0) pn = [-pn[0], -pn[1], -pn[2]];
        if (Math.sqrt(pn[0] * pn[0] + pn[1] * pn[1]) > 0.5) return Math.atan2(pn[1], pn[0]);
      }
      // 1) wall-like candidate face: its outward normal is the opening direction
      for (var i = 0; i < cands.length; i++) {
        var n = outN(cands[i]);
        var h = Math.sqrt(n[0] * n[0] + n[1] * n[1]);
        if (h > 0.5) return Math.atan2(n[1], n[0]);
      }
      // 2) lid-like candidate with a hinge: opens away from the hinge line
      for (var j = 0; j < cands.length; j++) {
        var e = cands[j];
        var f = e.face;
        if (f.hinge && f.hinge.a && f.hinge.b) {
          var fp = self._faceProjector(e.fi);
          var hm = [(f.hinge.a[0] + f.hinge.b[0]) / 2, (f.hinge.a[1] + f.hinge.b[1]) / 2];
          var hw = fp(hm);
          var c = centroid(e.pts);
          var dx = c[0] - hw[0], dy = c[1] - hw[1];
          if (Math.sqrt(dx * dx + dy * dy) > 1.5) return Math.atan2(dy, dx);
        }
      }
      // 3) flat-lying candidate (envelope / card / sleeve): opens away from the box centre
      for (var k = 0; k < cands.length; k++) {
        var c3 = centroid(cands[k].pts);
        var dx3 = c3[0] - cc[0], dy3 = c3[1] - cc[1];
        if (Math.sqrt(dx3 * dx3 + dy3 * dy3) > 2.0) return Math.atan2(dy3, dx3);
      }
      return null;
    };

    PBRView.prototype._buildFaces = function (model) {
      var THREE_OK = true;
      var tVis = this._tVis();
      var self = this;
      var faces = this._faces = [];
      model.faces.forEach(function (f, fi) {
        if (!f || !f.poly || f.poly.length < 3) return;
        var rec = { fi: fi, face: f, outerDir: 1, group: null, edge: null, capO: null, capI: null, windows: [], crease: null, perf: null };
        try {
          var poly = f.poly;
          var nz = newellNormal(poly.map(function (p) { return [p[0], p[1], 0]; }))[2];
          var osign = (self.faceOuterSign && self.faceOuterSign[fi]) || 1;
          rec.outerDir = (nz * osign >= 0) ? 1 : -1;
          var shape = shapeFromPoly(poly, f.holes);
          var group = new THREE.Group();
          group.matrixAutoUpdate = false;
          self._worldRoot.add(group);
          rec.group = group;

          // extruded slab with real cut-hole walls + beveled edges. ExtrudeGeometry adds the bevel
          // OUTSIDE `depth` on both ends, so shrink depth by 2×bevelThickness to land exactly on ±tVis/2.
          var bt = Math.min(0.28, tVis * 0.30), bs = Math.min(0.32, tVis * 0.36);
          var exDepth = Math.max(0.05, tVis - 2 * bt);
          var exOpts = { depth: exDepth, bevelEnabled: true, bevelThickness: bt, bevelSize: bs, bevelSegments: 1, steps: 1, curveSegments: 4 };
          var edgeGeo = new THREE.ExtrudeGeometry(shape, exOpts);
          edgeGeo.translate(0, 0, -exDepth / 2);
          var edgeMesh = new THREE.Mesh(edgeGeo, self._edgeMaterial());
          edgeMesh.castShadow = true; edgeMesh.receiveShadow = true;
          group.add(edgeMesh);
          rec.edge = edgeMesh;

          var half = tVis / 2 + 0.03;
          var capGeoO = new THREE.ShapeGeometry(shape, 4);
          var capGeoI = new THREE.ShapeGeometry(shape, 4);
          // UV arrays: sheet-tiled (kraft fiber) and design-space (panel text)
          var uvSheetO = new Float32Array(capGeoO.attributes.position.count * 2);
          var uvDesignO = new Float32Array(capGeoO.attributes.position.count * 2);
          var uvDesignI = new Float32Array(capGeoI.attributes.position.count * 2);
          var posO = capGeoO.attributes.position;
          var basisO = self.panelBasis[f.id] && self.panelBasis[f.id].outer;
          var basisI = self.panelBasis[f.id] && self.panelBasis[f.id].inner;
          for (var vi = 0; vi < posO.count; vi++) {
            var px = posO.getX(vi), py = posO.getY(vi);
            uvSheetO[vi * 2] = px / 110; uvSheetO[vi * 2 + 1] = py / 110;
            setDesignUV(uvDesignO, vi, px, py, basisO);
            setDesignUV(uvDesignI, vi, px, py, basisI);
          }
          capGeoO.setAttribute('uv', new THREE.BufferAttribute(uvSheetO, 2));
          capGeoI.setAttribute('uv', new THREE.BufferAttribute(uvSheetO.slice(), 2));
          // NB: no negative scaling here — DoubleSide materials flip the shading normal for back
          // faces via gl_FrontFacing, so a scaled cap would double-flip its lighting (dark top).
          capGeoO.translate(0, 0, rec.outerDir * half);
          capGeoI.translate(0, 0, -rec.outerDir * half);
          rec.uvSheetO = uvSheetO; rec.uvSheetI = uvSheetO.slice();
          rec.uvDesignO = uvDesignO; rec.uvDesignI = uvDesignI;

          var capO = new THREE.Mesh(capGeoO, self._materialFor(f, 'outer'));
          capO.receiveShadow = true; capO.castShadow = false;
          var capI = new THREE.Mesh(capGeoI, self._materialFor(f, 'inner'));
          capI.receiveShadow = true;
          group.add(capO); group.add(capI);
          rec.capO = capO; rec.capI = capI;

          // translucent acetate film over window cutouts
          var anti = tVis / 2 + 0.16;
          (f.holes || []).forEach(function (hole) {
            if (!hole || hole.kind !== 'window' || !hole.points || hole.points.length < 3) return;
            var wShape = shapeFromPoly(hole.points, null);
            var wGeo = new THREE.ShapeGeometry(wShape, 4);
            wGeo.translate(0, 0, rec.outerDir * anti);
            var wMesh = new THREE.Mesh(wGeo, self._acetateMaterial());
            wMesh.renderOrder = 3;
            group.add(wMesh);
            rec.windows.push(wMesh);
          });

          // subtle crease / hinge seam line on the outer surface
          if (f.hinge && f.hinge.a && f.hinge.b) {
            var cz = rec.outerDir * (tVis / 2 + 0.05);
            var cg = new THREE.BufferGeometry().setFromPoints([
              new THREE.Vector3(f.hinge.a[0], f.hinge.a[1], cz),
              new THREE.Vector3(f.hinge.b[0], f.hinge.b[1], cz)
            ]);
            var lm = new THREE.LineBasicMaterial({ color: 0x2a1c10, transparent: true, opacity: 0.30, depthWrite: false });
            lm.userData.__temp = true;
            var cl = new THREE.Line(cg, lm);
            group.add(cl);
            rec.crease = cl;
          }
          // perforation / tear-strip dashed hint
          if (f.perf && f.perf.length) {
            var pts = [];
            var pz = rec.outerDir * (tVis / 2 + 0.07);
            f.perf.forEach(function (ln) {
              if (ln && ln.length >= 2) {
                for (var i = 0; i < ln.length - 1; i++) {
                  pts.push(new THREE.Vector3(ln[i][0], ln[i][1], pz));
                  pts.push(new THREE.Vector3(ln[i + 1][0], ln[i + 1][1], pz));
                }
              }
            });
            if (pts.length) {
              var pg = new THREE.BufferGeometry().setFromPoints(pts);
              var pm = new THREE.LineDashedMaterial({ color: 0xffffff, transparent: true, opacity: 0.85, dashSize: 3, gapSize: 2.5, depthWrite: false });
              pm.userData.__temp = true;
              var pl = new THREE.LineSegments(pg, pm);
              pl.computeLineDistances();
              group.add(pl);
              rec.perf = pl;
            }
          }
          // local bbox for camera fit
          var bx0 = Infinity, by0 = Infinity, bx1 = -Infinity, by1 = -Infinity;
          poly.forEach(function (p) {
            if (p[0] < bx0) bx0 = p[0]; if (p[0] > bx1) bx1 = p[0];
            if (p[1] < by0) by0 = p[1]; if (p[1] > by1) by1 = p[1];
          });
          rec.bbox = [bx0, by0, bx1, by1];
          faces.push(rec);
        } catch (e) {
          if (window.console) console.warn('[fold-pbr] face failed', f && f.id, e);
        }
      });
      this._buildFilms(model);
    };

    // PET window film patch (model.filmPatches): a flat rectangle riding rigidly on the lid plane
    // (`patch.face`, e.g. lid_left) just off the inner surface.  Hidden at fold 0 and faded in
    // by draw() as the wings lift off the lid (show_s -> full_s), so it never covers the flat blank.
    PBRView.prototype._buildFilms = function (model) {
      this._films = [];
      var films = (model && model.filmPatches) || [];
      if (!films.length) return;
      var tVis = this._tVis();
      var self = this;
      var recById = {};
      this._faces.forEach(function (rec) { if (rec.face) recById[rec.face.id] = rec; });
      films.forEach(function (fp) {
        if (!fp || !fp.points || fp.points.length < 3) return;
        var refRec = recById[fp.face];
        if (!refRec || !refRec.group) return;
        try {
          var shape = new THREE.Shape();
          fp.points.forEach(function (pt, pi) { if (pi === 0) shape.moveTo(pt[0], pt[1]); else shape.lineTo(pt[0], pt[1]); });
          shape.closePath();
          var geo = new THREE.ShapeGeometry(shape, 4);
          geo.translate(0, 0, -refRec.outerDir * (tVis / 2 + 0.06));   // glued to the lid underside
          var mesh = new THREE.Mesh(geo, self._petFilmMaterial());
          mesh.renderOrder = 4;
          mesh.visible = false;
          mesh.castShadow = false; mesh.receiveShadow = false;
          refRec.group.add(mesh);
          self._films.push({ mesh: mesh, patch: fp });
        } catch (eF) {
          if (window.console) console.warn('[fold-pbr] film patch failed', fp && fp.id, eF);
        }
      });
    };

    function setDesignUV(arr, vi, px, py, basis) {
      if (!basis || !basis.M) { arr[vi * 2] = px / 110; arr[vi * 2 + 1] = py / 110; return; }
      // poly (x, y) -> sheet (x, -y); design = M^T · (sheet - ref)
      var sx = px - basis.ref[0], sy = -py - basis.ref[1];
      var M = basis.M; // sheet_x = a1*u + a2*v ; sheet_y = b1*u + b2*v
      var det = M[0] * M[3] - M[1] * M[2] || 1;
      var u = (M[3] * sx - M[1] * sy) / det;
      var v = (-M[2] * sx + M[0] * sy) / det;
      // design coords are measured from the basis origin (u0, v0) — the face's own bbox corner,
      // i.e. the same origin generator.js panelTexture() draws the canvas from. (2026-12-26:
      // without subtracting u0/v0 only one quadrant of the panel texture mapped to the face,
      // so Panel Editor text/barcodes landed half off the 3D box.)
      arr[vi * 2] = (u - basis.u0) / basis.dw;
      arr[vi * 2 + 1] = 1 - (v - basis.v0) / basis.dh;   // design top-left -> texture top-left (flipY)
    }

    // ---- materials
    PBRView.prototype._edgeMaterial = function () {
      var corr = !!(this.corrugated || this.boardFamily === 'corrugated');
      var key = 'edge|' + corr + '|' + (this.corrugated && this.fluteEdge === false ? 'n' : 'r');
      if (this._matCache[key]) return this._matCache[key];
      var m;
      if (corr) {
        m = new THREE.MeshStandardMaterial({
          map: edgeTextures(true), color: 0xffffff, roughness: 0.9, metalness: 0,
          side: THREE.DoubleSide, bumpMap: edgeTextures(true), bumpScale: 0.25
        });
      } else {
        var core = mixHex(this._outerHex || '#ba8c62', '#faf5e9', 0.62);
        m = new THREE.MeshStandardMaterial({ map: edgeTextures(false), color: core, roughness: 0.92, metalness: 0, side: THREE.DoubleSide });
      }
      this._matCache[key] = m;
      return m;
    };

    PBRView.prototype._acetateMaterial = function () {
      if (this._matCache['acetate']) return this._matCache['acetate'];
      var m = new THREE.MeshPhysicalMaterial({
        color: 0xdceefb, transparent: true, opacity: 0.26, roughness: 0.04, metalness: 0,
        clearcoat: 1.0, clearcoatRoughness: 0.03, envMapIntensity: 1.7, side: THREE.DoubleSide, depthWrite: false
      });
      this._matCache['acetate'] = m;
      return m;
    };

    // Clear PET window film (thicker / glossier than the acetate window skin): soft blue-white
    // tint, wet clearcoat sheen, opacity driven per fold state in draw().
    PBRView.prototype._petFilmMaterial = function () {
      if (this._matCache['petfilm']) return this._matCache['petfilm'];
      var m = new THREE.MeshPhysicalMaterial({
        color: 0xd9ecfa, transparent: true, opacity: PET_FILM_OPACITY, roughness: 0.05, metalness: 0,
        clearcoat: 1.0, clearcoatRoughness: 0.03, envMapIntensity: 1.8, ior: 1.57, side: THREE.DoubleSide, depthWrite: false
      });
      this._matCache['petfilm'] = m;
      return m;
    };

    PBRView.prototype._surfaceColor = function (pd, sideKey) {
      var hex = (pd && pd.bg) ? pd.bg : (sideKey === 'outer' ? this._outerHex : this._innerHex);
      if (this.accent) hex = mixHex(hex, this.accent, 0.42);
      if (sideKey === 'inner') hex = mixHex(hex, '#181410', 0.14);
      return hex;
    };

    PBRView.prototype._materialFor = function (face, sideKey) {
      var pd = (this.design && this.design.panels && face && this.design.panels[face.id]) ? this.design.panels[face.id][sideKey] : null;
      var texCv = pd && pd.tex ? pd.tex : null;
      var texId = 0;
      if (texCv) { if (!panelTexIds.has(texCv)) panelTexIds.set(texCv, ++panelTexSeq); texId = panelTexIds.get(texCv); }
      var baseHex = this._surfaceColor(pd, sideKey);
      var texKind = this.texture || 'kraft';
      var key = ['mat', sideKey, baseHex, texId, this.gloss, this.sheen, this.foil || '', texKind, this.corrugated ? 1 : 0].join('|');
      if (this._matCache[key]) return this._matCache[key];

      var gloss = this.gloss || 0;
      var mat;
      var foilHex = this.foil;
      if (foilHex) {
        mat = new THREE.MeshPhysicalMaterial({
          color: foilHex, metalness: 0.92, roughness: 0.24, clearcoat: 0.45, clearcoatRoughness: 0.18,
          envMapIntensity: 1.55, side: THREE.DoubleSide
        });
        var ft = fiberTextures(texKind);
        if (ft) { mat.bumpMap = ft.bump; mat.bumpScale = 0.22; mat.roughnessMap = ft.rough; }
      } else {
        var rough = gloss <= 0.05 ? 0.88 : (gloss < 0.7 ? 0.56 : 0.36);
        if (sideKey === 'inner') rough = Math.min(0.96, rough + 0.05);
        var clearcoat = gloss >= 0.7 ? 0.85 : (gloss > 0.25 ? 0.32 : 0.0);
        mat = new THREE.MeshPhysicalMaterial({
          color: baseHex, roughness: rough, metalness: 0,
          clearcoat: clearcoat, clearcoatRoughness: gloss >= 0.7 ? 0.12 : 0.3,
          envMapIntensity: sideKey === 'outer' ? 0.85 : 0.5, side: THREE.DoubleSide
        });
        if (texCv) {
          // composite panel design: base colour + fibre + text/logo canvas
          var cw = Math.max(16, texCv.width || 256), chh = Math.max(16, texCv.height || 256);
          var cv = document.createElement('canvas'); cv.width = cw; cv.height = chh;
          var c2 = cv.getContext('2d');
          c2.fillStyle = baseHex; c2.fillRect(0, 0, cw, chh);
          var ftc = fiberTextures(texKind);
          if (ftc && ftc.map && ftc.map.image) {
            // multiply the paper grain over the panel colour (same maths as the blank-stock mean
            // colour × fibre map) — a 50%-alpha white overlay washed blush/black panels out grey
            var pat = c2.createPattern(ftc.map.image, 'repeat');
            c2.globalCompositeOperation = 'multiply';
            c2.fillStyle = pat; c2.fillRect(0, 0, cw, chh);
            c2.globalCompositeOperation = 'source-over';
          }
          try { c2.drawImage(texCv, 0, 0, cw, chh); } catch (e) { /* ignore */ }
          var pt = new THREE.CanvasTexture(cv);
          pt.colorSpace = THREE.SRGBColorSpace;
          pt.anisotropy = 4;
          mat.map = pt;
          mat.color.set(0xffffff);
        } else {
          var ft = fiberTextures(texKind);
          if (ft) {
            // subtle ParcelDie proof mark on blank stock; hidden when the user added artwork/logo
            mat.map = (this.artwork && this.artwork.img) ? ft.mapClean : ft.map;
            mat.bumpMap = ft.bump;
            mat.bumpScale = gloss >= 0.7 ? 0.12 : 0.42;
            mat.roughnessMap = ft.rough;
          }
        }
      }
      this._matCache[key] = mat;
      return mat;
    };

    PBRView.prototype._applyMaterials = function () {
      var self = this;
      this._faces.forEach(function (rec) {
        if (rec.capO) rec.capO.material = self._materialFor(rec.face, 'outer');
        if (rec.capI) rec.capI.material = self._materialFor(rec.face, 'inner');
        if (rec.edge) rec.edge.material = self._edgeMaterial();
        // panel-design UV toggle per side
        var pdO = self.design && self.design.panels && self.design.panels[rec.face.id] && self.design.panels[rec.face.id].outer;
        var pdI = self.design && self.design.panels && self.design.panels[rec.face.id] && self.design.panels[rec.face.id].inner;
        if (rec.capO && rec.capO.geometry) self._setCapUV(rec.capO.geometry, rec, 'outer', !!(pdO && pdO.tex));
        if (rec.capI && rec.capI.geometry) self._setCapUV(rec.capI.geometry, rec, 'inner', !!(pdI && pdI.tex));
      });
      if (this._pillow) this._updatePillowMaterials();
      if (this._handleGroup) { this._rebuildHandle(); }
      if (this._hintGroup) this._rebuildHint();
    };

    PBRView.prototype._setCapUV = function (geo, rec, sideKey, useDesign) {
      var uv = geo.attributes.uv;
      if (!uv) return;
      var src = sideKey === 'outer' ? (useDesign ? rec.uvDesignO : rec.uvSheetO) : (useDesign ? rec.uvDesignI : rec.uvSheetI);
      if (!src) return;
      if (uv.count * 2 === src.length) {
        uv.array.set(src);
        uv.needsUpdate = true;
      }
    };

    // ---- panel design / artwork / label / accent
    PBRView.prototype.setPanelDesign = function (d) { this.design = d || null; this._applyMaterials(); this.draw(); };
    PBRView.prototype.setAccent = function (hex) { this.accent = hex || null; this._applyMaterials(); this.draw(); };
    PBRView.prototype.setLabel = function (img) { this.labelImg = img; this.draw(); };

    PBRView.prototype.setArtwork = function (art) {
      this.artwork = art || null;
      this._applyMaterials();
      this._rebuildArtwork();
      this.draw();
    };

    PBRView.prototype._rebuildArtwork = function () {
      var self = this;
      if (this._artGroup) { this._disposeObject(this._artGroup); this._artGroup = null; }
      this._arts = [];
      if (this._artTex) { this._artTex.dispose(); this._artTex = null; }
      var art = this.artwork;
      if (!art || !art.img || !this.sheet || !this.model || this.model.type !== 'rig') return;
      var sh = this.sheet;
      var SW = Math.max(1e-6, sh.maxx - sh.minx), SH = Math.max(1e-6, sh.maxy - sh.miny);
      var cxS = (sh.minx + sh.maxx) / 2, cyS = (sh.miny + sh.maxy) / 2;
      var scale = art.scale || 1, ox = art.ox || 0, oy = art.oy || 0, flip = art.flip ? -1 : 1;
      var W = 1400, H = Math.max(64, Math.round(W * SH / SW));
      var cv = document.createElement('canvas'); cv.width = W; cv.height = H;
      var c = cv.getContext('2d');
      var pxPerMm = W / SW;
      c.save();
      c.translate((cxS + ox - sh.minx) * pxPerMm, (cyS + oy - sh.miny) * pxPerMm);
      c.scale(-flip, 1); // flip=-1 mirrors
      var iw = art.img.naturalWidth || art.img.width || 1, ih = art.img.naturalHeight || art.img.height || 1;
      c.drawImage(art.img, -0.5 * SW * scale * pxPerMm, -0.5 * SH * scale * pxPerMm, SW * scale * pxPerMm, SH * scale * pxPerMm);
      c.restore();
      var tex = new THREE.CanvasTexture(cv);
      tex.colorSpace = THREE.SRGBColorSpace;
      tex.anisotropy = 4;
      this._artTex = tex;
      var grp = new THREE.Group();
      var mat = new THREE.MeshBasicMaterial({ map: tex, transparent: true, opacity: art.opacity == null ? 0.85 : art.opacity, depthWrite: false, toneMapped: true, side: THREE.DoubleSide });
      mat.userData.__temp = true;
      var tVis = this._tVis();
      this._faces.forEach(function (rec) {
        var f = rec.face;
        if (!f.poly || f.poly.length < 3) return;
        var shape = shapeFromPoly(f.poly, f.holes);
        var geo = new THREE.ShapeGeometry(shape, 4);
        var pos = geo.attributes.position;
        var uv = new Float32Array(pos.count * 2);
        for (var i = 0; i < pos.count; i++) {
          var x = pos.getX(i), y = pos.getY(i); // poly coords; sheet y = -y
          uv[i * 2] = (x - sh.minx) / SW;
          uv[i * 2 + 1] = 1 - ((-y - sh.miny) / SH);
        }
        geo.setAttribute('uv', new THREE.BufferAttribute(uv, 2));
        geo.translate(0, 0, rec.outerDir * (tVis / 2 + 0.09));
        var mesh = new THREE.Mesh(geo, mat);
        mesh.renderOrder = 2;
        rec.group.add(mesh);
        grp.add(mesh); // track for disposal on model change
      });
      // meshes already parented under face groups; keep references for cleanup
      this._artGroup = { traverse: function () { self._faces.forEach(function (rec) { if (rec.capO) { /* noop */ } }); }, remove: function () {}, children: grp.children };
      this._arts = grp.children;
    };

    // ---- studio / finish / board / carry handle / insert hint
    PBRView.prototype.setFinish = function (f) {
      if (!f) return;
      if (f.outer) { this._outerHex = f.outer; this.outerColor = hexToRgb(f.outer); }
      if (f.inner) { this._innerHex = f.inner; this.innerColor = hexToRgb(f.inner); }
      if (f.gloss != null) this.gloss = clamp(f.gloss, 0, 1);
      this._applyMaterials();
      this.draw();
    };
    PBRView.prototype.setMaterial = function (m) {
      this.material = m;
      if (MATERIALS[m]) {
        this.outerColor = MATERIALS[m].slice(); this.innerColor = MATERIALS[m].slice();
        var hex = rgbToHex(MATERIALS[m][0], MATERIALS[m][1], MATERIALS[m][2]);
        this._outerHex = hex; this._innerHex = hex;
      }
      this._applyMaterials();
      this.draw();
    };
    PBRView.prototype.setStudio = function (o) {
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
      this._applyMaterials();
      this.draw();
    };
    PBRView.prototype.setBoard = function (b) {
      if (!b) return;
      var t = Number(b.t);
      var changed = false;
      if (isFinite(t) && t > 0 && Math.abs(t - this.boardT) > 1e-6) { this.boardT = clamp(t, 0.1, 12); changed = true; }
      if (b.family && b.family !== this.boardFamily) { this.boardFamily = String(b.family); changed = true; }
      if (changed && this.model) {
        if (this.model.type === 'pillow') { this._buildPillow(); }
        else {
          // rebuild slab geometry for the new thickness (keep fold state)
          var m = this.model;
          this._disposeModel();
          this.model = m;
          this._buildFaces(m);
        }
        this._applyMaterials();
      }
      this.draw();
    };
    PBRView.prototype.setCarryHandle = function (v) {
      var nv = (v === 'white' || v === 'black' || v === 'clear') ? v : 'none';
      if (this.carryHandle === nv) return;
      this.carryHandle = nv;
      this._handleKey = '';
      this._rebuildHandle();
      this.draw();
    };
    PBRView.prototype.setFold = function (v) {
      if (this._foldAnim) { cancelAnimationFrame(this._foldAnim); this._foldAnim = 0; }
      this.fold = Math.max(0, Math.min(1, v));
      this.draw();
    };
    PBRView.prototype.setInsertHint = function (hint) { this.insertHint = hint || null; this._rebuildHint(); this.draw(); };
    PBRView.prototype.setShowInsertHint = function (on) { this.showInsertHint = !!on; if (this._hintGroup) this._hintGroup.visible = this.showInsertHint; this.draw(); };

    PBRView.prototype._rebuildHint = function () {
      if (this._hintGroup) { this._disposeObject(this._hintGroup); this._hintGroup = null; }
      var hint = this.insertHint;
      if (!hint || !hint.polys || !hint.polys.length) return;
      var grp = new THREE.Group();
      var innerHex = this._innerHex || '#ba8c62';
      var colHex = mixHex(innerHex, '#fff6e6', 0.32);
      var mat = new THREE.MeshStandardMaterial({ color: colHex, roughness: 0.9, metalness: 0, transparent: true, opacity: 0.72, side: THREE.DoubleSide });
      mat.userData.__temp = true;
      hint.polys.forEach(function (hp) {
        if (!hp.pts || hp.pts.length < 3) return;
        var pts = hp.pts;
        var shape = new THREE.Shape();
        pts.forEach(function (p, i) { if (i === 0) shape.moveTo(p[0], p[1]); else shape.lineTo(p[0], p[1]); });
        shape.closePath();
        var geo = new THREE.ShapeGeometry(shape, 4);
        var zavg = 0; pts.forEach(function (p) { zavg += p[2] || 0; }); zavg /= pts.length;
        geo.translate(0, 0, zavg);
        var mesh = new THREE.Mesh(geo, mat);
        grp.add(mesh);
      });
      grp.visible = this.showInsertHint !== false;
      this.scene.add(grp);
      // if hint polygons live in the pre-_toWorld frame, apply the same world transform as faces:
      // three-lite treats them as already world-space; keep as-is.
      grp.matrixAutoUpdate = false;
      this._hintGroup = grp;
    };

    // ---- pillow (procedural lens mesh)
    PBRView.prototype._buildPillow = function () {
      var m = this.model;
      if (!m || m.type !== 'pillow') return;
      var self = this;
      function buildSide(sign) {
        var nU = 16, nX = 18;
        var cols = nX + 1, rows = nU + 1;
        var geo = new THREE.BufferGeometry();
        var pos = new Float32Array(cols * rows * 3);
        var uv = new Float32Array(cols * rows * 2);
        var idx = [];
        for (var i = 0; i < cols; i++) {
          for (var j = 0; j < rows; j++) {
            var k = (i * rows + j);
            uv[k * 2] = i / nX; uv[k * 2 + 1] = j / nU;
          }
        }
        for (var xi = 0; xi < nX; xi++) {
          for (var uj = 0; uj < nU; uj++) {
            var a = xi * rows + uj, b = (xi + 1) * rows + uj, c = (xi + 1) * rows + uj + 1, d = xi * rows + uj + 1;
            if (sign > 0) idx.push(a, b, c, a, c, d); else idx.push(a, c, b, a, d, c);
          }
        }
        geo.setAttribute('position', new THREE.BufferAttribute(pos, 3));
        geo.setAttribute('uv', new THREE.BufferAttribute(uv, 2));
        geo.setIndex(idx);
        geo.userData.grid = { nU: nU, nX: nX };
        var mat = self._pillowMaterial(sign);
        var mesh = new THREE.Mesh(geo, mat);
        mesh.castShadow = true; mesh.receiveShadow = true;
        mesh.matrixAutoUpdate = false;
        return mesh;
      }
      var grp = new THREE.Group();
      var f = buildSide(1), b = buildSide(-1);
      grp.add(f); grp.add(b);
      this._worldRoot.add(grp);
      this._pillow = grp;
      this._pillowMeshes = [f, b];
      this._updatePillowGeometry();
    };

    PBRView.prototype._pillowMaterial = function (sign) {
      var key = 'pillow|' + sign + '|' + this._outerHex + '|' + this._innerHex + '|' + this.gloss + '|' + (this.foil || '') + '|' + this.texture;
      if (this._matCache[key]) return this._matCache[key];
      var hex = sign > 0 ? this._outerHex : this._innerHex;
      var gloss = this.gloss || 0;
      var mat;
      if (this.foil) {
        mat = new THREE.MeshPhysicalMaterial({ color: this.foil, metalness: 0.92, roughness: 0.24, clearcoat: 0.45, side: THREE.DoubleSide });
      } else {
        mat = new THREE.MeshPhysicalMaterial({
          color: hex, roughness: gloss <= 0.05 ? 0.88 : (gloss < 0.7 ? 0.56 : 0.36), metalness: 0,
          clearcoat: gloss >= 0.7 ? 0.8 : (gloss > 0.25 ? 0.3 : 0), clearcoatRoughness: 0.2,
          envMapIntensity: 0.9, side: THREE.DoubleSide
        });
        var ft = fiberTextures(this.texture || 'kraft');
        if (ft) { mat.map = ft.map; mat.bumpMap = ft.bump; mat.bumpScale = 0.4; }
      }
      this._matCache[key] = mat;
      return mat;
    };

    PBRView.prototype._updatePillowMaterials = function () {
      if (!this._pillowMeshes) return;
      this._pillowMeshes[0].material = this._pillowMaterial(1);
      this._pillowMeshes[1].material = this._pillowMaterial(-1);
    };

    PBRView.prototype._updatePillowGeometry = function () {
      var m = this.model;
      if (!m || m.type !== 'pillow' || !this._pillowMeshes) return;
      var L = m.L, W = m.W, H = m.H, P = m.P, s = this.fold;
      var se = s * s * (3 - 2 * s);
      var halfW = W / 2;
      this._pillowMeshes.forEach(function (mesh) {
        var sign = mesh === this._pillowMeshes[0] ? 1 : -1;
        var g = mesh.geometry;
        var grid = g.userData.grid;
        var pos = g.attributes.position;
        var nU = grid.nU, nX = grid.nX, rows = nU + 1;
        for (var i = 0; i <= nX; i++) {
          for (var j = 0; j <= nU; j++) {
            var u = -1 + 2 * j / nU;
            var xi = i / nX;
            var x = (xi - 0.5) * L;
            var y = (P * u) * (1 - se) + halfW * u * se;
            var prof = Math.pow(Math.max(0, 1 - u * u), 0.72);
            var taper = Math.sqrt(Math.max(0, 1 - Math.pow(Math.abs(x) / (L / 2), 6)));
            var z = (H / 2) * prof * taper * s * sign;
            var k = i * rows + j;
            pos.setXYZ(k, x, y, z);
          }
        }
        pos.needsUpdate = true;
        g.computeVertexNormals();
        g.computeBoundingSphere();
      }, this);
      this._pillow.scale.z = 1;
    };

    // ---- snap-in plastic carry handle (ported frame maths from three-lite)
    PBRView.prototype._carryHandleInfo = function () {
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

    PBRView.prototype._carryHandleFrame = function (info) {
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

    PBRView.prototype._pinHandleDims = function (fr) {
      var span = (fr.span != null && fr.span > 0) ? fr.span : 55.5;
      var slotW = fr.slotW || 13.0, slotH = fr.slotH || 22.5;
      var barH = fr.barH || 22.0;
      return {
        span: span,
        footLen: clamp(slotW * 0.80, 5, 18),
        footWid: clamp(slotH * 0.76, 8, 26),
        sw: clamp(barH * 0.66, 8, 16),
        st: 2.6,
        archH: clamp(span * 0.78, 22, 46),
        footTh: 2.2
      };
    };

    PBRView.prototype._carryHandleDims = function (w, holeH, holeW, spanOverride, mount, barH) {
      var bH = barH || holeH;
      var tabLen = clamp(w * 0.16, 10, 20);
      var tabW = clamp(bH + 5.4, 14, 34);
      if (mount === 'dual_lock') {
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

    PBRView.prototype._handleMaterial = function (style) {
      var key = 'handle|' + style;
      if (this._matCache[key]) return this._matCache[key];
      var m;
      if (style === 'black') {
        m = new THREE.MeshPhysicalMaterial({ color: 0x1d1f24, roughness: 0.36, metalness: 0, clearcoat: 0.55, clearcoatRoughness: 0.28, envMapIntensity: 0.9, side: THREE.DoubleSide });
      } else if (style === 'clear') {
        m = new THREE.MeshPhysicalMaterial({ color: 0xd8ecf8, transparent: true, opacity: 0.42, roughness: 0.08, metalness: 0, clearcoat: 1, clearcoatRoughness: 0.05, envMapIntensity: 1.5, side: THREE.DoubleSide });
      } else {
        m = new THREE.MeshPhysicalMaterial({ color: 0xf6f7f9, roughness: 0.3, metalness: 0, clearcoat: 0.6, clearcoatRoughness: 0.22, envMapIntensity: 1.0, side: THREE.DoubleSide });
      }
      m.userData.__temp = true;
      this._matCache[key] = m;
      return m;
    };

    // Local-frame group placed by basis (ex, ey, nOut) at origin, + origin offset along nOut.
    function frameObject(O, ex, ey, nOut) {
      var m = new THREE.Matrix4();
      m.makeBasis(
        new THREE.Vector3(ex[0], ex[1], ex[2]),
        new THREE.Vector3(ey[0], ey[1], ey[2]),
        new THREE.Vector3(nOut[0], nOut[1], nOut[2])
      );
      m.setPosition(O[0], O[1], O[2]);
      var g = new THREE.Group();
      g.matrixAutoUpdate = false;
      g.matrix.copy(m);
      return g;
    }

    function archShape(span, archH, thickness, uStart) {
      // shape in (x, z): top curve z = archH * (1-u^2)^0.62, bottom same minus thickness
      uStart = uStart || 0;
      var N = 18;
      var shape = new THREE.Shape();
      var top = [], bot = [];
      for (var i = 0; i <= N; i++) {
        var u = -1 + 2 * i / N;
        var x = u * span;
        var z = archH * Math.pow(Math.max(0, 1 - u * u), 0.62);
        top.push([x, z]); bot.push([x, z - thickness]);
      }
      shape.moveTo(top[0][0], top[0][1]);
      for (var t = 1; t < top.length; t++) shape.lineTo(top[t][0], top[t][1]);
      for (var b = bot.length - 1; b >= 0; b--) shape.lineTo(bot[b][0], bot[b][1]);
      shape.closePath();
      return shape;
    }

    function extrudeArch(span, archH, thickness, width, zOff) {
      var shape = archShape(span, archH, thickness);
      var geo = new THREE.ExtrudeGeometry(shape, { depth: width, bevelEnabled: true, bevelThickness: 0.35, bevelSize: 0.35, bevelSegments: 1, steps: 1, curveSegments: 3 });
      // shape plane (x,z) extruded along +Z -> rotate so extrude axis becomes local y
      geo.rotateX(Math.PI / 2);   // (x, sy, sz) -> (x, -sz, sy)
      geo.translate(0, width / 2, zOff || 0);
      return geo;
    }

    PBRView.prototype._rebuildHandle = function () {
      if (this._handleGroup) { 
        var old = this._handleGroup;
        old.traverse(function (o) { if (o.geometry) o.geometry.dispose(); });
        if (old.parent) old.parent.remove(old);
        this._handleGroup = null;
      }
      var info = this._carryHandleInfo();
      if (!info) return;
      var fr = this._carryHandleFrame(info);
      if (!fr) return;
      var tVis = this._tVis();
      var hT = tVis / 2;
      var mat = this._handleMaterial(fr.style);
      var root = new THREE.Group();
      var self = this;

      function addTo(parent, geo, pos) {
        var mesh = new THREE.Mesh(geo, mat);
        mesh.castShadow = true; mesh.receiveShadow = true;
        if (pos) mesh.position.set(pos[0], pos[1], pos[2]);
        parent.add(mesh);
        return mesh;
      }

      if (fr.cross) {
        var archHc = clamp(fr.dist * 0.42, 16, 42);
        var swc = clamp((fr.barH || fr.h) * 0.6, 7, 12);
        var g = frameObject(vAdd(fr.C, vScale(fr.nOut, hT + 0.4)), fr.ax, fr.wid, fr.avgN);
        var shape = new THREE.Shape();
        var N = 18, top = [], bot = [];
        for (var i = 0; i <= N; i++) {
          var tt = i / N;
          var z = archHc * Math.pow(Math.max(0, Math.sin(Math.PI * tt)), 0.62);
          top.push([tt * fr.dist, z]); bot.push([tt * fr.dist, z - 2.6]);
        }
        shape.moveTo(top[0][0], top[0][1]);
        for (var a = 1; a < top.length; a++) shape.lineTo(top[a][0], top[a][1]);
        for (var b = bot.length - 1; b >= 0; b--) shape.lineTo(bot[b][0], bot[b][1]);
        shape.closePath();
        var geo = new THREE.ExtrudeGeometry(shape, { depth: swc, bevelEnabled: true, bevelThickness: 0.35, bevelSize: 0.35, bevelSegments: 1, steps: 1, curveSegments: 3 });
        geo.rotateX(Math.PI / 2);
        geo.translate(0, swc / 2, 0);
        addTo(g, geo);
        root.add(g);
      } else if (fr.mount === 'pin_slots') {
        var dp = self._pinHandleDims(fr);
        var z0 = (fr.drop || 0) + hT + 0.2;
        var g2 = frameObject(vAdd(fr.C, vScale(fr.nOut, z0)), fr.ex, fr.ey, fr.nOut);
        addTo(g2, extrudeArch(dp.span, dp.archH, dp.st, dp.sw, 0));
        // locking feet on the inner lid (both pin slots)
        [-dp.span, dp.span].forEach(function (cx) {
          var foot = new THREE.BoxGeometry(dp.footLen, dp.footWid, dp.footTh);
          addTo(g2, foot, [cx, 0, dp.footTh / 2]);
        });
        root.add(g2);
      } else {
        var dims = self._carryHandleDims(fr.w, fr.h, fr.holeW, fr.mount === 'dual_lock' ? fr.span : null, fr.mount, fr.barH);
        var g3 = frameObject(vAdd(fr.C, vScale(fr.nOut, hT + 0.2)), fr.ex, fr.ey, fr.nOut);
        var centers = (fr.mount === 'dual_lock' && fr.span != null) ? [-fr.span, fr.span] : [-(fr.w / 2 - dims.tabLen / 2), fr.w / 2 - dims.tabLen / 2];
        centers.forEach(function (cx) {
          var tabGeo = new THREE.BoxGeometry(dims.tabLen, dims.tabW, dims.tabTh);
          addTo(g3, tabGeo, [cx, 0, dims.tabTh / 2]);
        });
        // arch span from the tabs
        var spanArch = (fr.mount === 'dual_lock' && fr.span != null) ? Math.abs(fr.span) : dims.span;
        addTo(g3, extrudeArch(spanArch, dims.archH, dims.st, dims.sw, dims.tabTh - 0.4));
        root.add(g3);
      }
      root.matrixAutoUpdate = false;
      this.scene.add(root);
      this._handleGroup = root;
    };

    // ---- zoom / camera / interaction (ports of three-lite)
    PBRView.prototype._emitZoom = function () {
      if (typeof this.onZoom === 'function') { try { this.onZoom(this.zoom); } catch (e) { /* ignore */ } }
    };
    PBRView.prototype._requestDraw = function () {
      var self = this;
      this._dirty = true;
      if (this._drawRaf) return;
      this._drawRaf = requestAnimationFrame(function () {
        self._drawRaf = 0;
        if (self._dirty) { self._dirty = false; self.draw(); }
      });
    };
    PBRView.prototype._orbitSensitivity = function () {
      var w = this._w || this.canvas.clientWidth || 356;
      var h = this._h || this.canvas.clientHeight || 320;
      var yawPerPx = (Math.PI * 1.6) / clamp(w, 300, 720);
      var pitchPerPx = (PITCH_MAX - PITCH_MIN) / Math.max(180, h * 0.78);
      return { yaw: yawPerPx, pitch: pitchPerPx };
    };

    PBRView.prototype._bind = function () {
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
          drag.id = null; drag.moved = false;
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
          var s = self._orbitSensitivity();
          var dYaw = -dx * s.yaw;
          var dPitch = dy * s.pitch;
          self.yaw += dYaw;
          var np = self.pitch + dPitch;
          if (np < PITCH_MIN || np > PITCH_MAX) { np = clamp(np, PITCH_MIN, PITCH_MAX); dPitch = 0; }
          self.pitch = np;
          var now = nowMs();
          var dt = clamp(now - drag.t, 8, 80) / 1000;
          drag.vyaw = drag.vyaw * 0.55 + (dYaw / dt) * 0.45;
          drag.vpitch = drag.vpitch * 0.55 + (dPitch / dt) * 0.45;
          drag.t = now;
          if (Math.abs(dx) + Math.abs(dy) > 0.4) drag.moved = true;
          self._requestDraw();
          if (drag.moved && typeof self.onOrbit === 'function') { try { self.onOrbit(); } catch (err) { /* ignore */ } }
        } else if (pointerCount >= 2) {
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
          var fresh = (nowMs() - drag.t) < 90;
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
      this.canvas.addEventListener('touchstart', function () { stopForTouch(); }, { passive: true });
      this.canvas.addEventListener('touchmove', function (e) { if (e.cancelable) e.preventDefault(); }, { passive: false });
      this.canvas.addEventListener('wheel', function (e) {
        e.preventDefault();
        self._stopAnim();
        self.zoom = clamp(self.zoom * (e.deltaY < 0 ? 1.1 : 0.9), 0.4, 3.5);
        self._emitZoom();
        self._requestDraw();
      }, { passive: false });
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

    PBRView.prototype._startMotion = function () {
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
        } else { self._lastTick = 0; }
      }
      this._motionRaf = requestAnimationFrame(tick);
    };
    PBRView.prototype._stopMotion = function () {
      this._inertia = null; this._lastTick = 0;
      if (this._motionRaf) { cancelAnimationFrame(this._motionRaf); this._motionRaf = 0; }
    };
    PBRView.prototype.setAutoSpin = function (on) {
      on = !!on;
      if (this.autoSpin === on) return;
      this.autoSpin = on;
      if (on) { this._stopAnim(); this._inertia = null; this._lastTick = 0; this._startMotion(); }
      else this._stopMotion();
      if (typeof this.onAutoSpinChange === 'function') { try { this.onAutoSpinChange(on); } catch (e) { /* ignore */ } }
    };
    PBRView.prototype.toggleAutoSpin = function () { this.setAutoSpin(!this.autoSpin); };

    PBRView.prototype.animateFold = function (v, dur) {
      var target = clamp(v, 0, 1);
      if (this._foldAnim) { cancelAnimationFrame(this._foldAnim); this._foldAnim = 0; }
      if (Math.abs(target - this.fold) < 1e-4) { this.fold = target; this.draw(); return; }
      var self = this, f0 = this.fold, t0 = nowMs(), d = dur || 200;
      function step(now) {
        var k = Math.min(1, Math.max(0, (now - t0) / d));
        var e = 1 - Math.pow(1 - k, 3);
        self.fold = f0 + (target - f0) * e;
        self.draw();
        if (k < 1) self._foldAnim = requestAnimationFrame(step);
        else { self._foldAnim = 0; self.fold = target; self.draw(); }
      }
      this._foldAnim = requestAnimationFrame(step);
    };

    PBRView.prototype.setZoom = function (z) { this.zoom = clamp(z, 0.4, 3.5); this._emitZoom(); this.draw(); };
    PBRView.prototype.zoomBy = function (f) { this.setZoom(this.zoom * f); };
    PBRView.prototype._stopAnim = function () {
      if (this._anim && this._anim.raf) cancelAnimationFrame(this._anim.raf);
      this._anim = null;
    };
    // camera presets are anchored to the model's opening side (openYaw): Front = opening side,
    // Iso = opening side swung 49° for a three-quarter view, Back/Side/Top follow the same frame.
    PBRView.prototype._presetAngles = function (name) {
      var base = (this.openYaw == null) ? -Math.PI / 2 : this.openYaw;
      if (name === 'front') return { yaw: base, pitch: 0.10 };
      if (name === 'back') return { yaw: base + Math.PI, pitch: 0.10 };
      if (name === 'side') return { yaw: base + Math.PI / 2, pitch: 0.10 };
      if (name === 'top') return { yaw: base, pitch: 1.45 };
      if (name === 'reset') return { yaw: base + 0.62, pitch: 0.52, zoom: 1 };
      return { yaw: base + 0.62, pitch: 0.52 };  // iso — opening side dominant, side swung 35°
    };
    PBRView.prototype.setPreset = function (name, animate) {
      var p = this._presetAngles(name) || CAM_PRESETS.iso;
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
    PBRView.prototype.setCamera = function (yaw, pitch, zoom, dur) {
      this._stopAnim(); this._stopMotion();
      if (this.autoSpin) this.setAutoSpin(false);
      var self = this;
      var y0 = this.yaw, p0 = this.pitch, z0 = this.zoom;
      var dy = yaw - y0;
      while (dy > Math.PI) dy -= Math.PI * 2;
      while (dy < -Math.PI) dy += Math.PI * 2;
      var ty = y0 + dy;
      var tp = pitch, tz = zoom != null ? zoom : z0;
      var t0 = nowMs();
      var durMs = dur || 240;
      function frame(now) {
        var k = Math.min(1, (now - t0) / durMs);
        var e = 1 - Math.pow(1 - k, 3);
        self.yaw = y0 + (ty - y0) * e;
        self.pitch = p0 + (tp - p0) * e;
        self.zoom = z0 + (tz - z0) * e;
        self._emitZoom();
        self.draw();
        if (k < 1) self._anim = { raf: requestAnimationFrame(frame) };
        else { self._anim = null; self.yaw = ty; }
      }
      this._anim = { raf: requestAnimationFrame(frame) };
    };

    PBRView.prototype.resize = function () {
      var w = this.canvas.clientWidth || 800, h = this.canvas.clientHeight || 440;
      var dpr = Math.min(2, window.devicePixelRatio || 1);
      w = Math.max(120, w); h = Math.max(120, h);
      this._w = w; this._h = h;
      this.renderer.setPixelRatio(dpr);
      this.renderer.setSize(w, h, false);
      this.camera.aspect = w / h;
      this.camera.updateProjectionMatrix();
      this.draw();
    };

    // ---- 2D backdrop helper (for exported PNG + mockup sheet; the live canvas stays transparent)
    PBRView.prototype._drawBackdrop2D = function (ctx, w, h) {
      var bd = BACKDROPS[this.backdrop] || BACKDROPS.warm;
      var g = ctx.createLinearGradient(0, 0, w * 0.25, h);
      for (var i = 0; i < bd.stops.length; i++) g.addColorStop(bd.stops[i][0], bd.stops[i][1]);
      ctx.fillStyle = g;
      ctx.fillRect(0, 0, w, h);
      if (this.backdrop === 'dark') {
        var rg = ctx.createRadialGradient(w * 0.5, h * 0.42, Math.min(w, h) * 0.08, w * 0.5, h * 0.45, Math.max(w, h) * 0.72);
        rg.addColorStop(0, 'rgba(92,104,120,0.42)'); rg.addColorStop(0.55, 'rgba(32,38,46,0.18)'); rg.addColorStop(1, 'rgba(0,0,0,0.45)');
        ctx.fillStyle = rg; ctx.fillRect(0, 0, w, h);
      }
    };

    function canvasToPngBlob(cv) {
      return new Promise(function (resolve) {
        try {
          var url = cv.toDataURL('image/png');
          var b64 = url.slice(url.indexOf(',') + 1);
          var bin = atob(b64);
          var bytes = new Uint8Array(bin.length);
          for (var i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
          resolve(new Blob([bytes], { type: 'image/png' }));
        } catch (e) {
          if (cv.toBlob) cv.toBlob(function (blob) { resolve(blob); }, 'image/png');
          else resolve(null);
        }
      });
    }

    // Free 3D mockup PNG — 2× render of the current angle/fold/finish, clean (no watermark).
    PBRView.prototype.exportPNG = function () {
      var w = Math.max(480, Math.round(this._w || this.canvas.clientWidth || 800));
      var h = Math.max(360, Math.round(this._h || this.canvas.clientHeight || 470));
      var sc = 2;
      var prevPR = this.renderer.getPixelRatio();
      var prevW = this._w, prevH = this._h;
      var url = null;
      try {
        this._w = w * sc; this._h = h * sc;
        this.renderer.setPixelRatio(1);
        this.renderer.setSize(w * sc, h * sc, false);
        this.camera.aspect = w / h;
        this.draw();
        url = this.renderer.domElement.toDataURL('image/png');
      } catch (e) { /* ignore */ }
      this._w = prevW; this._h = prevH;
      this.renderer.setPixelRatio(prevPR);
      this.resize();
      var self = this;
      return new Promise(function (resolve) {
        if (!url) { resolve(null); return; }
        var img = new Image();
        img.onload = function () {
          var out = document.createElement('canvas');
          out.width = w * sc; out.height = h * sc;
          var ctx = out.getContext('2d');
          ctx.save(); ctx.scale(sc, sc);
          self._drawBackdrop2D(ctx, w, h);
          ctx.drawImage(img, 0, 0, w, h);
          ctx.font = '600 11px -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Arial, sans-serif';
          ctx.fillStyle = 'rgba(27,42,51,0.55)';
          ctx.textAlign = 'right';
          ctx.fillText('ParcelDie · 3D mockup', w - 12, h - 10);
          ctx.restore();
          canvasToPngBlob(out).then(resolve);
        };
        img.onerror = function () { resolve(null); };
        img.src = url;
      });
    };
    PBRView.prototype.toPNG = PBRView.prototype.exportPNG;

    function roundRectPath(ctx, x, y, w, h, r) {
      ctx.beginPath();
      ctx.moveTo(x + r, y);
      ctx.arcTo(x + w, y, x + w, y + h, r);
      ctx.arcTo(x + w, y + h, x, y + h, r);
      ctx.arcTo(x, y + h, x, y, r);
      ctx.arcTo(x, y, x + w, y, r);
      ctx.closePath();
    }

    PBRView.prototype._renderTile = function (tw, th, yaw, pitch, foldV, zoom) {
      var self = this;
      var saveW = this._w, saveH = this._h;
      var sYaw = this.yaw, sPitch = this.pitch, sFold = this.fold, sZoom = this.zoom;
      this._w = tw; this._h = th;
      this.yaw = yaw; this.pitch = pitch; this.fold = foldV; this.zoom = zoom;
      this.renderer.setPixelRatio(2);
      this.renderer.setSize(tw, th, false);
      this.camera.aspect = tw / th;
      this.draw();
      var tile = document.createElement('canvas');
      tile.width = tw; tile.height = th;
      var c = tile.getContext('2d');
      this._drawBackdrop2D(c, tw, th);
      try { c.drawImage(this.renderer.domElement, 0, 0, tw, th); } catch (e) { /* ignore */ }
      this._w = saveW; this._h = saveH;
      this.yaw = sYaw; this.pitch = sPitch; this.fold = sFold; this.zoom = sZoom;
      return tile;
    };

    PBRView.prototype.renderMockupSheet = function (opts) {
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
      ctx.fillStyle = '#5d6b75'; ctx.textAlign = 'right';
      ctx.fillText(opts.subtitle || 'Free preview · studio mockup', W - PAD, PAD + 22);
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
        ctx.font = '700 14px -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Arial, sans-serif';
        var tw = ctx.measureText(t.label).width + 22;
        ctx.fillStyle = 'rgba(27,42,51,0.78)';
        roundRectPath(ctx, x + 16, y + 16, tw, 28, 14); ctx.fill();
        ctx.fillStyle = '#fff'; ctx.textAlign = 'left'; ctx.textBaseline = 'middle';
        ctx.fillText(t.label, x + 27, y + 31);
        ctx.restore();
      });
      ctx.fillStyle = '#5d6b75';
      ctx.font = '500 12px -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Arial, sans-serif';
      ctx.textAlign = 'left'; ctx.textBaseline = 'middle';
      ctx.fillText('ParcelDie · right-sized boxes, folded in your browser · no dimensions drawn on mockups', PAD, H - PAD - 4);
      // restore live renderer size
      var prevPR = this.renderer.getPixelRatio();
      this.renderer.setPixelRatio(prevPR);
      this.resize();
      return canvasToPngBlob(out);
    };
    PBRView.prototype.toMockupSheet = PBRView.prototype.renderMockupSheet;

    // ---- main render
    PBRView.prototype.draw = function () {
      this._dirty = false;
      if (!this.model) { this.renderer.clear(); return; }
      var self = this;
      var w = Math.max(100, this._w || this.canvas.clientWidth || 800);
      var h = Math.max(100, this._h || this.canvas.clientHeight || 440);
      this.camera.aspect = w / h;

      var isRig = this.model.type === 'rig';
      var tVis = this._tVis();
      var hT = tVis / 2;

      // 1) fold matrices for every face + world bbox
      var bx0 = Infinity, by0 = Infinity, bz0 = Infinity, bx1 = -Infinity, by1 = -Infinity, bz1 = -Infinity;
      var mtx = new THREE.Matrix4();
      var v3 = new THREE.Vector3();
      if (isRig) {
        for (var fi = 0; fi < this._faces.length; fi++) {
          var rec = this._faces[fi];
          var fp = this._faceProjector(rec.fi);
          var p0 = fp([0, 0]), p1 = fp([1, 0]), p2 = fp([0, 1]);
          var e0 = vSub(p1, p0), e1 = vSub(p2, p0), e2 = vCross(e0, e1);
          mtx.set(e0[0], e1[0], e2[0], p0[0],
                  e0[1], e1[1], e2[1], p0[1],
                  e0[2], e1[2], e2[2], p0[2],
                  0, 0, 0, 1);
          rec.group.matrix.copy(mtx);
          rec.group.matrixWorldNeedsUpdate = true;
          var bb = rec.bbox;
          for (var c = 0; c < 4; c++) {
            var cx = (c & 1) ? bb[2] : bb[0];
            var cy = (c & 2) ? bb[3] : bb[1];
            for (var cz = -1; cz <= 1; cz += 2) {
              v3.set(cx, cy, cz * hT).applyMatrix4(mtx);
              if (v3.x < bx0) bx0 = v3.x; if (v3.x > bx1) bx1 = v3.x;
              if (v3.y < by0) by0 = v3.y; if (v3.y > by1) by1 = v3.y;
              if (v3.z < bz0) bz0 = v3.z; if (v3.z > bz1) bz1 = v3.z;
            }
          }
        }
        // PET window film patch: fade in on the lid underside as the wings lift off the lid
        if (this._films && this._films.length) {
          var filmMat = this._petFilmMaterial();
          var filmA = 0;
          for (var fx = 0; fx < this._films.length; fx++) {
            var flm = this._films[fx];
            var fpch = flm.patch || {};
            var fs0 = (fpch.show_s != null) ? fpch.show_s : 0.36;
            var fs1 = (fpch.full_s != null) ? fpch.full_s : 0.50;
            var fa = (fs1 > fs0) ? Math.max(0, Math.min(1, (this.fold - fs0) / (fs1 - fs0))) : (this.fold >= fs1 ? 1 : 0);
            flm.mesh.visible = fa > 0.002;
            if (fa > filmA) filmA = fa;
          }
          filmMat.opacity = PET_FILM_OPACITY * filmA;
        }
      } else if (this._pillow) {
        this._updatePillowGeometry();
        var L = this.model.L, W = this.model.W, H = this.model.H, P = this.model.P;
        bx0 = -L / 2; bx1 = L / 2; by0 = -Math.max(P, W / 2); by1 = -by0; bz0 = -H / 2; bz1 = H / 2;
      }
      if (!isFinite(bx0)) { bx0 = -100; bx1 = 100; by0 = -100; by1 = 100; bz0 = 0; bz1 = 100; }
      this._bbox = [bx0, by0, bz0, bx1, by1, bz1];
      var ccx = (bx0 + bx1) / 2, ccy = (by0 + by1) / 2, ccz = (bz0 + bz1) / 2;
      var hx = Math.max(5, (bx1 - bx0) / 2), hy = Math.max(5, (by1 - by0) / 2), hz = Math.max(5, (bz1 - bz0) / 2);
      var R = Math.sqrt(hx * hx + hy * hy + hz * hz);
      this.center = [ccx, ccy, ccz];
      this.radius = R;

      // 2) carry handle follows the fold (rebuilt only when the fold / style actually changed)
      if (isRig && this.carryHandle !== 'none') {
        var hk = this.fold + '|' + this.carryHandle + '|' + (this.model.carryHandle ? this.model.carryHandle.face : '') + '|' + this.boardT;
        if (this._handleKey !== hk || !this._handleGroup) { this._handleKey = hk; this._rebuildHandle(); }
      }

      // 3) camera auto-fit (sphere fit, yaw/pitch/z-up like three-lite)
      var cy = Math.cos(this.yaw), sy = Math.sin(this.yaw);
      var cp = Math.cos(this.pitch), sp = Math.sin(this.pitch);
      var d = [cp * cy, cp * sy, sp];
      var fov = 26 * Math.PI / 180;
      var halfV = fov / 2;
      var halfH = Math.atan(Math.tan(halfV) * (w / h));
      var dist = (R / Math.sin(Math.min(halfV, halfH))) * 1.02 / (this.zoom || 1);
      this.camera.fov = 26;
      this.camera.position.set(ccx + d[0] * dist, ccy + d[1] * dist, ccz + d[2] * dist);
      this.camera.up.set(0, 0, 1);
      this.camera.lookAt(ccx, ccy, ccz);
      this.camera.near = Math.max(1, dist - R * 4);
      this.camera.far = dist + R * 10;
      this.camera.aspect = w / h;
      this.camera.updateProjectionMatrix();

      // 4) studio lights follow the box
      var LP = LIGHTING[this.lighting] || LIGHTING.softbox;
      var L = LP.dir; var ll = Math.sqrt(L[0] * L[0] + L[1] * L[1] + L[2] * L[2]) || 1;
      var lx = L[0] / ll, ly = L[1] / ll, lz = L[2] / ll;
      var key = this._lights.key, fill = this._lights.fill, rim = this._lights.rim, hemi = this._lights.hemi;
      key.intensity = LP.key;
      key.position.set(ccx + lx * R * 3.4, ccy + ly * R * 3.4, ccz + lz * R * 3.4);
      key.target.position.set(ccx, ccy, ccz); key.target.updateMatrixWorld();
      key.shadow.camera.left = -R * 1.7; key.shadow.camera.right = R * 1.7;
      key.shadow.camera.top = R * 1.7; key.shadow.camera.bottom = -R * 1.7;
      key.shadow.camera.near = Math.max(1, R * 0.4); key.shadow.camera.far = R * 8;
      key.shadow.camera.updateProjectionMatrix();
      // normalBias scaled to the board caliper (was a fixed 1.4 mm): a fixed 1.4 mm let thin
      // card (350 gsm) layering — lid closure over its dust flaps 0.25 mm apart — cast a dark
      // inset rectangle on the top face (2026-12-26 audit: tuck-top 4 cartons).
      key.shadow.normalBias = Math.min(1.4, Math.max(0.05, 0.5 * tVis));
      fill.intensity = LP.fill;
      fill.position.set(ccx - lx * R * 2.6 + 0.4 * R, ccy - ly * R * 2.6 + 0.2 * R, ccz + R * 0.9);
      fill.target.position.set(ccx, ccy, ccz); fill.target.updateMatrixWorld();
      rim.intensity = LP.rim;
      rim.position.set(ccx - lx * R * 1.2, ccy - ly * R * 1.0 + R * 1.6, ccz + R * 0.6);
      rim.target.position.set(ccx, ccy, ccz); rim.target.updateMatrixWorld();
      hemi.intensity = 0.14;
      this.scene.environmentIntensity = LP.env;
      this.renderer.toneMappingExposure = LP.exposure;

      // 5) floor: shadow catcher + soft contact blob under the footprint
      var span = bz1 - bz0;
      var floorZ = bz0 - Math.max(0.4, tVis * 0.25);
      var catScale = Math.max(R * 6, 200);
      var cm = new THREE.Matrix4();
      cm.makeScale(catScale, catScale, 1);
      cm.setPosition(ccx, ccy, floorZ - 0.25);
      this._catcher.matrix.copy(cm);
      this._catcher.matrixWorldNeedsUpdate = true;
      // footprint of the lowest 18% (flat sheets: whole blank)
      var zCut = span < 2.5 ? bz1 + 1 : bz0 + span * 0.18;
      var fx0 = Infinity, fx1 = -Infinity, fy0 = Infinity, fy1 = -Infinity;
      if (isRig) {
        for (var f2 = 0; f2 < this._faces.length; f2++) {
          var rec2 = this._faces[f2];
          var bb2 = rec2.bbox;
          var M2 = rec2.group.matrix;
          for (var c2 = 0; c2 < 4; c2++) {
            var px2 = (c2 & 1) ? bb2[2] : bb2[0];
            var py2 = (c2 & 2) ? bb2[3] : bb2[1];
            v3.set(px2, py2, 0).applyMatrix4(M2);
            if (v3.z <= zCut + 0.01) {
              if (v3.x < fx0) fx0 = v3.x; if (v3.x > fx1) fx1 = v3.x;
              if (v3.y < fy0) fy0 = v3.y; if (v3.y > fy1) fy1 = v3.y;
            }
          }
        }
      }
      if (!isFinite(fx0) || (fx1 - fx0) < 0.5) { fx0 = bx0; fx1 = bx1; fy0 = by0; fy1 = by1; }
      var gcx = (fx0 + fx1) / 2, gcy = (fy0 + fy1) / 2;
      var ghx = Math.max(2, (fx1 - fx0) / 2), ghy = Math.max(2, (fy1 - fy0) / 2);
      var bm = new THREE.Matrix4();
      bm.makeScale(ghx * 3.1, ghy * 3.1, 1);
      bm.setPosition(gcx, gcy, floorZ + 0.02);
      this._blob.matrix.copy(bm);
      this._blob.matrixWorldNeedsUpdate = true;
      this._blob.material.opacity = span < 2.5 ? 0.6 : 0.95;

      // 6) render
      this.renderer.render(this.scene, this.camera);
    };

    PBRView.prototype.dispose = function () {
      this._stopMotion();
      try { this._disposeModel(); } catch (e) { /* ignore */ }
      try { this.renderer.dispose(); } catch (e) { /* ignore */ }
    };

    // support check
    function supported() {
      try {
        var c = document.createElement('canvas');
        return !!(window.WebGLRenderingContext && (c.getContext('webgl2') || c.getContext('webgl')));
      } catch (e) { return false; }
    }

    return { supported: supported, create: function (canvas) { return new PBRView(canvas); }, revision: THREE.REVISION };
  }

  // ============================================================ facade + progressive upgrade
  var pbrImpl = null;
  var pbrStatus = { renderer: 'lite', ready: false, reason: 'loading' };
  var facades = [];
  var readyResolvers = [];
  var readyPromise = new Promise(function (res) { readyResolvers.push(res); });
  function finishReady(status) {
    pbrStatus = status; pbrStatus.ready = true;
    readyResolvers.forEach(function (r) { try { r(status); } catch (e) { /* ignore */ } });
  }

  var SKIP_REPLAY = { animateFold: 1, resize: 1, setZoom: 1, zoomBy: 1, setCamera: 1, setPreset: 1, toggleAutoSpin: 1, setAutoSpin: 1 };

  function createFacade(canvas) {
    var rec = { b: null, props: {}, calls: [], upgraded: false, lite: null, pbrCanvas: null };
    var liteView = LITE.create(canvas);
    rec.b = liteView; rec.lite = liteView;

    function upgrade() {
      if (rec.upgraded || !pbrImpl) return;
      if (!pbrImpl.supported()) return;
      var pbrView = null, cv = null;
      try {
        // WebGL can't share a canvas that already has a 2D context -> swap in a fresh canvas
        cv = document.createElement('canvas');
        cv.className = canvas.className || '';
        cv.id = canvas.id;
        var ti = canvas.getAttribute('tabindex'); if (ti != null) cv.setAttribute('tabindex', ti);
        var al = canvas.getAttribute('aria-label'); if (al) cv.setAttribute('aria-label', al);
        canvas.id = (canvas.id || 'fold3d') + 'Lite';
        canvas.removeAttribute('tabindex');
        canvas.setAttribute('aria-hidden', 'true');
        canvas.style.display = 'none';
        if (canvas.parentNode) canvas.parentNode.insertBefore(cv, canvas.nextSibling);
        pbrView = pbrImpl.create(cv);
      } catch (err) {
        if (window.console) console.warn('[fold-pbr] WebGL view failed — keeping three-lite fallback', err);
        if (cv && cv.parentNode) cv.parentNode.removeChild(cv);
        canvas.id = 'fold3d'; canvas.style.display = ''; canvas.removeAttribute('aria-hidden');
        return;
      }
      try {
        // propagate callbacks / props set on the facade before upgrade
        Object.keys(rec.props).forEach(function (k) { pbrView[k] = rec.props[k]; });
        for (var i = 0; i < rec.calls.length; i++) {
          var nm = rec.calls[i][0], args = rec.calls[i][1];
          if (SKIP_REPLAY[nm]) continue;
          if (typeof pbrView[nm] === 'function') {
            try { pbrView[nm].apply(pbrView, args); } catch (e1) { if (window.console) console.warn('[fold-pbr] replay', nm, e1); }
          }
        }
        // copy transient view state (yaw / pitch / zoom / fold / autoSpin)
        pbrView.yaw = rec.b.yaw; pbrView.pitch = rec.b.pitch;
        pbrView.zoom = rec.b.zoom; pbrView.fold = rec.b.fold;
        if (rec.b.autoSpin) pbrView.setAutoSpin(true);
        rec.b = pbrView;
        rec.upgraded = true;
        rec.pbrCanvas = cv;
        pbrView.resize();
        pbrView.draw();
        if (window.console) console.info('[fold-pbr] upgraded to Three.js r' + pbrImpl.revision + ' PBR');
      } catch (err2) {
        if (window.console) console.warn('[fold-pbr] upgrade replay failed — keeping three-lite', err2);
        try { pbrView.dispose(); } catch (e) { /* ignore */ }
        if (cv && cv.parentNode) cv.parentNode.removeChild(cv);
        canvas.id = 'fold3d'; canvas.style.display = ''; canvas.removeAttribute('aria-hidden');
        rec.b = rec.lite;
      }
    }

    var api = { __isFacade: true, __upgrade: upgrade, get __backend() { return rec.b; } };
    var proxy = new Proxy(api, {
      get: function (t, prop) {
        if (prop in t) return t[prop];
        if (prop === 'rendererName') return rec.b.rendererName || 'lite';
        if (prop in rec.props) return rec.props[prop];
        var b = rec.b;
        var v = b[prop];
        if (typeof v === 'function') {
          return function () {
            var args = Array.prototype.slice.call(arguments);
            rec.calls.push([prop, args]);
            return v.apply(rec.b, args);
          };
        }
        return v;
      },
      set: function (t, prop, val) {
        if (prop === 'rendererName') return true;
        rec.props[prop] = val;
        if (rec.b) rec.b[prop] = val;
        return true;
      }
    });
    rec.proxy = proxy;
    facades.push({ rec: rec, upgrade: upgrade });
    if (pbrImpl) upgrade();
    return proxy;
  }

  // wrap window.PDFold — three-lite stays as window.PDFoldLite and the runtime fallback
  var wrapped = Object.create(LITE);
  wrapped.create = function (canvas) { return createFacade(canvas); };
  wrapped.__pbrWrapped = true;
  wrapped.MATERIALS = LITE.MATERIALS;
  wrapped.CAM_PRESETS = CAM_PRESETS;
  wrapped.BACKDROPS = BACKDROPS;
  wrapped.LIGHTING = LIGHTING;
  wrapped.SHEENS = SHEENS;
  window.PDFoldLite = LITE;
  window.PDFold = wrapped;
  window.PDFoldPBR = {
    ready: readyPromise,
    status: function () { return pbrStatus; },
    isPBR: function (view) { return !!(view && view.rendererName === 'pbr'); },
    threeUrl: THREE_URL
  };

  // load the self-hosted Three.js module (same-origin -> CSP 'self' clean, no CDN)
  import(THREE_URL).then(function (THREE) {
    try {
      pbrImpl = buildPBR(THREE);
      if (!pbrImpl.supported()) { finishReady({ renderer: 'lite', reason: 'webgl-unavailable' }); return; }
      facades.forEach(function (f) { f.upgrade(); });
      finishReady({ renderer: 'pbr', revision: pbrImpl.revision });
    } catch (err) {
      if (window.console) console.warn('[fold-pbr] PBR init failed — three-lite fallback stays', err);
      finishReady({ renderer: 'lite', reason: String(err) });
    }
  }).catch(function (err) {
    if (window.console) console.warn('[fold-pbr] three.module.min.js failed to load — three-lite fallback stays', err);
    finishReady({ renderer: 'lite', reason: 'import-failed' });
  });
})();
