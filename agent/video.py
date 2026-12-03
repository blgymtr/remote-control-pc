"""Ekranı H.264 video olarak yayınlar (ekran.Yayin ile aynı arayüz).

Yakalama: dxcam (Masaüstü Çoğaltma; yalnız değişince yeni kare verir), olmazsa mss.
Kodlama: h264_nvenc (ekran kartı), yoksa libx264; B-kare yok, gecikmesiz ayar, Annex-B.

Paket biçimi (küçük uçlu):
  'V' u8 bayrak(1=anahtar kare) u16 kare_g u16 kare_y i32 imlec_x i32 imlec_y u16 ekran_g u16 ekran_y + H.264 (Annex-B)
  Veri boşsa yalnız imleç güncellemesidir.
"""
from __future__ import annotations

import struct
import threading
import time
from fractions import Fraction

import numpy as np

import ekran
import girdi

BASLIK = struct.Struct("<cBHHiiHH")

try:
    import av
    from av.video.frame import PictureType
except Exception:  # PyAV yoksa video kapalı, JPEG yolu kullanılır
    av = None

try:
    import dxcam
except Exception:
    dxcam = None

_kodlayici_adi: str | None = None
_kilit = threading.Lock()
_kameralar: dict[tuple[int, int], object] = {}
_kam_kilit = threading.Lock()


def _kodlayici_ac(ad: str, g: int, y: int, bit: int):
    c = av.CodecContext.create(ad, "w")
    c.width, c.height, c.pix_fmt = g, y, "yuv420p"
    c.time_base = Fraction(1, 1000)
    c.framerate = 30
    c.gop_size = 600
    c.max_b_frames = 0
    c.bit_rate = bit
    if ad == "h264_nvenc":
        c.options = {"preset": "p1", "tune": "ull", "zerolatency": "1", "delay": "0", "rc": "cbr",
                     "forced-idr": "1", "profile": "high"}
    elif ad == "h264_amf":
        c.options = {"usage": "ultralowlatency", "quality": "speed", "rc": "cbr"}
    elif ad == "h264_qsv":
        c.options = {"preset": "veryfast", "look_ahead": "0"}
    elif ad == "h264_mf":
        c.options = {"rate_control": "cbr", "scenario": "live_streaming"}
    else:
        c.options = {"preset": "ultrafast", "tune": "zerolatency", "forced-idr": "1"}
    c.open()
    return c


def var() -> bool:
    """Bu bilgisayarda H.264 kodlayıcı açılabiliyor mu (bir kez denenir)."""
    global _kodlayici_adi
    if av is None:
        return False
    with _kilit:
        if _kodlayici_adi is None:
            _kodlayici_adi = ""
            for ad in ("h264_nvenc", "h264_amf", "h264_qsv", "h264_mf", "libx264"):
                try:
                    k = _kodlayici_ac(ad, 640, 360, 500_000)
                    try:
                        k.close()
                    except Exception:
                        pass
                    _kodlayici_adi = ad
                    break
                except Exception:
                    continue
    return bool(_kodlayici_adi)


def _kamera(m: dict):
    """mss monitörüne denk gelen dxcam çıkışı (masaüstü koordinatı ve boyut birebir); yoksa None."""
    if dxcam is None:
        return None
    for d in range(4):
        for o in range(6):
            anahtar = (d, o)
            kam = _kameralar.get(anahtar)
            if kam is None:
                try:
                    kam = dxcam.create(device_idx=d, output_idx=o, output_color="BGRA", max_buffer_len=2,
                                       processor_backend="numpy")
                except Exception:
                    if o == 0:
                        break  # bu cihaz yok ya da çıkışı yok
                    continue
                if kam is None:
                    continue
                _kameralar[anahtar] = kam
            try:
                r = kam._output.desc.DesktopCoordinates
                if (r.left, r.top, r.right - r.left, r.bottom - r.top) == (m["left"], m["top"], m["width"], m["height"]):
                    return kam
            except Exception:
                continue
    return None


class VideoYayin:
    def __init__(self) -> None:
        self.ekran = 1
        self.en_g = 1280
        self.en_y = 1280
        self.kalite = 60
        self.zorla = True
        self.olcek = 1.0
        self.alan = (0, 0, 1, 1)
        self.son_imlec = None
        self.hata = None
        self.fps = 30
        self._kod = None
        self._kod_anahtar = None
        self._kod_kalite = 60
        self._kod_t = 0.0
        self._son: np.ndarray | None = None
        self._kam = None
        self._kam_ekran = None
        self._t0 = time.monotonic()

    def ayarla(self, ekran_no: int, en_g: int, en_y: int, kalite: int) -> None:
        self.ekran = ekran_no
        self.en_g = min(max(en_g, 320), 3840)
        self.en_y = min(max(en_y, 320), 3840)
        self.kalite = min(max(kalite, 20), 90)
        self.zorla = True

    def kapat(self) -> None:
        self._kod = None  # PyAV kodlayıcıyı çöp toplayıcı kapatır

    def _yakala(self, m: dict) -> np.ndarray | None:
        """Yeni kare (BGRA) ya da değişiklik yoksa None. Hata olursa mss'e düşer."""
        if self._kam_ekran != self.ekran:
            with _kam_kilit:
                self._kam = _kamera(m)
            self._kam_ekran = self.ekran
            self._son = None
        if self._kam is not None:
            try:
                with _kam_kilit:  # aynı çıkış birden çok bağlantıda paylaşılır
                    f = self._kam.grab()
                if f is not None:
                    return f
                return None
            except Exception:
                self._kam = None
        s = ekran._sct()
        g = s.grab(m)
        dizi = np.frombuffer(g.bgra, np.uint8).reshape(g.height, g.width, 4)
        if self._son is not None and self._son.shape == dizi.shape and np.array_equal(self._son, dizi):
            return None
        return dizi

    def kare(self) -> bytes | None:
        s = ekran._sct()
        monitorler = s.monitors
        m = monitorler[self.ekran] if 0 < self.ekran < len(monitorler) else monitorler[1]
        try:
            yeni = self._yakala(m)
            self.hata = None
        except Exception:
            self.hata = "ekran_alinamadi"
            ekran.kapat()
            return None
        if yeni is not None:
            self._son = yeni.copy() if self._kam is not None else yeni
        if self._son is None:
            return None
        Y, G = self._son.shape[:2]
        olcek = min(1.0, self.en_g / G, self.en_y / Y)
        fg, fy = max(2, int(G * olcek) // 2 * 2), max(2, int(Y * olcek) // 2 * 2)
        self.olcek = fg / G
        self.alan = (m["left"], m["top"], G, Y)
        ix, iy = girdi.imlec()
        cx, cy = int((ix - m["left"]) * self.olcek), int((iy - m["top"]) * self.olcek)
        simdi = time.monotonic()

        # Kodlayıcı: boyut değişince ya da kalite belirgin değişince (en sık 3 sn'de bir) yeniden açılır.
        anahtar = (fg, fy)
        kalite_degisti = abs(self.kalite - self._kod_kalite) >= 10 and simdi - self._kod_t > 3
        if self._kod is None or self._kod_anahtar != anahtar or kalite_degisti:
            self.kapat()
            bpp = 0.07 * (self.kalite / 60) ** 1.5
            bit = int(min(12_000_000, max(300_000, fg * fy * self.fps * bpp)))
            self._kod = _kodlayici_ac(_kodlayici_adi, fg, fy, bit)
            self._kod_anahtar, self._kod_kalite, self._kod_t = anahtar, self.kalite, simdi
            self.zorla = True

        if yeni is None and not self.zorla:
            if (cx, cy) == self.son_imlec:
                return None
            self.son_imlec = (cx, cy)
            return BASLIK.pack(b"V", 0, fg, fy, cx, cy, min(G, 65535), min(Y, 65535))
        self.son_imlec = (cx, cy)

        kare = av.VideoFrame.from_ndarray(self._son, format="bgra").reformat(fg, fy, "yuv420p")
        kare.pts = int((simdi - self._t0) * 1000)
        anahtar_kare = self.zorla
        if anahtar_kare:
            kare.pict_type = PictureType.I
        self.zorla = False
        try:
            paketler = self._kod.encode(kare)
        except Exception:
            self.kapat()
            self.hata = "ekran_alinamadi"
            return None
        veri = b"".join(bytes(p) for p in paketler)
        if not veri:
            return None
        anahtar_kare = anahtar_kare or any(p.is_keyframe for p in paketler)
        return BASLIK.pack(b"V", 1 if anahtar_kare else 0, fg, fy, cx, cy, min(G, 65535), min(Y, 65535)) + veri
