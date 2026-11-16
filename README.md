# TaskFlow — Proje ve Görev Yönetim Sistemi

Ekiplerin proje bazında görevleri **Kanban panosunda** takip ettiği, kullanıcı girişli, sade ve kurumsal
görünümlü bir proje/görev yönetim uygulaması.

- **Sunucu:** Python + Flask (tek uygulama, ek servis yok)
- **Veritabanı:** SQLite (CHECK, UNIQUE, FOREIGN KEY kısıtları, tetikleyiciler; sürümlü şema geçişi)
- **Arayüz:** HTML + CSS + JavaScript ES modülleri (framework yok), `fetch` ile REST JSON API
- **Güvenlik:** scrypt ile hash'lenmiş şifreler, imzalı HttpOnly oturum çerezi, CSRF başlık kontrolü,
  giriş denemesi sınırlama, proje bazlı yetkilendirme

## Hızlı Başlangıç

Gereksinim: Python 3.10+

```bash
python -m venv .venv
# Windows (PowerShell):   .venv\Scripts\Activate.ps1
# macOS / Linux:          source .venv/bin/activate
pip install -r requirements.txt
python run.py
```

Tarayıcıda **http://127.0.0.1:5000** adresini açın; giriş ekranı gelir.

| Demo hesabı | E-posta | Şifre |
|---|---|---|
| Yönetici | `ayse.yilmaz@example.com` | `TaskFlow2026` |
| Kullanıcı (ör.) | `can.ozturk@example.com` | `TaskFlow2026` |

Tüm demo kullanıcılarının şifresi `TaskFlow2026`'dır. Giriş ekranındaki **"Bilgileri doldur"** butonu demo
yönetici bilgilerini doldurur (demo şifresi değiştirildiğinde bu ipucu otomatik gizlenir).

## Örnek Veriler

- **Boş** bir veritabanıyla ilk açılışta otomatik yüklenir: 10 kullanıcı, 3 proje, 26 görev; görevler üç
  duruma, farklı etiketlere, atanmış/atanmamış ve yaklaşan/geçmiş teslim tarihlerine dağıtılmıştır.
- `python seed.py` — örnek verileri **mevcut verileri silmeden** ekler (aynı e-postalı kişi varsa yenisini
  oluşturmaz). Demo yalnızca bir kez yüklenir.
- `python seed.py --reset` — mevcut veritabanını `instance/taskmanager.backup-<tarih>.sqlite3` olarak
  yedekler ve sıfırdan örnek verilerle oluşturur.
- Eski sürümlerle oluşturulmuş veritabanları ilk açılışta **verileri korunarak** yükseltilir.

## Kullanıcılar ve Yetkiler

| Rol | Ne yapabilir |
|---|---|
| **Yönetici** (sistem) | Kullanıcı ekler, kullanıcı bilgilerini / rolünü / şifresini düzenler |
| **Kullanıcı** (sistem) | Kendi hesabını yönetir, proje oluşturur |
| **Yürütücü** (proje) | Projeyi düzenler, üye ekler/çıkarır, üye rollerini değiştirir, görev yürütücüsü olarak seçilebilir |
| **Üye** (proje) | Projenin görevlerini görür, oluşturur, düzenler, sürükleyip taşır ve siler |

- Kullanıcı **yalnızca üyesi olduğu projeleri** görür. Üyesi olmadığı bir projeye (URL ile bile) erişemez;
  sunucu bu durumda projenin varlığını açığa çıkarmamak için 404 döner.
- Projeyi oluşturan kişi otomatik olarak projenin **Yürütücüsü** olur. Projede en az bir Yürütücü kalmalıdır.
- Giriş ekranından hesap oluşturulabilir (`ALLOW_REGISTRATION=false` ile kapatılabilir). Sistemde hiç
  yönetici yoksa ilk oluşturulan hesap yönetici olur.
- Eski sürümden kalan kişilerin şifresi yoktur; yönetici **Kişiler → Düzenle** ekranından şifre tanımlayarak
  bu kişilerin giriş yapmasını sağlar.
- **Bu sürümde proje ve kişi silme yoktur** (arayüzde buton, API'de uç nokta bulunmaz). Görev silinebilir.

## Özellikler

| Alan | Neler var |
|---|---|
| Giriş / hesap | E-posta + şifre ile giriş, hesap oluşturma, anlaşılır hata mesajları, oturum süresi dolunca girişe yönlendirme, çıkış |
| Hesabım | Profil fotoğrafı yükleme/kaldırma (PNG, JPEG, WEBP, GIF; ≤ 2 MB), ad soyad, e-posta, telefon düzenleme, şifre değiştirme (diğer cihazlardaki oturumlar kapanır) |
| Üzerimdeki Projeler | Giriş sonrası ana ekran: proje adı, rolünüz, proje yürütücü(ler)i, toplam / devam eden / tamamlanan görev sayısı, ilerleme |
| Görevler | Başlık, açıklama, not, **proje yürütücüsü**, atanacak kişi, son teslim tarihi, iş yükü puanı, önem, etiket. Düzenleme ve onaylı silme |
| Kanban | YAPILACAK / DEVAM EDİYOR / TAMAMLANDI; soft mavi-gri, amber ve yeşil sütunlar; fare ve dokunmatik sürükle-bırak; durum anında veritabanına kaydedilir |
| İstatistikler | Toplam açık iş, devam eden, tamamlanan, atanmamış iş sayıları ve puan karşılıkları; üye başına açık iş yükü |
| Bildirimler | Teslim tarihinden 1 gün önce atanan kişiye otomatik e-posta (tekrar gönderilmez, gönderim kayıtları tutulur) |
| Sidebar | İkon butonuyla daraltılıp genişletilir (tercih hatırlanır), daraltılmışken ikon + tooltip; mobilde açılır menü |

## İş Kuralları

- **Proje adı** 1–100, **görev başlığı** 1–150 karakter; baştaki/sondaki boşluklar temizlenir, yalnızca boşluktan
  oluşan değerler reddedilir. Kontrol arayüzde, sunucuda ve veritabanı `CHECK` kısıtında yapılır.
- **İş yükü puanı** saat değildir; yalnızca **1, 2, 3, 5, 8, 13** (arayüzde yalnızca bu seçenekler, sunucuda
  doğrulama, veritabanında `CHECK`). 4, 6, 10 gibi değerler reddedilir.
- **E-posta benzersizliği büyük/küçük harfe duyarlıdır:** `Ali@x.com` ve `ali@x.com` iki ayrı kayıttır
  (veritabanında BINARY karşılaştırmalı `UNIQUE`). Girişte e-posta birebir aynı yazımla kullanılmalıdır.
- **Proje üyeliği:** `UNIQUE(project_id, person_id)`; aynı kişi bir projeye iki kez eklenemez, farklı projelerde
  yer alabilir.
- **Görev ataması:** en fazla bir kişi (`assigned_person_id`, `NULL` = atanmamış) ve yalnızca projenin üyesi.
- **Görev yürütücüsü** (`lead_person_id`) atanan kişiden ayrı bir alandır ve projede Yürütücü rolündeki biri olmalıdır.
- **Görev numaraları** proje içinde **#1'den** başlar, sırayla artar ve silinen numaralar tekrar kullanılmaz
  (`projects.next_task_number` sayacı + `UNIQUE(project_id, task_number)`).
- Yeni görev her zaman **Yapılacak** durumunda başlar. Son teslim tarihi geçmiş bir gün olamaz.
- **Açık iş yükü** = Yapılacak + Devam Ediyor görevlerinin puan toplamı; Tamamlandı görevler dahil edilmez.
  **Atanmamış** görevlerin açık puanı ayrıca gösterilir.

## E-posta Hatırlatmaları

`python run.py` ile arka planda bir zamanlayıcı başlar ve varsayılan olarak 5 dakikada bir **son teslim tarihi
yarın olan**, atanmış ve tamamlanmamış görevleri tarar. Her gönderim `task_notifications` tablosuna kaydedilir;
aynı görev + aynı teslim tarihi için hatırlatma bir kez gönderilir, başarısızlar sınırlı sayıda yeniden denenir.

**SMTP ayarı:** `.env.example` dosyasını `.env` olarak kopyalayıp `SMTP_*` ve `MAIL_FROM` değerlerini girin.
`SMTP_HOST` boşsa uygulama **konsol modunda** çalışır: e-postalar gönderilmez, `instance/taskmanager.log`
dosyasına yazılır. Taramayı işletim sisteminin zamanlayıcısından da çalıştırabilirsiniz:

```bash
flask --app taskmanager send-reminders
```

## Testler

```bash
pytest                       # 102 birim/API testi: iş kuralları, yetkilendirme, geçiş, bildirimler
```

Gerçek tarayıcıyla uçtan uca kabul testleri (sistemdeki Microsoft Edge kullanılır):

```bash
pip install -r requirements-dev.txt
# PowerShell:  $env:RUN_E2E = "1"; pytest tests/e2e -v
# bash:        RUN_E2E=1 pytest tests/e2e -v
```

E2E testleri; giriş ve hesap oluşturma, Hesabım, yalnızca üye olunan projelerin görünmesi, silme seçeneklerinin
olmaması, görev silme, yürütücü seçimi, puan seçenekleri, karakter sınırları, harfe duyarlı e-posta, mükerrer
üyelik, açık iş yükü, Kanban ve sürükle-bırak (fare + dokunmatik), #1'den başlayan numaralar, sidebar ve mobil
görünümü kapsar. Ekran görüntüleri `tests/e2e/screenshots/` klasörüne kaydedilir.

## Proje Yapısı

```
├── run.py                      # Sunucu + hatırlatma zamanlayıcısı
├── seed.py                     # Örnek veri (ekleyerek; --reset ile yedekleyip sıfırlar)
├── .env.example                # Oturum, SMTP ve zamanlayıcı ayarları
├── taskmanager/
│   ├── __init__.py             # Uygulama fabrikası, yapılandırma, sayfa yönlendirmeleri, güvenlik başlıkları
│   ├── auth.py                 # Şifre hash'leme, oturum, giriş denemesi sınırlama
│   ├── routes.py               # REST JSON API (+ giriş/CSRF koruması)
│   ├── services.py             # İş kuralları, doğrulama, yetki kontrolü
│   ├── notifications.py        # E-posta gönderimi, zamanlayıcı, CLI komutu
│   ├── demo_data.py            # Örnek veriler
│   ├── repository.py           # SQL sorguları
│   ├── database.py             # Bağlantı ve sürümlü şema geçişi (v1 → v2 → v3)
│   ├── schema.sql
│   ├── templates/              # index.html (uygulama), login.html (giriş)
│   └── static/
│       ├── style.css
│       ├── img/logo.svg
│       └── js/                 # app, login, board, forms, ui, api, validation, dom, constants
└── tests/                      # pytest + tests/e2e (Playwright)
```

## API

Tüm uç noktalar (giriş/kayıt hariç) oturum gerektirir (401). Durum değiştiren isteklerde
`X-Requested-With: fetch` başlığı zorunludur. Hatalarda `{"error": "...", "field": "<alan>"}` döner.

| Yöntem | Uç nokta | Açıklama |
|---|---|---|
| GET | `/api/auth/config` | Kayıt açık mı, demo ipucu |
| POST | `/api/auth/login`, `/api/auth/register`, `/api/auth/logout` | Giriş, hesap oluşturma, çıkış |
| GET | `/api/auth/me` | Oturumdaki kullanıcı |
| PUT | `/api/me`, `/api/me/password` | Profil, şifre değiştirme |
| POST / DELETE | `/api/me/avatar` | Profil fotoğrafı yükle / kaldır |
| GET / POST | `/api/projects` | Üyesi olunan projeler (kart istatistikleriyle) / yeni proje |
| GET / PUT | `/api/projects/<id>` | Proje / yeniden adlandır (Yürütücü) |
| GET / POST | `/api/people` | Kişiler / yeni kullanıcı (yönetici) |
| PUT | `/api/people/<id>` | Kullanıcıyı düzenle (yönetici) |
| GET | `/api/people/<id>/avatar` | Profil fotoğrafı |
| GET / POST | `/api/projects/<id>/members` | Üyeler / üye ekle (Yürütücü) |
| PUT / DELETE | `/api/projects/<id>/members/<person_id>` | Rol değiştir / projeden çıkar (Yürütücü) |
| GET / POST | `/api/projects/<id>/tasks` | Pano verisi / görev oluştur |
| PUT / DELETE | `/api/tasks/<id>` | Görevi güncelle / sil |
| PUT | `/api/tasks/<id>/status`, `/api/tasks/<id>/assignee` | Durum (sürükle-bırak), atama |
| GET / POST | `/api/notifications`, `/api/notifications/run` | Bildirim kayıtları / taramayı çalıştır |
