"""Örnek verilerle veritabanını doldurur: python seed.py

Belgedeki test senaryolarına uygun bir demo oluşturur:
- "Web Sitesi Yenileme" projesi; Ayşe ve Mehmet üye, Zeynep üye değil.
- Ayşe'nin 3 (Yapılacak), 5 (Devam Ediyor) ve 8 (Tamamlandı) puanlık görevleri
  -> Ayşe'nin açık iş yükü 8 puan.
Veritabanında zaten proje varsa hiçbir şey yapmaz.
"""

from taskmanager import create_app
from taskmanager import repository as repo


def seed():
    app = create_app()
    with app.app_context():
        if repo.list_projects():
            print("Veritabanında zaten veri var; örnek veri eklenmedi.")
            return

        ayse = repo.insert_person("Ayşe Yılmaz", "ayse@example.com")
        mehmet = repo.insert_person("Mehmet Demir", "mehmet@example.com")
        repo.insert_person("Zeynep Kaya", "zeynep@example.com")

        web = repo.insert_project("Web Sitesi Yenileme")
        repo.insert_member(web, ayse)
        repo.insert_member(web, mehmet)

        repo.insert_task(web, "Ana sayfa taslağını hazırla", "Orta", 3, ayse)
        t2 = repo.insert_task(web, "Giriş formunu kodla", "Yüksek", 5, ayse)
        t3 = repo.insert_task(web, "Renk paletini belirle", "Düşük", 8, ayse)
        t4 = repo.insert_task(web, "Sunucu kurulumunu yap", "Yüksek", 13, mehmet)
        repo.insert_task(web, "Footer metinlerini yaz", "Düşük", 2, None)
        repo.update_task_status(t2, "Devam Ediyor")
        repo.update_task_status(t3, "Tamamlandı")
        repo.update_task_status(t4, "Devam Ediyor")

        mobil = repo.insert_project("Mobil Uygulama")
        repo.insert_member(mobil, mehmet)
        repo.insert_task(mobil, "Ekran akışlarını çıkar", "Orta", 5, mehmet)

        print("Örnek veriler eklendi.")


if __name__ == "__main__":
    seed()
