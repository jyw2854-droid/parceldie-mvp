/* ParcelDie 3D fold preview — a dependency-free canvas renderer.
   Rig models: flat panels + hinge tree (exact same math as the server geometry engine).
   Pillow model: procedural lens-profile mesh driven by L / W / H. */
(function () {
  'use strict';

  var MATERIALS = {
    kraft: [186, 140, 98],
    white: [243, 239, 228],
    charcoal: [47, 53, 59]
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
    var h = hex.replace('#', '');
    if (h.length === 3) h = h[0] + h[0] + h[1] + h[1] + h[2] + h[2];
    return [parseInt(h.substr(0, 2), 16), parseInt(h.substr(2, 2), 16), parseInt(h.substr(4, 2), 16)];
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
    this.yaw = -0.72;
    this.pitch = 0.52;
    this.zoom = 1;
    this.material = 'kraft';
    this.accent = null;
    this.labelImg = null;
    this.radius = 100;
    this.center = [0, 0, 0];
    this._bind();
  }

  FoldView.prototype._bind = function () {
    var self = this;
    var dragging = false, lx = 0, ly = 0;
    this.canvas.addEventListener('pointerdown', function (e) {
      dragging = true; lx = e.clientX; ly = e.clientY;
      try { self.canvas.setPointerCapture(e.pointerId); } catch (err) {}
    });
    this.canvas.addEventListener('pointermove', function (e) {
      if (!dragging) return;
      self.yaw += (e.clientX - lx) * 0.008;
      self.pitch = Math.max(0.06, Math.min(1.5, self.pitch - (e.clientY - ly) * 0.008));
      lx = e.clientX; ly = e.clientY;
      self.draw();
    });
    function up(e) { dragging = false; }
    this.canvas.addEventListener('pointerup', up);
    this.canvas.addEventListener('pointercancel', up);
    this.canvas.addEventListener('wheel', function (e) {
      e.preventDefault();
      self.zoom = Math.max(0.45, Math.min(2.8, self.zoom * (e.deltaY < 0 ? 1.1 : 0.9)));
      self.draw();
    }, { passive: false });
  };

  FoldView.prototype.setModel = function (model) {
    this.model = model;
    this.radius = 100;
    this.center = [0, 0, 0];
    this.centerFlat = [0, 0, 0];
    this.radiusFlat = 100;
    this.radiusClosed = 100;
    this.floorZ = 0;
    if (!model) { this.chains = null; return; }
    if (model.type === 'pillow') {
      var L = model.L, W = model.W, H = model.H, P = model.P;
      this.T = function (p) { return p; };
      this.center = [0, 0, 0];
      this.centerFlat = [0, 0, 0];
      this.radiusClosed = Math.sqrt(L * L + W * W + H * H) / 2;
      this.radiusFlat = Math.sqrt(L * L + (2 * P) * (2 * P)) / 2;
      this.radius = this.radiusClosed;
      this.floorZ = -H / 2;
      this.chains = null;
    } else {
      this.T = model.upAxis === 'y'
        ? function (p) { return [p[0], -p[2], p[1]]; }   // tube structures: box height (flat y) becomes screen up
        : function (p) { return p; };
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
      // flat extents + closed extents -> camera smoothly zooms in while folding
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

  FoldView.prototype.setFold = function (v) { this.fold = Math.max(0, Math.min(1, v)); this.draw(); };
  FoldView.prototype.setMaterial = function (m) { this.material = m; this.draw(); };
  FoldView.prototype.setAccent = function (hex) { this.accent = hex; this.draw(); };
  FoldView.prototype.setLabel = function (img) { this.labelImg = img; this.draw(); };
  FoldView.prototype.resize = function () {
    var dpr = Math.min(2, window.devicePixelRatio || 1);
    var w = this.canvas.clientWidth || 800, h = this.canvas.clientHeight || 440;
    this.canvas.width = Math.max(200, Math.round(w * dpr));
    this.canvas.height = Math.max(160, Math.round(h * dpr));
    this.ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    this._w = w; this._h = h;
    this.draw();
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
    var offs = this.byPart || {};
    model.faces.forEach(function (f, fi) {
      var chain = self.chains[fi];
      var off = offs[f.part] || [0, 0, 0];
      var pts = f.poly.map(function (pt) {
        var p = [pt[0], pt[1], 0];
        for (var i = 0; i < chain.length; i++) {
          var hg = chain[i];
          p = rotHinge(p, hg.a, hg.b, hg.angle * s);
        }
        p[0] += off[0] * s; p[1] += off[1] * s; p[2] += off[2] * s;
        return self.T(p);
      });
      var n = newellNormal(pts);
      if (f.lift) {
        for (var k = 0; k < pts.length; k++) {
          pts[k] = [pts[k][0] + n[0] * f.lift * s, pts[k][1] + n[1] * f.lift * s, pts[k][2] + n[2] * f.lift * s];
        }
      }
      out.push({ pts: pts, normal: n, face: f, part: f.part });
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
    // Largest focal factor that keeps every vertex inside the padded canvas (padded for shadow too).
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
      d: d, D: D, f: f, w: w, h: h, R: R, cx: cx, cy: cyy, cz: cz, verts: verts
    };
  };

  FoldView.prototype.draw = function () {
    var ctx = this.ctx, w = this._w || 800, h = this._h || 440;
    ctx.clearRect(0, 0, w, h);
    if (!this.model) return;
    var base = MATERIALS[this.material] || MATERIALS.kraft;
    var col = base;
    if (this.accent) col = mixRgb(base, hexToRgb(this.accent), 0.42);
    var polys = this._buildPolys();
    var cam = this._camera(polys);

    // project + shade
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
      return { proj: proj, depth: zsum / proj.length, rgb: [col[0] * sh, col[1] * sh, col[2] * sh], face: pl.face, part: pl.part };
    });
    drawList.sort(function (a, b) { return a.depth - b.depth; });

    // ground shadow: sit it directly under the box's footprint, centred on the lowest vertices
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
    drawList.forEach(function (d) {
      var p = d.proj;
      ctx.beginPath();
      ctx.moveTo(p[0][0], p[0][1]);
      for (var i = 1; i < p.length; i++) ctx.lineTo(p[i][0], p[i][1]);
      ctx.closePath();
      ctx.fillStyle = 'rgb(' + Math.round(d.rgb[0]) + ',' + Math.round(d.rgb[1]) + ',' + Math.round(d.rgb[2]) + ')';
      ctx.fill();
      ctx.lineWidth = 1;
      ctx.strokeStyle = 'rgba(20,26,30,0.22)';
      ctx.stroke();
      if (d.face && d.face.print) printProj = p;
    });

    // artwork label on the print face (affine approximation from 3 corners)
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

  window.PDFold = { create: function (canvas) { return new FoldView(canvas); }, MATERIALS: MATERIALS };
})();
