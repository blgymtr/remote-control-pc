"""Erişim kodları, cihazlar, hız sınırı ve denetim kaydı.

İlkeler:
- Kodlar ve cihaz anahtarları diskte asla açık durmaz; yalnızca HMAC-SHA256 özetleri saklanır.
- Kodlar 80 bit, cihaz anahtarları 256 bit rastgeledir; tahminle bulunamaz.
- Denetim kaydına kod ya da anahtar yazılmaz.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import subprocess
import threading
import time
from pathlib import Path

AYAR_KLASORU = Path(os.environ.get("APPDATA", str(Path.home()))) / "RemoteControlYourPC"
AYAR_DOSYASI = AYAR_KLASORU / "ayar.json"
KAYIT_DOSYASI = AYAR_KLASORU / "denetim.jsonl"

# Karışmaması için 0/O, 1/I/L, U yok (Crockford tabanı).
ALFABE = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"
ROLLER = ("tam", "izle")
KOD_OMRU_SN = {"1s": 3600, "24s": 86400, "7g": 7 * 86400}
OTURUM_OMRU_SN = {"1s": 3600, "1g": 86400, "7g": 7 * 86400, "30g": 30 * 86400, "365g": 365 * 86400}
KOMUT_TURLERI = ("kombo", "klasor", "komut")
VARSAYILAN_KOMUTLAR = [
    {"id": "sekme_ileri", "ad": "Ctrl+Tab", "tur": "kombo", "deger": "ctrl+tab"},
    {"id": "sekme_kapat", "ad": "Ctrl+W", "tur": "kombo", "deger": "ctrl+w"},
    {"id": "sekme_ac", "ad": "Ctrl+Shift+T", "tur": "kombo", "deger": "ctrl+shift+t"},
    {"id": "indirilenler", "ad": "İndirilenler", "tur": "klasor", "deger": "indirilenler"},
]
KAYIT_MAX_BAYT = 2 * 1024 * 1024
KAYIT_TUT_SATIR = 2000

_kilit = threading.RLock()


def _simdi() -> int:
    return int(time.time())


SISTEM32 = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32"


def _klasoru_hazirla() -> None:
    AYAR_KLASORU.mkdir(parents=True, exist_ok=True)
    # Her açılışta: eski bir kurulumda klasör kalıtsal izinlerle kalmış olabilir.
    if os.name == "nt":
        # Klasöre yalnızca bu Windows kullanıcısı erişebilsin.
        kullanici = os.environ.get("USERNAME", "")
        if kullanici:
            subprocess.run(
                [str(SISTEM32 / "icacls.exe"), str(AYAR_KLASORU), "/inheritance:r", "/grant:r", f"{kullanici}:(OI)(CI)F"],
                capture_output=True,
                creationflags=0x08000000,
            )


def kod_bicimle(ham: str) -> str:
    """Kullanıcının yazdığı kodu tek biçime getirir (boşluk, tire, küçük harf, karışan harfler)."""
    s = ham.upper().replace("-", "").replace(" ", "")
    s = s.replace("O", "0").replace("I", "1").replace("L", "1").replace("U", "V")
    return s


class Depo:
    def __init__(self) -> None:
        _klasoru_hazirla()
        self.v = self._yukle()

    # --- dosya ---
    def _yukle(self) -> dict:
        if AYAR_DOSYASI.exists():
            v = json.loads(AYAR_DOSYASI.read_text(encoding="utf-8"))
        else:
            v = {}
        v.setdefault("gizli", secrets.token_hex(32))
        v.setdefault("kodlar", {})
        v.setdefault("cihazlar", {})
        v.setdefault("eslestirme_acik", True)
        v.setdefault("izinli_tailscale_hesaplari", [])
        v.setdefault("bosta_kes_dk", 30)
        v.setdefault("hizli_komutlar", [dict(k) for k in VARSAYILAN_KOMUTLAR])
        # Bu bilgisayarın kalıcı kimlik kodu: telefon QR ile gelince gösterilir, yönetim panelindekiyle karşılaştırılır.
        if "pc_kod" not in v:
            ham = "".join(secrets.choice(ALFABE) for _ in range(6))
            v["pc_kod"] = ham[:3] + "-" + ham[3:]
            self.v = v
            self.kaydet()
        return v

    def kaydet(self) -> None:
        with _kilit:
            gecici = AYAR_DOSYASI.with_suffix(".tmp")
            gecici.write_text(json.dumps(self.v, ensure_ascii=False, indent=1), encoding="utf-8")
            os.replace(gecici, AYAR_DOSYASI)

    def _ozet(self, deger: str) -> str:
        return hmac.new(bytes.fromhex(self.v["gizli"]), deger.encode(), hashlib.sha256).hexdigest()

    # --- kodlar ---
    def kod_olustur(self, etiket: str, rol: str, kod_omru: str, oturum_omru: str, tek_kullanim: bool = True) -> str:
        if rol not in ROLLER or kod_omru not in KOD_OMRU_SN or oturum_omru not in OTURUM_OMRU_SN:
            raise ValueError("geçersiz seçenek")
        etiket = (etiket or "").strip()[:40] or "İsimsiz"
        ham = "".join(secrets.choice(ALFABE) for _ in range(16))  # 16 x 5 bit = 80 bit
        kid = secrets.token_hex(6)
        with _kilit:
            self.v["kodlar"][kid] = {
                "ozet": self._ozet(ham),
                "etiket": etiket,
                "rol": rol,
                "olusma": _simdi(),
                "bitis": _simdi() + KOD_OMRU_SN[kod_omru],
                "oturum_omru": OTURUM_OMRU_SN[oturum_omru],
                "tek": bool(tek_kullanim),
                "kullanim": 0,
            }
            self.kaydet()
        denetim("kod_olusturuldu", etiket=etiket, rol=rol, kid=kid)
        return "-".join(ham[i:i + 4] for i in range(0, 16, 4))

    def kod_sil(self, kid: str) -> bool:
        with _kilit:
            k = self.v["kodlar"].pop(kid, None)
            self.kaydet()
        if k:
            denetim("kod_silindi", etiket=k["etiket"], kid=kid)
        return bool(k)

    def _kod_bul(self, ham: str) -> str | None:
        s = kod_bicimle(ham)
        if len(s) != 16 or any(c not in ALFABE for c in s):
            return None
        ozet = self._ozet(s)
        bulunan = None
        for kid, k in self.v["kodlar"].items():
            if hmac.compare_digest(k["ozet"], ozet):
                bulunan = kid
        return bulunan

    def kod_gecerli(self, ham: str) -> bool:
        """Kodu kullanmadan geçerli mi diye bakar (QR onay ekranı için)."""
        with _kilit:
            self._temizle()
            return self._kod_bul(ham) is not None

    def kod_reddet(self, ham: str) -> bool:
        """Telefonda "Hayır" denince kod yakılır: başka biri aynı QR'ı kullanamaz."""
        with _kilit:
            self._temizle()
            kid = self._kod_bul(ham)
            if kid is None:
                return False
            k = self.v["kodlar"].pop(kid)
            self.kaydet()
        denetim("kod_reddedildi", etiket=k["etiket"], kid=kid)
        return True

    def kodu_kullan(self, ham: str, cihaz_adi: str, kaynak: str) -> tuple[str, dict] | None:
        """Kod geçerliyse yeni cihaz kaydı açar ve (cihaz anahtarı, cihaz) döner."""
        s = kod_bicimle(ham)
        if len(s) != 16 or any(c not in ALFABE for c in s):
            return None
        ozet = self._ozet(s)
        with _kilit:
            self._temizle()
            bulunan = None
            for kid, k in self.v["kodlar"].items():
                if hmac.compare_digest(k["ozet"], ozet):
                    bulunan = (kid, k)
            if not bulunan:
                return None
            kid, k = bulunan
            anahtar = secrets.token_urlsafe(32)
            cid = secrets.token_hex(6)
            cihaz = {
                "ozet": self._ozet(anahtar),
                "ad": (cihaz_adi or "").strip()[:40] or "Telefon",
                "etiket": k["etiket"],
                "rol": k["rol"],
                "olusma": _simdi(),
                "bitis": _simdi() + k["oturum_omru"],
                "son": _simdi(),
                "kaynak": kaynak[:80],
            }
            self.v["cihazlar"][cid] = cihaz
            k["kullanim"] += 1
            if k["tek"]:
                del self.v["kodlar"][kid]
            self.kaydet()
        denetim("eslesti", etiket=cihaz["etiket"], cihaz=cihaz["ad"], rol=cihaz["rol"], cid=cid, kaynak=kaynak)
        return f"{cid}.{anahtar}", dict(cihaz, id=cid)

    # --- cihazlar ---
    def cihaz_dogrula(self, jeton: str | None) -> dict | None:
        if not jeton or "." not in jeton or len(jeton) > 200:
            return None
        cid, anahtar = jeton.split(".", 1)
        with _kilit:
            c = self.v["cihazlar"].get(cid)
            if not c:
                return None
            if not hmac.compare_digest(c["ozet"], self._ozet(anahtar)):
                return None
            if c["bitis"] < _simdi():
                return None
            if _simdi() - c.get("son", 0) > 300:
                c["son"] = _simdi()
                self.kaydet()
            return dict(c, id=cid)

    def cihaz_dogrula_id(self, cid: str) -> bool:
        with _kilit:
            c = self.v["cihazlar"].get(cid)
            return bool(c) and c["bitis"] > _simdi()

    def cihaz_sil(self, cid: str) -> bool:
        with _kilit:
            c = self.v["cihazlar"].pop(cid, None)
            self.kaydet()
        if c:
            denetim("cihaz_kaldirildi", cihaz=c["ad"], etiket=c["etiket"], cid=cid)
        return bool(c)

    def hepsini_sil(self) -> None:
        with _kilit:
            self.v["cihazlar"] = {}
            self.v["kodlar"] = {}
            self.kaydet()
        denetim("hepsi_kaldirildi")

    def _temizle(self) -> None:
        t = _simdi()
        self.v["kodlar"] = {k: v for k, v in self.v["kodlar"].items() if v["bitis"] > t}
        self.v["cihazlar"] = {k: v for k, v in self.v["cihazlar"].items() if v["bitis"] > t}

    def komutlar(self) -> list[dict]:
        with _kilit:
            return [dict(k) for k in self.v.get("hizli_komutlar", [])]

    def komut_bul(self, kid: str) -> dict | None:
        with _kilit:
            for k in self.v.get("hizli_komutlar", []):
                if k.get("id") == kid:
                    return dict(k)
        return None

    def komutlari_kaydet(self, liste: list[dict]) -> list[dict]:
        temiz: list[dict] = []
        for oge in liste[:30]:
            if not isinstance(oge, dict):
                continue
            ad = str(oge.get("ad", "")).strip()[:40]
            tur = str(oge.get("tur", "")).strip()
            deger = str(oge.get("deger", "")).strip()[:300]
            if not ad or tur not in KOMUT_TURLERI or not deger:
                continue
            kid = str(oge.get("id", "")).strip()[:24] or secrets.token_hex(4)
            temiz.append({"id": kid, "ad": ad, "tur": tur, "deger": deger})
        with _kilit:
            self.v["hizli_komutlar"] = temiz
            self.kaydet()
        denetim("komutlar_guncellendi", adet=len(temiz))
        return temiz

    def ozet_liste(self) -> dict:
        with _kilit:
            self._temizle()
            return {
                "kodlar": [
                    {"id": k, **{a: v[a] for a in ("etiket", "rol", "olusma", "bitis", "tek", "kullanim", "oturum_omru")}}
                    for k, v in self.v["kodlar"].items()
                ],
                "cihazlar": [
                    {"id": k, **{a: v[a] for a in ("ad", "etiket", "rol", "olusma", "bitis", "son", "kaynak")}}
                    for k, v in self.v["cihazlar"].items()
                ],
                "eslestirme_acik": self.v["eslestirme_acik"],
                "hizli_komutlar": [dict(k) for k in self.v.get("hizli_komutlar", [])],
            }


class HizSiniri:
    """Yanlış kod denemelerini kaynağa göre ve toplamda sınırlar; ceza süresi katlanır."""

    def __init__(self, kaynak_basi: int = 5, toplam: int = 20, pencere: int = 900) -> None:
        self.kaynak_basi, self.toplam, self.pencere = kaynak_basi, toplam, pencere
        self.hatalar: dict[str, list[float]] = {}
        self.ceza: dict[str, tuple[float, int]] = {}

    def _kirp(self, anahtar: str) -> list[float]:
        t = time.time()
        lst = [x for x in self.hatalar.get(anahtar, []) if t - x < self.pencere]
        self.hatalar[anahtar] = lst
        return lst

    def bekleme(self, kaynak: str) -> int:
        t = time.time()
        for a in (kaynak, "*"):
            bitis, _ = self.ceza.get(a, (0, 0))
            if bitis > t:
                return int(bitis - t) + 1
        return 0

    def hata(self, kaynak: str) -> None:
        t = time.time()
        for a, sinir in ((kaynak, self.kaynak_basi), ("*", self.toplam)):
            lst = self._kirp(a)
            lst.append(t)
            if len(lst) >= sinir:
                _, kat = self.ceza.get(a, (0, 0))
                # Kaynak başına 1 dk'dan 64 dk'ya katlanır. Genel kova en çok 8 dk: herkesi uzun süre
                # kilitleyemez (80 bitlik kod için bu yine de kaba kuvveti imkânsız kılar).
                ust = 6 if a != "*" else 3
                self.ceza[a] = (t + 60 * (2 ** min(kat, ust)), kat + 1)
                self.hatalar[a] = []

    def genel_sifirla(self) -> None:
        """Yönetici yeni kod üretince genel ceza kalkar: kilitlenmiş eşleştirme hemen açılır."""
        self.ceza.pop("*", None)
        self.hatalar.pop("*", None)

    def basari(self, kaynak: str) -> None:
        self.hatalar.pop(kaynak, None)


def denetim(olay: str, **alanlar) -> None:
    satir = {"zaman": time.strftime("%Y-%m-%d %H:%M:%S"), "olay": olay, **alanlar}
    try:
        _klasoru_hazirla()
        with _kilit:
            with open(KAYIT_DOSYASI, "a", encoding="utf-8") as f:
                f.write(json.dumps(satir, ensure_ascii=False) + "\n")
            if KAYIT_DOSYASI.exists() and KAYIT_DOSYASI.stat().st_size > KAYIT_MAX_BAYT:
                satirlar = KAYIT_DOSYASI.read_text(encoding="utf-8").splitlines()[-KAYIT_TUT_SATIR:]
                gecici = KAYIT_DOSYASI.with_suffix(".tmp")
                gecici.write_text("\n".join(satirlar) + "\n", encoding="utf-8")
                os.replace(gecici, KAYIT_DOSYASI)
    except OSError:
        pass


def son_kayitlar(n: int = 60) -> list[dict]:
    if not KAYIT_DOSYASI.exists():
        return []
    satirlar = KAYIT_DOSYASI.read_text(encoding="utf-8").splitlines()[-n:]
    out = []
    for s in reversed(satirlar):
        try:
            out.append(json.loads(s))
        except ValueError:
            pass
    return out
