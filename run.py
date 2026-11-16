"""Geliştirme sunucusunu başlatır: python run.py  ->  http://127.0.0.1:5000

Teslim tarihi hatırlatma zamanlayıcısı da bu süreçle birlikte başlar.
Ayarlar ortam değişkenlerinden veya proje kökündeki .env dosyasından okunur (bkz. .env.example).
"""

import logging
import os

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:  # python-dotenv kurulu değilse yalnızca ortam değişkenleri kullanılır
    pass

from taskmanager import create_app
from taskmanager.notifications import start_scheduler

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s [%(name)s] %(message)s")

app = create_app()

if __name__ == "__main__":
    debug = os.environ.get("FLASK_DEBUG", "1").lower() in {"1", "true", "yes", "on"}
    # Debug modunda Werkzeug, kodu izleyen bir ana süreç + asıl sunucu süreci çalıştırır.
    # Zamanlayıcıyı yalnızca asıl sunucu sürecinde başlatarak çift çalışmayı önlüyoruz.
    if not debug or os.environ.get("WERKZEUG_RUN_MAIN") == "true":
        start_scheduler(app)
    app.run(
        host=os.environ.get("HOST", "127.0.0.1"),
        port=int(os.environ.get("PORT", "5000")),
        debug=debug,
    )
