# Proje ve Görev Yönetim Sistemi

Ekiplerin proje bazında görevleri **Kanban panosunda** takip ettiği, sade ve kurumsal görünümlü
bir proje/görev yönetim uygulaması.

- **Sunucu:** Python + Flask (tek uygulama, ek servis yok)
- **Veritabanı:** SQLite (CHECK, UNIQUE, FOREIGN KEY kısıtları; sürümlü şema geçişi)
- **Arayüz:** HTML + CSS + JavaScript ES modülleri (framework yok), `fetch` ile REST JSON API
- **E-posta:** Python `smtplib` (SMTP) + uygulama içi zamanlayıcı

## Özellikler

| Alan | Neler var |
|---|---|
| Projeler | Oluşturma, yeniden adlandırma, silme (onay penceresiyle; görevler, bildirim kayıtları ve üyelikler birlikte silinir, kişiler kalır) |
| Kişiler | Ekleme / düzenleme / silme, arama; Ad Soyad, e-posta, telefon. E-posta benzersizliği **büyük/küçük harfe duyarlı** (`Ali@x.com` ≠ `ali@x.com`) |
| Proje üyeleri | Üye ekleme/çıkarma, "Kişileri Göster" modalı, "+" ile yeni kişi. Üyenin üzerine gelince görev istatistikleri (toplam görev, kazanılan puan, tamamlanan, devam eden, geciken) |
| Görevler | Başlık, açıklama, not, atanacak kişi, son teslim tarihi, puan (1-2-3-5-8-13), önem, etiket (FEATURE, FIX, BUG, IMPROVEMENT, RESEARCH, DOCUMENTATION). Düzenleme ve silme. `#1, #2…` numaraları silinse bile tekrar kullanılmaz |
| Kanban | Sürükle-bırak (fare + dokunmatik), hedef sütun vurgusu, otomatik kaydırma; kart menüsünden de durum değiştirilebilir. Değişiklik anında veritabanına kaydedilir |
| Pano | Toplam açık iş, devam eden, tamamlanan ve atanmamış iş **sayıları**; arama, kişi ve etiket filtreleri |
| Teslim tarihi | Gecikmiş (kırmızı), bugün/yakın (sarı) vurgusu; **1 gün önce** atanan kişiye otomatik e-posta |
| Arayüz | Daraltılabilir sidebar (ikon + tooltip, tercih hatırlanır), mobilde açılır menü, özel dropdown'lar, modal/onay pencereleri, yükleniyor/başarı/hata bildirimleri, responsive |

## Kurulum ve Çalıştırma

Gereksinim: Python 3.10+

```bash
python -m venv .venv
# Windows (PowerShell):   .venv\Scripts\Activate.ps1
# macOS / Linux:          source .venv/bin/activate
pip install -r requirements.txt
python run.py
```

Tarayıcıda **http://127.0.0.1:5000** adresini açın.

- Veritabanı `instance/taskmanager.sqlite3` konumunda otomatik oluşturulur.
- **Boş** bir veritabanıyla ilk açılışta örnek veriler (10 kişi, 3 proje, 26 görev) otomatik yüklenir.
  Veritabanında zaten veri varsa hiçbir şey eklenmez.
- Örnek verileri sonradan görmek için: `python seed.py --reset` (mevcut veritabanı önce
  `instance/taskmanager.backup-<tarih>.sqlite3` olarak yedeklenir).
- Eski sürümle oluşturulmuş veritabanları ilk açılışta **verileri korunarak** yeni şemaya yükseltilir.

## E-posta Hatırlatmaları

`python run.py` ile birlikte arka planda bir zamanlayıcı başlar ve varsayılan olarak 5 dakikada bir
**son teslim tarihi yarın olan** görevleri tarar. Tarayıcının açık olması gerekmez.

- Yalnızca **atanmış** ve **tamamlanmamış** görevler için gönderilir.
- Her gönderim `task_notifications` tablosuna kaydedilir (gönderildi / başarısız / gönderiliyor,
  deneme sayısı, hata mesajı). Aynı görev + aynı teslim tarihi için hatırlatma **bir kez** gönderilir;
  teslim tarihi değişirse yeni tarih için yeniden gönderilir.
- Başarısız gönderimler loglanır ve en fazla `REMINDER_MAX_ATTEMPTS` kez yeniden denenir.
- Kayıtlar arayüzde **Bildirimler** menüsünden görülebilir; "Şimdi kontrol et" ile tarama elle tetiklenebilir.

**SMTP ayarı:** `.env.example` dosyasını `.env` olarak kopyalayıp `SMTP_HOST`, `SMTP_PORT`,
`SMTP_USERNAME`, `SMTP_PASSWORD`, `MAIL_FROM` değerlerini girin (ör. Gmail için uygulama şifresi).
`SMTP_HOST` boşsa uygulama **konsol modunda** çalışır: e-postalar gönderilmez, içerikleri
`instance/taskmanager.log` dosyasına yazılır.

Sunucu sürekli açık değilse taramayı işletim sisteminin zamanlayıcısından da çalıştırabilirsiniz:

```bash
flask --app taskmanager send-reminders            # bir kez tara ve gönder
flask --app taskmanager send-reminders --date 2026-11-20   # test: o günü "bugün" say
```

## Testler

```bash
pytest                       # 91 birim/API testi (iş kuralları, geçiş, bildirimler)
```

Gerçek tarayıcıyla uçtan uca arayüz testleri (sistemdeki Microsoft Edge kullanılır):

```bash
pip install -r requirements-dev.txt
# PowerShell:  $env:RUN_E2E = "1"; pytest tests/e2e -v
# bash:        RUN_E2E=1 pytest tests/e2e -v
```

E2E testleri proje CRUD, kişi CRUD ve harfe duyarlı e-posta, görev oluşturma (not, etiket, tarih),
atama/atamayı kaldırma, fare ve dokunmatik sürükle-bırak, istatistiklerin güncellenmesi, üye
popover verileri, bildirim gönderimi, sidebar daraltma ve mobil görünümü kapsar. Ekran görüntüleri
`tests/e2e/screenshots/` klasörüne kaydedilir.

## Proje Yapısı

```
├── run.py                      # Sunucu + hatırlatma zamanlayıcısı
├── seed.py                     # Örnek veri yükleme (--reset ile yedekleyip sıfırlar)
├── .env.example                # SMTP ve zamanlayıcı ayarları
├── taskmanager/
│   ├── __init__.py             # Uygulama fabrikası, yapılandırma, loglama
│   ├── routes.py               # REST JSON API
│   ├── services.py             # İş kuralları ve doğrulama
│   ├── notifications.py        # E-posta gönderimi, zamanlayıcı, CLI komutu
│   ├── demo_data.py            # Örnek veriler
│   ├── repository.py           # SQL sorguları
│   ├── database.py             # Bağlantı ve sürümlü şema geçişi
│   ├── schema.sql
│   ├── templates/index.html
│   └── static/
│       ├── style.css           # Tasarım token'ları ve bileşen stilleri
│       └── js/
│           ├── app.js          # Durum yönetimi ve ekran bölümleri
│           ├── board.js        # Kanban + sürükle-bırak
│           ├── forms.js        # Proje / kişi / görev formları
│           ├── ui.js           # Toast, modal, onay, dropdown, menü, tooltip, popover
│           ├── api.js          # API istemcisi
│           ├── validation.js   # İstemci tarafı doğrulama
│           ├── dom.js          # DOM, ikon, avatar, tarih yardımcıları
│           └── constants.js
└── tests/                      # pytest + tests/e2e (Playwright)
```

## API

Hatalarda `{"error": "...", "field": "<hatalı alan>"}` döner (400 doğrulama, 404 bulunamadı, 409 çakışma).

| Yöntem | Uç nokta | Açıklama |
|---|---|---|
| GET / POST | `/api/projects` | Projeleri listele / oluştur `{name}` |
| GET / PUT / DELETE | `/api/projects/<id>` | Proje getir / yeniden adlandır / sil |
| GET / POST | `/api/people` | Kişileri listele / ekle `{name, email, phone?}` |
| PUT / DELETE | `/api/people/<id>` | Kişiyi güncelle / sil (görevleri atanmamış olur) |
| GET / POST | `/api/projects/<id>/members` | Üyeleri listele / ekle `{person_id}` |
| DELETE | `/api/projects/<id>/members/<person_id>` | Üyeyi çıkar (bu projedeki görevleri atanmamış olur) |
| GET | `/api/projects/<id>/tasks` | Görevler + `stats` + üye istatistikleri (`members`) + `workload` |
| POST | `/api/projects/<id>/tasks` | Görev oluştur `{title, description, note, priority, effort_points, tag, due_date, assigned_person_id}` |
| PUT / DELETE | `/api/tasks/<id>` | Görevi güncelle (kısmi) / sil |
| PUT | `/api/tasks/<id>/status` | Durum `{status}` (sürükle-bırak bunu kullanır) |
| PUT | `/api/tasks/<id>/assignee` | Atama `{assigned_person_id}` (`null` = atanmamış) |
| GET / POST | `/api/notifications`, `/api/notifications/run` | Bildirim kayıtları / taramayı elle çalıştır |

## İş Kuralları

- Proje adı 1–100, görev başlığı 1–150 karakter (trim sonrası); açıklama ≤ 2000, not ≤ 1000.
- Kişi adı ve e-posta zorunlu; e-posta formatı kontrol edilir ve **harfe duyarlı** benzersizdir.
  Telefon isteğe bağlıdır; girilirse 10–15 hane olmalıdır.
- Aynı kişi bir projeye iki kez eklenemez. Görev yalnızca proje üyesine atanabilir veya atanmamış kalır.
- Yeni görev her zaman **Yapılacak** durumunda başlar. Puan yalnızca 1, 2, 3, 5, 8, 13.
- Son teslim tarihi geçmiş bir gün olamaz (zaten gecikmiş bir görevin tarihi değiştirilmeden düzenlenebilir).
- **Açık iş** = Yapılacak + Devam Ediyor durumundaki görevler. Üyenin **kazanılan puanı** tamamladığı
  görevlerin puan toplamı; **açık iş yükü** tamamlanmamış görevlerinin puan toplamıdır.
- **Geciken görev** = teslim tarihi bugünden önce olan ve tamamlanmamış görev.

## Kapsam Dışı

Kullanıcı girişi ve yetkilendirme, dosya ekleri.
