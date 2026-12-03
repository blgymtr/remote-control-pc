"""PC'nin çaldığı sesi (WASAPI loopback) telefona aktarır.

Paket biçimi: 'A' u8 bicim (1 = Opus 48 kHz stereo, 2 = PCM s16 24 kHz mono) + veri.
Opus paketleri 20 ms'dir (WebCodecs AudioDecoder çözer); PCM, AudioDecoder'ı olmayan tarayıcılar içindir.
Ses çalmıyorken Windows loopback akışına veri vermez; o sırada paket de gitmez.
"""
from __future__ import annotations

import threading
from typing import Callable

try:
    import av
    import numpy as np
except Exception:
    av = None

try:
    import pyaudiowpatch as pyaudio
except Exception:
    pyaudio = None

OPUS, PCM = 1, 2
_DUZEN = {1: "mono", 2: "stereo", 3: "3.0", 4: "quad", 5: "5.0", 6: "5.1", 7: "6.1", 8: "7.1"}
_kilit = threading.Lock()


def var() -> bool:
    return av is not None and pyaudio is not None


class SesYayin:
    def __init__(self, gonder: Callable[[bytes], None], bicim: int = OPUS) -> None:
        self._gonder = gonder
        self.bicim = bicim
        self._pa = None
        self._akis = None
        self._kod = None
        self._donustur = None
        self._kanal = 2
        self._oran = 48000
        self._pts = 0
        self._aygit_adi = ""
        self._dur = threading.Event()
        self.hata: str | None = None

    def _ac(self) -> bool:
        try:
            self._pa = pyaudio.PyAudio()
            aygit = self._pa.get_default_wasapi_loopback()
            self._aygit_adi = str(aygit.get("name") or "")
            self._kanal = max(1, int(aygit["maxInputChannels"]))
            self._oran = int(aygit["defaultSampleRate"])
            # Çok kanallı (5.1/7.1) hoparlörde de doğru düzen; dönüştürücü stereoya indirger.
            duzen = _DUZEN.get(self._kanal, "stereo")
            if self.bicim == OPUS:
                k = av.CodecContext.create("libopus", "w")
                k.sample_rate = 48000
                k.layout = "stereo"
                k.format = "s16"
                k.bit_rate = 96000
                k.options = {"application": "audio", "frame_duration": "20", "vbr": "on"}
                k.open()
                self._kod = k
                self._donustur = av.AudioResampler(format="s16", layout="stereo", rate=48000, frame_size=960)
            else:
                self._donustur = av.AudioResampler(format="s16", layout="mono", rate=24000, frame_size=480)
            self._duzen = duzen
            self._akis = self._pa.open(format=pyaudio.paInt16, channels=self._kanal, rate=self._oran, input=True,
                                       input_device_index=aygit["index"], frames_per_buffer=self._oran // 50,
                                       stream_callback=self._geldi)
            self._akis.start_stream()
            return True
        except Exception:
            self._kapat()
            return False

    def baslat(self) -> bool:
        if not var():
            self.hata = "ses_yok"
            return False
        self._dur.clear()
        with _kilit:
            ok = self._ac()
        if not ok:
            self.hata = "ses_yok"
            return False
        threading.Thread(target=self._izle, name="ses-izle", daemon=True).start()
        return True

    def _izle(self) -> None:
        """Varsayılan ses çıkış aygıtı değişirse (kulaklık/hoparlör) akışı sessizce yeniler."""
        while not self._dur.wait(2.5):
            pa_test = None
            try:
                pa_test = pyaudio.PyAudio()
                yeni = str(pa_test.get_default_wasapi_loopback().get("name") or "")
            except Exception:
                yeni = ""
            finally:
                if pa_test is not None:
                    try:
                        pa_test.terminate()
                    except Exception:
                        pass
            if self._dur.is_set():
                return
            with _kilit:
                if self._dur.is_set():
                    return
                aktif = False
                try:
                    aktif = bool(self._akis is not None and self._akis.is_active())
                except Exception:
                    aktif = False
                if (yeni and yeni != self._aygit_adi) or not aktif:
                    self._kapat()
                    self._ac()

    def _geldi(self, veri, sayi, _zaman, _durum):
        try:
            dizi = np.frombuffer(veri, np.int16).reshape(1, -1)
            kare = av.AudioFrame.from_ndarray(dizi, format="s16", layout=self._duzen)
            kare.sample_rate = self._oran
            for p in self._donustur.resample(kare):
                if self._kod is not None:
                    p.pts = self._pts
                    self._pts += p.samples
                    for paket in self._kod.encode(p):
                        self._gonder(b"A\x01" + bytes(paket))
                else:
                    self._gonder(b"A\x02" + bytes(p.planes[0])[: p.samples * 2])
        except Exception:
            pass
        return (None, pyaudio.paContinue)

    def _kapat(self) -> None:
        try:
            if self._akis is not None:
                self._akis.stop_stream()
                self._akis.close()
        except Exception:
            pass
        try:
            if self._pa is not None:
                self._pa.terminate()
        except Exception:
            pass
        self._akis = self._pa = self._kod = self._donustur = None

    def durdur(self) -> None:
        self._dur.set()
        with _kilit:
            self._kapat()
