"""Geliştirme sunucusunu başlatır: python run.py  ->  http://127.0.0.1:5000

Teslim tarihi hatırlatma zamanlayıcısı da bu süreçle birlikte başlar.
Ayarlar ortam değişkenlerinden veya proje kökündeki .env dosyasından okunur (bkz. .env.example).
"""

import logging
import os
import socket
import sys

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:  # python-dotenv kurulu değilse yalnızca ortam değişkenleri kullanılır
    pass

from taskmanager import create_app
from taskmanager.notifications import start_scheduler

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s [%(name)s] %(message)s")

app = create_app()

def _port_in_use(host, port):
    """Windows aynı porta ikinci bir sunucunun bağlanmasına hata vermeden izin verebilir; o durumda
    istekler eski sunucuya (başka bir veritabanına) gidebilir. Bu yüzden başlamadan önce kontrol edilir."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        return s.connect_ex((host, port)) == 0


if __name__ == "__main__":
    debug = os.environ.get("FLASK_DEBUG", "1").lower() in {"1", "true", "yes", "on"}
    host = os.environ.get("HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", "5000"))
    is_reloader_child = os.environ.get("WERKZEUG_RUN_MAIN") == "true"
    if not is_reloader_child:
        if _port_in_use(host, port):
            sys.exit(f"HATA: {host}:{port} zaten kullanımda (başka bir TaskFlow sunucusu açık olabilir). "
                     f"Önce onu kapatın (Ctrl+C) veya farklı bir port seçin: $env:PORT = \"5001\"")
        print(f" * Veritabanı: {os.path.abspath(app.config['DATABASE'])}")
    # Debug modunda Werkzeug, kodu izleyen bir ana süreç + asıl sunucu süreci çalıştırır.
    # Zamanlayıcıyı yalnızca asıl sunucu sürecinde başlatarak çift çalışmayı önlüyoruz.
    if not debug or is_reloader_child:
        start_scheduler(app)
    app.run(host=host, port=port, debug=debug)
