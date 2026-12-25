# Third-party notices

ParcelDie ships the following third-party software, self-hosted (no external CDN):

## Three.js

- File: `static/js/vendor/three.module.min.js` (r170, ES module build)
- License: MIT — full text in `static/js/vendor/THREE_LICENSE.txt`
- Copyright © 2010-2024 three.js authors
- Source: https://github.com/mrdoob/three.js (npm package `three@0.170.0`, `build/three.module.min.js`)

Three.js is used by `static/js/fold-pbr.js` for the real-time WebGL PBR 3D preview. It is
loaded from the same origin only (`/static/js/vendor/three.module.min.js`), so the site's
`script-src 'self'` Content-Security-Policy needs no external host.

## Roboto / system UI fonts

No web fonts are bundled; the UI uses the operating-system font stack.

## Paddle.js (checkout)

The Paddle checkout overlay is loaded from `https://cdn.paddle.com` only on pages where a
Paddle client token is configured (see the site's Content-Security-Policy). It is not part of
this repository.
