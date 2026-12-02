"""Telefon ile PC arasında dosya aktarımı (yalnız tam kontrol rolü).

Güvenlik:
  * Telefondan gelen dosya yalnız İndirilenler klasörüne yazılır; ad temizlenir (yol, ayrılmış ad,
    alternatif veri akışı yok), var olan dosyanın üstüne yazılmaz, önce .part olarak iner.
  * Gelen dosyaya "internetten indirildi" işareti (Zone.Identifier, ZoneId=3) konur: Windows açmadan
    önce SmartScreen / Office korumalı görünüm uygular.
  * PC'den alırken ağ yolları (\\\\sunucu\\pay) reddedilir: Windows'un oraya kimlik bilgisi göndermesi önlenir.
    Alternatif veri akışları (dosya:akış) ve aygıt yolları (\\\\.\\, \\\\?\\) de reddedilir.
"""
from __future__ import annotations

import ctypes
import os
import re
import stat
import string
import unicodedata
from ctypes import wintypes
from pathlib import Path

SINIR = 4 * 1024 ** 3          # tek dosya en çok 4 GB
BOS_PAY = 1024 ** 3            # yükleme sonrası diskte en az 1 GB kalsın
LISTE_SINIR = 3000

_KLASORLER = {
    "masaustu": "{B4BFCC3A-DB2C-424C-B029-7FE99A87C641}",
    "indirilenler": "{374DE290-123F-4565-9164-39C4925E467B}",
    "belgeler": "{FDD39AD0-238F-46AF-ADB4-6C85480369C7}",
    "resimler": "{33E28130-4E1E-4676-835A-98395C3BC3BB}",
}
_AYRILMIS = {"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$",
             *(f"{o}{i}" for o in ("COM", "LPT") for i in (*range(10), "¹", "²", "³"))}


class _GUID(ctypes.Structure):
    _fields_ = [("a", wintypes.DWORD), ("b", wintypes.WORD), ("c", wintypes.WORD), ("d", ctypes.c_ubyte * 8)]


def _guid(s: str) -> _GUID:
    h = s.strip("{}").replace("-", "")
    g = _GUID(int(h[0:8], 16), int(h[8:12], 16), int(h[12:16], 16))
    for i in range(8):
        g.d[i] = int(h[16 + 2 * i:18 + 2 * i], 16)
    return g


def bilinen_klasor(ad: str) -> Path:
    """Kullanıcının taşıdığı (ör. D:\\İndirilenler) klasörü de doğru bulur."""
    yedek = {"masaustu": "Desktop", "indirilenler": "Downloads", "belgeler": "Documents", "resimler": "Pictures"}
    try:
        yol = ctypes.c_wchar_p()
        g = _guid(_KLASORLER[ad])
        if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(g), 0, None, ctypes.byref(yol)) == 0:
            try:
                return Path(yol.value)
            finally:
                ctypes.windll.ole32.CoTaskMemFree(yol)
    except Exception:
        pass
    return Path.home() / yedek[ad]


def kokler() -> list[dict]:
    o = [{"ad": k, "yol": str(bilinen_klasor(k)), "tur": "kisa"} for k in _KLASORLER]
    o.append({"ad": "ev", "yol": str(Path.home()), "tur": "kisa"})
    try:
        maske = ctypes.windll.kernel32.GetLogicalDrives()
    except Exception:
        maske = 0
    for i, h in enumerate(string.ascii_uppercase):
        if maske >> i & 1:
            k = f"{h}:\\"
            # Yalnız yerel ve çıkarılabilir diskler; ağ sürücüsü (4) ve CD (5) listelenmez.
            if ctypes.windll.kernel32.GetDriveTypeW(k) in (2, 3):
                o.append({"ad": k, "yol": k, "tur": "surucu"})
    return o


def temiz_ad(ad: str) -> str:
    ad = ad.replace("\\", "/").split("/")[-1]
    # Denetim ve biçim karakterleri (U+202E sağdan sola, sıfır genişlik) atılır: "fatura\u202etxt.exe" gibi
    # adlar Gezgin'de ve bantta zararsız görünmesin.
    ad = "".join(ch for ch in ad if not unicodedata.category(ch).startswith("C"))
    ad = re.sub(r'[<>:"|?*]', "_", ad).strip().rstrip(". ")
    if not ad or ad in (".", ".."):
        ad = "dosya"
    kok = ad.partition(".")[0].rstrip(" ")
    if kok.upper() in _AYRILMIS:
        ad = "_" + ad
    if len(ad) > 180:
        govde, uz = os.path.splitext(ad)
        ad = govde[: 180 - len(uz[:20])] + uz[:20]
    return ad


def bos_ad(klasor: Path, ad: str) -> Path:
    hedef = klasor / ad
    govde, uz = os.path.splitext(ad)
    i = 1
    while hedef.exists() or hedef.with_name(hedef.name + ".part").exists():
        hedef = klasor / f"{govde} ({i}){uz}"
        i += 1
    return hedef


def internet_isareti(yol: Path) -> None:
    try:
        with open(str(yol) + ":Zone.Identifier", "w", encoding="ascii") as f:
            f.write("[ZoneTransfer]\r\nZoneId=3\r\nReferrerUrl=remote-control-your-pc\r\n")
    except OSError:
        pass  # FAT/exFAT diskte akış yok


def guvenli_yol(ham: str) -> Path | None:
    """Telefonun istediği yolu doğrular; uygun değilse None."""
    if not isinstance(ham, str) or not ham or len(ham) > 1024 or "\x00" in ham:
        return None
    ham = ham.replace("/", "\\")
    if ham.startswith("\\\\") or not re.match(r"^[A-Za-z]:\\", ham):
        return None  # UNC, aygıt yolu, göreli yol
    if ":" in ham[2:]:
        return None  # alternatif veri akışı
    try:
        p = Path(os.path.realpath(ham))
    except (OSError, ValueError):
        return None
    s = str(p)
    if s.startswith("\\\\") or ":" in s[2:]:
        return None  # bağlantı noktası ağ yoluna çıkıyorsa
    return p


def listele(p: Path) -> dict:
    ogeler = []
    with os.scandir(p) as it:
        for g in it:
            try:
                st = g.stat(follow_symlinks=False)
            except OSError:
                continue
            nit = getattr(st, "st_file_attributes", 0)
            if nit & (stat.FILE_ATTRIBUTE_HIDDEN | stat.FILE_ATTRIBUTE_SYSTEM):
                continue
            try:
                klasor = g.is_dir()
            except OSError:
                continue
            ogeler.append({"ad": g.name, "k": bool(klasor), "b": 0 if klasor else st.st_size, "t": int(st.st_mtime)})
            if len(ogeler) >= LISTE_SINIR:
                break
    ogeler.sort(key=lambda o: (not o["k"], o["ad"].lower()))
    ust = str(p.parent) if p.parent != p else ""
    return {"yol": str(p), "ust": ust, "ogeler": ogeler, "kesik": len(ogeler) >= LISTE_SINIR}
