"""Her botu kendi klasöründen, kendi modülleriyle çalıştırır.

Botlar aynı adlı modüller kullanır (tema, ortak, asistan...). Bir bota geçerken başka
botun klasöründen yüklenmiş modüller unutulur ve o botun klasörü aramada başa alınır.
Bu demo tek kullanıcı içindir: iki kişi aynı anda farklı botları açarsa modüller karışabilir.
"""
from __future__ import annotations

import runpy
import sys
from pathlib import Path

BOTLAR = (Path(__file__).resolve().parent / "botlar").resolve()


def calistir(klasor: str, dosya: str = "app.py") -> None:
    yer = BOTLAR / klasor
    for ad, mod in list(sys.modules.items()):
        yol = getattr(mod, "__file__", None)
        if yol and Path(yol).resolve().is_relative_to(BOTLAR) and not Path(yol).resolve().is_relative_to(yer):
            del sys.modules[ad]
    sys.path[:] = [p for p in sys.path if not (p and Path(p).resolve().is_relative_to(BOTLAR))]
    sys.path.insert(0, str(yer))
    runpy.run_path(str(yer / dosya), run_name="__main__")
