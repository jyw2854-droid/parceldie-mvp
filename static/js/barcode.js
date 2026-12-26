/* ParcelDie — pure-JS EAN-13 & QR Code encoders + vector layout (no CDN, CSP-safe).
 *
 * Twin of dieline/barcode.py: identical geometry so the 2D preview (SVG), the 3D canvas
 * texture and the server exports (SVG / PDF) draw the same scannable symbol.
 *
 *   PDBarcode.normalizeEan13('400638133393')  -> {ok:true, data:'4006381333931', computed:true}
 *   PDBarcode.qrMatrix('https://…')           -> {ok:true, version, size, mask, modules}
 *   PDBarcode.layout('ean13'|'qr', data, mm)  -> {ok, kind, width, height, rects:[[x,y,w,h]…], digits}
 *   PDBarcode.place(panelW, panelH, spec)     -> {layout, x, y, w, h}  (bottom-centre of panel)
 *   PDBarcode.drawCanvas(ctx, spec, panelW, panelH)  — draws in millimetre units on a 2D canvas
 */
(function () {
  'use strict';

  // ------------------------------------------------------------------ EAN-13
  var EAN_L = ['0001101', '0011001', '0010011', '0111101', '0100011', '0110001', '0101111', '0111011', '0110111', '0001011'];
  var EAN_G = ['0100111', '0110011', '0011011', '0100001', '0011101', '0111001', '0000101', '0010001', '0001001', '0010111'];
  var EAN_R = ['1110010', '1100110', '1101100', '1000010', '1011100', '1001110', '1010000', '1000100', '1001000', '1110100'];
  var EAN_PARITY = ['LLLLLL', 'LLGLGG', 'LLGGLG', 'LLGGGL', 'LGLLGG', 'LGGLLG', 'LGGGLL', 'LGLGLG', 'LGLGGL', 'LGGLGL'];
  var EAN_MODULES = 95, EAN_QUIET_L = 11, EAN_QUIET_R = 7;
  var EAN_TOTAL = EAN_QUIET_L + EAN_MODULES + EAN_QUIET_R;     // 113
  var EAN_H_RATIO = 25.93 / 37.29;
  var EAN_BAR_RATIO = 22.85 / 37.29;

  function ean13CheckDigit(d12) {
    if (!/^\d{12}$/.test(d12)) return -1;
    var sum = 0;
    for (var i = 0; i < 12; i++) sum += (+d12[i]) * (i % 2 === 0 ? 1 : 3);
    return (10 - (sum % 10)) % 10;
  }

  function normalizeEan13(raw) {
    var s = String(raw == null ? '' : raw).replace(/\D+/g, '');
    if (s.length === 12) {
      var cd = ean13CheckDigit(s);
      return { ok: true, data: s + cd, computed: true, message: '' };
    }
    if (s.length === 13) {
      var want = ean13CheckDigit(s.slice(0, 12));
      if (+s[12] === want) return { ok: true, data: s, computed: false, message: '' };
      return { ok: false, data: s, computed: false, message: 'check_digit', expected: want };
    }
    return { ok: false, data: s, computed: false, message: 'length' };
  }

  function ean13Modules(d13) {
    var bits = [1, 0, 1];
    var parity = EAN_PARITY[+d13[0]];
    for (var i = 0; i < 6; i++) {
      var table = parity[i] === 'L' ? EAN_L : EAN_G;
      var b = table[+d13[1 + i]];
      for (var k = 0; k < 7; k++) bits.push(b[k] === '1' ? 1 : 0);
    }
    bits.push(0, 1, 0, 1, 0);
    for (var j = 0; j < 6; j++) {
      var rb = EAN_R[+d13[7 + j]];
      for (var m = 0; m < 7; m++) bits.push(rb[m] === '1' ? 1 : 0);
    }
    bits.push(1, 0, 1);
    return bits;
  }

  function ean13Layout(data13, widthMm) {
    var width = +widthMm;
    if (!(width > 0)) return null;
    var module = width / EAN_TOTAL;
    var bits = ean13Modules(data13);
    var barH = width * EAN_BAR_RATIO;
    var guardExtra = 5 * module;
    var isGuard = function (i) { return i <= 2 || (i >= 45 && i <= 49) || i >= 92; };
    var xOff = EAN_QUIET_L * module;
    var rects = [];
    var i = 0;
    while (i < EAN_MODULES) {
      if (bits[i]) {
        var j = i;
        while (j < EAN_MODULES && bits[j]) j++;
        rects.push([xOff + i * module, 0, (j - i) * module, barH]);
        i = j;
      } else i++;
    }
    // guard bars drawn full height on top of the normal runs
    for (var g = 0; g < EAN_MODULES; g++) {
      if (bits[g] && isGuard(g)) rects.push([xOff + g * module, 0, module, barH + guardExtra]);
    }
    var height = width * EAN_H_RATIO;
    var font = width * 0.078;
    var baseline = barH + (height - barH) * 0.86;
    var digits = [{ ch: data13[0], x: 6.4 * module, y: baseline, size: font }];
    for (var a = 0; a < 6; a++) digits.push({ ch: data13[1 + a], x: xOff + (3 + (a + 0.5) * 7) * module, y: baseline, size: font });
    for (var b2 = 0; b2 < 6; b2++) digits.push({ ch: data13[7 + b2], x: xOff + (50 + (b2 + 0.5) * 7) * module, y: baseline, size: font });
    return { kind: 'ean13', data: data13, width: width, height: height, module: module, rects: rects, digits: digits };
  }

  // ------------------------------------------------------------------ QR Code (byte mode, EC M, v1–10)
  var QR_M_BLOCKS = {
    1: [10, [[1, 16]]], 2: [16, [[1, 28]]], 3: [26, [[1, 44]]], 4: [18, [[2, 32]]], 5: [24, [[2, 43]]],
    6: [16, [[4, 27]]], 7: [18, [[4, 31]]], 8: [22, [[2, 38], [2, 39]]], 9: [22, [[3, 36], [2, 37]]],
    10: [26, [[4, 43], [1, 44]]]
  };
  var QR_ALIGN = { 1: [], 2: [6, 18], 3: [6, 22], 4: [6, 26], 5: [6, 30], 6: [6, 34], 7: [6, 22, 38], 8: [6, 24, 42], 9: [6, 26, 46], 10: [6, 28, 50] };
  var QR_REMAINDER = { 1: 0, 2: 7, 3: 7, 4: 7, 5: 7, 6: 7, 7: 0, 8: 0, 9: 0, 10: 0 };
  var QR_MAX_VERSION = 10;

  function qrCapacity(v) { var g = QR_M_BLOCKS[v][1], t = 0; for (var i = 0; i < g.length; i++) t += g[i][0] * g[i][1]; return t; }

  // GF(256) tables (primitive polynomial 0x11D)
  var GF_EXP = new Array(512), GF_LOG = new Array(256);
  (function () {
    var x = 1;
    for (var i = 0; i < 255; i++) { GF_EXP[i] = x; GF_LOG[x] = i; x <<= 1; if (x & 0x100) x ^= 0x11D; }
    for (var j = 255; j < 512; j++) GF_EXP[j] = GF_EXP[j - 255];
  })();
  function gfMul(a, b) { return (a === 0 || b === 0) ? 0 : GF_EXP[GF_LOG[a] + GF_LOG[b]]; }
  function rsGenerator(degree) {
    var poly = [1];
    for (var i = 0; i < degree; i++) {
      var nxt = new Array(poly.length + 1);
      for (var z = 0; z < nxt.length; z++) nxt[z] = 0;
      for (var j = 0; j < poly.length; j++) {
        nxt[j] ^= poly[j];
        nxt[j + 1] ^= gfMul(poly[j], GF_EXP[i]);
      }
      poly = nxt;
    }
    return poly.slice(1);
  }
  function rsRemainder(data, ecLen) {
    var gen = rsGenerator(ecLen);
    var rem = new Array(ecLen);
    for (var i = 0; i < ecLen; i++) rem[i] = 0;
    for (var d = 0; d < data.length; d++) {
      var factor = data[d] ^ rem[0];
      for (var k = 0; k < ecLen - 1; k++) rem[k] = rem[k + 1];
      rem[ecLen - 1] = 0;
      if (factor) for (var g = 0; g < ecLen; g++) rem[g] ^= gfMul(gen[g], factor);
    }
    return rem;
  }

  function utf8Bytes(str) {
    if (window.TextEncoder) return Array.prototype.slice.call(new TextEncoder().encode(str));
    var out = [], s = unescape(encodeURIComponent(str));
    for (var i = 0; i < s.length; i++) out.push(s.charCodeAt(i));
    return out;
  }

  function qrFormatBits(mask) {
    var data = (0 << 3) | mask;          // EC level M = 00
    var rem = data << 10;
    for (var i = 4; i >= 0; i--) if (rem & (1 << (i + 10))) rem ^= 0x537 << i;
    return ((data << 10) | rem) ^ 0x5412;
  }
  function qrVersionBits(version) {
    var rem = version << 12;
    for (var i = 5; i >= 0; i--) if (rem & (1 << (i + 12))) rem ^= 0x1F25 << i;
    return (version << 12) | rem;
  }

  function qrFunctionModules(version) {
    var n = 17 + 4 * version, func = [], dark = [];
    for (var r = 0; r < n; r++) {
      func.push(new Array(n)); dark.push(new Array(n));
      for (var c = 0; c < n; c++) { func[r][c] = false; dark[r][c] = false; }
    }
    function setFn(r, c, v) { if (r >= 0 && r < n && c >= 0 && c < n) { func[r][c] = true; dark[r][c] = !!v; } }
    var finders = [[0, 0], [0, n - 7], [n - 7, 0]];
    for (var fi = 0; fi < 3; fi++) {
      var fr = finders[fi][0], fc = finders[fi][1];
      for (var dr = -1; dr <= 7; dr++) for (var dc = -1; dc <= 7; dc++) {
        var rr = fr + dr, cc = fc + dc;
        if (rr < 0 || rr >= n || cc < 0 || cc >= n) continue;
        if (!(dr >= 0 && dr <= 6 && dc >= 0 && dc <= 6)) setFn(rr, cc, false);
        else {
          var ring = dr === 0 || dr === 6 || dc === 0 || dc === 6;
          var core = dr >= 2 && dr <= 4 && dc >= 2 && dc <= 4;
          setFn(rr, cc, ring || core);
        }
      }
    }
    for (var t = 8; t < n - 8; t++) {
      if (!func[6][t]) setFn(6, t, t % 2 === 0);
      if (!func[t][6]) setFn(t, 6, t % 2 === 0);
    }
    var centers = QR_ALIGN[version];
    for (var a = 0; a < centers.length; a++) for (var b = 0; b < centers.length; b++) {
      var ar = centers[a], ac = centers[b];
      if ((ar < 9 && ac < 9) || (ar < 9 && ac > n - 10) || (ar > n - 10 && ac < 9)) continue;
      for (var ddr = -2; ddr <= 2; ddr++) for (var ddc = -2; ddc <= 2; ddc++) {
        var r2 = ar + ddr, c2 = ac + ddc;
        if (r2 >= 0 && r2 < n && c2 >= 0 && c2 < n && !func[r2][c2]) setFn(r2, c2, Math.max(Math.abs(ddr), Math.abs(ddc)) !== 1);
      }
    }
    setFn(4 * version + 9, 8, true);
    for (var i = 0; i < 9; i++) { if (!func[8][i]) setFn(8, i, false); if (!func[i][8]) setFn(i, 8, false); }
    for (var k = 0; k < 8; k++) { if (!func[8][n - 1 - k]) setFn(8, n - 1 - k, false); if (!func[n - 1 - k][8]) setFn(n - 1 - k, 8, false); }
    if (version >= 7) {
      for (var v1 = 0; v1 < 6; v1++) for (var v2 = 0; v2 < 3; v2++) { setFn(n - 11 + v2, v1, false); setFn(v1, n - 11 + v2, false); }
    }
    return { func: func, dark: dark };
  }

  function qrPlaceFormat(dark, mask) {
    var n = dark.length, bits = qrFormatBits(mask);
    function bit(i) { return ((bits >> i) & 1) === 1; }
    var A = [[8, 0], [8, 1], [8, 2], [8, 3], [8, 4], [8, 5], [8, 7], [8, 8], [7, 8], [5, 8], [4, 8], [3, 8], [2, 8], [1, 8], [0, 8]];
    for (var i = 0; i < 15; i++) dark[A[i][0]][A[i][1]] = bit(14 - i);
    var B = [[n - 1, 8], [n - 2, 8], [n - 3, 8], [n - 4, 8], [n - 5, 8], [n - 6, 8], [n - 7, 8],
      [8, n - 8], [8, n - 7], [8, n - 6], [8, n - 5], [8, n - 4], [8, n - 3], [8, n - 2], [8, n - 1]];
    for (var j = 0; j < 15; j++) dark[B[j][0]][B[j][1]] = bit(14 - j);
  }
  function qrPlaceVersion(dark, version) {
    if (version < 7) return;
    var n = dark.length, bits = qrVersionBits(version);
    for (var i = 0; i < 18; i++) {
      var b = ((bits >> i) & 1) === 1;
      var r = Math.floor(i / 3), c = n - 11 + (i % 3);
      dark[r][c] = b; dark[c][r] = b;
    }
  }
  function qrMaskCond(mask, r, c) {
    switch (mask) {
      case 0: return (r + c) % 2 === 0;
      case 1: return r % 2 === 0;
      case 2: return c % 3 === 0;
      case 3: return (r + c) % 3 === 0;
      case 4: return (Math.floor(r / 2) + Math.floor(c / 3)) % 2 === 0;
      case 5: return ((r * c) % 2) + ((r * c) % 3) === 0;
      case 6: return (((r * c) % 2) + ((r * c) % 3)) % 2 === 0;
      default: return (((r + c) % 2) + ((r * c) % 3)) % 2 === 0;
    }
  }
  function qrPenalty(m) {
    var n = m.length, score = 0, r, c, i;
    for (r = 0; r < n; r++) {
      var run = 1;
      for (c = 1; c < n; c++) { if (m[r][c] === m[r][c - 1]) run++; else { if (run >= 5) score += run - 2; run = 1; } }
      if (run >= 5) score += run - 2;
    }
    for (c = 0; c < n; c++) {
      var run2 = 1;
      for (r = 1; r < n; r++) { if (m[r][c] === m[r - 1][c]) run2++; else { if (run2 >= 5) score += run2 - 2; run2 = 1; } }
      if (run2 >= 5) score += run2 - 2;
    }
    for (r = 0; r < n - 1; r++) for (c = 0; c < n - 1; c++) {
      var v = m[r][c];
      if (v === m[r][c + 1] && v === m[r + 1][c] && v === m[r + 1][c + 1]) score += 3;
    }
    var pat1 = [1, 0, 1, 1, 1, 0, 1, 0, 0, 0, 0], pat2 = [0, 0, 0, 0, 1, 0, 1, 1, 1, 0, 1];
    function checkLine(get) {
      var cnt = 0;
      for (var s = 0; s <= n - 11; s++) {
        var ok1 = true, ok2 = true;
        for (var t = 0; t < 11; t++) {
          var b = get(s + t) ? 1 : 0;
          if (b !== pat1[t]) ok1 = false;
          if (b !== pat2[t]) ok2 = false;
        }
        if (ok1 || ok2) cnt += 40;
      }
      return cnt;
    }
    for (r = 0; r < n; r++) {
      (function (row) { score += checkLine(function (x) { return m[row][x]; }); })(r);
      (function (col) { score += checkLine(function (x) { return m[x][col]; }); })(r);
    }
    var darkN = 0;
    for (r = 0; r < n; r++) for (c = 0; c < n; c++) if (m[r][c]) darkN++;
    var percent = darkN * 100 / (n * n);
    score += Math.floor(Math.abs(percent - 50) / 5) * 10;
    return score;
  }

  function qrMatrix(text) {
    var str = String(text == null ? '' : text);
    if (!str) return { ok: false, error: 'empty' };
    var payload = utf8Bytes(str);
    if (payload.length > 213) return { ok: false, error: 'too_long', bytes: payload.length };
    var version = 0;
    for (var v = 1; v <= QR_MAX_VERSION; v++) {
      var ccBits = v <= 9 ? 8 : 16;
      if (4 + ccBits + 8 * payload.length <= qrCapacity(v) * 8) { version = v; break; }
    }
    if (!version) return { ok: false, error: 'too_long', bytes: payload.length };
    var cap = qrCapacity(version);
    var bits = [];
    function push(val, n) { for (var i = n - 1; i >= 0; i--) bits.push((val >> i) & 1); }
    push(0b0100, 4);
    push(payload.length, version <= 9 ? 8 : 16);
    for (var p = 0; p < payload.length; p++) push(payload[p], 8);
    var zeros = Math.min(4, cap * 8 - bits.length);
    for (var z = 0; z < zeros; z++) bits.push(0);
    while (bits.length % 8) bits.push(0);
    var words = [];
    for (var w = 0; w < bits.length; w += 8) {
      var val = 0;
      for (var bb = 0; bb < 8; bb++) val = (val << 1) | bits[w + bb];
      words.push(val);
    }
    var pad = [0xEC, 0x11], pk = 0;
    while (words.length < cap) { words.push(pad[pk % 2]); pk++; }
    // interleave blocks
    var ecLen = QR_M_BLOCKS[version][0], groups = QR_M_BLOCKS[version][1];
    var blocks = [], ecBlocks = [], pos = 0;
    for (var gi = 0; gi < groups.length; gi++) {
      for (var gc = 0; gc < groups[gi][0]; gc++) {
        var blk = words.slice(pos, pos + groups[gi][1]);
        pos += groups[gi][1];
        blocks.push(blk);
        ecBlocks.push(rsRemainder(blk, ecLen));
      }
    }
    var codewords = [], maxD = 0;
    for (var q = 0; q < blocks.length; q++) if (blocks[q].length > maxD) maxD = blocks[q].length;
    for (var d = 0; d < maxD; d++) for (var q2 = 0; q2 < blocks.length; q2++) if (d < blocks[q2].length) codewords.push(blocks[q2][d]);
    for (var e = 0; e < ecLen; e++) for (var q3 = 0; q3 < ecBlocks.length; q3++) codewords.push(ecBlocks[q3][e]);

    var n = 17 + 4 * version;
    var fm = qrFunctionModules(version), func = fm.func;
    var darkBase = [];
    for (var r0 = 0; r0 < n; r0++) darkBase.push(fm.dark[r0].slice());
    qrPlaceVersion(darkBase, version);
    var stream = [];
    for (var cw = 0; cw < codewords.length; cw++) for (var bi = 7; bi >= 0; bi--) stream.push((codewords[cw] >> bi) & 1);
    for (var rm = 0; rm < QR_REMAINDER[version]; rm++) stream.push(0);
    var bitIdx = 0, col = n - 1, upward = true;
    while (col > 0) {
      if (col === 6) col--;
      for (var step = 0; step < n; step++) {
        var rr = upward ? (n - 1 - step) : step;
        for (var dc = 0; dc >= -1; dc--) {
          var cc = col + dc;
          if (cc < 0 || func[rr][cc]) continue;
          darkBase[rr][cc] = bitIdx < stream.length ? !!stream[bitIdx] : false;
          bitIdx++;
        }
      }
      col -= 2; upward = !upward;
    }
    var best = null;
    for (var mask = 0; mask < 8; mask++) {
      var m = [];
      for (var r1 = 0; r1 < n; r1++) {
        m.push(new Array(n));
        for (var c1 = 0; c1 < n; c1++) {
          var v1 = darkBase[r1][c1];
          if (!func[r1][c1] && qrMaskCond(mask, r1, c1)) v1 = !v1;
          m[r1][c1] = v1;
        }
      }
      qrPlaceFormat(m, mask);
      m[4 * version + 9][8] = true;
      var pen = qrPenalty(m);
      if (!best || pen < best.pen) best = { pen: pen, mask: mask, m: m };
    }
    return { ok: true, version: version, size: n, mask: best.mask, modules: best.m };
  }

  function qrLayout(text, sizeMm) {
    var size = +sizeMm;
    if (!(size > 0)) return null;
    var qr = qrMatrix(text);
    if (!qr.ok) return null;
    var n = qr.size, total = n + 8, module = size / total, rects = [];
    for (var y = 0; y < n; y++) {
      var x = 0;
      while (x < n) {
        if (qr.modules[y][x]) {
          var x0 = x;
          while (x < n && qr.modules[y][x]) x++;
          rects.push([(x0 + 4) * module, (y + 4) * module, (x - x0) * module, module]);
        } else x++;
      }
    }
    return { kind: 'qr', data: String(text), width: size, height: size, module: module, version: qr.version, mask: qr.mask, rects: rects, digits: [] };
  }

  // ------------------------------------------------------------------ unified layout + placement
  function layout(type, data, sizeMm) {
    if (type === 'ean13') {
      var nn = normalizeEan13(data);
      if (!nn.ok) {
        if (nn.message === 'check_digit') return { ok: false, error: 'check_digit', expected: nn.expected };
        return { ok: false, error: 'length' };
      }
      var lay = ean13Layout(nn.data, sizeMm);
      if (!lay) return { ok: false, error: 'size' };
      lay.ok = true;
      return lay;
    }
    if (type === 'qr') {
      var q = qrMatrix(data);
      if (!q.ok) return { ok: false, error: q.error || 'invalid' };
      var lay2 = qrLayout(data, sizeMm);
      if (!lay2) return { ok: false, error: 'size' };
      lay2.ok = true;
      return lay2;
    }
    return null;
  }

  var MIN_SIZE = 8, MAX_SIZE = 200;

  function clampSize(v, def) {
    var f = +v;
    if (!isFinite(f)) return def;
    return Math.max(MIN_SIZE, Math.min(MAX_SIZE, f));
  }

  // Place the symbol at the bottom-centre of a panel (design mm, y down). Shrinks to fit.
  function place(panelW, panelH, spec) {
    if (!spec || !spec.type || spec.type === 'none') return null;
    var want = clampSize(spec.size, spec.type === 'qr' ? 25 : 37);
    var ratio = spec.type === 'ean13' ? EAN_H_RATIO : 1.0;
    var maxW = panelW * 0.86, maxH = panelH * 0.5;
    var w = Math.min(want, maxW, maxH / ratio);
    if (!(w >= MIN_SIZE)) return null;
    var lay = layout(spec.type, spec.data, w);
    if (!lay || !lay.ok) return null;
    var h = lay.height;
    var x = (panelW - w) / 2;
    var margin = Math.max(2, Math.min(6, panelH * 0.08));
    var y = panelH - margin - h;
    if (y < panelH * 0.02) y = Math.max(0.5, panelH * 0.02);
    return { layout: lay, x: x, y: y, w: w, h: h };
  }

  // Draw in millimetre units on a canvas whose transform already maps 1 unit = 1 mm.
  function drawCanvas(ctx, panelW, panelH, spec) {
    var pl = place(panelW, panelH, spec);
    if (!pl) return null;
    var lay = pl.layout;
    ctx.save();
    ctx.fillStyle = '#ffffff';
    ctx.fillRect(pl.x - lay.module * 1.2, pl.y - lay.module * 1.2, pl.w + lay.module * 2.4, pl.h + lay.module * 2.4);
    ctx.fillStyle = '#000000';
    for (var i = 0; i < lay.rects.length; i++) {
      var r = lay.rects[i];
      ctx.fillRect(pl.x + r[0], pl.y + r[1], r[2], r[3]);
    }
    ctx.textAlign = 'center';
    ctx.textBaseline = 'alphabetic';
    for (var d = 0; d < lay.digits.length; d++) {
      var dg = lay.digits[d];
      ctx.font = '600 ' + dg.size + 'px "Helvetica Neue", Helvetica, Arial, sans-serif';
      ctx.fillText(dg.ch, pl.x + dg.x, pl.y + dg.y);
    }
    ctx.restore();
    return pl;
  }

  window.PDBarcode = {
    ean13CheckDigit: ean13CheckDigit,
    normalizeEan13: normalizeEan13,
    ean13Modules: ean13Modules,
    ean13Layout: ean13Layout,
    qrMatrix: qrMatrix,
    qrLayout: qrLayout,
    layout: layout,
    place: place,
    drawCanvas: drawCanvas,
    clampSize: clampSize,
    EAN_H_RATIO: EAN_H_RATIO
  };
})();
