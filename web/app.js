"use strict";
(() => {
  const $ = (s) => document.querySelector(s);
  const $$ = (s) => Array.from(document.querySelectorAll(s));

  // ------------------------------------------------------------ metinler
  // Ekrandaki anlık iletiler anahtarla tutulur; dil değişince yeniden yazılır.
  let hataK = null, ortuK = null;
  function hataYaz(k, d) {
    hataK = k ? [k, d] : null;
    const el = $("#eslestir-hata");
    el.hidden = !k;
    el.textContent = k ? T(k, d) : "";
  }
  window.addEventListener("dil", () => {
    if (hataK) hataYaz(...hataK);
    if (ortuK) $("#ortu-metin").textContent = T(ortuK);
    $("#s-dil").value = DIL;
    modYaz(); ustYaz();
  });

  // ------------------------------------------------------------ eşleştirme
  function zamanAsimi(ms) {
    if (AbortSignal.timeout) return AbortSignal.timeout(ms);
    const c = new AbortController(); setTimeout(() => c.abort(), ms); return c.signal;
  }
  async function durumAl() {
    try {
      // Ağ değişirken (Wi-Fi -> mobil veri) istek asılı kalabilir; 5 sn sonra vazgeç.
      const r = await fetch("/api/durum", { cache: "no-store", credentials: "same-origin", signal: zamanAsimi(5000) });
      return await r.json();
    } catch { return null; }
  }

  function kodBicimle(v) {
    const s = v.toUpperCase().replace(/[^0-9A-Z]/g, "").slice(0, 16);
    return s.replace(/(.{4})(?=.)/g, "$1-");
  }

  // Telefonun adını tahmin eder (kullanıcı boş bırakırsa cihaz listesinde anlamlı görünsün).
  function varsayilanCihazAdi() {
    const ua = navigator.userAgent;
    if (/iPad/.test(ua) || (/Macintosh/.test(ua) && navigator.maxTouchPoints > 1)) return "iPad";
    if (/iPhone/.test(ua)) return "iPhone";
    if (/Android/.test(ua)) return "Android";
    return "Tarayıcı";
  }

  function eslestirmeGoster(d) {
    $("#uzak").hidden = true;
    $("#eslestir").hidden = false;
    $("#dil-degistir").addEventListener("click", () => dilSec(DIL === "tr" ? "en" : "tr"));
    const kod = $("#kod");
    kod.addEventListener("input", () => {
      const once = kod.value;
      kod.value = kodBicimle(once);
    });
    // QR ile gelindiyse kod adresin # kısmındadır (sunucuya gitmez); alana yaz, adresten sil.
    const qrKod = new URLSearchParams(location.hash.slice(1)).get("k");
    if (qrKod) {
      history.replaceState(null, "", location.pathname + location.search);
      qrOnayla(kodBicimle(qrKod));
    }
    $("#eslestir-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      hataYaz(null);
      const ham = kod.value.replace(/-/g, "");
      if (ham.length !== 16) { hataYaz("kod_eksik"); kod.focus(); return; }
      const dugme = $("#eslestir-dugme");
      const dugmeYaz = (k) => { dugme.dataset.t = k; dugme.textContent = T(k); };
      dugme.disabled = true; dugmeYaz("eslestir_bekle");
      try {
        const r = await fetch("/api/eslestir", {
          method: "POST", credentials: "same-origin", cache: "no-store",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ kod: ham, cihaz: $("#cihaz").value.trim() }),
        });
        const v = await r.json().catch(() => ({}));
        if (r.ok && v.ok) { kod.value = ""; dugmeYaz("eslestir_dugme"); dugme.disabled = false; baslat(); return; }
        if (v.hata === "bekle") hataYaz("hata_bekle", { sn: v.sn });
        else hataYaz(v.hata === "kapali" ? "hata_kapali" : "hata_gecersiz");
      } catch { hataYaz("hata_ag"); }
      dugme.disabled = false; dugmeYaz("eslestir_dugme");
    });
  }

  // QR ile gelen kişiye hangi bilgisayara bağlandığı sorulur; kod, yönetim panelindeki kodla karşılaştırılır.
  // Hayır: kod hiç kullanılmaz, tarayıcıda hiçbir şey kalmaz, sayfa iptal ekranında kapanır.
  // Evet: kod doğrulanır ve bağlantı kurulur.
  async function kodIstegi(yol, kodMetni) {
    try {
      const r = await fetch(yol, {
        method: "POST", credentials: "same-origin", cache: "no-store",
        headers: { "Content-Type": "application/json" }, body: JSON.stringify({ kod: kodMetni.replace(/-/g, "") }),
      });
      return { ok: r.ok, v: await r.json().catch(() => ({})) };
    } catch { return { ok: false, v: { hata: "ag" } }; }
  }
  async function qrOnayla(kodMetni) {
    // Önce kod sunucuda (kullanılmadan) doğrulanır; PC adı ve kimlik kodu yalnız geçerli koda verilir.
    const k = await kodIstegi("/api/kod-kontrol", kodMetni);
    if (!k.ok) {
      $("#kod").value = kodMetni;
      if (k.v.hata === "bekle") hataYaz("hata_bekle", { sn: k.v.sn });
      else hataYaz(k.v.hata === "kapali" ? "hata_kapali" : k.v.hata === "ag" ? "hata_ag" : "hata_gecersiz");
      return;
    }
    const pc = k.v.pc;
    const kutu = $("#qr-onay");
    $("#qr-onay-metin").textContent = T("qr_onay_metin", { ad: pc.ad });
    $("#qr-onay-kod").textContent = pc.kod;
    $("#qr-onay-adres").textContent = location.host;
    kutu.hidden = false;
    const evet = $("#qr-evet"), hayir = $("#qr-hayir");
    evet.focus();
    hayir.onclick = () => {
      kutu.hidden = true;
      // Kod yakılır: bu QR'ı (fotoğrafı çekilmiş olsa bile) başka kimse kullanamaz.
      kodIstegi("/api/kod-reddet", kodMetni);
      $("#kod").value = "";
      $(".eslestir-ic").hidden = true;
      $("#iptal").hidden = false;
      try { sessionStorage.clear(); } catch {}
      // Ana ekrana eklenmiş uygulamada kapatma çalışmaz; o zaman iptal ekranı kalır.
      setTimeout(() => { try { window.close(); } catch {} }, 600);
    };
    evet.onclick = () => {
      kutu.hidden = true;
      $("#kod").value = kodMetni;
      const ad = $("#cihaz");
      if (!ad.value.trim()) ad.value = varsayilanCihazAdi();
      $("#eslestir-form").requestSubmit();
    };
  }

  // ------------------------------------------------------------ uzak ekran durumu
  const ayar = {
    mod: localStorage.getItem("rcp.mod") || "fare",
    hiz: parseFloat(localStorage.getItem("rcp.hiz") || "1.6"),
    kalite: localStorage.getItem("rcp.kalite") || "oto",
    ekran: parseInt(localStorage.getItem("rcp.ekran") || "1", 10),
    don: localStorage.getItem("rcp.don") === "1",
    yayin: localStorage.getItem("rcp.yayin") || "video",
  };
  const S = {
    fg: 0, fy: 0, mg: 1, my: 1,       // kare boyutu ve fiziksel ekran boyutu
    cx: -1, cy: -1, yerelT: 0,         // imleç (kare pikseli)
    zoom: 1, ox: 0, oy: 0,             // görünüm
    VW: 0, VH: 0, dpr: 1,
    kirli: true, rol: "tam", bayt: 0, gecikme: 0,
  };
  let ws = null, kuyruk = Promise.resolve(), bekleyenDX = 0, bekleyenDY = 0, bekleyenTekerY = 0, bekleyenTekerX = 0;
  let yenidenSayac = 0, bitti = false, bitisNedeni = null, pingT = null, sonPong = 0, acilisT = null;
  const kare = document.createElement("canvas");
  const kctx = kare.getContext("2d");
  const gorunum = $("#gorunum");
  const gctx = gorunum.getContext("2d");

  function gonder(m) { if (ws && ws.readyState === 1) ws.send(JSON.stringify(m)); }
  const kontrolVar = () => S.rol === "tam";

  // ------------------------------------------------------------ görünüm geometrisi
  const olcek = () => (S.fg ? Math.min(S.VW / S.fg, S.VH / S.fy) * S.zoom : 1);
  function sinirla() {
    const s = olcek(), w = S.fg * s, h = S.fy * s;
    S.ox = w <= S.VW ? (S.VW - w) / 2 : Math.min(0, Math.max(S.VW - w, S.ox));
    S.oy = h <= S.VH ? (S.VH - h) / 2 : Math.min(0, Math.max(S.VH - h, S.oy));
    $("#sigdir").hidden = S.zoom <= 1.01;
  }
  // Elle döndürmede dokunma noktası, döndürülmüş görünümün koordinatına çevrilir.
  const yerel = (x, y) => (ayar.don ? [y, innerWidth - x] : [x, y]);
  const nokta = (t) => yerel(t.clientX, t.clientY);
  function boyutla() {
    const vv = window.visualViewport, uzak = $("#uzak");
    uzak.classList.toggle("donuk", ayar.don);
    $("#dondur").setAttribute("aria-pressed", String(ayar.don));
    if (ayar.don) {
      uzak.style.setProperty("--uzun", innerHeight + "px");
      uzak.style.setProperty("--kisa", innerWidth + "px");
      S.VW = innerHeight; S.VH = innerWidth;
    } else {
      S.VW = Math.round(vv ? vv.width : innerWidth);
      S.VH = Math.round(vv ? vv.height : innerHeight);
    }
    S.dpr = Math.min(3, window.devicePixelRatio || 1);
    gorunum.width = Math.round(S.VW * S.dpr);
    gorunum.height = Math.round(S.VH * S.dpr);
    gorunum.style.width = S.VW + "px";
    gorunum.style.height = S.VH + "px";
    sinirla();
    S.kirli = true;
  }
  const ekranaGore = (x, y) => [(x - S.ox) / olcek(), (y - S.oy) / olcek()];
  function imleciTakip() {
    if (S.zoom <= 1.01 || S.cx < 0) return;
    const s = olcek(), px = S.ox + S.cx * s, py = S.oy + S.cy * s, m = 0.18;
    if (px < S.VW * m) S.ox += S.VW * m - px;
    if (px > S.VW * (1 - m)) S.ox -= px - S.VW * (1 - m);
    if (py < S.VH * m) S.oy += S.VH * m - py;
    if (py > S.VH * (1 - m)) S.oy -= py - S.VH * (1 - m);
    sinirla();
  }

  // ------------------------------------------------------------ çizim
  function imlecCiz(x, y) {
    const c = gctx;
    c.save();
    c.translate(x, y);
    c.scale(S.dpr, S.dpr);
    c.beginPath();
    c.moveTo(0, 0); c.lineTo(0, 17); c.lineTo(4.2, 13); c.lineTo(7.2, 19.5); c.lineTo(9.8, 18.3); c.lineTo(6.9, 12); c.lineTo(12.4, 12); c.closePath();
    c.fillStyle = "#fff"; c.strokeStyle = "#000"; c.lineWidth = 1.2; c.lineJoin = "round";
    c.fill(); c.stroke();
    c.restore();
  }
  function ciz() {
    if (S.kirli) {
      S.kirli = false;
      const s = olcek(), d = S.dpr;
      gctx.setTransform(1, 0, 0, 1, 0, 0);
      gctx.fillStyle = "#0c0f0e";
      gctx.fillRect(0, 0, gorunum.width, gorunum.height);
      if (S.fg) {
        gctx.imageSmoothingEnabled = true;
        gctx.imageSmoothingQuality = s > 1 ? "low" : "high";
        gctx.drawImage(kare, Math.round(S.ox * d), Math.round(S.oy * d), Math.round(S.fg * s * d), Math.round(S.fy * s * d));
        if (S.cx >= 0 && S.cy >= 0 && S.cx <= S.fg && S.cy <= S.fy) imlecCiz((S.ox + S.cx * s) * d, (S.oy + S.cy * s) * d);
      }
    }
    girdiBosalt();
    requestAnimationFrame(ciz);
  }

  // ------------------------------------------------------------ kare çözme
  function boyutUygula(fg, fy) {
    if (fg === S.fg && fy === S.fy) return;
    // İlk karede görünüm sıfırlanır; sonraki boyut değişimlerinde (otomatik kalite) yakınlaştırma korunur.
    const ilk = !S.fg, k = ilk ? 1 : fg / S.fg;
    if (!ilk && S.cx >= 0) { S.cx *= k; S.cy *= k; }
    kare.width = fg; kare.height = fy; S.fg = fg; S.fy = fy;
    if (ilk) S.zoom = 1;
    sinirla();
  }
  function imlecUygula(cx, cy) {
    // Kareler yolda gecikir; son yerel hareketten sonra bir gidiş-dönüş süresi geçmeden eski imleç konumu
    // yerel tahminin üstüne yazılırsa imleç geri zıplar.
    if (performance.now() - S.yerelT > Math.max(250, S.gecikme * 2 + 200)) { S.cx = cx; S.cy = cy; }
  }

  // ---- H.264 (WebCodecs). Desteklenmezse ya da art arda hata verirse JPEG'e dönülür.
  const VID = { destek: false, coz: null, kodek: "", g: 0, y: 0, anahtarBekle: true, hata: 0, istendi: 0, ts: 0 };
  async function videoDestegi() {
    if (typeof VideoDecoder !== "function" || typeof EncodedVideoChunk !== "function") return false;
    try {
      const r = await VideoDecoder.isConfigSupported({ codec: "avc1.42e01f", optimizeForLatency: true });
      return !!r.supported;
    } catch { return false; }
  }
  const videoIste = () => VID.destek && ayar.yayin === "video";
  function spsKodek(u8) {
    // Annex-B içinde SPS'i (NAL 7) bul: profil, kısıt ve seviye baytları kodek dizgesini verir.
    const h = (x) => x.toString(16).padStart(2, "0");
    for (let i = 0; i + 6 < u8.length; i++) {
      if (u8[i] === 0 && u8[i + 1] === 0 && u8[i + 2] === 1) {
        if ((u8[i + 3] & 31) === 7) return "avc1." + h(u8[i + 4]) + h(u8[i + 5]) + h(u8[i + 6]);
        i += 2;
      }
    }
    return null;
  }
  function anahtarIste() {
    const n = performance.now();
    if (n - VID.istendi > 400) { VID.istendi = n; gonder({ t: "yenile" }); }
  }
  function videoSifirla() {
    if (VID.coz) { try { VID.coz.close(); } catch {} }
    VID.coz = null; VID.anahtarBekle = true;
  }
  function videoHata() {
    videoSifirla();
    VID.hata++;
    if (VID.hata >= 2) {
      // Bu telefonda video çözülemiyor: bundan sonra resim aktarımı (ayarlardan geri açılabilir).
      ayar.yayin = "jpeg"; localStorage.setItem("rcp.yayin", "jpeg");
      $("#s-yayin").value = "jpeg";
      balon(T("yayin_dustu"), 4000);
      ayarGonder();
    }
    anahtarIste();
  }
  function videoKur(kodek, g, y) {
    videoSifirla();
    VID.kodek = kodek; VID.g = g; VID.y = y;
    VID.coz = new VideoDecoder({
      output: (f) => {
        VID.hata = 0;
        if (kare.width === VID.g && kare.height === VID.y) kctx.drawImage(f, 0, 0, kare.width, kare.height);
        f.close();
        S.kirli = true;
      },
      error: () => { setTimeout(videoHata, 0); },
    });
    VID.coz.configure({ codec: kodek, codedWidth: g, codedHeight: y, optimizeForLatency: true });
  }
  function videoIsle(buf) {
    // Onay (ack) hemen gider: sunucu yalnız ağ süresini ölçer, çözme süresi kaliteyi düşürmez.
    gonder({ t: "ack" });
    const dv = new DataView(buf);
    const anahtar = (dv.getUint8(1) & 1) === 1, fg = dv.getUint16(2, true), fy = dv.getUint16(4, true);
    const cx = dv.getInt32(6, true), cy = dv.getInt32(10, true);
    S.mg = dv.getUint16(14, true) || 1; S.my = dv.getUint16(16, true) || 1;
    boyutUygula(fg, fy);
    imlecUygula(cx, cy);
    S.kirli = true;
    if (buf.byteLength <= 18) return; // yalnız imleç
    const veri = new Uint8Array(buf, 18);
    if (anahtar) {
      const kodek = spsKodek(veri) || VID.kodek || "avc1.42e01f";
      if (!VID.coz || VID.coz.state === "closed" || kodek !== VID.kodek || fg !== VID.g || fy !== VID.y) {
        try { videoKur(kodek, fg, fy); } catch { return videoHata(); }
      }
      VID.anahtarBekle = false;
    } else if (VID.anahtarBekle || !VID.coz || VID.coz.state !== "configured") {
      return anahtarIste(); // anahtar kare gelmeden fark karesi çözülemez
    }
    // Çözücü geride kalırsa (arka plandan dönüş) biriktirme: yeni anahtar kareyle baştan başla.
    if (!anahtar && VID.coz.decodeQueueSize > 8) { videoSifirla(); return anahtarIste(); }
    try {
      VID.ts += 33333;
      VID.coz.decode(new EncodedVideoChunk({ type: anahtar ? "key" : "delta", timestamp: VID.ts, data: veri }));
    } catch { videoHata(); }
  }

  // ---- JPEG parçaları
  async function kareIsle(buf) {
    try {
      const dv = new DataView(buf);
      if (dv.getUint8(0) !== 70) return;
      const n = dv.getUint16(1, true), fg = dv.getUint16(3, true), fy = dv.getUint16(5, true);
      const cx = dv.getInt32(7, true), cy = dv.getInt32(11, true);
      S.mg = dv.getUint16(15, true) || 1; S.my = dv.getUint16(17, true) || 1;
      if (VID.coz) videoSifirla(); // videodan resme geçildi
      boyutUygula(fg, fy);
      let o = 19;
      const isler = [];
      for (let i = 0; i < n; i++) {
        const x = dv.getUint16(o, true), y = dv.getUint16(o + 2, true), len = dv.getUint32(o + 8, true);
        const blob = new Blob([new Uint8Array(buf, o + 12, len)], { type: "image/jpeg" });
        isler.push(createImageBitmap(blob).then((b) => ({ x, y, b })));
        o += 12 + len;
      }
      const parcalar = await Promise.all(isler);
      for (const p of parcalar) { kctx.drawImage(p.b, p.x, p.y); p.b.close && p.b.close(); }
      imlecUygula(cx, cy);
      S.kirli = true;
    } catch (e) { /* bozuk kare: atla */ }
    finally { gonder({ t: "ack" }); }
  }

  // ------------------------------------------------------------ bağlantı
  function ustYaz() {
    const g = S.gecikme;
    const nokta = $("#durum-nokta");
    nokta.className = "durum-nokta " + (!ws || ws.readyState !== 1 ? "kotu" : g < 90 ? "iyi" : g < 220 ? "orta" : "kotu");
    $("#ust-metin").textContent = `${Math.round(g)} ${T("ms")} · ${(S.bayt / 1e6).toFixed(1)} ${T("mb")}`;
    $("#o-veri").textContent = `${(S.bayt / 1e6).toFixed(1)} ${T("mb")}`;
  }
  function ortu(anahtar, donen, dugme) {
    ortuK = anahtar || null;
    $("#ortu").hidden = !anahtar;
    $("#ortu-metin").textContent = anahtar ? T(anahtar) : "";
    $("#ortu-donen").hidden = !donen;
    $("#ortu-dugme").hidden = !dugme;
  }
  function ayarGonder() {
    const uzun = Math.max(S.VW, S.VH) * S.dpr;
    gonder({ t: "ayar", ekran: ayar.ekran, kalite: ayar.kalite, g: Math.round(Math.max(uzun, 960)), y: Math.round(Math.max(uzun, 960)), video: videoIste() });
  }
  let yenidenT = null;
  function yenidenPlanla(ms) { clearTimeout(yenidenT); yenidenT = setTimeout(baglan, ms); }
  async function kapandi() {
    clearInterval(pingT); ustYaz();
    girdiSifirla();
    if (bitti) return;
    yenidenSayac++;
    ortu(yenidenSayac > 3 ? "yeniden_ts" : "yeniden", true, false);
    const d = await durumAl();
    if (bitti || (ws && ws.readyState <= 1)) return;
    // Oturum düştüyse eşleştirme ekranına dön; arka arkaya yenileme döngüsüne girme (en çok 30 sn'de bir).
    if (d && !d.giris) {
      const son = +sessionStorage.getItem("rcp.yenile") || 0;
      if (Date.now() - son > 30000) { sessionStorage.setItem("rcp.yenile", String(Date.now())); location.reload(); }
      else { bitti = true; ortu("kes_cikis", false, false); }
      return;
    }
    if (!d && yenidenSayac > 3) ortu("yeniden_ts", true, false);
    yenidenPlanla(Math.min(4000, 300 * yenidenSayac));
  }
  // Ağ değişince eski soket sessizce ölür; iOS'ta close() da uzun süre onclose üretmeyebilir.
  // Eski soketi bırakıp beklemeden yeniden bağlan.
  function soketiBirak() {
    clearTimeout(acilisT);
    const eski = ws; ws = null;
    if (!eski) return;
    eski.onopen = eski.onmessage = eski.onclose = eski.onerror = null;
    try { eski.close(); } catch {}
    kapandi();
  }
  function baglan() {
    clearTimeout(yenidenT);
    if (ws && ws.readyState <= 1) return;
    bitti = false; bitisNedeni = null;
    if (!navigator.onLine) { ortu("yeniden", true, false); return yenidenPlanla(1500); }
    const p = location.protocol === "https:" ? "wss:" : "ws:";
    try { ws = new WebSocket(`${p}//${location.host}/ws`); }
    catch { ws = null; ortu("yeniden", true, false); return yenidenPlanla(1500); }
    ws.binaryType = "arraybuffer";
    if (yenidenSayac === 0) ortu("baglaniyor", true, false);
    // iOS'ta (uygulamadan dönüşte, VPN yeni açılırken) soket "bağlanıyor"da sonsuza dek kalabilir; 6 sn'de açılmazsa bırak.
    clearTimeout(acilisT);
    const bu = ws;
    acilisT = setTimeout(() => { if (ws === bu && bu.readyState !== 1) soketiBirak(); }, 6000);
    // Bazı tarayıcılar başarısız bağlantıda yalnız "error" verir, "close" hiç gelmez; onu da kopma say.
    ws.onerror = () => { if (ws === bu && bu.readyState !== 1) soketiBirak(); };
    ws.onopen = () => {
      clearTimeout(acilisT);
      yenidenSayac = 0; ortu(null); sonPong = performance.now();
      videoSifirla();
      ayarGonder(); gonder({ t: "yenile" });
      if (SES.acik) sesIste(true); // yeniden bağlanınca ses kendiliğinden sürer
      clearInterval(pingT);
      pingT = setInterval(() => {
        gonder({ t: "ping", ts: performance.now() });
        if (performance.now() - sonPong > 7000) soketiBirak();
        ustYaz();
      }, 2000);
    };
    ws.onmessage = (e) => {
      if (typeof e.data !== "string") {
        S.bayt += e.data.byteLength;
        const buf = e.data;
        const tur = new Uint8Array(buf, 0, 1)[0];
        if (tur === 86) videoIsle(buf);        // 'V' sıralı çözülür, hemen
        else if (tur === 65) sesIsle(buf);     // 'A' ses, onay beklemez
        else kuyruk = kuyruk.then(() => kareIsle(buf));
        return;
      }
      let m; try { m = JSON.parse(e.data); } catch { return; }
      if (m.t === "pong") { sonPong = performance.now(); S.gecikme = performance.now() - m.ts; ustYaz(); }
      else if (m.t === "bilgi") bilgiIsle(m);
      else if (m.t === "uyari") ortu(String(m.k), false, false);
      else if (m.t === "ses") sesDurum(m);
      else if (m.t === "parlaklik") balon(m.v == null ? T("parlaklik_yok") : T("parlaklik", { v: m.v }), m.v == null ? 3500 : 1200);
      else if (m.t === "kes") { bitti = true; bitisNedeni = m.neden; ortu("kes_" + m.neden, false, m.neden !== "iptal" && m.neden !== "cikis"); }
    };
    ws.onclose = () => { if (ws === bu) { clearTimeout(acilisT); ws = null; kapandi(); } };
  }
  function bilgiIsle(m) {
    S.rol = m.rol;
    S.ekranlar = m.ekranlar || [];
    $("#izle-rozet").hidden = m.rol === "tam";
    $$("[data-kontrol]").forEach((b) => { b.hidden = m.rol !== "tam"; });
    if (m.rol !== "tam" && !$("#p-dosya").hidden) panelleriKapat();
    const sec = $("#s-ekran");
    sec.innerHTML = "";
    for (const e of S.ekranlar) {
      const o = document.createElement("option");
      o.value = e.no; o.textContent = `${e.no}. ${e.g}×${e.y}`;
      sec.appendChild(o);
    }
    if (!S.ekranlar.some((e) => e.no === ayar.ekran)) ayar.ekran = 1;
    sec.value = String(ayar.ekran);
    ekranDugmeYaz();
    ayarGonder();
  }
  function ekranDugmeYaz() {
    const b = $("#d-ekran"), liste = S.ekranlar || [];
    b.hidden = liste.length <= 1;
    if (liste.length > 1) b.textContent = `${ayar.ekran}/${liste.length}`;
  }
  window.addEventListener("online", () => { if (!bitti) { if (ws && ws.readyState === 1) canliMi(); else baglan(); } });
  // Uygulamaya dönünce (ya da ağ değişince) bağlantı açık görünse de ölü olabilir: ping at, 3 sn'de yanıt yoksa yeniden bağlan.
  function canliMi() {
    const t = performance.now();
    gonder({ t: "ping", ts: t });
    setTimeout(() => { if (ws && sonPong < t && !bitti) soketiBirak(); }, 3000);
  }
  // Uygulamaya dönüş: arka planda durmuş zamanlayıcıları bekleme, hemen yokla.
  // "Boşta kaldı" kesmesi arka plandayken geldiyse dönüşte kendiliğinden yeniden bağlan.
  // Yalnız uzak ekran açıkken: eşleştirme ekranında bağlanmaya çalışmak "giriş yok -> yenile" döngüsü yaratır.
  let uzakta = false;
  function geriDondu(e) {
    if (!uzakta || document.visibilityState !== "visible") return;
    if (e && e.type === "pageshow" && !e.persisted) return;
    if (bitti && bitisNedeni !== "bosta") return;
    if (bitti) { bitti = false; ortu(null); }
    if (ws && ws.readyState === 1) return canliMi();
    if (ws && ws.readyState === 0) return soketiBirak();
    yenidenSayac = 0;
    baglan();
  }
  document.addEventListener("visibilitychange", geriDondu);
  window.addEventListener("pageshow", geriDondu);
  window.addEventListener("focus", geriDondu);

  // ------------------------------------------------------------ girdi gönderimi
  function girdiBosalt() {
    // İmleç telefonda tutulur ve PC'ye mutlak konum olarak gider: çizilen imleç ile tıklanan yer hep aynıdır,
    // imleç görüntülenen monitörün dışına kaçmaz.
    if (imlecDegisti) { imlecDegisti = false; gonder({ t: "git", x: S.cx, y: S.cy }); }
    if (bekleyenDX || bekleyenDY) {
      const dx = Math.trunc(bekleyenDX), dy = Math.trunc(bekleyenDY);
      if (dx || dy) { gonder({ t: "kay", dx, dy }); bekleyenDX -= dx; bekleyenDY -= dy; }
    }
    if (bekleyenTekerX || bekleyenTekerY) {
      const ty = Math.trunc(bekleyenTekerY), tx = Math.trunc(bekleyenTekerX);
      if (ty || tx) { gonder({ t: "teker", dy: ty, dx: tx }); bekleyenTekerY -= ty; bekleyenTekerX -= tx; }
    }
  }
  function girdiSifirla() { bekleyenDX = bekleyenDY = bekleyenTekerX = bekleyenTekerY = 0; }
  let imlecDegisti = false;
  function imleciKaydir(dxCss, dyCss, dt) {
    if (!S.fg) return;
    if (S.cx < 0 || S.cy < 0) { S.cx = S.fg / 2; S.cy = S.fy / 2; }
    // Yavaş kaydırmada telefon genişliği ≈ ekranın %120'si (hassas), hızlıda 4-5 katı (bir fiske kenara götürür).
    // Yakınlaştırınca hareket küçülür, küçük hedefler kolay tutturulur.
    const v = Math.hypot(dxCss, dyCss) / Math.max(dt, 1);
    const f = ayar.hiz * Math.min(5, 0.8 + v * 1.8) * 0.75 * (S.fg / Math.max(S.VW, 1)) / Math.sqrt(S.zoom);
    S.cx = Math.min(S.fg - 1, Math.max(0, S.cx + dxCss * f));
    S.cy = Math.min(S.fy - 1, Math.max(0, S.cy + dyCss * f));
    S.yerelT = performance.now();
    imlecDegisti = true;
    imleciTakip();
    S.kirli = true;
  }
  function noktayaGit(x, y) {
    const [fx, fy] = ekranaGore(x, y);
    const cx = Math.min(S.fg, Math.max(0, fx)), cy = Math.min(S.fy, Math.max(0, fy));
    girdiBosalt();
    gonder({ t: "git", x: cx, y: cy });
    S.cx = cx; S.cy = cy; S.yerelT = performance.now(); S.kirli = true;
  }
  const tikla = (d = "sol", e = "tik") => gonder({ t: "dugme", d, e });

  // ------------------------------------------------------------ dokunma hareketleri
  let g = null;
  const merkez = (t) => { const a = nokta(t[0]), b = nokta(t[1]); return [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2]; };
  const merkezN = (t) => {
    let x = 0, y = 0;
    for (let i = 0; i < t.length; i++) { const [a, b] = nokta(t[i]); x += a; y += b; }
    return [x / t.length, y / t.length];
  };
  function yakinlastir(kat, mx = S.VW / 2, my = S.VH / 2) {
    const eskiS = olcek(), fx = (mx - S.ox) / eskiS, fy = (my - S.oy) / eskiS;
    S.zoom = Math.min(6, Math.max(1, S.zoom * kat));
    const yeniS = olcek();
    S.ox = mx - fx * yeniS; S.oy = my - fy * yeniS;
    sinirla(); S.kirli = true;
  }
  const uzaklik = (t) => Math.hypot(t[0].clientX - t[1].clientX, t[0].clientY - t[1].clientY);

  function arayuzGizle(gizle) {
    $("#ust").classList.toggle("gizli", gizle);
    $("#arac").classList.toggle("gizli", gizle);
    $("#hizli").classList.toggle("gizli", gizle);
  }

  gorunum.addEventListener("touchstart", (e) => {
    e.preventDefault();
    gonder({ t: "canli" });
    panelleriKapat();
    const t = e.touches, simdi = performance.now();
    if (t.length === 1) {
      // Tek parmak her zaman yeni hareket başlatır. iOS bir dokunuşun bitişini yutarsa (sistem hareketi,
      // bildirim) eski hareket takılı kalıp sonraki dokunuşları yok saydırıyordu.
      if (g) { clearTimeout(g.uzun); if (g.surukle) tikla("sol", "birak"); }
      const [x, y] = nokta(t[0]);
      g = { tip: "bir", x0: x, y0: y, x, y, t0: simdi, tSon: simdi, kaydi: false, surukle: false, bitti: false };
      g.uzun = setTimeout(() => {
        if (!g || g.tip !== "bir" || g.kaydi || !kontrolVar()) return;
        if (ayar.mod === "fare") { girdiBosalt(); tikla("sol", "bas"); g.surukle = true; }
        else { noktayaGit(g.x0, g.y0); tikla("sag", "tik"); g.bitti = true; }
        if (navigator.vibrate) navigator.vibrate(15);
      }, 450);
    } else if (t.length === 2) {
      if (g && g.tip === "bir") { clearTimeout(g.uzun); if (g.surukle) tikla("sol", "birak"); }
      const [mx, my] = merkez(t);
      g = { tip: "iki", t0: simdi, m0: [mx, my], mSon: [mx, my], d0: uzaklik(t), dSon: uzaklik(t), z0: S.zoom, tur: null };
    } else if (t.length >= 3) {
      if (g) { clearTimeout(g.uzun); if (g.surukle) tikla("sol", "birak"); }
      const m3 = merkezN(t);
      g = { tip: "uc", t0: simdi, m0: m3, yapildi: false };
    }
  }, { passive: false });

  gorunum.addEventListener("touchmove", (e) => {
    e.preventDefault();
    if (!g) return;
    const t = e.touches, simdi = performance.now();
    if (g.tip === "bir" && t.length === 1) {
      const [x, y] = nokta(t[0]), dx = x - g.x, dy = y - g.y, dt = simdi - g.tSon;
      if (!g.kaydi && Math.hypot(x - g.x0, y - g.y0) > 12) { g.kaydi = true; if (!g.surukle) clearTimeout(g.uzun); }
      if (g.kaydi && kontrolVar() && !g.bitti) {
        if (ayar.mod === "fare") { imleciKaydir(dx, dy, dt); girdiBosalt(); }
        else {
          if (!g.surukle) { noktayaGit(g.x0, g.y0); tikla("sol", "bas"); g.surukle = true; }
          noktayaGit(x, y);
        }
      } else if (g.kaydi && !kontrolVar() && S.zoom > 1.01) {
        S.ox += dx; S.oy += dy; sinirla(); S.kirli = true;
      }
      g.x = x; g.y = y; g.tSon = simdi;
    } else if (g.tip === "iki" && t.length === 2) {
      const [mx, my] = merkez(t), d = uzaklik(t);
      if (!g.tur) {
        // Yakınlaştırılmışken iki parmak görüntüyü gezdirir; tam ekrandayken PC'de tekerlekle kaydırır.
        if (Math.abs(d - g.d0) > 36) g.tur = "sikistir";
        else if (Math.hypot(mx - g.m0[0], my - g.m0[1]) > 14) g.tur = kontrolVar() && S.zoom <= 1.01 ? "teker" : "kaydir";
      }
      if (g.tur === "sikistir") {
        const eskiS = olcek();
        const [fx, fy] = [(mx - S.ox) / eskiS, (my - S.oy) / eskiS];
        S.zoom = Math.min(6, Math.max(1, g.z0 * d / g.d0));
        const yeniS = olcek();
        S.ox = mx - fx * yeniS + (mx - g.mSon[0]);
        S.oy = my - fy * yeniS + (my - g.mSon[1]);
        sinirla(); S.kirli = true;
      } else if (g.tur === "teker") {
        bekleyenTekerY += (my - g.mSon[1]) * 3;
        bekleyenTekerX -= (mx - g.mSon[0]) * 3;
      } else if (g.tur === "kaydir") {
        S.ox += mx - g.mSon[0]; S.oy += my - g.mSon[1]; sinirla(); S.kirli = true;
      }
      g.mSon = [mx, my]; g.dSon = d;
    } else if (g.tip === "uc" && t.length >= 3 && !g.yapildi && kontrolVar()) {
      // Üç parmak: sağa Alt+Tab (sonraki pencere), sola Alt+Shift+Tab (önceki), yukarı Win+Tab (tüm pencereler).
      const [mx, my] = merkezN(t), dx = mx - g.m0[0], dy = my - g.m0[1], esik = 48;
      let kombo = null;
      if (Math.abs(dx) > esik && Math.abs(dx) > Math.abs(dy) * 1.3) kombo = dx > 0 ? ["tab", ["alt"]] : ["tab", ["alt", "shift"]];
      else if (dy < -esik && Math.abs(dy) > Math.abs(dx) * 1.3) kombo = ["tab", ["win"]];
      if (kombo) {
        g.yapildi = true;
        gonder({ t: "tus", k: kombo[0], ek: kombo[1] });
        if (navigator.vibrate) navigator.vibrate(12);
      }
    }
  }, { passive: false });

  function dokunmaBitti(e) {
    e.preventDefault();
    if (!g) return;
    const kalan = e.touches.length, sure = performance.now() - g.t0;
    if (g.tip === "bir") {
      clearTimeout(g.uzun);
      if (g.surukle) { girdiBosalt(); tikla("sol", "birak"); }
      else if (!g.kaydi && !g.bitti && sure < 450 && kontrolVar()) {
        if (ayar.mod === "fare") { girdiBosalt(); tikla("sol", "tik"); }
        else { noktayaGit(g.x0, g.y0); tikla("sol", "tik"); }
      } else if (!g.kaydi && sure < 300 && !kontrolVar()) arayuzGizle(!$("#arac").classList.contains("gizli"));
      g = null;
    } else if (g.tip === "iki") {
      if (kalan === 0) {
        if (!g.tur && sure < 500 && kontrolVar()) {
          girdiBosalt();
          if (ayar.mod === "dokun") noktayaGit(g.m0[0], g.m0[1]);
          tikla("sag", "tik");
        }
        g = null;
      }
    } else if (g.tip === "uc") {
      if (kalan === 0) { if (!g.yapildi && sure < 400) arayuzGizle(!$("#arac").classList.contains("gizli")); g = null; }
    }
  }
  gorunum.addEventListener("touchend", dokunmaBitti, { passive: false });
  gorunum.addEventListener("touchcancel", dokunmaBitti, { passive: false });
  document.addEventListener("gesturestart", (e) => e.preventDefault());

  // Masaüstü tarayıcıda deneme için fare desteği (dokun modu gibi çalışır)
  let fareBasili = false;
  gorunum.addEventListener("mousedown", (e) => { if (!kontrolVar()) return; noktayaGit(...yerel(e.clientX, e.clientY)); tikla(e.button === 2 ? "sag" : "sol", "bas"); fareBasili = true; });
  gorunum.addEventListener("mousemove", (e) => { if (fareBasili) noktayaGit(...yerel(e.clientX, e.clientY)); });
  window.addEventListener("mouseup", (e) => { if (fareBasili) { tikla(e.button === 2 ? "sag" : "sol", "birak"); fareBasili = false; } });
  gorunum.addEventListener("contextmenu", (e) => e.preventDefault());
  gorunum.addEventListener("wheel", (e) => { e.preventDefault(); if (kontrolVar()) bekleyenTekerY -= e.deltaY; }, { passive: false });

  // ------------------------------------------------------------ klavye
  const kb = $("#kb");
  const NOBET = "  ";
  let klavyeAcik = false;
  function klavyeAc(ac) {
    klavyeAcik = ac;
    $("#d-klavye").setAttribute("aria-pressed", String(ac));
    if (ac) { kb.value = NOBET; kb.focus(); kb.setSelectionRange(NOBET.length, NOBET.length); }
    else kb.blur();
  }
  kb.addEventListener("blur", () => { if (klavyeAcik) { klavyeAcik = false; $("#d-klavye").setAttribute("aria-pressed", "false"); } });
  kb.addEventListener("beforeinput", (e) => {
    if (!e.cancelable) return;
    e.preventDefault();
    const tip = e.inputType;
    if (tip === "insertText" || tip === "insertCompositionText") { if (e.data) gonder({ t: "yazi", s: e.data }); }
    else if (tip === "insertFromPaste" || tip === "insertReplacementText") {
      const s = e.dataTransfer ? e.dataTransfer.getData("text/plain") : e.data;
      if (s) gonder({ t: "yazi", s: s.slice(0, 500) });
    }
    else if (tip === "insertLineBreak" || tip === "insertParagraph") gonder({ t: "tus", k: "enter", ek: [] });
    else if (tip === "deleteContentBackward") gonder({ t: "tus", k: "backspace", ek: [] });
    else if (tip === "deleteContentForward") gonder({ t: "tus", k: "delete", ek: [] });
    else if (tip === "deleteWordBackward") gonder({ t: "tus", k: "backspace", ek: ["ctrl"] });
  });
  kb.addEventListener("input", () => {
    const v = kb.value;
    if (v === NOBET) return;
    if (v.startsWith(NOBET)) { const s = v.slice(NOBET.length); if (s) gonder({ t: "yazi", s }); }
    else for (let i = v.length; i < NOBET.length; i++) gonder({ t: "tus", k: "backspace", ek: [] });
    kb.value = NOBET;
  });
  const OZEL = { Enter: "enter", Backspace: "backspace", Tab: "tab", Escape: "esc", ArrowUp: "up", ArrowDown: "down", ArrowLeft: "left", ArrowRight: "right", Delete: "delete", Home: "home", End: "end", PageUp: "pgup", PageDown: "pgdn" };
  kb.addEventListener("keydown", (e) => {
    const ek = [];
    if (e.ctrlKey || e.metaKey) ek.push("ctrl");
    if (e.altKey) ek.push("alt");
    if (OZEL[e.key]) { e.preventDefault(); if (e.shiftKey) ek.push("shift"); gonder({ t: "tus", k: OZEL[e.key], ek }); }
    else if (ek.length && e.key.length === 1 && /[a-z0-9]/i.test(e.key)) { e.preventDefault(); gonder({ t: "tus", k: e.key.toLowerCase(), ek }); }
  });

  // ------------------------------------------------------------ araç çubuğu ve paneller
  function panelleriKapat() {
    $$(".panel").forEach((p) => { p.hidden = true; });
    $("#d-tuslar").setAttribute("aria-expanded", "false");
    $("#d-ayar").setAttribute("aria-expanded", "false");
    $("#d-dosya").setAttribute("aria-expanded", "false");
    $("#d-sistem").setAttribute("aria-expanded", "false");
    sistemDurdur();
  }
  function panelAc(id, dugme) {
    const acik = !$(id).hidden;
    panelleriKapat();
    if (!acik) { $(id).hidden = false; dugme.setAttribute("aria-expanded", "true"); }
  }
  function modYaz() {
    $("#mod-yazi").textContent = ayar.mod === "fare" ? T("mod_fare") : T("mod_dokun");
    $("#ipucu").textContent = ayar.mod === "fare" ? T("ipucu_fare") : T("ipucu_dokun");
  }

  function aracKur() {
    $("#d-klavye").addEventListener("click", () => klavyeAc(!klavyeAcik));
    $("#d-mod").addEventListener("click", () => { ayar.mod = ayar.mod === "fare" ? "dokun" : "fare"; localStorage.setItem("rcp.mod", ayar.mod); modYaz(); });
    $("#d-sag").addEventListener("click", () => tikla("sag", "tik"));
    $("#d-tuslar").addEventListener("click", (e) => panelAc("#p-tuslar", e.currentTarget));
    $("#d-ayar").addEventListener("click", (e) => panelAc("#p-ayar", e.currentTarget));
    $("#d-dosya").addEventListener("click", (e) => { panelAc("#p-dosya", e.currentTarget); if (!$("#p-dosya").hidden) dosyaAc(); });
    $("#d-sistem").addEventListener("click", (e) => { panelAc("#p-sistem", e.currentTarget); if (!$("#p-sistem").hidden) sistemAc(); });
    $("#d-ekran").addEventListener("click", () => {
      const liste = S.ekranlar || [];
      if (liste.length <= 1) return;
      const i = liste.findIndex((x) => x.no === ayar.ekran);
      ayar.ekran = liste[(i + 1) % liste.length].no;
      localStorage.setItem("rcp.ekran", String(ayar.ekran));
      $("#s-ekran").value = String(ayar.ekran);
      ekranDugmeYaz();
      ayarGonder();
    });
    dosyaKur();
    sistemKur();
    hizliKur();
    $("#d-ses").addEventListener("click", sesDugme);
    const yay = $("#s-yayin");
    yay.value = ayar.yayin;
    yay.querySelector('[value="video"]').disabled = !VID.destek;
    yay.addEventListener("change", () => {
      ayar.yayin = yay.value; localStorage.setItem("rcp.yayin", ayar.yayin);
      VID.hata = 0; videoSifirla(); ayarGonder(); gonder({ t: "yenile" });
    });
    $$("[data-kapat]").forEach((b) => b.addEventListener("click", panelleriKapat));
    $("#sigdir").addEventListener("click", () => { S.zoom = 1; sinirla(); S.kirli = true; });
    const odak = () => (ayar.mod === "fare" && S.cx >= 0 ? [S.ox + S.cx * olcek(), S.oy + S.cy * olcek()] : [S.VW / 2, S.VH / 2]);
    $("#yakinlas").addEventListener("click", () => yakinlastir(1.4, ...odak()));
    $("#uzaklas").addEventListener("click", () => yakinlastir(1 / 1.4, ...odak()));
    $("#dondur").addEventListener("click", () => {
      ayar.don = !ayar.don; localStorage.setItem("rcp.don", ayar.don ? "1" : "0");
      S.zoom = 1; boyutla(); ayarGonder();
    });

    $$("[data-deg]").forEach((b) => {
      b.setAttribute("aria-pressed", "false");
      b.addEventListener("click", () => {
        const bas = b.getAttribute("aria-pressed") !== "true";
        b.setAttribute("aria-pressed", String(bas));
        gonder({ t: "degistirici", k: b.dataset.deg, bas });
      });
    });
    $$("[data-tus]").forEach((b) => b.addEventListener("click", () => gonder({ t: "tus", k: b.dataset.tus, ek: [] })));
    $$("[data-kombo]").forEach((b) => b.addEventListener("click", () => {
      const p = b.dataset.kombo.split("+");
      gonder({ t: "tus", k: p.pop(), ek: p });
    }));

    const dil = $("#s-dil");
    dil.value = DIL;
    dil.addEventListener("change", () => dilSec(dil.value));
    const kal = $("#s-kalite"), hiz = $("#s-hiz"), ek = $("#s-ekran");
    kal.value = ayar.kalite;
    hiz.value = String(ayar.hiz);
    $("#o-hiz").textContent = ayar.hiz.toFixed(1) + "×";
    kal.addEventListener("change", () => { ayar.kalite = kal.value; localStorage.setItem("rcp.kalite", ayar.kalite); ayarGonder(); });
    hiz.addEventListener("input", () => { ayar.hiz = parseFloat(hiz.value); localStorage.setItem("rcp.hiz", hiz.value); $("#o-hiz").textContent = ayar.hiz.toFixed(1) + "×"; });
    ek.addEventListener("change", () => { ayar.ekran = parseInt(ek.value, 10); localStorage.setItem("rcp.ekran", ek.value); ekranDugmeYaz(); ayarGonder(); });
    $("#cikis").addEventListener("click", async () => {
      if (!confirm(T("cikis_onay"))) return;
      bitti = true;
      try { await fetch("/api/cikis", { method: "POST", credentials: "same-origin" }); } catch {}
      location.reload();
    });
    $("#ortu-dugme").addEventListener("click", () => { ortu(null); baglan(); });
    modYaz();
  }

  // ------------------------------------------------------------ bilgi balonu
  let balonT = null;
  function balon(metin, ms = 1500) {
    const b = $("#balon");
    b.textContent = metin; b.hidden = false;
    clearTimeout(balonT); balonT = setTimeout(() => { b.hidden = true; }, ms);
  }

  // ------------------------------------------------------------ hızlı düğmeler (yalnız tam rol)
  function hizliKur() {
    // Basılı tutunca kaydırma ve parlaklık tekrarlar; tek dokunuş bir adım.
    const eylem = (ad) => {
      if (!kontrolVar()) return;
      gonder({ t: "canli" });
      if (ad === "parlak+") gonder({ t: "parlaklik", d: 10 });
      else if (ad === "parlak-") gonder({ t: "parlaklik", d: -10 });
      else if (ad === "sol") { girdiBosalt(); tikla("sol", "tik"); }
      else if (ad === "sag") { girdiBosalt(); tikla("sag", "tik"); }
      else if (ad === "yukari") gonder({ t: "teker", dy: 240, dx: 0 });
      else if (ad === "asagi") gonder({ t: "teker", dy: -240, dx: 0 });
    };
    $$("[data-hizli]").forEach((b) => {
      const ad = b.dataset.hizli, tekrarli = ad === "yukari" || ad === "asagi" || ad.startsWith("parlak");
      let zaman = null, aralik = null;
      const bitir = () => { clearTimeout(zaman); clearInterval(aralik); zaman = aralik = null; };
      b.addEventListener("pointerdown", (e) => {
        e.preventDefault();
        bitir();
        eylem(ad);
        if (navigator.vibrate) navigator.vibrate(8);
        if (tekrarli) zaman = setTimeout(() => { aralik = setInterval(() => eylem(ad), ad.startsWith("parlak") ? 450 : 110); }, 380);
      });
      ["pointerup", "pointercancel", "pointerleave"].forEach((o) => b.addEventListener(o, bitir));
      b.addEventListener("contextmenu", (e) => e.preventDefault());
    });
  }

  // ------------------------------------------------------------ PC sesi
  // Opus (WebCodecs AudioDecoder) varsa onunla, yoksa (iOS 26 öncesi) 24 kHz PCM ile çalınır.
  // Gelen parçalar küçük bir tamponla (≈80 ms) art arda zamanlanır; birikme 350 ms'yi geçerse atlanır.
  const SES = { acik: false, istek: false, ctx: null, coz: null, bicim: "pcm", sonraki: 0, ts: 0 };
  function sesBaglam() {
    if (!SES.ctx) {
      const AC = window.AudioContext || window.webkitAudioContext;
      SES.ctx = new AC({ latencyHint: "interactive", sampleRate: 48000 });
    }
    // iOS: sessiz anahtarı açıkken de çalsın (medya gibi davran).
    try { if (navigator.audioSession) navigator.audioSession.type = "playback"; } catch {}
    if (SES.ctx.state !== "running") SES.ctx.resume().catch(() => {});
    return SES.ctx;
  }
  async function sesBicimi() {
    if (typeof AudioDecoder !== "function") return "pcm";
    try {
      const r = await AudioDecoder.isConfigSupported({ codec: "opus", sampleRate: 48000, numberOfChannels: 2 });
      return r.supported ? "opus" : "pcm";
    } catch { return "pcm"; }
  }
  function sesCozKur() {
    if (SES.coz) { try { SES.coz.close(); } catch {} SES.coz = null; }
    if (SES.bicim !== "opus") return;
    SES.coz = new AudioDecoder({
      output: (a) => {
        const n = a.numberOfFrames, k = a.numberOfChannels;
        const b = SES.ctx.createBuffer(k, n, a.sampleRate);
        for (let i = 0; i < k; i++) {
          const d = new Float32Array(n);
          a.copyTo(d, { planeIndex: i, format: "f32-planar" });
          b.copyToChannel(d, i);
        }
        a.close();
        sesCal(b);
      },
      error: () => { SES.coz = null; SES.bicim = "pcm"; if (SES.acik) sesIste(true); },
    });
    SES.coz.configure({ codec: "opus", sampleRate: 48000, numberOfChannels: 2 });
  }
  function sesCal(b) {
    const c = SES.ctx;
    if (!c || !SES.acik) return;
    const simdi = c.currentTime;
    if (SES.sonraki < simdi + 0.02 || SES.sonraki > simdi + 0.35) SES.sonraki = simdi + 0.08;
    const k = c.createBufferSource();
    k.buffer = b; k.connect(c.destination); k.start(SES.sonraki);
    SES.sonraki += b.duration;
  }
  function sesIsle(buf) {
    if (!SES.acik || !SES.ctx) return;
    const u = new Uint8Array(buf), bicim = u[1];
    if (bicim === 1 && SES.coz && SES.coz.state === "configured") {
      SES.ts += 20000;
      try { SES.coz.decode(new EncodedAudioChunk({ type: "key", timestamp: SES.ts, data: u.subarray(2) })); } catch {}
    } else if (bicim === 2) {
      const n = (buf.byteLength - 2) >> 1, dv = new DataView(buf, 2), b = SES.ctx.createBuffer(1, n, 24000), d = b.getChannelData(0);
      for (let i = 0; i < n; i++) d[i] = dv.getInt16(i * 2, true) / 32768;
      sesCal(b);
    }
  }
  function sesIste(ac) { gonder(ac ? { t: "ses", acik: true, bicim: SES.bicim } : { t: "ses", acik: false }); }
  async function sesDugme() {
    const d = $("#d-ses");
    if (SES.acik || SES.istek) {
      SES.acik = SES.istek = false; sesIste(false);
      if (SES.coz) { try { SES.coz.close(); } catch {} SES.coz = null; }
      d.setAttribute("aria-pressed", "false"); d.classList.remove("bekliyor");
      balon(T("ses_kapandi"));
      return;
    }
    sesBaglam(); // dokunuşun içinde: iOS sesi yalnız kullanıcı hareketiyle başlatır
    SES.bicim = await sesBicimi();
    SES.istek = true; d.classList.add("bekliyor");
    sesIste(true);
  }
  function sesDurum(m) {
    const d = $("#d-ses");
    d.classList.remove("bekliyor");
    if (m.acik && SES.istek) {
      SES.acik = true; SES.istek = false; SES.sonraki = 0;
      sesCozKur();
      d.setAttribute("aria-pressed", "true");
      balon(T("ses_acik"));
    } else if (!m.acik) {
      if (m.k) balon(T("ses_yok"), 3000);
      if (m.k || !SES.acik) { SES.acik = SES.istek = false; d.setAttribute("aria-pressed", "false"); }
    }
  }
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "visible" && SES.acik && SES.ctx && SES.ctx.state !== "running") SES.ctx.resume().catch(() => {});
  });

  // ------------------------------------------------------------ dosya aktarımı (yalnız tam rol)
  const DOSYA = { yol: "", kokler: null, ogeler: [], kesik: false, sira: localStorage.getItem("rcp.dsira") || "ad" };
  const boyYaz = (b) => (b < 1024 ? b + " B" : b < 1048576 ? (b / 1024).toFixed(0) + " KB" : b < 1073741824 ? (b / 1048576).toFixed(1) + " MB" : (b / 1073741824).toFixed(2) + " GB");
  function dosyaDurum(metin, hata = false) {
    const el = $("#dosya-durum");
    el.hidden = !metin; el.textContent = metin || ""; el.classList.toggle("hata", hata);
  }
  function dosyaGonder(f) {
    // XMLHttpRequest: yükleme ilerlemesi yalnız onunla izlenebilir. Ad başlıkta (URL'de değil) gider.
    return new Promise((tamam) => {
      const x = new XMLHttpRequest();
      x.open("POST", "/api/dosya/yukle");
      x.withCredentials = true;
      x.setRequestHeader("Content-Type", "application/octet-stream");
      x.setRequestHeader("X-Dosya-Adi", encodeURIComponent(f.name));
      const cubuk = $("#dosya-cubuk");
      $("#dosya-ilerleme").hidden = false;
      x.upload.onprogress = (e) => {
        if (!e.lengthComputable) return;
        const y = Math.floor((e.loaded / e.total) * 100);
        cubuk.style.width = y + "%";
        dosyaDurum(T("dosya_gidiyor", { ad: f.name, y }));
        gonder({ t: "canli" });
      };
      x.onload = () => {
        let v = {}; try { v = JSON.parse(x.responseText); } catch {}
        if (x.status === 200 && v.ok) { dosyaDurum(T("dosya_gitti", { ad: v.ad || f.name })); tamam(true); return; }
        const neden = { buyuk: "dh_buyuk", yer: "dh_yer", mesgul: "dh_mesgul" }[v.hata] || "dh_diger";
        dosyaDurum(T("dosya_hata", { ad: f.name, neden: T(neden) }), true); tamam(false);
      };
      x.onerror = x.onabort = () => { dosyaDurum(T("dosya_hata", { ad: f.name, neden: T("dh_ag") }), true); tamam(false); };
      x.send(f);
    }).finally(() => { $("#dosya-ilerleme").hidden = true; $("#dosya-cubuk").style.width = "0"; });
  }
  function dosyaCiz() {
    const liste = $("#dosya-liste");
    liste.textContent = "";
    const filtre = ($("#dosya-ara").value || "").trim().toLowerCase();
    let ogeler = DOSYA.ogeler.slice();
    if (filtre) ogeler = ogeler.filter((o) => o.ad.toLowerCase().includes(filtre));
    ogeler.sort((a, b) => {
      if (a.k !== b.k) return a.k ? -1 : 1;
      if (DOSYA.sira === "yeni") return (b.t || 0) - (a.t || 0) || a.ad.localeCompare(b.ad);
      return a.ad.localeCompare(b.ad, undefined, { sensitivity: "base" });
    });
    for (const o of ogeler) {
      const li = document.createElement("li");
      const tam = DOSYA.yol.replace(/\\$/, "") + "\\" + o.ad;
      let el;
      if (o.k) {
        el = document.createElement("button"); el.type = "button";
        el.addEventListener("click", () => dosyaListe(tam));
      } else {
        // Doğrudan bağlantı: büyük dosya da belleğe alınmadan iner (iOS indirme sayfası açar).
        el = document.createElement("a");
        el.href = "/api/dosya/indir?yol=" + encodeURIComponent(tam);
        el.setAttribute("download", o.ad);
      }
      const isaret = document.createElement("span"); isaret.className = "dosya-isaret"; isaret.textContent = o.k ? "›" : "↓";
      const ad = document.createElement("span"); ad.className = "dosya-ad"; ad.textContent = o.ad;
      el.append(isaret, ad);
      if (!o.k) { const b = document.createElement("span"); b.className = "dosya-boy"; b.textContent = boyYaz(o.b); el.appendChild(b); }
      li.appendChild(el); liste.appendChild(li);
    }
    if (!ogeler.length) { const li = document.createElement("li"); li.className = "bos"; li.textContent = T("klasor_bos"); liste.appendChild(li); }
    if (DOSYA.kesik) { const li = document.createElement("li"); li.className = "bos"; li.textContent = T("klasor_kesik"); liste.appendChild(li); }
  }
  async function dosyaListe(yol) {
    const liste = $("#dosya-liste");
    let v = null;
    try {
      const r = await fetch("/api/dosya/liste?yol=" + encodeURIComponent(yol), { credentials: "same-origin", cache: "no-store" });
      v = await r.json(); if (!r.ok) v = null;
    } catch {}
    if (!v) { liste.textContent = ""; const li = document.createElement("li"); li.className = "bos"; li.textContent = T("klasor_hata"); liste.appendChild(li); return; }
    DOSYA.yol = v.yol; DOSYA.ogeler = v.ogeler || []; DOSYA.kesik = !!v.kesik;
    $("#dosya-yol").textContent = "\u200e" + v.yol;
    $("#dosya-yukari").disabled = !v.ust;
    $("#dosya-yukari").dataset.yol = v.ust;
    dosyaCiz();
  }
  async function dosyaAc() {
    if (!DOSYA.kokler) {
      try {
        const r = await fetch("/api/dosya/kokler", { credentials: "same-origin", cache: "no-store" });
        if (r.ok) DOSYA.kokler = (await r.json()).kokler;
      } catch {}
      const kap = $("#dosya-kokler");
      kap.textContent = "";
      for (const k of DOSYA.kokler || []) {
        const b = document.createElement("button");
        b.type = "button"; b.className = "tus";
        if (k.tur === "kisa") b.dataset.t = "kok_" + k.ad;
        b.textContent = k.tur === "kisa" ? T("kok_" + k.ad) : k.ad;
        b.addEventListener("click", () => dosyaListe(k.yol));
        kap.appendChild(b);
      }
    }
    if (!DOSYA.yol && DOSYA.kokler) {
      const ind = DOSYA.kokler.find((k) => k.ad === "indirilenler");
      if (ind) dosyaListe(ind.yol);
    }
  }
  function dosyaSiraYaz() {
    const b = $("#dosya-sirala"), k = DOSYA.sira === "yeni" ? "dosya_sirala_yeni" : "dosya_sirala_ad";
    b.dataset.t = k; b.textContent = T(k);
  }
  function dosyaKur() {
    const girdi = $("#dosya-girdi");
    girdi.addEventListener("change", async () => {
      const dosyalar = Array.from(girdi.files || []);
      girdi.value = "";
      for (const f of dosyalar) { if (!(await dosyaGonder(f))) break; }
      if (DOSYA.yol) dosyaListe(DOSYA.yol);
    });
    $("#dosya-yukari").addEventListener("click", (e) => { const y = e.currentTarget.dataset.yol; if (y) dosyaListe(y); });
    $("#dosya-ara").addEventListener("input", dosyaCiz);
    $("#dosya-sirala").addEventListener("click", () => {
      DOSYA.sira = DOSYA.sira === "ad" ? "yeni" : "ad";
      localStorage.setItem("rcp.dsira", DOSYA.sira);
      dosyaSiraYaz(); dosyaCiz();
    });
    dosyaSiraYaz();
  }

  // ------------------------------------------------------------ sistem durumu, pano, hızlı komutlar, güç
  let sisT = null;
  function sistemDurdur() { clearInterval(sisT); sisT = null; }
  async function sistemYenile() {
    try {
      const r = await fetch("/api/sistem", { credentials: "same-origin", cache: "no-store" });
      if (!r.ok) return;
      const v = await r.json();
      $("#sis-cpu").textContent = `${v.cpu.toFixed(0)}%`;
      $("#sis-ram").textContent = `${v.ram.yuzde}% · ${v.ram.kullanilan_gb}/${v.ram.toplam_gb}G`;
      $("#sis-ag").textContent = `↓${v.ag.in_mbs.toFixed(1)} ↑${v.ag.out_mbs.toFixed(1)} MB/s`;
      const gk = $("#sis-gpu-k");
      if (v.gpu) {
        gk.hidden = false;
        $("#sis-gpu").textContent = `${v.gpu.yuzde}% · ${v.gpu.sicaklik}°C`;
      } else gk.hidden = true;
      const pk = $("#sis-pil-k");
      if (v.pil) {
        pk.hidden = false;
        $("#sis-pil").textContent = `${v.pil.yuzde}%` + (v.pil.sarj ? ` (${T("sis_sarj")})` : "");
      } else pk.hidden = true;
      gucZamanliYaz(v.kapatma_bitis);
    } catch {}
  }
  function gucZamanliYaz(bitis) {
    const d = $("#guc-durum"), ip = $("#guc-iptal");
    if (bitis && bitis > Date.now() / 1000) {
      const dk = Math.max(1, Math.ceil((bitis - Date.now() / 1000) / 60));
      d.textContent = T("guc_kalan", { dk }); d.hidden = false; ip.hidden = false;
    } else {
      d.hidden = true; ip.hidden = true;
    }
  }
  async function komutlariYukle() {
    if (!kontrolVar()) return;
    const kap = $("#komut-izgara");
    try {
      const r = await fetch("/api/komutlar", { credentials: "same-origin", cache: "no-store" });
      if (!r.ok) return;
      const liste = (await r.json()).komutlar || [];
      kap.textContent = "";
      if (!liste.length) { const p = document.createElement("p"); p.className = "bos"; p.textContent = T("komut_yok"); kap.appendChild(p); return; }
      for (const k of liste) {
        const b = document.createElement("button");
        b.type = "button"; b.className = "tus"; b.textContent = k.ad;
        b.addEventListener("click", async () => {
          gonder({ t: "canli" });
          try {
            const rr = await fetch("/api/komut-calistir", {
              method: "POST", credentials: "same-origin", cache: "no-store",
              headers: { "Content-Type": "application/json" }, body: JSON.stringify({ id: k.id }),
            });
            balon(T(rr.ok ? "komut_tamam" : "komut_hata", { ad: k.ad }));
          } catch { balon(T("komut_hata", { ad: k.ad })); }
        });
        kap.appendChild(b);
      }
    } catch {}
  }
  function sistemAc() {
    sistemYenile();
    komutlariYukle();
    sistemDurdur();
    sisT = setInterval(sistemYenile, 2000);
  }
  function sistemKur() {
    const alan = $("#pano-metin");
    $("#pano-al").addEventListener("click", async () => {
      try {
        const r = await fetch("/api/pano", { credentials: "same-origin", cache: "no-store" });
        if (!r.ok) throw new Error();
        const v = await r.json();
        alan.value = v.metin || "";
        if (!alan.value) { balon(T("pano_bos")); return; }
        try { await navigator.clipboard.writeText(alan.value); } catch {}
        balon(T("pano_alindi"));
      } catch { balon(T("pano_hata")); }
    });
    const panoGonder = async (yapistir) => {
      gonder({ t: "canli" });
      try {
        const r = await fetch("/api/pano", {
          method: "POST", credentials: "same-origin", cache: "no-store",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ metin: alan.value, yapistir }),
        });
        balon(T(r.ok ? (yapistir ? "pano_yapistirildi" : "pano_gonderildi") : "pano_hata"));
      } catch { balon(T("pano_hata")); }
    };
    $("#pano-gonder").addEventListener("click", () => panoGonder(false));
    $("#pano-yapistir").addEventListener("click", () => panoGonder(true));

    $$("[data-guc]").forEach((b) => {
      b.addEventListener("click", async () => {
        const eylem = b.dataset.guc, dk = parseInt(b.dataset.dk || "0", 10);
        if (eylem === "kilitle" && !confirm(T("guc_onay_kilitle"))) return;
        if (eylem === "uyku" && !confirm(T("guc_onay_uyku"))) return;
        if (eylem === "yeniden_baslat" && !confirm(T("guc_onay_yeniden"))) return;
        if (eylem === "zamanli_kapat" && !confirm(T("guc_onay_zamanli", { dk }))) return;
        try {
          const r = await fetch("/api/guc", {
            method: "POST", credentials: "same-origin", cache: "no-store",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ eylem, dk }),
          });
          const v = await r.json().catch(() => ({}));
          if (!r.ok || !v.ok) { balon(T("pano_hata")); return; }
          if (eylem === "zamanli_kapat") { gucZamanliYaz(v.kapatma_bitis); balon(T("guc_tamam_zamanli", { dk })); }
          else if (eylem === "zamanli_iptal") { gucZamanliYaz(null); balon(T("guc_tamam_iptal")); }
          else if (eylem === "ekran_kapat") balon(T("guc_tamam_ekran"));
          else if (eylem === "kilitle") balon(T("guc_tamam_kilitle"));
          else if (eylem === "uyku") balon(T("guc_tamam_uyku"));
          else if (eylem === "yeniden_baslat") balon(T("guc_tamam_yeniden"));
        } catch {}
      });
    });
  }

  // ------------------------------------------------------------ başlangıç
  async function uzakGoster() {
    VID.destek = await videoDestegi();
    if (!VID.destek && ayar.yayin === "video") ayar.yayin = "jpeg";
    uzakta = true;
    $("#eslestir").hidden = true;
    $("#uzak").hidden = false;
    // Odaklanan bir öğe kapsayıcıyı kaydırmasın; görünüm her zaman 0,0'da kalır.
    $("#uzak").addEventListener("scroll", (e) => { e.target.scrollLeft = 0; e.target.scrollTop = 0; });
    boyutla();
    (window.visualViewport || window).addEventListener("resize", () => { boyutla(); ayarGonder(); });
    aracKur();
    requestAnimationFrame(ciz);
    baglan();
  }

  async function baslat() {
    metinleriYaz();
    const d = await durumAl();
    if (d && d.giris && location.hash) history.replaceState(null, "", location.pathname + location.search);
    if (d && d.giris) uzakGoster();
    else eslestirmeGoster(d);
  }
  let basladi = false;
  const ilk = () => { if (!basladi) { basladi = true; baslat(); } };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", ilk); else ilk();
})();
