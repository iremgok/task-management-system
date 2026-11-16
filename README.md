# Proje ve Görev Yönetim Sistemi

Ders uygulaması için hazırlanmış basit bir proje ve görev yönetim sistemi.
Ekip üyeleri proje bazında görevleri **Kanban panosu** üzerinde takip eder,
görev durumlarını butonlarla değiştirir ve kişilerin **açık iş yükünü** izler.

- **Sunucu:** Python + Flask (tek uygulama, ek servis yok)
- **Veritabanı:** SQLite (CHECK, UNIQUE ve FOREIGN KEY kısıtlarıyla)
- **Arayüz:** HTML, CSS, JavaScript (framework yok, `fetch` ile REST JSON API), renkli ve responsive

---

## Kurulum ve Çalıştırma

Gereksinim: Python 3.10 veya üzeri.

```bash
# 1) Sanal ortam oluşturun
python -m venv .venv

# 2) Sanal ortamı etkinleştirin
#    Windows (PowerShell):
.venv\Scripts\Activate.ps1
#    macOS / Linux:
source .venv/bin/activate

# 3) Bağımlılıkları yükleyin
pip install -r requirements.txt

# 4) (İsteğe bağlı) Örnek verileri yükleyin
python seed.py

# 5) Uygulamayı başlatın
python run.py
```

Tarayıcıda **http://127.0.0.1:5000** adresini açın.

Veritabanı dosyası ilk çalıştırmada otomatik olarak `instance/taskmanager.sqlite3`
konumunda oluşturulur. Farklı bir konum için `TASKMANAGER_DB` ortam değişkenini kullanabilirsiniz.
Sıfırdan başlamak için bu dosyayı silmeniz yeterlidir.

### Testleri çalıştırma

```bash
pytest
```

Testler her seferinde geçici bir veritabanı kullanır; asıl verilerinize dokunmaz.

---

## Kullanım

1. Sol panelde **Projeler** bölümünden yeni bir proje oluşturun.
2. **Kişiler** bölümünden ad ve e-posta ile kişi kaydedin.
3. **Proje Üyeleri** bölümünden seçili projeye kişileri üye olarak ekleyin.
4. **Yeni Görev** formuyla başlık, önem, puan ve (isteğe bağlı) atanan kişiyi seçip görev oluşturun.
   Görev her zaman **Yapılacak** sütununda başlar.
5. Kart üzerindeki renkli butonlarla görevi sütunlar arasında taşıyın
   (Yapılacak ⇄ Devam Ediyor ⇄ Tamamlandı). Kart üzerindeki açılır listeden
   atanan kişiyi değiştirebilir veya görevi atanmamış bırakabilirsiniz.
6. Üstteki **Açık İş Yükü** kartları her işlemden sonra otomatik güncellenir.

---

## Proje Yapısı

```
task-management-system/
├── run.py                    # Geliştirme sunucusunu başlatır
├── seed.py                   # Örnek veri yükler
├── requirements.txt
├── README.md
├── taskmanager/
│   ├── __init__.py           # Flask uygulama fabrikası (create_app)
│   ├── routes.py             # REST JSON API uç noktaları
│   ├── services.py           # İş mantığı: doğrulamalar ve iş yükü hesabı
│   ├── repository.py         # Veri erişimi: SQL sorguları
│   ├── database.py           # SQLite bağlantı yönetimi ve şema kurulumu
│   ├── schema.sql            # Tablolar ve kısıtlar
│   ├── templates/index.html  # Tek sayfalık arayüz
│   └── static/
│       ├── style.css         # Renkli, responsive tasarım
│       └── app.js            # Kanban panosu ve formlar (fetch API)
└── tests/
    ├── conftest.py
    └── test_app.py           # Belgedeki senaryolar ve iş kuralı testleri
```

### Mimari katmanlar

| Katman | Dosyalar | Sorumluluk |
|---|---|---|
| Arayüz | `templates/index.html`, `static/` | Kanban panosu ve formları çizer, girdileri trim eder, `fetch` ile API'ye istek atar |
| İş Mantığı | `routes.py`, `services.py` | İstekleri karşılar, iş kurallarını doğrular, iş yükünü hesaplar, JSON döner |
| Veri Erişimi | `repository.py`, `database.py`, `schema.sql` | Bağlantıyı yönetir, SELECT / INSERT / UPDATE sorgularını çalıştırır |

---

## Veritabanı

| Tablo | Alanlar ve kısıtlar |
|---|---|
| `projects` | `id` PK, `name` NOT NULL, `CHECK(length(trim(name)) BETWEEN 1 AND 100)` |
| `people` | `id` PK, `name` NOT NULL, `email` NOT NULL **UNIQUE** (büyük/küçük harf duyarsız) |
| `project_members` | `id` PK, `project_id` FK → projects, `person_id` FK → people, **UNIQUE(project_id, person_id)** |
| `tasks` | `id` PK, `project_id` FK NOT NULL, `title` `CHECK(1–150)`, `priority` `CHECK IN ('Düşük','Orta','Yüksek')`, `status` `CHECK IN ('Yapılacak','Devam Ediyor','Tamamlandı')`, `effort_points` `CHECK IN (1,2,3,5,8,13)`, `assigned_person_id` FK → people, **NULL olabilir** |

Yabancı anahtar kontrolü her bağlantıda `PRAGMA foreign_keys = ON` ile açılır.

---

## API

Tüm uç noktalar JSON alır ve döner. Hatalı isteklerde `{"error": "açıklama"}` döner.

| Yöntem | Uç nokta | Açıklama | Hata kodları |
|---|---|---|---|
| GET | `/api/projects` | Projeleri üye ve açık görev sayılarıyla listeler | |
| POST | `/api/projects` | Proje oluşturur. Gövde: `{"name": "..."}` | 400 |
| GET | `/api/people` | Kişileri listeler | |
| POST | `/api/people` | Kişi kaydeder. Gövde: `{"name": "...", "email": "..."}` | 400, 409 (e-posta kayıtlı) |
| GET | `/api/projects/<id>/members` | Projenin üyelerini listeler | 404 |
| POST | `/api/projects/<id>/members` | Üye ekler. Gövde: `{"person_id": 1}` | 404, 409 (zaten üye) |
| GET | `/api/projects/<id>/tasks` | Görevler ve açık iş yükü özeti | 404 |
| POST | `/api/projects/<id>/tasks` | Görev oluşturur. Gövde: `{"title", "priority", "effort_points", "assigned_person_id"}` | 400, 404 |
| PUT | `/api/tasks/<id>/status` | Durumu günceller. Gövde: `{"status": "Devam Ediyor"}` | 400, 404 |
| PUT | `/api/tasks/<id>/assignee` | Atanan kişiyi değiştirir (atanmamış için `null`). Gövde: `{"assigned_person_id": 2}` | 400, 404 |

`/api/projects/<id>/tasks` örnek yanıtı:

```json
{
  "project": {"id": 1, "name": "Web Sitesi Yenileme"},
  "tasks": [
    {"id": 1, "project_id": 1, "title": "Ana sayfa taslağını hazırla", "priority": "Orta",
     "status": "Yapılacak", "effort_points": 3, "assigned_person_id": 1, "assigned_person_name": "Ayşe Yılmaz"}
  ],
  "workload": {
    "members": [{"person_id": 1, "name": "Ayşe Yılmaz", "open_points": 8, "open_task_count": 2}],
    "unassigned_open_points": 2,
    "unassigned_open_task_count": 1,
    "total_open_points": 23
  }
}
```

---

## İş Kuralları

- Proje adı ve görev başlığı **trim edildikten sonra** değerlendirilir: proje adı 1–100, görev başlığı 1–150 karakter. Kayıtta temizlenmiş hali saklanır.
- Kişi adı ve e-postası zorunludur, e-posta sistem genelinde benzersizdir (`Ali@x.com` ile `ali@x.com` aynı kabul edilir).
- Aynı kişi aynı projeye ikinci kez eklenemez (veritabanındaki bileşik UNIQUE kısıtı).
- Görev yalnızca **projenin üyelerinden birine** atanabilir ya da atanmamış bırakılabilir; en fazla bir kişiye atanır.
- Yeni görev her zaman **Yapılacak** durumunda başlar (istemci başka durum gönderse bile).
- İş yükü puanı zorunludur ve yalnızca **1, 2, 3, 5, 8, 13** olabilir. Hem Flask hem veritabanı CHECK kısıtı kontrol eder.

### Açık iş yükü hesabı

Bir kişinin seçili projedeki **Yapılacak** ve **Devam Ediyor** durumundaki görevlerinin puan toplamıdır.
**Tamamlandı** görevler dahil edilmez. Atanmamış görevlerin açık puanı ayrı bir metrik olarak gösterilir.

Örnek: Ayşe'nin 3 (Yapılacak), 5 (Devam Ediyor) ve 8 (Tamamlandı) puanlık görevleri varsa
açık iş yükü **3 + 5 = 8** puandır. 5 puanlık görev tamamlanınca **3** puana düşer.

---

## Test Senaryoları

`tests/test_app.py` belgedeki tüm senaryoları kapsar:

| Senaryo | Beklenen | Test |
|---|---|---|
| Görev üye olan Ayşe'ye atanıyor | Başarılı | `test_assign_task_to_member_succeeds` |
| Görev üye olmayan Zeynep'e atanıyor | Hata (400) | `test_assign_task_to_non_member_fails` |
| Görev atanmamış bırakılıyor | Başarılı, `assigned_person_id` NULL | `test_unassigned_task_keeps_null` |
| Mehmet aynı projeye tekrar ekleniyor | Hata (409) | `test_duplicate_membership_fails`, `test_db_unique_membership_constraint` |
| Göreve 4 puan giriliyor | Hata (400) | `test_effort_points_4_fails`, `test_db_check_rejects_invalid_effort` |
| Ayşe: 3 Yapılacak, 5 Devam Ediyor, 8 Tamamlandı | Açık iş yükü 8 | `test_open_workload_excludes_done` |
| Ayşe'nin 5 puanlık görevi tamamlanıyor | Açık iş yükü 3 | `test_open_workload_excludes_done` |

Bunlara ek olarak trim/uzunluk sınırları, e-posta benzersizliği, geçersiz durum ve önem değerleri,
proje bazlı iş yükü ayrımı ve atanmamış görev metriği de test edilir.

---

## Kapsam Dışı

Kullanıcı girişi ve yetkilendirme, bildirimler, dosya ekleri, sürükle-bırak ve proje/kişi silme
bu sürümde bilinçli olarak yer almaz.
