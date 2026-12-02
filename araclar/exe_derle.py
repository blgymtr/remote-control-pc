"""RemotePC.exe'yi derler: python araclar/exe_derle.py

Çıktı: dist/RemotePC.exe (tek dosya, konsol penceresiz). Gerekenler: requirements.txt + pyinstaller.
"""
import subprocess
import sys
from pathlib import Path

from PIL import Image

KOK = Path(__file__).resolve().parent.parent
BUILD = KOK / "build"
BUILD.mkdir(exist_ok=True)
ICO = BUILD / "RemotePC.ico"
Image.open(KOK / "web" / "ikon-512.png").save(ICO, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])

ayrac = ";" if sys.platform == "win32" else ":"
komut = [
    sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onefile", "--windowed", "--noupx",
    "--name", "RemotePC", "--icon", str(ICO),
    "--paths", str(KOK / "agent"),
    "--add-data", f"{KOK / 'web'}{ayrac}web",
    "--hidden-import", "pystray._win32",
    # H.264 (PyAV ve ffmpeg DLL'leri), dxcam (comtypes ile DXGI), ses (PortAudio), parlaklık (WMI)
    "--collect-all", "av", "--collect-all", "dxcam", "--collect-submodules", "comtypes",
    "--collect-all", "pyaudiowpatch",
    "--collect-submodules", "screen_brightness_control", "--hidden-import", "wmi",
    "--hidden-import", "pythoncom", "--hidden-import", "pywintypes", "--hidden-import", "win32com.client",
    "--exclude-module", "pystray._xorg", "--exclude-module", "pystray._gtk", "--exclude-module", "pystray._appindicator",
    "--distpath", str(KOK / "dist"), "--workpath", str(BUILD / "pyi"), "--specpath", str(BUILD),
    str(KOK / "agent" / "uygulama.py"),
]
sys.exit(subprocess.call(komut, cwd=KOK))
