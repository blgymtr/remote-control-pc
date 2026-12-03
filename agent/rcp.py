"""remote-control-your-pc: bilgisayar ajanı.

Ağ modeli:
  * Uzak arayüz yalnızca 127.0.0.1:47800 dinler. Hiçbir ağ kartına açılmaz.
  * Telefondan erişim yalnızca `tailscale serve` üzerinden gelir: WireGuard ile uçtan uca
    şifreli, geçerli HTTPS sertifikalı, yalnızca sizin Tailscale ağınızdan erişilebilir.
  * Yönetim paneli ayrı bir porttadır (127.0.0.1:47801), Tailscale'e hiç verilmez ve
    yalnızca bu bilgisayardan, açılışta üretilen anahtarla açılır.
"""
from __future__ import annotations

import argparse
import asyncio
import ctypes
import json
import os
import secrets
import socket
import shutil
import subprocess
import sys
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import quote, unquote

try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass


def _verimlilik_modunu_kapat() -> None:
    """Windows 11, penceresi görünmeyen arka plan süreçlerini 'verimlilik moduna' (EcoQoS) alıp
    zamanlayıcılarını seyreltebilir; yayın döngüsü saniyede birkaç kareye düşer, ping yarım saniyeye çıkar.
    Bu süreç için hız kısıtlamasını ve zamanlayıcı seyreltmeyi kapatır."""
    from ctypes import wintypes

    class Kisit(ctypes.Structure):
        _fields_ = [("Version", wintypes.ULONG), ("ControlMask", wintypes.ULONG), ("StateMask", wintypes.ULONG)]

    try:
        k32 = ctypes.windll.kernel32
        k32.GetCurrentProcess.restype = wintypes.HANDLE
        k32.SetProcessInformation.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
        # PROCESS_POWER_THROTTLING_EXECUTION_SPEED | IGNORE_TIMER_RESOLUTION; StateMask 0 = kısıtlama yok
        k = Kisit(1, 0x1 | 0x4, 0)
        k32.SetProcessInformation(k32.GetCurrentProcess(), 4, ctypes.byref(k), ctypes.sizeof(k))  # ProcessPowerThrottling
        ctypes.windll.winmm.timeBeginPeriod(1)
    except Exception:
        pass


_verimlilik_modunu_kapat()

from aiohttp import WSMsgType, web

sys.path.insert(0, str(Path(__file__).resolve().parent))
import dosya as aktarim  # noqa: E402  (rcp.dosya() yardımcıyla ad çakışmasın)
import ekran  # noqa: E402
import parlaklik  # noqa: E402
import ses  # noqa: E402
import sistem  # noqa: E402
import video  # noqa: E402
import girdi  # noqa: E402
from bant import Bant  # noqa: E402
from guvenlik import AYAR_KLASORU, Depo, HizSiniri, denetim, son_kayitlar  # noqa: E402

UZAK_PORT = 47800
YONETIM_PORT = 47801
# Exe (PyInstaller) içinde web dosyaları paketin açıldığı geçici klasördedir.
WEB = (Path(getattr(sys, "_MEIPASS", "")) / "web") if getattr(sys, "frozen", False) else Path(__file__).resolve().parent.parent / "web"
YONETIM_ANAHTAR_DOSYASI = AYAR_KLASORU / "yonetim.anahtar"
CEREZ_GUVENLI = "__Host-rcp"
CEREZ_YEREL = "rcp"

KALITE = {
    "oto": {"g": 1280, "y": 1280, "q": 60, "fps": 30, "oto": True},
    "dusuk": {"g": 960, "y": 960, "q": 45, "fps": 12, "oto": False},
    "orta": {"g": 1280, "y": 1280, "q": 60, "fps": 20, "oto": False},
    "yuksek": {"g": 1920, "y": 1920, "q": 75, "fps": 30, "oto": False},
}

OTO_OLCEKLER = (1.0, 0.8, 0.62, 0.5)
CIHAZ_BASI_BAGLANTI = 2   # aynı cihazdan aynı anda en çok iki bağlantı (yenileme sırasında eskisi kapanana dek)
TOPLAM_BAGLANTI = 6       # her bağlantı bir yakalama + kodlayıcı açar: PC'yi yormasın

depo = Depo()
hiz = HizSiniri()
baglantilar: dict[str, dict] = {}
tailscale_adlari: set[str] = set()
bant: Bant | None = None


# ---------------------------------------------------------------- yardımcılar

def tailscale_yolu() -> str | None:
    yol = shutil.which("tailscale")
    if yol:
        return yol
    for aday in (r"C:\Program Files\Tailscale\tailscale.exe", r"C:\Program Files (x86)\Tailscale\tailscale.exe"):
        if os.path.exists(aday):
            return aday
    return None


def tailscale_adini_oku() -> None:
    yol = tailscale_yolu()
    if not yol:
        return
    try:
        cikti = subprocess.run([yol, "status", "--json"], capture_output=True, timeout=8, creationflags=0x08000000).stdout
        v = json.loads(cikti)
        ad = (v.get("Self") or {}).get("DNSName", "").rstrip(".").lower()
        # Makine adı değişince eski ad izinli listede kalmasın: liste her okumada yenilenir.
        tailscale_adlari.clear()
        if ad and v.get("BackendState") == "Running":
            tailscale_adlari.add(ad)
    except Exception:
        pass


async def tailscale_takip() -> None:
    while True:
        await asyncio.to_thread(tailscale_adini_oku)
        await asyncio.sleep(60)


def izinli_hostlar(port: int) -> set[str]:
    h = {f"127.0.0.1:{port}", f"localhost:{port}"}
    if port == UZAK_PORT:
        for ad in tailscale_adlari | set(depo.v.get("ek_adlar", [])):
            h |= {ad, f"{ad}:443"}
    return h


def izinli_kokenler(port: int) -> set[str]:
    k = {f"http://127.0.0.1:{port}", f"http://localhost:{port}"}
    if port == UZAK_PORT:
        for ad in tailscale_adlari | set(depo.v.get("ek_adlar", [])):
            k.add(f"https://{ad}")
    return k


def kaynak(istek: web.Request) -> str:
    return (istek.headers.get("Tailscale-User-Login") or istek.headers.get("X-Forwarded-For", "").split(",")[0].strip() or "yerel")[:80]


def uyanik_tut(ekran_da: bool) -> None:
    # ES_CONTINUOUS | ES_SYSTEM_REQUIRED (| ES_DISPLAY_REQUIRED)
    bayrak = 0x80000000 | 0x00000001 | (0x00000002 if ekran_da else 0)
    try:
        ctypes.windll.kernel32.SetThreadExecutionState(bayrak)
    except Exception:
        pass


def bant_guncelle() -> None:
    if bant:
        bant.guncelle([f"{b['ad']} ({b['etiket']})" + (" · " + bant.metin("ses") if b.get("ses") else "") for b in baglantilar.values()])
    uyanik_tut(bool(baglantilar))


async def herkesi_kes(neden: str, cihaz_id: str | None = None) -> None:
    for b in list(baglantilar.values()):
        if cihaz_id is None or b["cihaz"] == cihaz_id:
            try:
                await b["ws"].send_str(json.dumps({"t": "kes", "neden": neden}))
                await b["ws"].close()
            except Exception:
                pass


GUVENLIK_BASLIKLARI = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=(), usb=(), clipboard-read=()",
    "Cache-Control": "no-store",
}


def csp(host: str) -> str:
    return ("default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; "
            "img-src 'self' blob: data:; manifest-src 'self'; "
            f"connect-src 'self' wss://{host} ws://{host}; "
            "base-uri 'none'; form-action 'none'; frame-ancestors 'none'")


def koruma(port: int):
    @web.middleware
    async def ara(request: web.Request, handler):
        istek, isleyici = request, handler
        if istek.remote not in ("127.0.0.1", "::1"):
            return web.Response(status=403)
        if istek.headers.get("Tailscale-Funnel-Request"):
            denetim("funnel_reddedildi")
            return web.Response(status=403, text="Funnel kapalı olmalı. / Funnel must be off.")
        host = istek.headers.get("Host", "").lower()
        if host not in izinli_hostlar(port):
            denetim("host_reddedildi", host=host[:100], port=port)
            return web.Response(status=421)
        hesaplar = depo.v.get("izinli_tailscale_hesaplari") or []
        giris = istek.headers.get("Tailscale-User-Login")
        yerel_host = host.startswith(("127.0.0.1", "localhost"))
        if port == UZAK_PORT and hesaplar and (giris not in hesaplar) and (giris or not yerel_host):
            denetim("hesap_reddedildi", hesap=(giris or "-")[:80])
            return web.Response(status=403)
        if istek.method not in ("GET", "HEAD") or istek.path.endswith("/ws"):
            koken = istek.headers.get("Origin")
            if koken not in izinli_kokenler(port) and not (koken and koken.startswith("https://") and koken[8:] in izinli_hostlar(port)):
                denetim("koken_reddedildi", koken=(koken or "-")[:100], port=port)
                return web.Response(status=403)
        try:
            yanit = await isleyici(istek)
        except web.HTTPException as e:
            yanit = e
        if getattr(yanit, "prepared", False):  # WebSocket: başlıklar zaten gitti
            return yanit
        for k, v in GUVENLIK_BASLIKLARI.items():
            yanit.headers.setdefault(k, v)
        yanit.headers["Content-Security-Policy"] = csp(host)
        if not host.startswith(("127.0.0.1", "localhost")):
            yanit.headers["Strict-Transport-Security"] = "max-age=31536000"
        return yanit
    return ara


def dosya(ad: str, tip: str | None = None) -> web.FileResponse:
    yanit = web.FileResponse(WEB / ad)
    if tip:
        yanit.content_type = tip
    return yanit


async def json_oku(istek: web.Request, sinir: int = 2048) -> dict:
    if (istek.content_length or 0) > sinir:
        raise web.HTTPRequestEntityTooLarge(max_size=sinir, actual_size=istek.content_length or 0)
    govde = await istek.content.read(sinir + 1)
    if len(govde) > sinir:
        raise web.HTTPRequestEntityTooLarge(max_size=sinir, actual_size=len(govde))
    try:
        v = json.loads(govde or b"{}")
    except ValueError:
        raise web.HTTPBadRequest()
    if not isinstance(v, dict):
        raise web.HTTPBadRequest()
    return v


# ---------------------------------------------------------------- uzak arayüz

def oturum(istek: web.Request) -> dict | None:
    return depo.cihaz_dogrula(istek.cookies.get(CEREZ_GUVENLI) or istek.cookies.get(CEREZ_YEREL))


async def u_ana(istek):
    return dosya("index.html", "text/html")


async def u_manifest(istek):
    return dosya("manifest.webmanifest", "application/manifest+json")


async def u_durum(istek):
    c = oturum(istek)
    if not c:
        return web.json_response({"giris": False, "eslestirme": depo.v["eslestirme_acik"]})
    return web.json_response({"giris": True, "ad": c["ad"], "rol": c["rol"], "bitis": c["bitis"], "pc": pc_bilgi()})


def pc_bilgi() -> dict:
    return {"ad": socket.gethostname()[:40], "kod": depo.v["pc_kod"]}


async def _kod_denemesi(istek):
    """QR onayı uçları için ortak giriş: hız sınırı ve kod alanı. (kaynak, kod) ya da hata yanıtı döner."""
    src = kaynak(istek)
    bekle = hiz.bekleme(src)
    if bekle:
        return None, web.json_response({"hata": "bekle", "sn": bekle}, status=429)
    v = await json_oku(istek)
    return (src, str(v.get("kod", ""))[:40]), None


async def u_kod_kontrol(istek):
    """QR ile gelen telefona, kodu kullanmadan, hangi bilgisayara bağlanacağını söyler. PC adı ve kimlik kodu
    yalnız geçerli kodu bilene verilir: sahte bir ajan bunları önceden öğrenip taklit edemez."""
    g, hata = await _kod_denemesi(istek)
    if hata:
        return hata
    src, kod = g
    if not depo.v["eslestirme_acik"]:
        return web.json_response({"hata": "kapali"}, status=403)
    if not depo.kod_gecerli(kod):
        hiz.hata(src)
        denetim("yanlis_kod", kaynak=src)
        await asyncio.sleep(0.6 + secrets.randbelow(400) / 1000)
        return web.json_response({"hata": "gecersiz"}, status=401)
    return web.json_response({"ok": True, "pc": pc_bilgi()})


async def u_kod_reddet(istek):
    g, hata = await _kod_denemesi(istek)
    if hata:
        return hata
    src, kod = g
    if not depo.kod_reddet(kod):
        hiz.hata(src)
        return web.json_response({"hata": "gecersiz"}, status=401)
    return web.json_response({"ok": True})


async def u_eslestir(istek):
    src = kaynak(istek)
    bekle = hiz.bekleme(src)
    if bekle:
        return web.json_response({"hata": "bekle", "sn": bekle}, status=429)
    if not depo.v["eslestirme_acik"]:
        return web.json_response({"hata": "kapali"}, status=403)
    v = await json_oku(istek)
    kod, ad = str(v.get("kod", ""))[:40], str(v.get("cihaz", ""))[:40]
    sonuc = depo.kodu_kullan(kod, ad, src)
    if not sonuc:
        hiz.hata(src)
        denetim("yanlis_kod", kaynak=src)
        await asyncio.sleep(0.6 + secrets.randbelow(400) / 1000)
        return web.json_response({"hata": "gecersiz"}, status=401)
    hiz.basari(src)
    jeton, cihaz = sonuc
    yanit = web.json_response({"ok": True, "ad": cihaz["ad"], "rol": cihaz["rol"]})
    guvenli = (istek.headers.get("Origin") or "").startswith("https://")
    yanit.set_cookie(CEREZ_GUVENLI if guvenli else CEREZ_YEREL, jeton, max_age=cihaz["bitis"] - int(time.time()),
                     path="/", httponly=True, secure=guvenli, samesite="Strict")
    return yanit


async def u_cikis(istek):
    c = oturum(istek)
    if c:
        depo.cihaz_sil(c["id"])
        await herkesi_kes("cikis", c["id"])
    yanit = web.json_response({"ok": True})
    for ad in (CEREZ_GUVENLI, CEREZ_YEREL):
        yanit.del_cookie(ad, path="/")
    return yanit


def _sayi(v, alt, ust, varsayilan=0):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return varsayilan
    if f != f:
        return varsayilan
    return min(max(f, alt), ust)


async def u_ws(istek):
    c = oturum(istek)
    if not c:
        return web.Response(status=401)
    if (sum(b["cihaz"] == c["id"] for b in baglantilar.values()) >= CIHAZ_BASI_BAGLANTI
            or len(baglantilar) >= TOPLAM_BAGLANTI):
        denetim("baglanti_siniri", cihaz=c["ad"], etiket=c["etiket"])
        return web.Response(status=429)
    ws = web.WebSocketResponse(heartbeat=10, max_msg_size=8192, compress=False)
    await ws.prepare(istek)

    bid = secrets.token_hex(4)
    baslangic = int(time.time())
    baglantilar[bid] = {"ws": ws, "cihaz": c["id"], "ad": c["ad"], "etiket": c["etiket"], "rol": c["rol"], "baslangic": int(time.time()), "kaynak": kaynak(istek)}
    bant_guncelle()
    denetim("baglandi", cihaz=c["ad"], etiket=c["etiket"], rol=c["rol"], kaynak=kaynak(istek))

    yonet = c["rol"] == "tam"
    havuz = ThreadPoolExecutor(max_workers=1, thread_name_prefix="ekran")
    havuz_ses = ThreadPoolExecutor(max_workers=1, thread_name_prefix="ses")
    loop = asyncio.get_running_loop()
    yayin = ekran.Yayin()
    durum = {"kalite": "oto", "fps": 20, "hedef_q": 60, "ucusta": deque(), "gecikme": 0.15, "son_girdi": time.monotonic(),
             "son_kare": time.monotonic(), "bayt": 0, "kare": 0, "gecikme_top": 0.0, "ack": 0,
             "taban": (1280, 1280), "adim": 0, "adim_t": 0.0,
             "yakala": 0, "yakala_top": 0.0, "en_az": 0.1}
    kova = {"jeton": 400.0, "zaman": time.monotonic()}
    uyan = asyncio.Event()
    ses_kuyruk: asyncio.Queue = asyncio.Queue()
    sesler: list = []  # açık SesYayin (en çok bir)

    def ses_geldi(veri: bytes) -> None:  # ses iş parçacığından
        loop.call_soon_threadsafe(ses_kuyruk.put_nowait, veri)

    async def ses_dongusu():
        while not ws.closed:
            veri = await ses_kuyruk.get()
            # Bağlantı yetişemezse ses birikmesin: 300 ms'den eskisi atılır (gecikme büyümez).
            while ses_kuyruk.qsize() > 15:
                veri = ses_kuyruk.get_nowait()
            if sesler and not ws.closed:
                await ws.send_bytes(veri)
                durum["bayt"] += len(veri)

    def ses_kapat() -> None:
        while sesler:
            havuz_ses.submit(sesler.pop().durdur)
        if baglantilar.get(bid, {}).get("ses"):
            baglantilar[bid]["ses"] = False
            bant_guncelle()

    def kalite_uygula(ad: str, en_g: int, en_y: int) -> None:
        k = KALITE.get(ad, KALITE["oto"])
        durum["kalite"] = ad if ad in KALITE else "oto"
        durum["fps"] = k["fps"]
        durum["hedef_q"] = k["q"]
        durum["taban"] = (min(k["g"], en_g), min(k["y"], en_y))
        durum["adim"] = 0
        yayin.fps = k["fps"]
        yayin.ayarla(yayin.ekran, *durum["taban"], k["q"])

    def olcek_uygula(adim: int, simdi: float) -> None:
        # Otomatik kalitede yavaş bağlantıda (mobil veri) çözünürlük de düşer; kare küçülür, gecikme azalır.
        durum["adim"], durum["adim_t"] = adim, simdi
        g, y = durum["taban"]
        f = OTO_OLCEKLER[adim]
        yayin.ayarla(yayin.ekran, int(g * f), int(y * f), yayin.kalite)

    ekranlar = await loop.run_in_executor(havuz, ekran.ekranlar)
    await ws.send_str(json.dumps({"t": "bilgi", "ekranlar": ekranlar, "rol": c["rol"], "ad": c["ad"]}))

    async def yayin_dongusu():
        while not ws.closed:
            t0 = time.monotonic()
            if len(durum["ucusta"]) < 2:
                ty = time.monotonic()
                veri = await loop.run_in_executor(havuz, yayin.kare)
                durum["yakala_top"] += time.monotonic() - ty
                durum["yakala"] += 1
                if veri:
                    await ws.send_bytes(veri)
                    durum["ucusta"].append((time.monotonic(), len(veri)))
                    durum["bayt"] += len(veri)
                    durum["kare"] += 1
                    durum["son_kare"] = time.monotonic()
                elif yayin.hata:
                    await ws.send_str(json.dumps({"t": "uyari", "k": yayin.hata}))
                    await asyncio.sleep(1.5)
            sakin = time.monotonic() - max(durum["son_kare"], durum["son_girdi"]) > 2
            aralik = 0.2 if sakin else 1 / durum["fps"]
            # Girdi gelince beklemeyi kes: sakin ekranda ilk dokunuşun sonucu 200 ms beklemeden yakalanır.
            kalan = aralik - (time.monotonic() - t0)
            if kalan > 0:
                try:
                    await asyncio.wait_for(uyan.wait(), kalan)
                except asyncio.TimeoutError:
                    pass
            uyan.clear()
            await asyncio.sleep(max(0.004, 1 / 40 - (time.monotonic() - t0)))

    async def denetle():
        bosta = max(1, int(depo.v.get("bosta_kes_dk", 30))) * 60
        while not ws.closed:
            await asyncio.sleep(15)
            if not depo.cihaz_dogrula_id(c["id"]):
                await ws.send_str(json.dumps({"t": "kes", "neden": "iptal"}))
                await ws.close()
                return
            if time.monotonic() - durum["son_girdi"] > bosta:
                await ws.send_str(json.dumps({"t": "kes", "neden": "bosta"}))
                await ws.close()
                return

    gorevler = [asyncio.create_task(yayin_dongusu()), asyncio.create_task(denetle()), asyncio.create_task(ses_dongusu())]
    try:
        async for mesaj in ws:
            if mesaj.type != WSMsgType.TEXT:
                break
            simdi = time.monotonic()
            kova["jeton"] = min(400.0, kova["jeton"] + (simdi - kova["zaman"]) * 400)
            kova["zaman"] = simdi
            if kova["jeton"] < 1:
                continue
            kova["jeton"] -= 1
            try:
                m = json.loads(mesaj.data)
                t = m.get("t") if isinstance(m, dict) else None
            except ValueError:
                continue
            if t == "ack":
                if durum["ucusta"]:
                    gonderim, boy = durum["ucusta"].popleft()
                    gecen = simdi - gonderim
                    durum["gecikme"] = durum["gecikme"] * 0.8 + gecen * 0.2
                    durum["gecikme_top"] += gecen
                    durum["ack"] += 1
                    # Bağlantının kendi gidiş-dönüşü (mobil veride 150-300 ms) yavaşlık sayılmaz; yalnızca
                    # gidiş-dönüşün üstündeki fazla (kare boyutundan gelen aktarım süresi) ölçülür. Gidiş-dönüş
                    # küçük karelerden (imleç, küçük değişiklik) öğrenilir; büyük karelerin süresi aktarımı da içerir.
                    if boy < 8000:
                        durum["en_az"] = min(durum["en_az"] + 0.01, gecen)
                    fazla = durum["gecikme"] - durum["en_az"]
                    if KALITE.get(durum["kalite"], {}).get("oto"):
                        q = yayin.kalite
                        if fazla > 0.25:
                            if q > 36:
                                yayin.kalite = max(36, q - 6)
                            elif durum["adim"] < len(OTO_OLCEKLER) - 1 and simdi - durum["adim_t"] > 2:
                                olcek_uygula(durum["adim"] + 1, simdi)
                        elif fazla < 0.08:
                            if durum["adim"] > 0 and q >= durum["hedef_q"] and simdi - durum["adim_t"] > 4:
                                olcek_uygula(durum["adim"] - 1, simdi)
                            elif q < durum["hedef_q"]:
                                yayin.kalite = min(durum["hedef_q"], q + 2)
                continue
            if t == "ping":
                await ws.send_str(json.dumps({"t": "pong", "ts": m.get("ts"), "q": yayin.kalite}))
                continue
            if t == "ayar":
                # Telefon H.264 çözebiliyorsa ve bu PC'de kodlayıcı varsa video yayını; yoksa JPEG parçaları.
                istek_video = bool(m.get("video"))
                if istek_video != isinstance(yayin, video.VideoYayin):
                    if not istek_video or await loop.run_in_executor(havuz, video.var):
                        eski = yayin
                        yayin = video.VideoYayin() if istek_video else ekran.Yayin()
                        yayin.ekran = eski.ekran
                        yayin.kalite = eski.kalite
                        havuz.submit(getattr(eski, "kapat", lambda: None))
                        denetim("yayin_turu", cihaz=c["ad"], tur="h264" if istek_video else "jpeg")
                no = int(_sayi(m.get("ekran"), 1, 16, 1))
                if no != yayin.ekran:
                    yayin.ekran = no
                kalite_uygula(str(m.get("kalite", "oto")), int(_sayi(m.get("g"), 320, 3840, 1280)), int(_sayi(m.get("y"), 320, 3840, 1280)))
                continue
            if t == "yenile":
                yayin.zorla = True
                continue
            if t == "ses":
                # PC sesi her iki rolde de açılabilir (görüntü gibi izlemenin parçası); bilgisayar başındaki kişi
                # bantta "ses" yazısını görür.
                ses_kapat()
                if m.get("acik"):
                    sy = ses.SesYayin(ses_geldi, ses.PCM if m.get("bicim") == "pcm" else ses.OPUS)
                    if await loop.run_in_executor(havuz_ses, sy.baslat):
                        sesler.append(sy)
                        baglantilar[bid]["ses"] = True
                        bant_guncelle()
                        denetim("ses_acildi", cihaz=c["ad"], etiket=c["etiket"])
                        await ws.send_str(json.dumps({"t": "ses", "acik": True}))
                    else:
                        await ws.send_str(json.dumps({"t": "ses", "acik": False, "k": sy.hata or "ses_yok"}))
                else:
                    await ws.send_str(json.dumps({"t": "ses", "acik": False}))
                continue
            if t == "canli":
                durum["son_girdi"] = simdi
                uyan.set()
                continue
            if not yonet:
                continue
            durum["son_girdi"] = simdi
            uyan.set()
            if t == "kay":
                girdi.kaydir(_sayi(m.get("dx"), -4000, 4000), _sayi(m.get("dy"), -4000, 4000))
            elif t == "git":
                sol, ust, G, Y = yayin.alan
                o = yayin.olcek or 1
                girdi.git(sol + _sayi(m.get("x"), 0, 65535) / o, ust + _sayi(m.get("y"), 0, 65535) / o)
            elif t == "dugme":
                girdi.dugme(str(m.get("d")), str(m.get("e")))
            elif t == "teker":
                girdi.tekerlek(int(_sayi(m.get("dy"), -2400, 2400)), int(_sayi(m.get("dx"), -2400, 2400)))
            elif t == "tus":
                ekler = m.get("ek") if isinstance(m.get("ek"), list) else []
                girdi.tus(str(m.get("k"))[:16], [str(e)[:8] for e in ekler[:4]])
            elif t == "degistirici":
                girdi.degistirici(str(m.get("k"))[:8], bool(m.get("bas")))
            elif t == "yazi":
                girdi.yazi(str(m.get("s", ""))[:500])
            elif t == "parlaklik" and not durum.get("parlak"):
                # DDC/CI yavaş olabilir (yarım saniyeye kadar): ses iş parçacığında, girdiyi bekletmeden.
                # Aynı anda tek istek: art arda basışlar kuyruk biriktirmez.
                durum["parlak"] = True

                async def parlak(adim: int) -> None:
                    try:
                        v = await loop.run_in_executor(havuz_ses, parlaklik.degistir, adim)
                        if not ws.closed:
                            await ws.send_str(json.dumps({"t": "parlaklik", "v": v}))
                    finally:
                        durum["parlak"] = False
                asyncio.create_task(parlak(int(_sayi(m.get("d"), -50, 50, 0))))
    finally:
        for g in gorevler:
            g.cancel()
        ses_kapat()
        havuz_ses.shutdown(wait=False)
        if yonet:
            girdi.hepsini_birak()
        havuz.submit(getattr(yayin, "kapat", lambda: None))
        havuz.submit(ekran.kapat)
        havuz.shutdown(wait=False)
        baglantilar.pop(bid, None)
        bant_guncelle()
        sure = max(1, int(time.time()) - baslangic)
        denetim("ayrildi", cihaz=c["ad"], etiket=c["etiket"], sure_sn=sure, mb=round(durum["bayt"] / 1e6, 1),
                kare_sn=round(durum["kare"] / sure, 1), gecikme_ms=round(1000 * durum["gecikme_top"] / max(1, durum["ack"])),
                yakala_ms=round(1000 * durum["yakala_top"] / max(1, durum["yakala"])))
    return ws


# ---------------------------------------------------------------- dosya aktarımı (yalnız tam rol)

def tam_oturum(istek: web.Request) -> dict:
    c = oturum(istek)
    if not c:
        raise web.HTTPUnauthorized()
    if c["rol"] != "tam":
        denetim("dosya_reddedildi", cihaz=c["ad"], etiket=c["etiket"])
        raise web.HTTPForbidden()
    return c


async def u_dosya_kokler(istek):
    tam_oturum(istek)
    return web.json_response({"kokler": await asyncio.to_thread(aktarim.kokler)})


async def u_dosya_liste(istek):
    tam_oturum(istek)
    p = aktarim.guvenli_yol(istek.query.get("yol", ""))
    if p is None:
        return web.json_response({"hata": "yol"}, status=400)
    try:
        return web.json_response(await asyncio.to_thread(aktarim.listele, p))
    except FileNotFoundError:
        return web.json_response({"hata": "yok"}, status=404)
    except NotADirectoryError:
        return web.json_response({"hata": "yol"}, status=400)
    except PermissionError:
        return web.json_response({"hata": "izin"}, status=403)
    except OSError:
        return web.json_response({"hata": "okunamadi"}, status=500)


async def u_dosya_indir(istek):
    c = tam_oturum(istek)
    p = aktarim.guvenli_yol(istek.query.get("yol", ""))
    if p is None or not p.is_file():
        return web.Response(status=404)
    try:
        boy = p.stat().st_size
        with open(p, "rb"):
            pass  # okunabiliyor mu (kilitli ya da izinsiz dosyada yarım indirme olmasın)
    except OSError:
        return web.Response(status=403)
    denetim("dosya_indirildi", cihaz=c["ad"], etiket=c["etiket"], dosya=p.name[:120], mb=round(boy / 1e6, 1))
    if bant:
        bant.bildir(bant.metin("gonderildi") + p.name)
    yanit = web.FileResponse(p, chunk_size=256 * 1024)
    yanit.content_type = "application/octet-stream"
    ad_ascii = "".join(ch if 32 <= ord(ch) < 127 and ch not in '"\\;' else "_" for ch in p.name)
    yanit.headers["Content-Disposition"] = f"attachment; filename=\"{ad_ascii}\"; filename*=UTF-8''{quote(p.name, safe='')}"
    return yanit


yukleme_suruyor: set[str] = set()


async def u_dosya_yukle(istek):
    c = tam_oturum(istek)
    boy = istek.content_length
    if boy is None:
        return web.json_response({"hata": "boy"}, status=411)
    if boy > aktarim.SINIR:
        return web.json_response({"hata": "buyuk"}, status=413)
    # Aynı cihazdan aynı anda tek yükleme: kötüye kullanımda disk ve bant genişliği sınırlı kalır.
    if c["id"] in yukleme_suruyor:
        return web.json_response({"hata": "mesgul"}, status=429)
    klasor = aktarim.bilinen_klasor("indirilenler")
    try:
        klasor.mkdir(parents=True, exist_ok=True)
        if shutil.disk_usage(klasor).free < boy + aktarim.BOS_PAY:
            return web.json_response({"hata": "yer"}, status=507)
    except OSError:
        return web.json_response({"hata": "yazilamadi"}, status=500)
    ad = aktarim.temiz_ad(unquote(istek.headers.get("X-Dosya-Adi", ""))[:255])
    yukleme_suruyor.add(c["id"])
    gecici = None  # yalnız bu isteğin kendi oluşturduğu .part silinir
    alinan = 0
    try:
        f = None
        for _ in range(50):  # .part adı "x" kipiyle ayrılır: iki yükleme aynı adı alamaz
            gecici = aktarim.bos_ad(klasor, ad)
            gecici = gecici.with_name(gecici.name + ".part")
            try:
                f = await asyncio.to_thread(open, gecici, "xb")
                break
            except FileExistsError:
                gecici = None
        if f is None:
            raise OSError("ad ayrılamadı")
        try:
            async for parca in istek.content.iter_chunked(1 << 20):
                alinan += len(parca)
                if alinan > boy:
                    raise ValueError("fazla")
                await asyncio.to_thread(f.write, parca)
        finally:
            await asyncio.to_thread(f.close)
        if alinan != boy:
            raise ValueError("eksik")
        # İşaret yeniden adlandırmadan önce konur: dosya hiçbir an işaretsiz görünmez (akış adla birlikte taşınır).
        await asyncio.to_thread(aktarim.internet_isareti, gecici)
        hedef = gecici.with_name(gecici.name[:-5])
        for _ in range(50):  # os.rename hedef varsa hata verir: başka dosyanın üstüne asla yazılmaz
            try:
                await asyncio.to_thread(os.rename, gecici, hedef)
                break
            except FileExistsError:
                hedef = aktarim.bos_ad(klasor, ad)
        else:
            raise OSError("ad bulunamadı")
    except BaseException as e:
        if gecici is not None:
            try:
                gecici.unlink()
            except OSError:
                pass
        if not isinstance(e, (OSError, ValueError)):
            raise
        return web.json_response({"hata": "yarim"}, status=400)
    finally:
        yukleme_suruyor.discard(c["id"])
    denetim("dosya_alindi", cihaz=c["ad"], etiket=c["etiket"], dosya=hedef.name[:120], mb=round(boy / 1e6, 1))
    if bant:
        bant.bildir(bant.metin("alindi") + hedef.name)
    return web.json_response({"ok": True, "ad": hedef.name})


# ---------------------------------------------------------------- sistem, güç, pano ve hızlı komutlar

async def u_sistem(istek):
    if not oturum(istek):
        return web.Response(status=401)
    return web.json_response(await asyncio.to_thread(sistem.durum))


async def u_guc(istek):
    c = tam_oturum(istek)
    v = await json_oku(istek)
    eylem = str(v.get("eylem", ""))[:24]
    dk = int(_sayi(v.get("dk"), 0, 720, 0))
    sonuc = await asyncio.to_thread(sistem.guc, eylem, dk)
    if sonuc.get("ok"):
        denetim("guc", cihaz=c["ad"], etiket=c["etiket"], eylem=eylem, **({"dk": dk} if dk else {}))
    return web.json_response(sonuc, status=200 if sonuc.get("ok") else 400)


async def u_pano_oku(istek):
    tam_oturum(istek)
    metin = await asyncio.to_thread(sistem.pano_oku)
    return web.json_response({"metin": metin})


async def u_pano_yaz(istek):
    c = tam_oturum(istek)
    v = await json_oku(istek, sinir=131072)
    metin = str(v.get("metin", ""))
    yapistir = bool(v.get("yapistir"))
    ok = await asyncio.to_thread(sistem.pano_yaz, metin)
    if ok and yapistir:
        girdi.tus("v", ["ctrl"])
    if ok:
        denetim("pano_gonderildi", cihaz=c["ad"], etiket=c["etiket"], uzunluk=len(metin))
    return web.json_response({"ok": ok})


async def u_komutlar(istek):
    tam_oturum(istek)
    return web.json_response({"komutlar": depo.komutlar()})


def _komut_uygula(k: dict) -> bool:
    tur, deger = k.get("tur"), str(k.get("deger", "")).strip()
    if not deger:
        return False
    if tur == "kombo":
        parcalar = [p.strip().lower() for p in deger.split("+") if p.strip()]
        if not parcalar:
            return False
        girdi.tus(parcalar[-1], parcalar[:-1])
        return True
    if tur == "klasor":
        if deger in ("masaustu", "indirilenler", "belgeler", "resimler"):
            hedef = str(aktarim.bilinen_klasor(deger))
        elif deger == "ev":
            hedef = str(Path.home())
        else:
            hedef = deger
        os.startfile(hedef)
        return True
    if tur == "komut":
        subprocess.Popen(deger, shell=True, creationflags=0x08000000)
        return True
    return False


async def u_komut_calistir(istek):
    c = tam_oturum(istek)
    v = await json_oku(istek)
    k = depo.komut_bul(str(v.get("id", "")))
    if not k:
        return web.json_response({"ok": False, "hata": "yok"}, status=404)
    try:
        ok = await asyncio.to_thread(_komut_uygula, k)
    except Exception:
        ok = False
    if ok:
        denetim("komut_calistirildi", cihaz=c["ad"], etiket=c["etiket"], komut=k["ad"])
    return web.json_response({"ok": ok}, status=200 if ok else 500)


# ---------------------------------------------------------------- yönetim paneli

# Açılış anahtarı tek kullanımlıktır: kullanılınca yenisi üretilip dosyaya yazılır (tarayıcı geçmişindeki
# adres işe yaramaz). Panel oturumu çerezde değil, sayfanın kendi belleğinde (sessionStorage) durur ve her
# istekte X-Yonetim başlığıyla gider: 127.0.0.1'in başka bir portundaki sunucuya hiçbir zaman gönderilmez.
YONETIM_ANAHTARI = secrets.token_urlsafe(24)
yonetim_oturumlari: dict[str, float] = {}
YONETIM_OTURUM_OMRU = 12 * 3600


def yonetim_anahtari_yenile() -> None:
    global YONETIM_ANAHTARI
    YONETIM_ANAHTARI = secrets.token_urlsafe(24)
    try:
        YONETIM_ANAHTAR_DOSYASI.write_text(YONETIM_ANAHTARI)
    except OSError:
        pass


def yonetici_mi(istek: web.Request) -> bool:
    jeton = istek.headers.get("X-Yonetim", "")
    simdi = time.time()
    for k, bitis in list(yonetim_oturumlari.items()):
        if bitis < simdi:
            yonetim_oturumlari.pop(k, None)
    return bool(jeton) and any(secrets.compare_digest(jeton, k) for k in yonetim_oturumlari)


async def y_ana(istek):
    t = istek.query.get("t")
    if t:
        if not secrets.compare_digest(t, YONETIM_ANAHTARI):
            denetim("yonetim_anahtari_reddedildi")
            return web.Response(status=403, text="Bu bağlantı kullanılmış. Paneli Yönetim.bat ya da tepsi simgesiyle yeniden açın. / This link was already used. Reopen the panel from Yönetim.bat or the tray icon.", content_type="text/plain", charset="utf-8")
        yonetim_anahtari_yenile()
        oturum_jetonu = secrets.token_urlsafe(32)
        if len(yonetim_oturumlari) >= 5:
            yonetim_oturumlari.pop(min(yonetim_oturumlari, key=yonetim_oturumlari.get))
        yonetim_oturumlari[oturum_jetonu] = time.time() + YONETIM_OTURUM_OMRU
        # Jeton adresin # kısmında gelir (sunucuya ve kayıtlara gitmez); sayfa onu hemen alıp adresten siler.
        return web.Response(status=302, headers={"Location": f"/#o={oturum_jetonu}"})
    # Sayfanın kendisinde gizli bilgi yok; bütün veriler başlık isteyen API'lerden gelir.
    return dosya("yonetim.html", "text/html")


def y_gerekli(isleyici):
    async def sar(istek):
        if not yonetici_mi(istek):
            return web.Response(status=403)
        return await isleyici(istek)
    return sar


@y_gerekli
async def y_liste(istek):
    v = depo.ozet_liste()
    v["baglantilar"] = [{"id": k, **{a: b[a] for a in ("ad", "etiket", "rol", "baslangic", "kaynak", "cihaz")}} for k, b in baglantilar.items()]
    v["tailscale"] = sorted(tailscale_adlari)
    v["tailscale_kurulu"] = bool(tailscale_yolu())
    v["pc"] = {"ad": socket.gethostname()[:40], "kod": depo.v["pc_kod"]}
    return web.json_response(v)


@y_gerekli
async def y_kod(istek):
    v = await json_oku(istek)
    try:
        kod = depo.kod_olustur(str(v.get("etiket", "")), str(v.get("rol", "")), str(v.get("kod_omru", "")), str(v.get("oturum_omru", "")), bool(v.get("tek", True)))
    except ValueError:
        return web.json_response({"hata": "gecersiz"}, status=400)
    hiz.genel_sifirla()
    return web.json_response({"kod": kod})


@y_gerekli
async def y_kod_sil(istek):
    v = await json_oku(istek)
    return web.json_response({"ok": depo.kod_sil(str(v.get("id")))})


@y_gerekli
async def y_cihaz_sil(istek):
    v = await json_oku(istek)
    cid = str(v.get("id"))
    ok = depo.cihaz_sil(cid)
    await herkesi_kes("iptal", cid)
    return web.json_response({"ok": ok})


@y_gerekli
async def y_kes(istek):
    await herkesi_kes("yonetici")
    denetim("herkes_kesildi")
    return web.json_response({"ok": True})


@y_gerekli
async def y_kilitle(istek):
    depo.hepsini_sil()
    await herkesi_kes("iptal")
    return web.json_response({"ok": True})


@y_gerekli
async def y_eslestirme(istek):
    v = await json_oku(istek)
    depo.v["eslestirme_acik"] = bool(v.get("acik"))
    depo.kaydet()
    denetim("eslestirme_" + ("acildi" if depo.v["eslestirme_acik"] else "kapandi"))
    return web.json_response({"ok": True})


@y_gerekli
async def y_kayit(istek):
    return web.json_response(son_kayitlar(80))


@y_gerekli
async def y_komutlar(istek):
    v = await json_oku(istek, sinir=16384)
    liste = v.get("komutlar")
    if not isinstance(liste, list):
        return web.json_response({"hata": "gecersiz"}, status=400)
    return web.json_response({"ok": True, "komutlar": depo.komutlari_kaydet(liste)})


# ---------------------------------------------------------------- başlatma

def uzak_uygulama() -> web.Application:
    app = web.Application(middlewares=[koruma(UZAK_PORT)], client_max_size=4096)
    app.router.add_get("/", u_ana)
    app.router.add_get("/manifest.webmanifest", u_manifest)
    app.router.add_get("/api/durum", u_durum)
    app.router.add_post("/api/eslestir", u_eslestir)
    app.router.add_post("/api/kod-kontrol", u_kod_kontrol)
    app.router.add_post("/api/kod-reddet", u_kod_reddet)
    app.router.add_post("/api/cikis", u_cikis)
    app.router.add_get("/ws", u_ws)
    app.router.add_get("/api/dosya/kokler", u_dosya_kokler)
    app.router.add_get("/api/dosya/liste", u_dosya_liste)
    app.router.add_get("/api/dosya/indir", u_dosya_indir)
    app.router.add_post("/api/dosya/yukle", u_dosya_yukle)
    app.router.add_get("/api/sistem", u_sistem)
    app.router.add_post("/api/guc", u_guc)
    app.router.add_get("/api/pano", u_pano_oku)
    app.router.add_post("/api/pano", u_pano_yaz)
    app.router.add_get("/api/komutlar", u_komutlar)
    app.router.add_post("/api/komut-calistir", u_komut_calistir)
    app.router.add_static("/static", WEB, follow_symlinks=False)
    return app


def yonetim_uygulama() -> web.Application:
    app = web.Application(middlewares=[koruma(YONETIM_PORT)], client_max_size=4096)
    app.router.add_get("/", y_ana)
    app.router.add_get("/api/liste", y_liste)
    app.router.add_get("/api/kayit", y_kayit)
    app.router.add_post("/api/kod", y_kod)
    app.router.add_post("/api/kod-sil", y_kod_sil)
    app.router.add_post("/api/cihaz-sil", y_cihaz_sil)
    app.router.add_post("/api/kes", y_kes)
    app.router.add_post("/api/kilitle", y_kilitle)
    app.router.add_post("/api/eslestirme", y_eslestirme)
    app.router.add_post("/api/komutlar", y_komutlar)
    app.router.add_static("/static", WEB, follow_symlinks=False)
    return app


def yaz(metin: str) -> None:
    # Pencereli exe'de konsol yoktur (sys.stdout None).
    if sys.stdout:
        try:
            print(metin)
        except Exception:
            pass


def tarayici_ac(adres: str) -> None:
    """Varsayılan tarayıcıda açar. (explorer.exe'ye adres vermek bazı Windows 11 sürümlerinde tarayıcı yerine
    Belgeler klasörünü açıyor; ajan normal yetkiyle çalıştığı için ShellExecute yeterli.)"""
    os.startfile(adres)


def yonetimi_ac() -> bool:
    if not YONETIM_ANAHTAR_DOSYASI.exists():
        yaz("Ajan çalışmıyor. Önce Başlat.bat ile başlatın.")
        return False
    tarayici_ac(f"http://127.0.0.1:{YONETIM_PORT}/?t={YONETIM_ANAHTAR_DOSYASI.read_text().strip()}")
    return True


async def ana(acik_tarayici: bool, hazir=None) -> None:
    global bant
    loop = asyncio.get_running_loop()
    bant = Bant(lambda: asyncio.run_coroutine_threadsafe(herkesi_kes("yonetici"), loop))
    uyanik_tut(False)
    YONETIM_ANAHTAR_DOSYASI.write_text(YONETIM_ANAHTARI)
    asyncio.create_task(tailscale_takip())

    for app, port in ((uzak_uygulama(), UZAK_PORT), (yonetim_uygulama(), YONETIM_PORT)):
        runner = web.AppRunner(app, access_log=None)
        await runner.setup()
        await web.TCPSite(runner, "127.0.0.1", port).start()

    # Hangi yeteneklerin bu kurulumda çalıştığı (exe'de eksik paket varsa burada görünür).
    await asyncio.to_thread(video.var)  # kodlayıcıyı bir kez yoklar
    denetim("ajan_basladi", h264=video._kodlayici_adi or "yok", ses="var" if ses.var() else "yok",
            parlaklik="var" if parlaklik.sbc is not None else "yok", dxcam="var" if video.dxcam is not None else "yok")
    yaz("remote-control-your-pc çalışıyor (yalnızca 127.0.0.1).")
    yaz(f"  Telefon arayüzü (yerel test): http://127.0.0.1:{UZAK_PORT}")
    yaz("  Yönetim paneli:              Yönetim.bat")
    if hazir:
        hazir(loop)
    if acik_tarayici:
        tarayici_ac(f"http://127.0.0.1:{YONETIM_PORT}/?t={YONETIM_ANAHTARI}")
    await asyncio.Event().wait()


if __name__ == "__main__":
    p = argparse.ArgumentParser(prog="rcp")
    p.add_argument("komut", nargs="?", default="calistir", choices=["calistir", "yonetim"])
    p.add_argument("--panel", action="store_true", help="başlarken yönetim panelini aç")
    a = p.parse_args()
    if a.komut == "yonetim":
        sys.exit(0 if yonetimi_ac() else 1)
    else:
        try:
            asyncio.run(ana(a.panel))
        finally:
            try:
                YONETIM_ANAHTAR_DOSYASI.unlink()
            except OSError:
                pass
