// Yerel QR kodu üretici (bayt kipi, hata düzeltme M, sürüm 1-9). Dış kütüphane yok.
// Kullanım: qrSvg("https://...") -> <svg> öğesi.
"use strict";
(() => {
  const ECC_BLOK = [-1, 10, 16, 26, 18, 24, 16, 18, 22, 22, 26];
  const BLOK_SAYISI = [-1, 1, 1, 1, 2, 2, 4, 4, 4, 5, 5];

  function hamModul(s) {
    let r = (16 * s + 128) * s + 64;
    if (s >= 2) { const n = Math.floor(s / 7) + 2; r -= (25 * n - 10) * n - 55; if (s >= 7) r -= 36; }
    return r;
  }
  const veriKodSozcugu = (s) => Math.floor(hamModul(s) / 8) - ECC_BLOK[s] * BLOK_SAYISI[s];

  function carp(x, y) {
    let z = 0;
    for (let i = 7; i >= 0; i--) { z = (z << 1) ^ ((z >>> 7) * 0x11d); z ^= ((y >>> i) & 1) * x; }
    return z;
  }
  function rsBolen(derece) {
    const r = new Array(derece - 1).fill(0); r.push(1);
    let kok = 1;
    for (let i = 0; i < derece; i++) {
      for (let j = 0; j < r.length; j++) { r[j] = carp(r[j], kok); if (j + 1 < r.length) r[j] ^= r[j + 1]; }
      kok = carp(kok, 2);
    }
    return r;
  }
  function rsKalan(veri, bolen) {
    const r = bolen.map(() => 0);
    for (const b of veri) {
      const f = b ^ r.shift(); r.push(0);
      bolen.forEach((c, i) => { r[i] ^= carp(c, f); });
    }
    return r;
  }

  function kodla(metin) {
    const bayt = Array.from(new TextEncoder().encode(metin));
    let s = 1;
    for (; s <= 9; s++) if (4 + 8 + bayt.length * 8 <= veriKodSozcugu(s) * 8) break;
    if (s > 9) throw new Error("QR için metin çok uzun");
    const kap = veriKodSozcugu(s) * 8;
    const bit = [];
    const ekle = (v, n) => { for (let i = n - 1; i >= 0; i--) bit.push((v >>> i) & 1); };
    ekle(4, 4); ekle(bayt.length, 8); bayt.forEach((b) => ekle(b, 8));
    ekle(0, Math.min(4, kap - bit.length));
    ekle(0, (8 - (bit.length % 8)) % 8);
    for (let p = 0xec; bit.length < kap; p ^= 0xec ^ 0x11) ekle(p, 8);
    const veri = [];
    for (let i = 0; i < bit.length; i += 8) veri.push(bit.slice(i, i + 8).reduce((a, b) => (a << 1) | b, 0));

    // Hata düzeltme ve harmanlama
    const nb = BLOK_SAYISI[s], el = ECC_BLOK[s], ham = Math.floor(hamModul(s) / 8);
    const kisaSayi = nb - (ham % nb), kisaUz = Math.floor(ham / nb), bolen = rsBolen(el);
    const bloklar = [];
    for (let i = 0, k = 0; i < nb; i++) {
      const d = veri.slice(k, k + kisaUz - el + (i < kisaSayi ? 0 : 1));
      k += d.length;
      const e = rsKalan(d, bolen);
      if (i < kisaSayi) d.push(0);
      bloklar.push(d.concat(e));
    }
    const son = [];
    for (let i = 0; i < bloklar[0].length; i++)
      bloklar.forEach((b, j) => { if (i !== kisaUz - el || j >= kisaSayi) son.push(b[i]); });
    return { s, son };
  }

  function matris({ s, son }) {
    const n = s * 4 + 17;
    const m = Array.from({ length: n }, () => new Array(n).fill(false));
    const f = Array.from({ length: n }, () => new Array(n).fill(false));
    const koy = (x, y, d) => { m[y][x] = d; f[y][x] = true; };
    for (let i = 0; i < n; i++) { koy(6, i, i % 2 === 0); koy(i, 6, i % 2 === 0); }
    for (const [cx, cy] of [[3, 3], [n - 4, 3], [3, n - 4]])
      for (let dy = -4; dy <= 4; dy++) for (let dx = -4; dx <= 4; dx++) {
        const x = cx + dx, y = cy + dy, u = Math.max(Math.abs(dx), Math.abs(dy));
        if (x >= 0 && x < n && y >= 0 && y < n) koy(x, y, u !== 2 && u !== 4);
      }
    if (s > 1) {
      const na = Math.floor(s / 7) + 2, adim = Math.floor((s * 8 + na * 3 + 5) / (na * 4 - 4)) * 2;
      const poz = [6];
      for (let p = n - 7; poz.length < na; p -= adim) poz.splice(1, 0, p);
      for (let i = 0; i < na; i++) for (let j = 0; j < na; j++) {
        if ((i === 0 && j === 0) || (i === 0 && j === na - 1) || (i === na - 1 && j === 0)) continue;
        for (let dy = -2; dy <= 2; dy++) for (let dx = -2; dx <= 2; dx++)
          koy(poz[i] + dx, poz[j] + dy, Math.max(Math.abs(dx), Math.abs(dy)) !== 1);
      }
    }
    const bicim = (maske) => {
      const d = maske; // M düzeyi = 00
      let r = d;
      for (let i = 0; i < 10; i++) r = (r << 1) ^ ((r >>> 9) * 0x537);
      const b = ((d << 10) | r) ^ 0x5412, g = (i) => ((b >>> i) & 1) === 1;
      for (let i = 0; i <= 5; i++) koy(8, i, g(i));
      koy(8, 7, g(6)); koy(8, 8, g(7)); koy(7, 8, g(8));
      for (let i = 9; i < 15; i++) koy(14 - i, 8, g(i));
      for (let i = 0; i < 8; i++) koy(n - 1 - i, 8, g(i));
      for (let i = 8; i < 15; i++) koy(8, n - 15 + i, g(i));
      koy(8, n - 8, true);
    };
    bicim(0);
    if (s >= 7) {
      let r = s;
      for (let i = 0; i < 12; i++) r = (r << 1) ^ ((r >>> 11) * 0x1f25);
      const b = (s << 12) | r;
      for (let i = 0; i < 18; i++) {
        const d = ((b >>> i) & 1) === 1, a = n - 11 + (i % 3), c = Math.floor(i / 3);
        koy(a, c, d); koy(c, a, d);
      }
    }
    let i = 0;
    for (let sag = n - 1; sag >= 1; sag -= 2) {
      if (sag === 6) sag = 5;
      for (let v = 0; v < n; v++) for (let j = 0; j < 2; j++) {
        const x = sag - j, y = ((sag + 1) & 2) === 0 ? n - 1 - v : v;
        if (!f[y][x] && i < son.length * 8) { m[y][x] = ((son[i >>> 3] >>> (7 - (i & 7))) & 1) === 1; i++; }
      }
    }
    const MASKE = [
      (x, y) => (x + y) % 2 === 0, (x, y) => y % 2 === 0, (x) => x % 3 === 0, (x, y) => (x + y) % 3 === 0,
      (x, y) => (Math.floor(x / 3) + Math.floor(y / 2)) % 2 === 0, (x, y) => ((x * y) % 2) + ((x * y) % 3) === 0,
      (x, y) => (((x * y) % 2) + ((x * y) % 3)) % 2 === 0, (x, y) => (((x + y) % 2) + ((x * y) % 3)) % 2 === 0,
    ];
    const uygula = (k) => { for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) if (!f[y][x] && MASKE[k](x, y)) m[y][x] = !m[y][x]; };
    const ceza = () => {
      let p = 0, koyu = 0;
      for (let a = 0; a < n; a++) {
        let rs = 1, rc = 1;
        for (let b = 1; b < n; b++) {
          if (m[a][b] === m[a][b - 1]) { rs++; if (rs === 5) p += 3; else if (rs > 5) p++; } else rs = 1;
          if (m[b][a] === m[b - 1][a]) { rc++; if (rc === 5) p += 3; else if (rc > 5) p++; } else rc = 1;
        }
      }
      for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) {
        if (m[y][x]) koyu++;
        if (x < n - 1 && y < n - 1 && m[y][x] === m[y][x + 1] && m[y][x] === m[y + 1][x] && m[y][x] === m[y + 1][x + 1]) p += 3;
      }
      return p + Math.floor(Math.abs(koyu * 20 - n * n * 10) / (n * n)) * 10;
    };
    let enIyi = 0, enAz = Infinity;
    for (let k = 0; k < 8; k++) {
      uygula(k); bicim(k);
      const c = ceza();
      if (c < enAz) { enAz = c; enIyi = k; }
      uygula(k);
    }
    uygula(enIyi); bicim(enIyi);
    return m;
  }

  window.qrMatris = (metin) => matris(kodla(metin));
  window.qrSvg = (metin) => {
    const m = window.qrMatris(metin), n = m.length, k = 4, NS = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(NS, "svg");
    svg.setAttribute("viewBox", `0 0 ${n + 2 * k} ${n + 2 * k}`);
    svg.setAttribute("shape-rendering", "crispEdges");
    const zemin = document.createElementNS(NS, "rect");
    zemin.setAttribute("width", "100%"); zemin.setAttribute("height", "100%"); zemin.setAttribute("fill", "#fff");
    let d = "";
    for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) if (m[y][x]) d += `M${x + k},${y + k}h1v1h-1z`;
    const yol = document.createElementNS(NS, "path");
    yol.setAttribute("d", d); yol.setAttribute("fill", "#000");
    svg.append(zemin, yol);
    return svg;
  };
})();
