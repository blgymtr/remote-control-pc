"""Canlı sistem durumu (CPU, RAM, GPU, ağ hızı, pil), güç/monitör denetimi ve çift yönlü pano.

Ek bağımlılık gerektirmez: Windows API (ctypes) ve varsa nvidia-smi kullanır.
"""
from __future__ import annotations

import ctypes
import os
import shutil
import subprocess
import threading
import time
from ctypes import wintypes
from pathlib import Path

SISTEM32 = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32"
GIZLI = 0x08000000  # CREATE_NO_WINDOW
PANO_SINIR = 65536

_kilit = threading.Lock()
_son_cpu: tuple[int, int, int] | None = None
_son_ag: tuple[float, int, int] | None = None
_son_gpu: tuple[float, dict | None] = (0.0, None)
_nvsmi_yol: str | None = None
_kapatma_bitis: int | None = None


# ---------------------------------------------------------------- CPU / RAM / Pil

class _FILETIME(ctypes.Structure):
    _fields_ = [("dwLowDateTime", wintypes.DWORD), ("dwHighDateTime", wintypes.DWORD)]


class _MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [
        ("dwLength", wintypes.DWORD),
        ("dwMemoryLoad", wintypes.DWORD),
        ("ullTotalPhys", ctypes.c_uint64),
        ("ullAvailPhys", ctypes.c_uint64),
        ("ullTotalPageFile", ctypes.c_uint64),
        ("ullAvailPageFile", ctypes.c_uint64),
        ("ullTotalVirtual", ctypes.c_uint64),
        ("ullAvailVirtual", ctypes.c_uint64),
        ("ullAvailExtendedVirtual", ctypes.c_uint64),
    ]


class _SYSTEM_POWER_STATUS(ctypes.Structure):
    _fields_ = [
        ("ACLineStatus", ctypes.c_ubyte),
        ("BatteryFlag", ctypes.c_ubyte),
        ("BatteryLifePercent", ctypes.c_ubyte),
        ("SystemStatusFlag", ctypes.c_ubyte),
        ("BatteryLifeTime", wintypes.DWORD),
        ("BatteryFullLifeTime", wintypes.DWORD),
    ]


def _ft(f: _FILETIME) -> int:
    return (f.dwHighDateTime << 32) | f.dwLowDateTime


def _cpu_yuzde() -> float:
    global _son_cpu
    bos, cekirdek, kullanici = _FILETIME(), _FILETIME(), _FILETIME()
    if not ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(bos), ctypes.byref(cekirdek), ctypes.byref(kullanici)):
        return 0.0
    simdi = (_ft(bos), _ft(cekirdek), _ft(kullanici))
    once = _son_cpu
    _son_cpu = simdi
    if once is None:
        return 0.0
    d_bos = simdi[0] - once[0]
    d_top = (simdi[1] - once[1]) + (simdi[2] - once[2])
    if d_top <= 0:
        return 0.0
    return round(max(0.0, min(100.0, (1.0 - d_bos / d_top) * 100.0)), 1)


def _ram_bilgi() -> dict:
    st = _MEMORYSTATUSEX()
    st.dwLength = ctypes.sizeof(st)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st)):
        return {"yuzde": 0, "kullanilan_gb": 0.0, "toplam_gb": 0.0}
    top = st.ullTotalPhys / (1024 ** 3)
    kul = (st.ullTotalPhys - st.ullAvailPhys) / (1024 ** 3)
    return {"yuzde": int(st.dwMemoryLoad), "kullanilan_gb": round(kul, 1), "toplam_gb": round(top, 1)}


def _pil_bilgi() -> dict | None:
    st = _SYSTEM_POWER_STATUS()
    if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(st)):
        return None
    if (st.BatteryFlag & 128) or st.BatteryLifePercent > 100:
        return None  # masaüstü (pil yok)
    return {"yuzde": int(st.BatteryLifePercent), "sarj": st.ACLineStatus == 1}


# ---------------------------------------------------------------- Ağ hızı (iphlpapi GetIfTable)

class _MIB_IFROW(ctypes.Structure):
    _fields_ = [
        ("wszName", ctypes.c_wchar * 256),
        ("dwIndex", wintypes.DWORD),
        ("dwType", wintypes.DWORD),
        ("dwMtu", wintypes.DWORD),
        ("dwSpeed", wintypes.DWORD),
        ("dwPhysAddrLen", wintypes.DWORD),
        ("bPhysAddr", ctypes.c_ubyte * 8),
        ("dwAdminStatus", wintypes.DWORD),
        ("dwOperStatus", wintypes.DWORD),
        ("dwLastChange", wintypes.DWORD),
        ("dwInOctets", wintypes.DWORD),
        ("dwInUcastPkts", wintypes.DWORD),
        ("dwInNUcastPkts", wintypes.DWORD),
        ("dwInDiscards", wintypes.DWORD),
        ("dwInErrors", wintypes.DWORD),
        ("dwInUnknownProtos", wintypes.DWORD),
        ("dwOutOctets", wintypes.DWORD),
        ("dwOutUcastPkts", wintypes.DWORD),
        ("dwOutNUcastPkts", wintypes.DWORD),
        ("dwOutDiscards", wintypes.DWORD),
        ("dwOutErrors", wintypes.DWORD),
        ("dwOutQLen", wintypes.DWORD),
        ("dwDescrLen", wintypes.DWORD),
        ("bDescr", ctypes.c_ubyte * 256),
    ]


def _ag_sayaclari() -> tuple[int, int]:
    """Döngü dışı etkin ağ arayüzlerinin toplam alınan/gönderilen baytlarını döner."""
    try:
        iphlp = ctypes.windll.iphlpapi
        boy = wintypes.DWORD(0)
        iphlp.GetIfTable(None, ctypes.byref(boy), False)
        if boy.value <= 4:
            return 0, 0
        tampon = ctypes.create_string_buffer(boy.value)
        if iphlp.GetIfTable(tampon, ctypes.byref(boy), False) != 0:
            return 0, 0
        adet = ctypes.c_uint32.from_buffer(tampon, 0).value
        alinan = gonderilen = 0
        satir_boy = ctypes.sizeof(_MIB_IFROW)
        for i in range(adet):
            ofset = 4 + i * satir_boy
            if ofset + satir_boy > boy.value:
                break
            satir = _MIB_IFROW.from_buffer_copy(tampon, ofset)
            # 24 = softwareLoopback; yalnız bağlı/çalışan arayüzler
            if satir.dwType == 24 or satir.dwOperStatus < 4:
                continue
            alinan += satir.dwInOctets
            gonderilen += satir.dwOutOctets
        return alinan, gonderilen
    except Exception:
        return 0, 0


def _ag_hizi() -> dict:
    global _son_ag
    t = time.monotonic()
    al, gon = _ag_sayaclari()
    once = _son_ag
    _son_ag = (t, al, gon)
    if once is None:
        return {"in_mbs": 0.0, "out_mbs": 0.0}
    dt = max(0.1, t - once[0])
    # 32-bit sayaç taşması için negatif farkı yoksay
    d_al = max(0, al - once[1])
    d_gon = max(0, gon - once[2])
    return {
        "in_mbs": round(d_al / dt / (1024 * 1024), 2),
        "out_mbs": round(d_gon / dt / (1024 * 1024), 2),
    }


# ---------------------------------------------------------------- GPU (NVIDIA varsa)

def _nvidia_smi_yolu() -> str | None:
    global _nvsmi_yol
    if _nvsmi_yol is not None:
        return _nvsmi_yol or None
    yol = shutil.which("nvidia-smi")
    if not yol:
        for aday in (
            SISTEM32 / "nvidia-smi.exe",
            Path(r"C:\Program Files\NVIDIA Corporation\NVSMI\nvidia-smi.exe"),
        ):
            if aday.exists():
                yol = str(aday)
                break
    _nvsmi_yol = yol or ""
    return yol


def _gpu_bilgi() -> dict | None:
    global _son_gpu
    t = time.monotonic()
    if t - _son_gpu[0] < 2.0:
        return _son_gpu[1]
    yol = _nvidia_smi_yolu()
    if not yol:
        _son_gpu = (t, None)
        return None
    try:
        cikti = subprocess.run(
            [yol, "--query-gpu=utilization.gpu,temperature.gpu,memory.used,memory.total", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=2, creationflags=GIZLI,
        ).stdout.strip()
        ilk = cikti.splitlines()[0].split(",")
        sonuc = {
            "yuzde": int(float(ilk[0].strip())),
            "sicaklik": int(float(ilk[1].strip())),
            "vram_mb": int(float(ilk[2].strip())),
            "vram_top_mb": int(float(ilk[3].strip())),
        }
    except Exception:
        sonuc = None
    _son_gpu = (t, sonuc)
    return sonuc


def durum() -> dict:
    """Anlık sistem özetini döner."""
    global _kapatma_bitis
    with _kilit:
        cpu = _cpu_yuzde()
        ram = _ram_bilgi()
        ag = _ag_hizi()
        pil = _pil_bilgi()
    gpu = _gpu_bilgi()
    simdi = int(time.time())
    if _kapatma_bitis and _kapatma_bitis <= simdi:
        _kapatma_bitis = None
    return {
        "cpu": cpu,
        "ram": ram,
        "ag": ag,
        "gpu": gpu,
        "pil": pil,
        "kapatma_bitis": _kapatma_bitis,
    }


# ---------------------------------------------------------------- Güç ve monitör

def guc(eylem: str, dk: int = 0) -> dict:
    """Güç veya monitör eylemi uygular (yalnız tam kontrol rolü çağırır)."""
    global _kapatma_bitis
    if eylem == "ekran_kapat":
        # HWND_BROADCAST (0xFFFF), WM_SYSCOMMAND (0x0112), SC_MONITORPOWER (0xF170), 2 = kapat
        ctypes.windll.user32.PostMessageW(0xFFFF, 0x0112, 0xF170, 2)
        return {"ok": True}
    if eylem == "kilitle":
        ctypes.windll.user32.LockWorkStation()
        return {"ok": True}
    if eylem == "uyku":
        # Hibernate=False, ForceCritical=False, DisableWakeEvent=False
        ctypes.windll.powrprof.SetSuspendState(0, 0, 0)
        return {"ok": True}
    if eylem == "zamanli_kapat":
        dk = max(1, min(720, int(dk)))
        # Önce varsa eski zamanlayıcıyı iptal et
        subprocess.run([str(SISTEM32 / "shutdown.exe"), "/a"], capture_output=True, creationflags=GIZLI)
        r = subprocess.run([str(SISTEM32 / "shutdown.exe"), "/s", "/t", str(dk * 60)], capture_output=True, creationflags=GIZLI)
        if r.returncode == 0:
            _kapatma_bitis = int(time.time()) + dk * 60
            return {"ok": True, "kapatma_bitis": _kapatma_bitis}
        return {"ok": False}
    if eylem == "zamanli_iptal":
        subprocess.run([str(SISTEM32 / "shutdown.exe"), "/a"], capture_output=True, creationflags=GIZLI)
        _kapatma_bitis = None
        return {"ok": True, "kapatma_bitis": None}
    if eylem == "yeniden_baslat":
        r = subprocess.run([str(SISTEM32 / "shutdown.exe"), "/r", "/t", "5"], capture_output=True, creationflags=GIZLI)
        return {"ok": r.returncode == 0}
    return {"ok": False, "hata": "gecersiz"}


# ---------------------------------------------------------------- Pano (Windows Clipboard)

_u32 = ctypes.WinDLL("user32", use_last_error=True)
_k32 = ctypes.WinDLL("kernel32", use_last_error=True)
_u32.OpenClipboard.argtypes = [wintypes.HWND]
_u32.OpenClipboard.restype = wintypes.BOOL
_u32.CloseClipboard.argtypes = []
_u32.CloseClipboard.restype = wintypes.BOOL
_u32.EmptyClipboard.argtypes = []
_u32.EmptyClipboard.restype = wintypes.BOOL
_u32.GetClipboardData.argtypes = [wintypes.UINT]
_u32.GetClipboardData.restype = wintypes.HANDLE
_u32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
_u32.SetClipboardData.restype = wintypes.HANDLE
_k32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
_k32.GlobalAlloc.restype = wintypes.HGLOBAL
_k32.GlobalLock.argtypes = [wintypes.HGLOBAL]
_k32.GlobalLock.restype = ctypes.c_void_p
_k32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
_k32.GlobalUnlock.restype = wintypes.BOOL
_k32.GlobalFree.argtypes = [wintypes.HGLOBAL]
_k32.GlobalFree.restype = wintypes.HGLOBAL

CF_UNICODETEXT = 13
GMEM_MOVEABLE = 0x0002


def _pano_ac() -> bool:
    for _ in range(5):
        if _u32.OpenClipboard(None):
            return True
        time.sleep(0.02)
    return False


def pano_oku() -> str:
    """Windows panosundaki düz metni okur (en çok PANO_SINIR karakter)."""
    if not _pano_ac():
        return ""
    try:
        h = _u32.GetClipboardData(CF_UNICODETEXT)
        if not h:
            return ""
        p = _k32.GlobalLock(h)
        if not p:
            return ""
        try:
            return ctypes.wstring_at(p)[:PANO_SINIR]
        finally:
            _k32.GlobalUnlock(h)
    finally:
        _u32.CloseClipboard()


def pano_yaz(metin: str) -> bool:
    """Verilen metni Windows panosuna yazar."""
    metin = (metin or "")[:PANO_SINIR]
    veri = (metin + "\x00").encode("utf-16-le")
    if not _pano_ac():
        return False
    h = None
    try:
        if not _u32.EmptyClipboard():
            return False
        h = _k32.GlobalAlloc(GMEM_MOVEABLE, len(veri))
        if not h:
            return False
        p = _k32.GlobalLock(h)
        if not p:
            _k32.GlobalFree(h)
            return False
        try:
            ctypes.memmove(p, veri, len(veri))
        finally:
            _k32.GlobalUnlock(h)
        if not _u32.SetClipboardData(CF_UNICODETEXT, h):
            _k32.GlobalFree(h)
            return False
        h = None  # Sahiplik Windows'a geçti
        return True
    finally:
        _u32.CloseClipboard()
