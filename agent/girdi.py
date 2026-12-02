"""Windows fare ve klavye girdisi (SendInput)."""
from __future__ import annotations

import ctypes
from ctypes import wintypes

user32 = ctypes.WinDLL("user32", use_last_error=True)
ULONG_PTR = ctypes.c_size_t


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", wintypes.DWORD), ("wParamL", wintypes.WORD), ("wParamH", wintypes.WORD)]


class _U(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("type", wintypes.DWORD), ("u", _U)]


user32.SendInput.argtypes = (wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int)
user32.MapVirtualKeyW.argtypes = (wintypes.UINT, wintypes.UINT)
user32.GetCursorPos.argtypes = (ctypes.POINTER(wintypes.POINT),)

M_MOVE, M_ABS, M_VDESK = 0x0001, 0x8000, 0x4000
M_WHEEL, M_HWHEEL = 0x0800, 0x1000
BTN = {"sol": (0x0002, 0x0004), "sag": (0x0008, 0x0010), "orta": (0x0020, 0x0040)}
K_EXT, K_UP, K_UNI = 0x0001, 0x0002, 0x0004

VK = {
    "enter": 0x0D, "esc": 0x1B, "tab": 0x09, "backspace": 0x08, "space": 0x20,
    "delete": 0x2E, "insert": 0x2D, "home": 0x24, "end": 0x23, "pgup": 0x21, "pgdn": 0x22,
    "left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28,
    "ctrl": 0xA2, "shift": 0xA0, "alt": 0xA4, "win": 0x5B, "menu": 0x5D,
    "printscreen": 0x2C, "capslock": 0x14,
    "volup": 0xAF, "voldown": 0xAE, "mute": 0xAD, "playpause": 0xB3, "next": 0xB0, "prev": 0xB1,
}
VK.update({f"f{i}": 0x6F + i for i in range(1, 13)})
VK.update({c: ord(c.upper()) for c in "abcdefghijklmnopqrstuvwxyz0123456789"})
UZATILMIS = {0x2E, 0x2D, 0x24, 0x23, 0x21, 0x22, 0x25, 0x26, 0x27, 0x28, 0x5B, 0x5D, 0x2C,
             0xAF, 0xAE, 0xAD, 0xB3, 0xB0, 0xB1}
DEGISTIRICI = ("ctrl", "shift", "alt", "win")

_basili_tus: set[str] = set()
_basili_dugme: set[str] = set()


def _gonder(*girdiler: INPUT) -> None:
    dizi = (INPUT * len(girdiler))(*girdiler)
    user32.SendInput(len(girdiler), dizi, ctypes.sizeof(INPUT))


def _fare(bayrak: int, dx: int = 0, dy: int = 0, veri: int = 0) -> INPUT:
    i = INPUT(type=0)
    i.mi = MOUSEINPUT(dx, dy, veri & 0xFFFFFFFF, bayrak, 0, 0)
    return i


def _tus(vk: int, yukari: bool) -> INPUT:
    i = INPUT(type=1)
    bayrak = (K_UP if yukari else 0) | (K_EXT if vk in UZATILMIS else 0)
    i.ki = KEYBDINPUT(vk, user32.MapVirtualKeyW(vk, 0), bayrak, 0, 0)
    return i


def _sanal_ekran() -> tuple[int, int, int, int]:
    g = user32.GetSystemMetrics
    return g(76), g(77), max(1, g(78)), max(1, g(79))


def imlec() -> tuple[int, int]:
    p = wintypes.POINT()
    user32.GetCursorPos(ctypes.byref(p))
    return p.x, p.y


def git(x: float, y: float) -> None:
    vx, vy, vw, vh = _sanal_ekran()
    x = min(max(int(round(x)), vx), vx + vw - 1)
    y = min(max(int(round(y)), vy), vy + vh - 1)
    nx = ((x - vx) * 2 + 1) * 32768 // vw
    ny = ((y - vy) * 2 + 1) * 32768 // vh
    _gonder(_fare(M_MOVE | M_ABS | M_VDESK, nx, ny))


def kaydir(dx: float, dy: float) -> None:
    x, y = imlec()
    git(x + dx, y + dy)


def dugme(ad: str, eylem: str) -> None:
    if ad not in BTN:
        return
    asagi, yukari = BTN[ad]
    if eylem == "bas":
        _basili_dugme.add(ad)
        _gonder(_fare(asagi))
    elif eylem == "birak":
        _basili_dugme.discard(ad)
        _gonder(_fare(yukari))
    elif eylem == "tik":
        _gonder(_fare(asagi), _fare(yukari))
    elif eylem == "cift":
        _gonder(_fare(asagi), _fare(yukari), _fare(asagi), _fare(yukari))


def tekerlek(dy: int, dx: int = 0) -> None:
    if dy:
        _gonder(_fare(M_WHEEL, veri=int(dy)))
    if dx:
        _gonder(_fare(M_HWHEEL, veri=int(dx)))


def degistirici(ad: str, basili: bool) -> None:
    if ad not in DEGISTIRICI:
        return
    if basili and ad not in _basili_tus:
        _basili_tus.add(ad)
        _gonder(_tus(VK[ad], False))
    elif not basili and ad in _basili_tus:
        _basili_tus.discard(ad)
        _gonder(_tus(VK[ad], True))


def tus(ad: str, ekler: list[str]) -> None:
    """Bir tuşa basar; ekler (ctrl, shift...) basılı değilse yalnız bu tuş için basılı tutulur."""
    if ad not in VK:
        return
    gecici = [m for m in ekler if m in DEGISTIRICI and m not in _basili_tus]
    seq = [_tus(VK[m], False) for m in gecici]
    seq += [_tus(VK[ad], False), _tus(VK[ad], True)]
    seq += [_tus(VK[m], True) for m in reversed(gecici)]
    _gonder(*seq)


def yazi(metin: str) -> None:
    seq: list[INPUT] = []
    for ch in metin:
        if ch == "\n":
            seq += [_tus(VK["enter"], False), _tus(VK["enter"], True)]
            continue
        if ch == "\t":
            seq += [_tus(VK["tab"], False), _tus(VK["tab"], True)]
            continue
        b = ch.encode("utf-16-le")
        for k in range(0, len(b), 2):
            birim = int.from_bytes(b[k:k + 2], "little")
            for yukari in (False, True):
                i = INPUT(type=1)
                i.ki = KEYBDINPUT(0, birim, K_UNI | (K_UP if yukari else 0), 0, 0)
                seq.append(i)
    if seq:
        _gonder(*seq)


def hepsini_birak() -> None:
    for ad in list(_basili_dugme):
        dugme(ad, "birak")
    for ad in list(_basili_tus):
        degistirici(ad, False)
