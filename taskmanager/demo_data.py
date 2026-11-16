"""Örnek (demo) veriler.

Uygulama ilk kez boş bir veritabanıyla açıldığında panonun boş görünmemesi için yüklenir.
Veritabanında herhangi bir proje veya kişi varsa hiçbir şey eklenmez; böylece kullanıcı
verileriyle çakışma olmaz. Teslim tarihleri bugüne göre hesaplanır (yaklaşan / geçmiş görevler).
"""

from datetime import date, timedelta

from . import repository as repo

SEEDED_KEY = "demo_seeded"

PEOPLE = [
    ("Ayşe Yılmaz", "ayse.yilmaz@example.com", "+90 532 412 18 07"),
    ("Mehmet Demir", "mehmet.demir@example.com", "+90 533 287 64 11"),
    ("Zeynep Kaya", "zeynep.kaya@example.com", "+90 535 904 32 58"),
    ("Can Öztürk", "can.ozturk@example.com", "+90 542 610 77 23"),
    ("Elif Şahin", "elif.sahin@example.com", "+90 544 158 90 36"),
    ("Burak Arslan", "burak.arslan@example.com", "+90 505 733 21 49"),
    ("Selin Koç", "selin.koc@example.com", "+90 506 349 85 12"),
    ("Emre Aydın", "emre.aydin@example.com", "+90 507 821 46 90"),
    ("Deniz Çelik", "deniz.celik@example.com", "+90 551 276 03 64"),
    ("Ece Yıldız", "ece.yildiz@example.com", "+90 552 690 14 75"),
]

PROJECTS = {
    "web": ("Kurumsal Web Sitesi Yenileme", ["Ayşe Yılmaz", "Mehmet Demir", "Can Öztürk", "Elif Şahin", "Selin Koç"]),
    "mobile": ("Mobil Uygulama v2.0", ["Zeynep Kaya", "Burak Arslan", "Emre Aydın", "Deniz Çelik", "Ece Yıldız", "Mehmet Demir"]),
    "portal": ("Müşteri Destek Portalı", ["Ayşe Yılmaz", "Zeynep Kaya", "Burak Arslan", "Selin Koç"]),
}

# (proje, başlık, açıklama, not, önem, puan, etiket, durum, atanan, teslim (bugüne göre gün) )
TASKS = [
    ("web", "Ana sayfa hero bölümünü yeniden tasarla", "Yeni marka kimliğine uygun hero alanı ve CTA butonları.", "Figma dosyası tasarım kanalında.", "Yüksek", 5, "FEATURE", "Devam Ediyor", "Ayşe Yılmaz", 1),
    ("web", "İletişim formu doğrulama hatası", "Telefon alanı boş bırakıldığında form gönderilemiyor.", "", "Yüksek", 3, "BUG", "Yapılacak", "Can Öztürk", -2),
    ("web", "Blog sayfalarında SEO meta etiketleri", "Başlık, açıklama ve Open Graph etiketlerini ekle.", "", "Orta", 3, "IMPROVEMENT", "Yapılacak", "Elif Şahin", 4),
    ("web", "Çerez onay banner'ı", "KVKK uyumlu çerez onay bileşeni.", "Hukuk ekibinin metni bekleniyor.", "Orta", 2, "FEATURE", "Tamamlandı", "Selin Koç", -5),
    ("web", "Görsel optimizasyonu (WebP)", "Tüm ürün görsellerini WebP formatına dönüştür.", "", "Düşük", 2, "IMPROVEMENT", "Tamamlandı", "Mehmet Demir", -3),
    ("web", "Footer bağlantılarının düzeltilmesi", "Kırık sosyal medya bağlantıları güncellenecek.", "", "Düşük", 1, "FIX", "Yapılacak", None, 6),
    ("web", "Erişilebilirlik denetimi (WCAG 2.1)", "Kontrast, klavye gezinimi ve ARIA etiketlerini incele.", "Lighthouse raporunu ekle.", "Orta", 8, "RESEARCH", "Devam Ediyor", "Ayşe Yılmaz", 9),
    ("web", "Stil rehberi dokümantasyonu", "Renk, tipografi ve bileşen kullanım kuralları.", "", "Düşük", 3, "DOCUMENTATION", "Yapılacak", None, 12),
    ("web", "Çoklu dil desteği (TR/EN)", "i18n altyapısı ve dil seçici.", "", "Yüksek", 13, "FEATURE", "Yapılacak", "Mehmet Demir", 20),
    ("mobile", "Biyometrik giriş (Face ID / parmak izi)", "iOS ve Android için biyometrik kimlik doğrulama.", "", "Yüksek", 8, "FEATURE", "Devam Ediyor", "Zeynep Kaya", 2),
    ("mobile", "Android 14'te bildirim izni çökmesi", "İzin isteği reddedildiğinde uygulama kapanıyor.", "Crashlytics #4821", "Yüksek", 5, "BUG", "Devam Ediyor", "Burak Arslan", -1),
    ("mobile", "Karanlık mod desteği", "Sistem temasına uyumlu karanlık mod.", "", "Orta", 5, "FEATURE", "Yapılacak", "Ece Yıldız", 1),
    ("mobile", "Liste ekranında kaydırma performansı", "Uzun listelerde FPS düşüşü giderilecek.", "", "Orta", 3, "IMPROVEMENT", "Tamamlandı", "Emre Aydın", -6),
    ("mobile", "Ödeme ekranında yanlış tutar gösterimi", "Kuruş yuvarlama hatası.", "", "Yüksek", 2, "FIX", "Tamamlandı", "Deniz Çelik", -4),
    ("mobile", "Çevrimdışı mod araştırması", "Yerel önbellek ve senkronizasyon seçeneklerini değerlendir.", "", "Orta", 8, "RESEARCH", "Yapılacak", None, 15),
    ("mobile", "Uygulama içi onboarding akışı", "İlk açılışta 3 adımlı tanıtım ekranları.", "", "Orta", 5, "FEATURE", "Yapılacak", "Emre Aydın", 7),
    ("mobile", "API istemcisi dokümantasyonu", "Mobil ekip için uç nokta ve hata kodu rehberi.", "", "Düşük", 2, "DOCUMENTATION", "Tamamlandı", "Mehmet Demir", -8),
    ("mobile", "Push bildirim zamanlaması", "Kullanıcının saat dilimine göre gönderim.", "", "Orta", 3, "IMPROVEMENT", "Devam Ediyor", "Deniz Çelik", 3),
    ("portal", "Destek talebi oluşturma formu", "Kategori, öncelik ve dosya alanlarıyla yeni talep formu.", "", "Yüksek", 8, "FEATURE", "Devam Ediyor", "Selin Koç", 1),
    ("portal", "Talep listesinde sıralama hatası", "Tarihe göre sıralama ters çalışıyor.", "", "Orta", 2, "BUG", "Yapılacak", "Burak Arslan", -3),
    ("portal", "SLA raporları için araştırma", "Mevcut araçların raporlama yeteneklerini karşılaştır.", "", "Düşük", 5, "RESEARCH", "Tamamlandı", "Zeynep Kaya", -10),
    ("portal", "Sık sorulan sorular sayfası", "En çok gelen 20 soru için içerik.", "", "Düşük", 3, "DOCUMENTATION", "Yapılacak", None, 2),
    ("portal", "Canlı destek widget entegrasyonu", "Sohbet balonu ve çalışma saatleri kontrolü.", "", "Orta", 5, "FEATURE", "Yapılacak", "Ayşe Yılmaz", 10),
    ("portal", "E-posta şablonlarının iyileştirilmesi", "Mobil uyumlu ve marka renklerine uygun şablonlar.", "", "Düşük", 2, "IMPROVEMENT", "Tamamlandı", "Selin Koç", -2),
    ("portal", "Oturum zaman aşımı düzeltmesi", "Kullanıcı 5 dakikada bir çıkış yapıyor.", "", "Yüksek", 3, "FIX", "Devam Ediyor", None, 0),
    ("portal", "Yetkisiz erişim kontrolü", "Başka müşterinin taleplerine URL ile erişilebiliyor.", "Güvenlik ekibine bilgi verildi.", "Yüksek", 5, "BUG", "Yapılacak", "Zeynep Kaya", 5),
]


def is_empty():
    return repo.count_rows("projects") == 0 and repo.count_rows("people") == 0


def seed_if_empty():
    """Veritabanı boşsa ve daha önce demo yüklenmemişse örnek verileri ekler."""
    if repo.get_meta(SEEDED_KEY) or not is_empty():
        return False
    seed()
    return True


def seed(today=None):
    today = today or date.today()
    people = {name: repo.insert_person(name, email, phone) for name, email, phone in PEOPLE}

    projects = {}
    for key, (name, members) in PROJECTS.items():
        projects[key] = repo.insert_project(name)
        for member in members:
            repo.insert_member(projects[key], people[member])

    for key, title, description, note, priority, points, tag, status, assignee, due_in in TASKS:
        repo.insert_task(
            projects[key], title, priority, points, people[assignee] if assignee else None,
            description=description, note=note, tag=tag, status=status,
            due_date=(today + timedelta(days=due_in)).isoformat() if due_in is not None else None,
        )

    repo.set_meta(SEEDED_KEY, today.isoformat())
