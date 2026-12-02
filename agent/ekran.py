"""Ekran yakalama ve kareyi değişen parçalar halinde JPEG'e çevirme.

Paket biçimi (küçük uçlu):
  baslik: 'F' u16 parca_sayisi u16 kare_g u16 kare_y i32 imlec_x i32 imlec_y u16 ekran_g u16 ekran_y
  her parca: u16 x u16 y u16 g u16 y u32 uzunluk + JPEG
"""
from __future__ import annotations

import io
import struct
import threading

import mss
import numpy as np
from PIL import Image

import girdi

PARCA = 64
BASLIK = struct.Struct("<cHHHiiHH")
PARCA_BASLIK = struct.Struct("<HHHHI")

_yerel = threading.local()


def _sct():
    s = getattr(_yerel, "s", None)
    if s is None:
        s = _yerel.s = mss.mss()
    return s


def kapat() -> None:
    s = getattr(_yerel, "s", None)
    if s is not None:
        s.close()
        _yerel.s = None


def ekranlar() -> list[dict]:
    m = _sct().monitors
    return [{"no": i, "g": x["width"], "y": x["height"], "sol": x["left"], "ust": x["top"]} for i, x in enumerate(m) if i > 0]


class Yayin:
    def __init__(self) -> None:
        self.ekran = 1
        self.en_g = 1280
        self.en_y = 1280
        self.kalite = 60
        self.zorla = True
        self.onceki: np.ndarray | None = None
        self.olcek = 1.0
        self.alan = (0, 0, 1, 1)  # sol, ust, g, y (fiziksel piksel)
        self.son_imlec = None
        self.hata = None

    def ayarla(self, ekran: int, en_g: int, en_y: int, kalite: int) -> None:
        self.ekran = ekran
        self.en_g = min(max(en_g, 320), 3840)
        self.en_y = min(max(en_y, 320), 3840)
        self.kalite = min(max(kalite, 20), 90)
        self.zorla = True

    def kare(self) -> bytes | None:
        s = _sct()
        monitorler = s.monitors
        m = monitorler[self.ekran] if 0 < self.ekran < len(monitorler) else monitorler[1]
        try:
            goruntu = s.grab(m)
            self.hata = None
        except Exception as e:  # kilit ekranı, UAC masaüstü
            self.hata = "ekran_alinamadi"
            kapat()
            return None
        G, Y = goruntu.size
        img = Image.frombuffer("RGB", (G, Y), goruntu.bgra, "raw", "BGRX", 0, 1)
        olcek = min(1.0, self.en_g / G, self.en_y / Y)
        if olcek < 1.0:
            img = img.resize((max(1, round(G * olcek)), max(1, round(Y * olcek))), Image.BILINEAR, reducing_gap=2.0)
        fg, fy = img.size
        self.olcek = fg / G
        self.alan = (m["left"], m["top"], G, Y)
        dizi = np.asarray(img)

        dikdortgenler: list[tuple[int, int, int, int]] = []
        if self.zorla or self.onceki is None or self.onceki.shape != dizi.shape:
            dikdortgenler = [(0, 0, fg, fy)]
        else:
            fark = np.any(dizi != self.onceki, axis=2)
            if fark.any():
                dikdortgenler = self._parcalar(fark, fg, fy)
        self.onceki = dizi
        self.zorla = False

        ix, iy = girdi.imlec()
        cx = int((ix - m["left"]) * self.olcek)
        cy = int((iy - m["top"]) * self.olcek)
        if not dikdortgenler and (cx, cy) == self.son_imlec:
            return None
        self.son_imlec = (cx, cy)

        parcalar = []
        for x, y, w, h in dikdortgenler:
            tampon = io.BytesIO()
            img.crop((x, y, x + w, y + h)).save(tampon, "JPEG", quality=self.kalite, subsampling=2, optimize=False)
            veri = tampon.getvalue()
            parcalar.append(PARCA_BASLIK.pack(x, y, w, h, len(veri)) + veri)
        return BASLIK.pack(b"F", len(parcalar), fg, fy, cx, cy, min(G, 65535), min(Y, 65535)) + b"".join(parcalar)

    @staticmethod
    def _parcalar(fark: np.ndarray, fg: int, fy: int) -> list[tuple[int, int, int, int]]:
        T = PARCA
        sy, sx = -(-fy // T), -(-fg // T)
        dolgu = np.zeros((sy * T, sx * T), bool)
        dolgu[:fy, :fg] = fark
        kare = dolgu.reshape(sy, T, sx, T).any(axis=(1, 3))
        if kare.mean() > 0.45:
            return [(0, 0, fg, fy)]
        acik: dict[tuple[int, int], list[int]] = {}
        sonuc: list[list[int]] = []
        for r in range(sy):
            satir = kare[r]
            kosular = []
            c = 0
            while c < sx:
                if satir[c]:
                    b = c
                    while c < sx and satir[c]:
                        c += 1
                    kosular.append((b, c))
                else:
                    c += 1
            yeni_acik = {}
            for k in kosular:
                if k in acik:
                    acik[k][3] += 1
                    yeni_acik[k] = acik[k]
                else:
                    d = [k[0], r, k[1] - k[0], 1]
                    sonuc.append(d)
                    yeni_acik[k] = d
            acik = yeni_acik
        out = []
        for c0, r0, cw, rh in sonuc:
            x, y = c0 * T, r0 * T
            out.append((x, y, min(fg, x + cw * T) - x, min(fy, y + rh * T) - y))
        return out
