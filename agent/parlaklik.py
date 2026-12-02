"""Ekran parlaklığı: dizüstü panel (WMI) ve harici monitör (DDC/CI), screen-brightness-control ile.

Birden çok monitörde hepsi aynı adımla değişir. Monitör DDC/CI desteklemiyorsa (ya da menüsünden
kapalıysa) None döner; arayüz bunu bildirir.
"""
from __future__ import annotations

import threading

try:
    import screen_brightness_control as sbc
except Exception:
    sbc = None

_kilit = threading.Lock()


def degistir(adim: int) -> int | None:
    """Parlaklığı adim kadar (yüzde puanı) değiştirir; ilk monitörün yeni değerini döndürür."""
    if sbc is None:
        return None
    adim = max(-50, min(50, int(adim)))
    with _kilit:
        try:
            simdi = sbc.get_brightness()
            if not simdi:
                return None
            yeni = None
            for i, deger in enumerate(simdi):
                if deger is None:
                    continue
                d = max(0, min(100, int(deger) + adim))
                sbc.set_brightness(d, display=i)
                yeni = d if yeni is None else yeni
            return yeni
        except Exception:
            return None
