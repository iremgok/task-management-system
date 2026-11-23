"""Örnek verileri yükler.

    python seed.py           Örnek verileri ekler. Mevcut veriler SİLİNMEZ ve değiştirilmez
                             (aynı e-postalı kişi varsa yenisi oluşturulmaz). Demo bir kez yüklenir.
    python seed.py --reset   Mevcut veritabanını yedekleyip örnek verilerle sıfırdan oluşturur.

Not: Uygulama boş bir veritabanıyla ilk kez açıldığında örnek veriler zaten otomatik yüklenir.
Demo hesapları: tüm kullanıcıların şifresi TaskFlow2026; yönetici ayse.yilmaz@example.com.
"""

import argparse
import os
import shutil
from datetime import datetime

from taskmanager import create_app, demo_data


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--reset", action="store_true", help="Veritabanını yedekleyip sıfırdan örnek verilerle oluştur.")
    args = parser.parse_args()

    if args.reset:
        probe = create_app({"SEED_DEMO_DATA": False})
        path = probe.config["DATABASE"]
        if os.path.exists(path):
            backup = f"{os.path.splitext(path)[0]}.backup-{datetime.now():%Y%m%d-%H%M%S}.sqlite3"
            shutil.move(path, backup)
            print(f"Mevcut veritabanı yedeklendi: {backup}")

    app = create_app({"SEED_DEMO_DATA": False})
    with app.app_context():
        if demo_data.is_seeded():
            if demo_data.seed_extras():
                print("Yeni özelliklerin örnek verileri (notlar, takvim, mesajlar, alt görevler, özel sütunlar) eklendi.")
                return
            print("Örnek veriler bu veritabanına zaten yüklenmiş. Sıfırdan yüklemek için: python seed.py --reset")
            return
        demo_data.seed()
        print("Örnek veriler eklendi (mevcut kayıtlara dokunulmadı).")
        print(f"Demo yönetici: {demo_data.DEMO_ADMIN_EMAIL} / {demo_data.DEMO_PASSWORD}")


if __name__ == "__main__":
    main()
