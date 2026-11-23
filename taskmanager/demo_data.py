"""Örnek (demo) veriler.

* Uygulama boş bir veritabanıyla ilk kez açıldığında otomatik yüklenir.
* `python seed.py` ile mevcut verileri SİLMEDEN de eklenebilir: aynı e-postaya sahip kişi zaten
  varsa yenisi oluşturulmaz, mevcut kişi kullanılır (şifresine dokunulmaz).
* Demo yalnızca bir kez yüklenir (app_meta.demo_seeded).
* Görev numaraları proje içinde #1'den başlar.
* Teslim tarihleri bugüne göre hesaplanır (yaklaşan / geçmiş görevler).
* Tüm demo kullanıcılarının şifresi DEMO_PASSWORD'dür; yönetici Ayşe Yılmaz'dır.
"""

from datetime import date, datetime, timedelta

from flask import current_app

from . import repository as repo
from .auth import hash_password, verify_password

SEEDED_KEY = "demo_seeded"
DEMO_PASSWORD = "TaskFlow2026"
DEMO_ADMIN_EMAIL = "ayse.yilmaz@example.com"

# (ad, e-posta, telefon, sistem rolü)
PEOPLE = [
    ("Ayşe Yılmaz", DEMO_ADMIN_EMAIL, "+90 532 412 18 07", "admin"),
    ("Mehmet Demir", "mehmet.demir@example.com", "+90 533 287 64 11", "member"),
    ("Zeynep Kaya", "zeynep.kaya@example.com", "+90 535 904 32 58", "member"),
    ("Can Öztürk", "can.ozturk@example.com", "+90 542 610 77 23", "member"),
    ("Elif Şahin", "elif.sahin@example.com", "+90 544 158 90 36", "member"),
    ("Burak Arslan", "burak.arslan@example.com", "+90 505 733 21 49", "member"),
    ("Selin Koç", "selin.koc@example.com", "+90 506 349 85 12", "member"),
    ("Emre Aydın", "emre.aydin@example.com", "+90 507 821 46 90", "member"),
    ("Deniz Çelik", "deniz.celik@example.com", "+90 551 276 03 64", "member"),
    ("Ece Yıldız", "ece.yildiz@example.com", "+90 552 690 14 75", "member"),
]

# Proje türü ve açıklaması (anahtar -> (tür, açıklama)). İlk üye Proje Lideridir.
PROJECT_INFO = {
    "web": ("Web", "Kurumsal web sitesinin yeni marka kimliğine göre yeniden tasarlanması, SEO ve erişilebilirlik iyileştirmeleri."),
    "mobile": ("Mobil", "iOS ve Android uygulamasının 2.0 sürümü: biyometrik giriş, karanlık mod ve performans iyileştirmeleri."),
    "portal": ("Yazılım", "Müşterilerin destek talebi açıp takip edebileceği self-servis destek portalı."),
}

# anahtar: (proje adı, [(üye, proje rolü)])  — ilk sıradaki kişi projeyi oluşturan Yürütücüdür.
PROJECTS = {
    "web": ("Kurumsal Web Sitesi Yenileme", [
        ("Ayşe Yılmaz", "Yürütücü"), ("Mehmet Demir", "Yürütücü"), ("Can Öztürk", "Üye"),
        ("Elif Şahin", "Üye"), ("Selin Koç", "Üye"),
    ]),
    "mobile": ("Mobil Uygulama v2.0", [
        ("Zeynep Kaya", "Yürütücü"), ("Ayşe Yılmaz", "Üye"), ("Burak Arslan", "Üye"), ("Emre Aydın", "Üye"),
        ("Deniz Çelik", "Üye"), ("Ece Yıldız", "Üye"), ("Mehmet Demir", "Üye"),
    ]),
    "portal": ("Müşteri Destek Portalı", [
        ("Selin Koç", "Yürütücü"), ("Ayşe Yılmaz", "Yürütücü"), ("Zeynep Kaya", "Üye"), ("Burak Arslan", "Üye"),
    ]),
}

# (proje, başlık, açıklama, not, önem, puan, etiket, durum, atanan, yürütücü, teslim (bugüne göre gün))
TASKS = [
    ("web", "Ana sayfa hero bölümünü yeniden tasarla", "Yeni marka kimliğine uygun hero alanı ve CTA butonları.", "Figma dosyası tasarım kanalında.", "Yüksek", 5, "FEATURE", "Devam Ediyor", "Ayşe Yılmaz", "Ayşe Yılmaz", 1),
    ("web", "İletişim formu doğrulama hatası", "Telefon alanı boş bırakıldığında form gönderilemiyor.", "", "Yüksek", 3, "BUG", "Yapılacak", "Can Öztürk", "Mehmet Demir", -2),
    ("web", "Blog sayfalarında SEO meta etiketleri", "Başlık, açıklama ve Open Graph etiketlerini ekle.", "", "Orta", 3, "IMPROVEMENT", "Yapılacak", "Elif Şahin", "Ayşe Yılmaz", 4),
    ("web", "Çerez onay banner'ı", "KVKK uyumlu çerez onay bileşeni.", "Hukuk ekibinin metni bekleniyor.", "Orta", 2, "FEATURE", "Tamamlandı", "Selin Koç", "Mehmet Demir", -5),
    ("web", "Görsel optimizasyonu (WebP)", "Tüm ürün görsellerini WebP formatına dönüştür.", "", "Düşük", 2, "IMPROVEMENT", "Tamamlandı", "Mehmet Demir", "Mehmet Demir", -3),
    ("web", "Footer bağlantılarının düzeltilmesi", "Kırık sosyal medya bağlantıları güncellenecek.", "", "Düşük", 1, "FIX", "Yapılacak", None, "Mehmet Demir", 6),
    ("web", "Erişilebilirlik denetimi (WCAG 2.1)", "Kontrast, klavye gezinimi ve ARIA etiketlerini incele.", "Lighthouse raporunu ekle.", "Orta", 8, "RESEARCH", "Devam Ediyor", "Ayşe Yılmaz", "Ayşe Yılmaz", 9),
    ("web", "Stil rehberi dokümantasyonu", "Renk, tipografi ve bileşen kullanım kuralları.", "", "Düşük", 3, "DOCUMENTATION", "Yapılacak", None, "Ayşe Yılmaz", 12),
    ("web", "Çoklu dil desteği (TR/EN)", "i18n altyapısı ve dil seçici.", "", "Yüksek", 13, "FEATURE", "Yapılacak", "Mehmet Demir", "Ayşe Yılmaz", 20),
    ("mobile", "Biyometrik giriş (Face ID / parmak izi)", "iOS ve Android için biyometrik kimlik doğrulama.", "", "Yüksek", 8, "FEATURE", "Devam Ediyor", "Zeynep Kaya", "Zeynep Kaya", 2),
    ("mobile", "Android 14'te bildirim izni çökmesi", "İzin isteği reddedildiğinde uygulama kapanıyor.", "Crashlytics #4821", "Yüksek", 5, "BUG", "Devam Ediyor", "Burak Arslan", "Zeynep Kaya", -1),
    ("mobile", "Karanlık mod desteği", "Sistem temasına uyumlu karanlık mod.", "", "Orta", 5, "FEATURE", "Yapılacak", "Ece Yıldız", "Zeynep Kaya", 1),
    ("mobile", "Liste ekranında kaydırma performansı", "Uzun listelerde FPS düşüşü giderilecek.", "", "Orta", 3, "IMPROVEMENT", "Tamamlandı", "Emre Aydın", "Zeynep Kaya", -6),
    ("mobile", "Ödeme ekranında yanlış tutar gösterimi", "Kuruş yuvarlama hatası.", "", "Yüksek", 2, "FIX", "Tamamlandı", "Deniz Çelik", "Zeynep Kaya", -4),
    ("mobile", "Çevrimdışı mod araştırması", "Yerel önbellek ve senkronizasyon seçeneklerini değerlendir.", "", "Orta", 8, "RESEARCH", "Yapılacak", None, "Zeynep Kaya", 15),
    ("mobile", "Uygulama içi onboarding akışı", "İlk açılışta 3 adımlı tanıtım ekranları.", "", "Orta", 5, "FEATURE", "Yapılacak", "Ayşe Yılmaz", "Zeynep Kaya", 7),
    ("mobile", "API istemcisi dokümantasyonu", "Mobil ekip için uç nokta ve hata kodu rehberi.", "", "Düşük", 2, "DOCUMENTATION", "Tamamlandı", "Mehmet Demir", "Zeynep Kaya", -8),
    ("mobile", "Push bildirim zamanlaması", "Kullanıcının saat dilimine göre gönderim.", "", "Orta", 3, "IMPROVEMENT", "Devam Ediyor", "Deniz Çelik", "Zeynep Kaya", 3),
    ("portal", "Destek talebi oluşturma formu", "Kategori, öncelik ve dosya alanlarıyla yeni talep formu.", "", "Yüksek", 8, "FEATURE", "Devam Ediyor", "Selin Koç", "Selin Koç", 1),
    ("portal", "Talep listesinde sıralama hatası", "Tarihe göre sıralama ters çalışıyor.", "", "Orta", 2, "BUG", "Yapılacak", "Burak Arslan", "Selin Koç", -3),
    ("portal", "SLA raporları için araştırma", "Mevcut araçların raporlama yeteneklerini karşılaştır.", "", "Düşük", 5, "RESEARCH", "Tamamlandı", "Zeynep Kaya", "Ayşe Yılmaz", -10),
    ("portal", "Sık sorulan sorular sayfası", "En çok gelen 20 soru için içerik.", "", "Düşük", 3, "DOCUMENTATION", "Yapılacak", None, "Selin Koç", 2),
    ("portal", "Canlı destek widget entegrasyonu", "Sohbet balonu ve çalışma saatleri kontrolü.", "", "Orta", 5, "FEATURE", "Yapılacak", "Ayşe Yılmaz", "Selin Koç", 10),
    ("portal", "E-posta şablonlarının iyileştirilmesi", "Mobil uyumlu ve marka renklerine uygun şablonlar.", "", "Düşük", 2, "IMPROVEMENT", "Tamamlandı", "Selin Koç", "Ayşe Yılmaz", -2),
    ("portal", "Oturum zaman aşımı düzeltmesi", "Kullanıcı 5 dakikada bir çıkış yapıyor.", "", "Yüksek", 3, "FIX", "Devam Ediyor", None, "Ayşe Yılmaz", 0),
    ("portal", "Yetkisiz erişim kontrolü", "Başka müşterinin taleplerine URL ile erişilebiliyor.", "Güvenlik ekibine bilgi verildi.", "Yüksek", 5, "BUG", "Yapılacak", "Zeynep Kaya", "Selin Koç", 5),
]


def is_empty():
    return repo.count_rows("projects") == 0 and repo.count_rows("people") == 0


def is_seeded():
    return bool(repo.get_meta(SEEDED_KEY))


def seed_if_empty():
    """Veritabanı boşsa ve daha önce demo yüklenmemişse örnek verileri ekler."""
    if is_seeded() or not is_empty():
        return False
    seed()
    return True


def seed(today=None):
    """Örnek verileri ekler. Mevcut hiçbir kaydı silmez veya değiştirmez."""
    today = today or date.today()
    password_hash = hash_password(DEMO_PASSWORD)  # tüm demo hesapları aynı (herkese açık) şifreyi kullanır

    people = {}
    for name, email, phone, role in PEOPLE:
        existing = repo.get_credentials_by_email(email)
        people[name] = existing["id"] if existing else repo.insert_person(
            name, email, phone, password_hash=password_hash, role=role)

    projects = {}
    for key, (name, members) in PROJECTS.items():
        creator, _ = members[0]
        project_type, description = PROJECT_INFO[key]
        projects[key] = repo.insert_project(name, creator_id=people[creator], project_type=project_type,
                                            description=description, leader_id=people[creator])
        for member, role in members[1:]:
            repo.insert_member(projects[key], people[member], role)

    for key, title, description, note, priority, points, tag, status, assignee, lead, due_in in TASKS:
        repo.insert_task(
            projects[key], title, priority, points, people[assignee] if assignee else None,
            description=description, note=note, tag=tag, status=status,
            lead_person_id=people[lead] if lead else None,
            due_date=(today + timedelta(days=due_in)).isoformat() if due_in is not None else None,
        )

    repo.set_meta(SEEDED_KEY, today.isoformat())
    seed_extras(today)


# ---------------------------------------------------------------- extras (v4)
EXTRAS_KEY = "demo_extras_seeded"

# (proje, sütun adı, temel durum, renk, sütuna taşınacak görev başlığı)
EXTRA_COLUMNS = [
    ("mobile", "Test", "Devam Ediyor", "#EDE9FE", "Push bildirim zamanlaması"),
    ("web", "İncele", "Devam Ediyor", "#E0F2FE", None),
]

SUBTASKS = {
    "Biyometrik giriş (Face ID / parmak izi)": [("iOS Face ID entegrasyonu", True), ("Android BiometricPrompt", True),
                                                ("Yedek PIN akışı", False), ("Güvenlik testi", False)],
    "Ana sayfa hero bölümünü yeniden tasarla": [("Figma tasarımının onayı", True), ("Responsive kırılımlar", False),
                                                ("CTA buton animasyonları", False)],
    "Destek talebi oluşturma formu": [("Form alanları", True), ("Dosya yükleme", True), ("Doğrulama mesajları", False)],
    "Erişilebilirlik denetimi (WCAG 2.1)": [("Kontrast taraması", True), ("Klavye ile gezinme", False),
                                            ("Ekran okuyucu testi", False)],
}

# (sahip, başlık, içerik, renk, sütun)
NOTES = [
    ("Ayşe Yılmaz", "Sprint retrosu", "Neler iyi gitti / neler geliştirilmeli başlıklarıyla 30 dk.", "purple", "Fikirler"),
    ("Ayşe Yılmaz", "Bülten fikri", "Aylık ürün güncellemelerini müşterilere e-posta ile duyuralım.", "yellow", "Fikirler"),
    ("Ayşe Yılmaz", "Bütçe tablosunu güncelle", "Q4 lisans giderleri eklenecek.", "orange", "Yapılacaklar"),
    ("Ayşe Yılmaz", "Mehmet ile 1:1", "Kariyer hedefleri ve eğitim bütçesi.", "blue", "Yapılacaklar"),
    ("Ayşe Yılmaz", "Tasarım sistemi dokümanı", "Renk ve tipografi bölümleri tamamlandı.", "green", "Tamamlananlar"),
    ("Zeynep Kaya", "Mağaza ekran görüntüleri", "2.0 sürümü için yeni ekran görüntüleri hazırlanacak.", "pink", "Yapılacaklar"),
]

# (proje veya None, başlık, tür, gün farkı, başlangıç saati, süre (dk), yer, düzenleyen, davetliler)
EVENTS = [
    ("web", "Haftalık web ekibi toplantısı", "Toplantı", 1, "10:00", 45, "Toplantı Odası 2", "Ayşe Yılmaz",
     ["Mehmet Demir", "Can Öztürk", "Elif Şahin", "Selin Koç"]),
    ("mobile", "2.0 sürüm planlaması", "Toplantı", 2, "14:00", 60, "https://meet.example.com/mobil", "Zeynep Kaya",
     ["Ayşe Yılmaz", "Burak Arslan", "Emre Aydın", "Deniz Çelik", "Ece Yıldız"]),
    ("portal", "Müşteri geri bildirim değerlendirmesi", "Toplantı", 4, "11:30", 30, "", "Selin Koç",
     ["Ayşe Yılmaz", "Zeynep Kaya"]),
    (None, "Şirket içi eğitim: Erişilebilirlik", "Etkinlik", 6, "15:00", 90, "Konferans salonu", "Ayşe Yılmaz",
     ["Elif Şahin", "Can Öztürk", "Deniz Çelik"]),
]

# (proje anahtarı veya ("dm", kişi1, kişi2), gönderen, mesaj)
MESSAGES = [
    ("web", "Ayşe Yılmaz", "Herkese merhaba! Hero tasarımı için Figma linkini kanala ekledim."),
    ("web", "Mehmet Demir", "Teşekkürler, WebP dönüşümleri tamamlandı."),
    ("web", "Can Öztürk", "İletişim formu hatasına bugün bakıyorum."),
    ("mobile", "Zeynep Kaya", "Biyometrik giriş testlerine yarın başlıyoruz."),
    ("mobile", "Burak Arslan", "Android 14 bildirim çökmesi için düzeltme PR'ı hazır."),
    ("portal", "Selin Koç", "Destek formunda dosya yükleme tamam, doğrulama mesajları kaldı."),
    (("dm", "Ayşe Yılmaz", "Mehmet Demir"), "Mehmet Demir", "Ayşe Hanım, çoklu dil desteği için tahmini 2 sprint diyebiliriz."),
    (("dm", "Ayşe Yılmaz", "Mehmet Demir"), "Ayşe Yılmaz", "Harika, planlamaya ekliyorum. Teşekkürler!"),
]


def _demo_ids():
    """Demo kişilerinin ve projelerinin kimlikleri (yalnızca demo verisi gerçekten varsa)."""
    from .database import get_db

    db = get_db()
    people = {}
    for name, email, _phone, _role in PEOPLE:
        row = db.execute("SELECT id FROM people WHERE email = ? AND is_active = 1", (email,)).fetchone()
        if row:
            people[name] = row["id"]
    projects = {}
    for key, (name, members) in PROJECTS.items():
        creator = people.get(members[0][0])
        row = db.execute(
            "SELECT p.id FROM projects p JOIN project_members pm ON pm.project_id = p.id "
            "WHERE p.name = ? AND pm.person_id = ? ORDER BY p.id LIMIT 1",
            (name, creator),
        ).fetchone() if creator else None
        if row:
            projects[key] = row["id"]
    return people, projects


def seed_extras(today=None):
    """Yeni özellikler için örnek veriler (bir kez). Mevcut kayıtları silmez; yalnızca demo projelerine
    ve demo kişilerine ekleme yapar. Demo verisi yoksa hiçbir şey yapmaz."""
    if repo.get_meta(EXTRAS_KEY):
        return False
    today = today or date.today()
    people, projects = _demo_ids()
    if not people or not projects:
        return False
    from .database import get_db

    db = get_db()
    with db:
        for key, (project_type, description) in PROJECT_INFO.items():
            if key in projects:
                db.execute("UPDATE projects SET project_type = ?, description = ? WHERE id = ? AND description = ''",
                           (project_type, description, projects[key]))
                leader = people.get(PROJECTS[key][1][0][0])
                db.execute("UPDATE projects SET leader_id = ? WHERE id = ? AND leader_id IS NULL", (leader, projects[key]))

    for key, name, status, color, task_title in EXTRA_COLUMNS:
        if key not in projects:
            continue
        exists = db.execute("SELECT id FROM project_columns WHERE project_id = ? AND name = ?", (projects[key], name)).fetchone()
        column_id = exists["id"] if exists else repo.insert_column(projects[key], name, status, color)
        if task_title:
            task = db.execute("SELECT id FROM tasks WHERE project_id = ? AND title = ?", (projects[key], task_title)).fetchone()
            if task:
                repo.move_task(task["id"], status, column_id)

    for title, items in SUBTASKS.items():
        task = db.execute(
            f"SELECT id FROM tasks WHERE title = ? AND project_id IN ({','.join('?' * len(projects))})",
            (title, *projects.values()),
        ).fetchone()
        if task and not repo.list_subtasks(task["id"]):
            for sub, done in items:
                sid = repo.insert_subtask(task["id"], sub)
                if done:
                    repo.update_subtask(sid, sub, True)

    for owner, title, content, color, status in NOTES:
        if owner in people:
            repo.insert_note(people[owner], title, content, color, status)

    for key, title, kind, day, start, minutes, location, organizer, invitees in EVENTS:
        if organizer not in people or (key and key not in projects):
            continue
        h, m = map(int, start.split(":"))
        begin = datetime.combine(today + timedelta(days=day), datetime.min.time()).replace(hour=h, minute=m)
        end = begin + timedelta(minutes=minutes)
        repo.insert_event({
            "title": title, "description": "", "kind": kind, "location": location,
            "start_at": begin.strftime("%Y-%m-%dT%H:%M"), "end_at": end.strftime("%Y-%m-%dT%H:%M"),
            "project_id": projects.get(key) if key else None, "created_by": people[organizer],
        }, [people[n] for n in invitees if n in people])

    for target, sender, body in MESSAGES:
        if sender not in people:
            continue
        if isinstance(target, tuple):
            _, a, b = target
            if a not in people or b not in people:
                continue
            cid = repo.get_or_create_dm(people[a], people[b])
        else:
            if target not in projects:
                continue
            cid = repo.project_conversation_id(projects[target])
        repo.insert_message(cid, people[sender], body)

    repo.set_meta(EXTRAS_KEY, today.isoformat())
    return True


def login_hint():
    """Giriş ekranında gösterilecek demo hesap bilgisi; demo şifresi değiştirildiyse gösterilmez."""
    if not current_app.config.get("SHOW_DEMO_LOGIN_HINT") or not is_seeded():
        return None
    creds = repo.get_credentials_by_email(DEMO_ADMIN_EMAIL)
    if not creds or not verify_password(creds["password_hash"], DEMO_PASSWORD):
        return None
    return {"email": DEMO_ADMIN_EMAIL, "password": DEMO_PASSWORD}
