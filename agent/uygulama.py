"""remote-control-your-pc: Windows uygulaması (RemotePC.exe) giriş noktası.

Ajanı (rcp.py) arka planda çalıştırır ve görev çubuğunda bir simge gösterir:
yönetim paneli, telefon adresi, bağlantıları kesme, Windows açılışında başlatma, çıkış.
Ağ modeli değişmez: ajan yalnızca 127.0.0.1 dinler, dışarıdan tek yol `tailscale serve`.

Kullanım:
  RemotePC.exe              ajanı başlatır ve yönetim panelini açar
  RemotePC.exe --arkaplan   panel açmadan başlar (Windows açılışında böyle çalışır)
  RemotePC.exe yonetim      çalışan ajanın yönetim panelini açar
"""
from __future__ import annotations

import asyncio
import base64
import ctypes
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rcp  # noqa: E402
from guvenlik import SISTEM32  # noqa: E402

import pystray  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

GOREV_ADI = "remote-control-your-pc"
GIZLI = 0x08000000  # CREATE_NO_WINDOW


def _turkce() -> bool:
    try:
        return (ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF) == 0x1F
    except Exception:
        return True


M = {
    "baslik": "Remote PC",
    "panel": "Yönetim panelini aç",
    "kopyala": "Telefon adresini kopyala",
    "kes": "Tüm bağlantıları kes",
    "oto": "Windows açılışında başlat",
    "cikis": "Çıkış",
    "adres": "Telefon: {a}",
    "ts_yok": "Tailscale kurulu değil",
    "ts_kapali": "Tailscale kapalı ya da oturum açılmamış",
    "serve_izin": "Tailscale serve izni gerekiyor (panelden bakın)",
    "serve_baska": "Tailscale serve başka bir ayarda; elle bakın",
    "funnel": "UYARI: Tailscale Funnel açık",
    "bagli": "{n} cihaz bağlı",
    "kimse": "Kimse bağlı değil",
    "port_hata": "Remote PC başlatılamadı: 47800 ya da 47801 portu başka bir program tarafından kullanılıyor.",
    "hata": "Remote PC başlatılamadı:\n{e}",
} if _turkce() else {
    "baslik": "Remote PC",
    "panel": "Open admin panel",
    "kopyala": "Copy phone address",
    "kes": "Disconnect everyone",
    "oto": "Start with Windows",
    "cikis": "Quit",
    "adres": "Phone: {a}",
    "ts_yok": "Tailscale isn't installed",
    "ts_kapali": "Tailscale is off or not signed in",
    "serve_izin": "Tailscale serve needs permission (see the panel)",
    "serve_baska": "Tailscale serve has another setup; check it manually",
    "funnel": "WARNING: Tailscale Funnel is on",
    "bagli": "{n} device(s) connected",
    "kimse": "No one connected",
    "port_hata": "Remote PC couldn't start: port 47800 or 47801 is used by another program.",
    "hata": "Remote PC couldn't start:\n{e}",
}


def mesaj(metin: str) -> None:
    ctypes.windll.user32.MessageBoxW(None, metin, "Remote PC", 0x40)


# ---------------------------------------------------------------- tek kopya

_kilit = None


def tek_kopya() -> bool:
    global _kilit
    _kilit = ctypes.windll.kernel32.CreateMutexW(None, False, "Local\\RemoteControlYourPC")
    return ctypes.windll.kernel32.GetLastError() != 183  # ERROR_ALREADY_EXISTS


# ---------------------------------------------------------------- Tailscale serve

def _ts(yol: str, *arg: str, zaman: float = 10) -> subprocess.CompletedProcess:
    return subprocess.run([yol, *arg], capture_output=True, timeout=zaman, creationflags=GIZLI)


def serve_hazirla() -> tuple[str, str | None]:
    """Tailscale serve'ün 127.0.0.1:47800'e yönlendirdiğinden emin olur.
    Dönüş: (durum, adres). Funnel asla açılmaz; açıksa uyarı verilir."""
    yol = rcp.tailscale_yolu()
    if not yol:
        return "ts_yok", None
    try:
        st = json.loads(_ts(yol, "status", "--json").stdout or b"{}")
    except Exception:
        return "ts_kapali", None
    ad = ((st.get("Self") or {}).get("DNSName") or "").rstrip(".").lower()
    if st.get("BackendState") != "Running" or not ad:
        return "ts_kapali", None
    hedef = f"http://127.0.0.1:{rcp.UZAK_PORT}"

    def oku() -> dict:
        try:
            return json.loads(_ts(yol, "serve", "status", "--json").stdout or b"{}") or {}
        except Exception:
            return {}

    sv = oku()
    if any(sv.get("AllowFunnel", {}).values()):
        return "funnel", ad
    web = sv.get("Web") or {}
    bizim = (web.get(f"{ad}:443") or {}).get("Handlers", {}).get("/", {}).get("Proxy")
    if bizim == hedef:
        return "tamam", ad
    # Başka bir serve ayarı varsa dokunma; yalnızca bizim eski kaydımız (ör. makine adı değişti) varsa yenile.
    vekiller = [h.get("Proxy") for w in web.values() for h in (w.get("Handlers") or {}).values()]
    if any(v != hedef for v in vekiller):
        return "serve_baska", ad
    try:
        if vekiller:
            _ts(yol, "serve", "reset")
        _ts(yol, "serve", "--bg", str(rcp.UZAK_PORT), zaman=20)
    except subprocess.TimeoutExpired:
        return "serve_izin", ad  # tailnet'te serve henüz izinli değil; komut onay bağlantısı bekler
    sv = oku()
    bizim = ((sv.get("Web") or {}).get(f"{ad}:443") or {}).get("Handlers", {}).get("/", {}).get("Proxy")
    return ("tamam" if bizim == hedef else "serve_izin"), ad


# ---------------------------------------------------------------- Windows açılışında başlatma

def otomatik_acik() -> bool:
    try:
        return subprocess.run([str(SISTEM32 / "schtasks.exe"), "/Query", "/TN", GOREV_ADI], capture_output=True, creationflags=GIZLI).returncode == 0
    except Exception:
        return False


def _gorev_xml(exe: str) -> str:
    kullanici = f"{os.environ.get('USERDOMAIN', '')}\\{os.environ.get('USERNAME', '')}".strip("\\")
    return f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo><Description>remote-control-your-pc</Description></RegistrationInfo>
  <Triggers><LogonTrigger><Enabled>true</Enabled><UserId>{kullanici}</UserId></LogonTrigger></Triggers>
  <Principals><Principal id="Author"><UserId>{kullanici}</UserId><LogonType>InteractiveToken</LogonType><RunLevel>LeastPrivilege</RunLevel></Principal></Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <ExecutionTimeLimit>PT0S</ExecutionTimeLimit>
    <RestartOnFailure><Interval>PT1M</Interval><Count>5</Count></RestartOnFailure>
    <Enabled>true</Enabled>
  </Settings>
  <Actions Context="Author"><Exec><Command>"{exe}"</Command><Arguments>--arkaplan</Arguments></Exec></Actions>
</Task>
"""


PS = SISTEM32 / "WindowsPowerShell" / "v1.0" / "powershell.exe"


def _gorev_komutu(ac: bool) -> str:
    if ac:
        xml64 = base64.b64encode(_gorev_xml(sys.executable).encode("utf-16-le")).decode()
        return (f"Register-ScheduledTask -TaskName '{GOREV_ADI}' -Force -Xml "
                f"([Text.Encoding]::Unicode.GetString([Convert]::FromBase64String('{xml64}'))) | Out-Null")
    return f"Unregister-ScheduledTask -TaskName '{GOREV_ADI}' -Confirm:$false"


def _ps(komut: str) -> bool:
    """Normal yetkiyle, pencere göstermeden çalıştırır; başarılıysa True."""
    try:
        return subprocess.run([str(PS), "-NoProfile", "-NonInteractive", "-Command", komut],
                              capture_output=True, timeout=30, creationflags=GIZLI).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def otomatik_degistir(ac: bool) -> None:
    """Ajan normal kullanıcı yetkisiyle başlar (yönetici değil): kullanıcının yazabildiği bir exe'nin yönetici
    olarak çalışması, bilgisayardaki herhangi bir zararlı programa sessiz yetki yükseltme yolu açardı.
    Kendi kullanıcısı için normal yetkili görev Windows onayı (UAC) istemeden kurulup kaldırılır.
    Görev tanımı dosyaya yazılmaz, komut satırında gider; programlar tam System32 yoluyla çağrılır."""
    if not getattr(sys, "frozen", False):
        return
    komut = _gorev_komutu(ac)
    if _ps(komut):
        return
    # Eski sürümün (v1.1.0 ve öncesi) yönetici yetkisiyle kurduğu görev ancak yönetici yetkisiyle değiştirilebilir
    # ya da silinebilir: yalnız bu durumda ve kullanıcı menüden istediği için bir kez onay istenir.
    ctypes.windll.shell32.ShellExecuteW(None, "runas", str(PS), f'-NoProfile -NonInteractive -WindowStyle Hidden -Command "{komut}"', None, 0)


# ---------------------------------------------------------------- simge

def simge(bagli: bool) -> Image.Image:
    img = Image.open(rcp.WEB / "ikon-192.png").convert("RGBA").resize((64, 64), Image.LANCZOS)
    if bagli:
        d = ImageDraw.Draw(img)
        d.ellipse([40, 2, 62, 24], fill=(255, 106, 77, 255), outline=(22, 28, 26, 255), width=3)
    return img


def kopyala(metin: str) -> None:
    subprocess.run([str(SISTEM32 / "clip.exe")], input=metin.encode("utf-16-le"), creationflags=GIZLI)


# ---------------------------------------------------------------- ana akış

def main() -> None:
    arg = sys.argv[1:]
    if arg[:1] == ["yonetim"]:
        rcp.yonetimi_ac()
        return
    if not tek_kopya():
        # Zaten çalışıyor: yeni pencere açmak yerine paneli göster.
        rcp.yonetimi_ac()
        return

    durum = {"loop": None, "hata": None, "serve": "ts_kapali", "adres": None, "bagli": 0, "oto": otomatik_acik()}
    hazir = threading.Event()

    def ajan() -> None:
        def hazir_cagir(loop):
            durum["loop"] = loop
            hazir.set()
        try:
            asyncio.run(rcp.ana("--arkaplan" not in arg, hazir_cagir))
        except OSError as e:
            durum["hata"] = M["port_hata"] if getattr(e, "winerror", None) == 10048 or e.errno in (98, 10048) else M["hata"].format(e=e)
        except Exception as e:  # noqa: BLE001
            durum["hata"] = M["hata"].format(e=e)
        hazir.set()

    threading.Thread(target=ajan, name="ajan", daemon=True).start()

    def kes(_i=None, _m=None):
        if durum["loop"]:
            asyncio.run_coroutine_threadsafe(rcp.herkesi_kes("yonetici"), durum["loop"])

    def adres_kopyala(_i=None, _m=None):
        if durum["adres"]:
            kopyala(f"https://{durum['adres']}")

    def oto_degis(_i=None, _m=None):
        otomatik_degistir(not durum["oto"])

        def sonra():
            for _ in range(20):
                time.sleep(1.5)
                yeni = otomatik_acik()
                if yeni != durum["oto"]:
                    durum["oto"] = yeni
                    ikon.update_menu()
                    return
        threading.Thread(target=sonra, daemon=True).start()

    def cikis(_i=None, _m=None):
        ikon.visible = False
        ikon.stop()

    def durum_yazi(_i=None) -> str:
        s = durum["serve"]
        if s == "tamam":
            return M["adres"].format(a=f"https://{durum['adres']}")
        return M[s]

    menu = pystray.Menu(
        pystray.MenuItem(durum_yazi, None, enabled=False),
        pystray.MenuItem(lambda _i: M["bagli"].format(n=durum["bagli"]) if durum["bagli"] else M["kimse"], None, enabled=False),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem(M["panel"], lambda _i, _m: rcp.yonetimi_ac(), default=True),
        pystray.MenuItem(M["kopyala"], adres_kopyala, enabled=lambda _i: durum["serve"] == "tamam"),
        pystray.MenuItem(M["kes"], kes, enabled=lambda _i: durum["bagli"] > 0),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem(M["oto"], oto_degis, checked=lambda _i: durum["oto"], visible=getattr(sys, "frozen", False)),
        pystray.MenuItem(M["cikis"], cikis),
    )
    ikon = pystray.Icon("RemotePC", simge(False), M["baslik"], menu)

    def kur(i: pystray.Icon) -> None:
        i.visible = True
        hazir.wait(20)
        if durum["hata"]:
            mesaj(durum["hata"])
            i.stop()
            return
        son_serve = 0.0
        while True:
            if time.monotonic() - son_serve > 60:
                son_serve = time.monotonic()
                try:
                    durum["serve"], durum["adres"] = serve_hazirla()
                except Exception:
                    durum["serve"] = "ts_kapali"
            n = len(rcp.baglantilar)
            if n != durum["bagli"]:
                durum["bagli"] = n
                i.icon = simge(n > 0)
            i.title = f"{M['baslik']} · {durum_yazi()}"[:127]
            i.update_menu()
            time.sleep(2)

    try:
        ikon.run(setup=lambda i: threading.Thread(target=kur, args=(i,), daemon=True).start())
    finally:
        try:
            rcp.YONETIM_ANAHTAR_DOSYASI.unlink()
        except OSError:
            pass
        os._exit(0)


if __name__ == "__main__":
    main()
