"""Bilgisayar ekranının üstünde, uzaktan kimin bağlı olduğunu gösteren bant.

Bant yayına girmez (WDA_EXCLUDEFROMCAPTURE); yalnızca bilgisayar başındaki kişi görür.
"""
from __future__ import annotations

import ctypes
import queue
import threading
from typing import Callable

ZEMIN, YAZI, VURGU, CIZGI = "#161c1a", "#e3e2da", "#9fc7b8", "#2c3532"


def _windows_turkce_mi() -> bool:
    try:
        return (ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF) == 0x1F
    except Exception:
        return True


# Bant bilgisayar başındaki kişi içindir; dili Windows arayüz diline göre seçilir.
METIN = ({"kes": "Bağlantıyı kes", "bagli": "Uzaktan bağlı: "} if _windows_turkce_mi()
         else {"kes": "Disconnect", "bagli": "Connected remotely: "})


class Bant:
    def __init__(self, kes: Callable[[], None]) -> None:
        self._kes = kes
        self._kuyruk: queue.Queue = queue.Queue()
        threading.Thread(target=self._calis, name="bant", daemon=True).start()

    def guncelle(self, baglantilar: list[str]) -> None:
        self._kuyruk.put(list(baglantilar))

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
        gizli = {"ayarlandi": False}

        def yakalamadan_gizle() -> None:
            if gizli["ayarlandi"]:
                return
            try:
                hwnd = ctypes.windll.user32.GetParent(kok.winfo_id()) or kok.winfo_id()
                ctypes.windll.user32.SetWindowDisplayAffinity(hwnd, 0x11)
                gizli["ayarlandi"] = True
            except Exception:
                pass

        def yokla() -> None:
            son = None
            try:
                while True:
                    son = self._kuyruk.get_nowait()
            except queue.Empty:
                pass
            if son is not None:
                if son:
                    yazi.config(text=METIN["bagli"] + ", ".join(son))
                    kok.update_idletasks()
                    g = kok.winfo_reqwidth()
                    x = (kok.winfo_screenwidth() - g) // 2
                    kok.geometry(f"+{x}+8")
                    kok.deiconify()
                    kok.attributes("-topmost", True)
                    yakalamadan_gizle()
                else:
                    kok.withdraw()
            kok.after(250, yokla)

        kok.after(250, yokla)
        kok.mainloop()
