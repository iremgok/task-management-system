"""Örnek verileri yükler.

    python seed.py           Veritabanı boşsa örnek verileri ekler (mevcut verilere dokunmaz).
    python seed.py --reset   Mevcut veritabanını yedekleyip örnek verilerle sıfırdan oluşturur.

Not: Uygulama boş bir veritabanıyla ilk kez açıldığında örnek veriler zaten otomatik yüklenir.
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
        if demo_data.is_empty():
            demo_data.seed()
            print("Örnek veriler eklendi.")
        else:
            print("Veritabanında zaten veri var; örnek veri eklenmedi. Sıfırlamak için: python seed.py --reset")


if __name__ == "__main__":
    main()
