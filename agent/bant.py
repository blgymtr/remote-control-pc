"""Bilgisayar ekranının üstünde, uzaktan kimin bağlı olduğunu gösteren bant.

Bant yayına girmez (WDA_EXCLUDEFROMCAPTURE); yalnızca bilgisayar başındaki kişi görür.
"""
from __future__ import annotations

import ctypes
import queue
import threading
import time
from typing import Callable

ZEMIN, YAZI, VURGU, CIZGI = "#161c1a", "#e3e2da", "#9fc7b8", "#2c3532"


def _windows_turkce_mi() -> bool:
    try:
        return (ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF) == 0x1F
    except Exception:
        return True


# Bant bilgisayar başındaki kişi içindir; dili Windows arayüz diline göre seçilir.
METIN = ({"kes": "Bağlantıyı kes", "bagli": "Uzaktan bağlı: ", "ses": "ses dinliyor",
          "alindi": "Telefondan dosya geldi (İndirilenler): ", "gonderildi": "Telefona dosya gönderildi: "}
         if _windows_turkce_mi() else
         {"kes": "Disconnect", "bagli": "Connected remotely: ", "ses": "listening to audio",
          "alindi": "File received from phone (Downloads): ", "gonderildi": "File sent to phone: "})
BILDIRIM_SN = 8


class Bant:
    def __init__(self, kes: Callable[[], None]) -> None:
        self._kes = kes
        self._kuyruk: queue.Queue = queue.Queue()
        threading.Thread(target=self._calis, name="bant", daemon=True).start()

    def guncelle(self, baglantilar: list[str]) -> None:
        self._kuyruk.put(list(baglantilar))

    @staticmethod
    def metin(anahtar: str) -> str:
        return METIN.get(anahtar, anahtar)

    def bildir(self, metin: str) -> None:
        """Bantta birkaç saniye görünen olay satırı (dosya geldi/gitti). Bağlı kimse yoksa da görünür."""
        self._kuyruk.put(("olay", metin[:160]))

    def _calis(self) -> None:
        try:
            import tkinter as tk
        except Exception:
            return
        kok = tk.Tk()
        kok.withdraw()
        kok.overrideredirect(True)
        kok.attributes("-topmost", True)
        kok.configure(bg=VURGU)
        ic = tk.Frame(kok, bg=ZEMIN)
        ic.pack(padx=1, pady=1)
        nokta = tk.Label(ic, text="●", fg="#ff6a4d", bg=ZEMIN, font=("Segoe UI", 11))
        nokta.pack(side="left", padx=(12, 6), pady=6)
        yazi = tk.Label(ic, text="", fg=YAZI, bg=ZEMIN, font=("Segoe UI", 10))
        yazi.pack(side="left", pady=6)
        dugme = tk.Label(ic, text=METIN["kes"], fg=ZEMIN, bg=VURGU, font=("Segoe UI Semibold", 10), padx=12, pady=3, cursor="hand2")
        dugme.pack(side="left", padx=(14, 8), pady=6)
        dugme.bind("<Button-1>", lambda _e: self._kes())
        olay = tk.Label(kok, text="", fg=YAZI, bg=CIZGI, font=("Segoe UI", 9), anchor="w", padx=12, pady=3)
        gizli = {"ayarlandi": False}
        durum = {"liste": [], "olay_bitis": 0.0}

        def yakalamadan_gizle() -> None:
            if gizli["ayarlandi"]:
                return
            try:
                hwnd = ctypes.windll.user32.GetParent(kok.winfo_id()) or kok.winfo_id()
                ctypes.windll.user32.SetWindowDisplayAffinity(hwnd, 0x11)
                gizli["ayarlandi"] = True
            except Exception:
                pass

        def yerlestir() -> None:
            olay_var = time.monotonic() < durum["olay_bitis"]
            if not olay_var and olay.winfo_manager():
                olay.pack_forget()
            if durum["liste"]:
                yazi.config(text=METIN["bagli"] + ", ".join(durum["liste"]))
                if not ic.winfo_manager():
                    ic.pack(padx=1, pady=1, before=olay) if olay.winfo_manager() else ic.pack(padx=1, pady=1)
            else:
                ic.pack_forget()
            if not durum["liste"] and not olay_var:
                kok.withdraw()
                return
            kok.update_idletasks()
            g = kok.winfo_reqwidth()
            x = (kok.winfo_screenwidth() - g) // 2
            kok.geometry(f"+{x}+8")
            kok.deiconify()
            kok.attributes("-topmost", True)
            yakalamadan_gizle()

        def yokla() -> None:
            degisti = False
            try:
                while True:
                    m = self._kuyruk.get_nowait()
                    degisti = True
                    if isinstance(m, tuple):
                        olay.config(text=m[1])
                        olay.pack(fill="x", padx=1, pady=(0, 1))
                        durum["olay_bitis"] = time.monotonic() + BILDIRIM_SN
                    else:
                        durum["liste"] = m
            except queue.Empty:
                pass
            if durum["olay_bitis"] and time.monotonic() >= durum["olay_bitis"]:
                durum["olay_bitis"] = 0.0
                degisti = True
            if degisti:
                yerlestir()
            kok.after(250, yokla)

        kok.after(250, yokla)
        kok.mainloop()
