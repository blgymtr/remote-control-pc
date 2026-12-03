"use strict";
(() => {
  const $ = (s) => document.querySelector(s);
  const rol = (r) => T(r === "tam" ? "y_rol_tam" : "y_rol_izle");
  const olay = (o) => { const k = "y_olay_" + o; const s = T(k); return s === k ? o : s; };
  const alan = (a) => { const k = "y_alan_" + a; const s = T(k); return s === k ? a : s; };

  // Panel oturumu: adresin # kısmında gelir, sekmenin belleğine alınır ve adresten silinir.
  // Çerez kullanılmaz; jeton yalnız bu sayfanın isteklerinde X-Yonetim başlığıyla gider.
  const gelen = new URLSearchParams(location.hash.slice(1)).get("o");
  if (gelen) { sessionStorage.setItem("rcp.yonetim", gelen); history.replaceState(null, "", location.pathname); }
  const jeton = sessionStorage.getItem("rcp.yonetim") || "";
  async function api(yol, govde) {
    const r = await fetch(yol, govde === undefined ? { cache: "no-store", headers: { "X-Yonetim": jeton } } : {
      method: "POST", cache: "no-store", headers: { "Content-Type": "application/json", "X-Yonetim": jeton }, body: JSON.stringify(govde),
    });
    if (r.status === 403) { document.body.textContent = T("y_oturum_gecersiz"); throw new Error("403"); }
    return r.json();
  }
  const tarih = (t) => new Date(t * 1000).toLocaleString(DIL === "tr" ? "tr-TR" : "en-GB", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
  function sure(sn) {
    const d = Math.floor(sn / 60);
    return d < 1 ? T("y_az_once") : d < 60 ? T("y_dk", { d }) : T("y_sa_dk", { s: Math.floor(d / 60), d: d % 60 });
  }
  function hucre(tr, metin, sinif) { const td = document.createElement("td"); td.textContent = metin; if (sinif) td.className = sinif; tr.appendChild(td); return td; }
  function dugme(tr, yazi, is) {
    const td = document.createElement("td"), b = document.createElement("button");
    b.type = "button"; b.className = "btn btn--secondary kucuk"; b.textContent = yazi; b.addEventListener("click", is);
    td.appendChild(b); tr.appendChild(td);
  }
  function bosSatir(tbody, n, metin) {
    const tr = document.createElement("tr"), td = document.createElement("td");
    td.colSpan = n; td.className = "bos"; td.textContent = metin; tr.appendChild(td); tbody.appendChild(tr);
  }

  let adresler = [], sonKod = null, komutlar = [];
  function qrYaz() {
    const kutu = $("#yeni-kod-qr");
    kutu.textContent = "";
    if (!sonKod) return;
    if (adresler.length) {
      // Kod adresin # kısmında: tarayıcı bunu sunucuya göndermez, telefon sayfası okuyup siler.
      kutu.appendChild(qrSvg(`https://${adresler[0]}/#k=${sonKod.replace(/-/g, "")}`));
      $("#yeni-kod-qr-not").textContent = T("y_qr_not");
    } else $("#yeni-kod-qr-not").textContent = T("y_qr_yok");
  }

  async function yenile() {
    const v = await api("/api/liste");
    const yeniAdres = v.tailscale.join(",") !== adresler.join(",");
    adresler = v.tailscale;
    if (yeniAdres) qrYaz();
    $("#ts-durum").textContent = T(!v.tailscale_kurulu ? "y_ts_kurulu_degil" : v.tailscale.length ? "y_ts_bagli" : "y_ts_oturumsuz");
    $("#ts-adres").textContent = v.tailscale.length ? v.tailscale.map((a) => "https://" + a).join(", ") : T("y_ts_adres_yok");
    $("#pc-kod").textContent = v.pc ? `${v.pc.kod} · ${v.pc.ad}` : "—";
    $("#eslestirme").checked = v.eslestirme_acik;
    $("#eslestirme-yazi").textContent = T(v.eslestirme_acik ? "y_acik" : "y_kapali");
    const simdi = Date.now() / 1000;

    const tb = $("#t-bag"); tb.innerHTML = "";
    if (!v.baglantilar.length) bosSatir(tb, 6, T("y_kimse_yok"));
    for (const b of v.baglantilar) {
      const tr = document.createElement("tr");
      hucre(tr, b.ad); hucre(tr, b.etiket); hucre(tr, rol(b.rol)); hucre(tr, sure(simdi - b.baslangic)); hucre(tr, b.kaynak, "mono");
      dugme(tr, T("y_erisimi_kaldir"), async () => { if (confirm(T("y_erisim_onay", { ad: b.ad }))) { await api("/api/cihaz-sil", { id: b.cihaz }); yenile(); } });
      tb.appendChild(tr);
    }
    const tc = $("#t-cihaz"); tc.innerHTML = "";
    if (!v.cihazlar.length) bosSatir(tc, 6, T("y_cihaz_yok"));
    for (const c of v.cihazlar) {
      const tr = document.createElement("tr");
      hucre(tr, c.ad); hucre(tr, c.etiket); hucre(tr, rol(c.rol)); hucre(tr, tarih(c.son)); hucre(tr, tarih(c.bitis));
      dugme(tr, T("y_kaldir"), async () => { if (confirm(T("y_kaldir_onay", { ad: c.ad }))) { await api("/api/cihaz-sil", { id: c.id }); yenile(); } });
      tc.appendChild(tr);
    }
    const tk = $("#t-kod"); tk.innerHTML = "";
    if (!v.kodlar.length) bosSatir(tk, 5, T("y_kod_yok"));
    for (const k of v.kodlar) {
      const tr = document.createElement("tr");
      hucre(tr, k.etiket); hucre(tr, rol(k.rol)); hucre(tr, tarih(k.bitis)); hucre(tr, k.tek ? T("y_tek_kullanimlik") : T("y_kez", { n: k.kullanim }));
      dugme(tr, T("y_sil"), async () => { await api("/api/kod-sil", { id: k.id }); yenile(); });
      tk.appendChild(tr);
    }
    komutlar = v.hizli_komutlar || [];
    const tkm = $("#t-komut"); tkm.innerHTML = "";
    if (!komutlar.length) bosSatir(tkm, 4, T("y_komut_yok"));
    for (const k of komutlar) {
      const tr = document.createElement("tr");
      hucre(tr, k.ad); hucre(tr, T("y_komut_tur_" + k.tur)); hucre(tr, k.deger, "mono");
      dugme(tr, T("y_sil"), async () => {
        await api("/api/komutlar", { komutlar: komutlar.filter((x) => x.id !== k.id) });
        yenile();
      });
      tkm.appendChild(tr);
    }
    const kay = await api("/api/kayit");
    const tl = $("#t-kayit"); tl.innerHTML = "";
    for (const s of kay) {
      const tr = document.createElement("tr");
      const { zaman, olay: o, ...ek } = s;
      hucre(tr, zaman, "mono"); hucre(tr, olay(o));
      hucre(tr, Object.entries(ek).filter(([a]) => !["cid", "kid"].includes(a))
        .map(([a, b]) => `${alan(a)}: ${a === "rol" ? rol(b) : b}`).join(" · "));
      tl.appendChild(tr);
    }
  }

  function kur() {
    metinleriYaz();
    document.title = T("y_baslik_sekme");
    const dil = $("#y-dil");
    dil.value = DIL;
    dil.addEventListener("change", () => dilSec(dil.value));
    window.addEventListener("dil", () => { document.title = T("y_baslik_sekme"); dil.value = DIL; qrYaz(); yenile(); });

    $("#kod-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const v = await api("/api/kod", {
        etiket: $("#k-etiket").value, rol: $("#k-rol").value, kod_omru: $("#k-kod-omru").value,
        oturum_omru: $("#k-oturum").value, tek: $("#k-tek").checked,
      });
      if (v.kod) { sonKod = v.kod; $("#yeni-kod-metin").textContent = v.kod; $("#yeni-kod").hidden = false; $("#k-etiket").value = ""; qrYaz(); }
      yenile();
    });
    $("#kopyala").addEventListener("click", async () => {
      try { await navigator.clipboard.writeText($("#yeni-kod-metin").textContent); $("#kopyala").textContent = T("y_kopyalandi"); } catch {}
      setTimeout(() => { $("#kopyala").textContent = T("y_kopyala"); }, 1500);
    });
    $("#eslestirme").addEventListener("change", async (e) => { await api("/api/eslestirme", { acik: e.target.checked }); yenile(); });
    $("#kes").addEventListener("click", async () => { await api("/api/kes", {}); yenile(); });
    $("#kilitle").addEventListener("click", async () => {
      if (!confirm(T("y_kilitle_onay"))) return;
      await api("/api/kilitle", {}); sonKod = null; qrYaz(); $("#yeni-kod").hidden = true; yenile();
    });
    $("#komut-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const ad = $("#km-ad").value.trim(), tur = $("#km-tur").value, deger = $("#km-deger").value.trim();
      if (!ad || !deger) return;
      await api("/api/komutlar", { komutlar: [...komutlar, { ad, tur, deger }] });
      $("#km-ad").value = ""; $("#km-deger").value = "";
      yenile();
    });
    yenile();
    setInterval(yenile, 4000);
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", kur); else kur();
})();
