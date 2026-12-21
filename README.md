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
- Örnek veriler ayrıca notlar, toplantılar, proje grubu / birebir mesajlar, alt görevler ve özel pano
  sütunları ("Test", "İncele") içerir.
- `python seed.py` — örnek verileri **mevcut verileri silmeden** ekler (aynı e-postalı kişi varsa yenisini
  oluşturmaz). Demo yalnızca bir kez yüklenir; demo daha önce yüklenmişse yalnızca yeni özelliklerin örnek
  verileri eklenir.
- `python seed.py --reset` — mevcut veritabanını `instance/taskmanager.backup-<tarih>.sqlite3` olarak
  yedekler ve sıfırdan örnek verilerle oluşturur.
- Eski sürümlerle oluşturulmuş veritabanları ilk açılışta **verileri korunarak** yükseltilir.

## Kullanıcılar ve Yetkiler

| Rol | Ne yapabilir |
|---|---|
| **Yönetici** (sistem) | Kullanıcı ekler, düzenler, pasife alır / yeniden aktif eder; üyesi olduğu her projeyi yönetebilir |
| **Kullanıcı** (sistem) | Kendi hesabını yönetir, proje oluşturur |
| **Proje Lideri** (proje) | Proje oluşturulurken seçilir (varsayılan: oluşturan). Projeyi düzenler/pasife alır, kişi ekler/çıkarır, görev açıp kapatır. Her zaman Yürütücüdür; projeden çıkarılamaz |
| **Yürütücü** (proje) | Lider ile aynı yönetim yetkileri; görev yürütücüsü olarak seçilebilir |
| **Üye** (proje) | Projenin görevlerini görür, oluşturur, düzenler, sürükleyip taşır ve siler |

- Kullanıcı **yalnızca üyesi olduğu aktif projeleri** görür. Üyesi olmadığı bir projeye (URL ile bile) erişemez;
  sunucu bu durumda projenin varlığını açığa çıkarmamak için 404 döner.
- Projede en az bir Yürütücü kalmalıdır.
- Giriş ekranından hesap oluşturulabilir (`ALLOW_REGISTRATION=false` ile kapatılabilir). Sistemde hiç
  yönetici yoksa ilk oluşturulan hesap yönetici olur.
- **Kalıcı silme yoktur — pasif silme vardır.** Projeler ve kişiler `is_active = 0` ile pasife alınır,
  arayüzde gizlenir ama veritabanında kalır (veritabanı tetikleyicisi `DELETE`'i de engeller). Pasif projeler
  *Üzerimdeki Projeler → Pasif projeler* bölümünden, pasif kişiler *Kişiler → Pasif kişileri göster* ile geri
  alınabilir. Görevler, alt görevler, notlar, toplantılar ve özel sütunlar silinebilir.
- **Mükerrer kişi kayıtları:** eski sürümlerden kalan şifresiz kişi kaydı, aynı ada sahip hesaplı kayıtla
  sürüm 4 geçişinde otomatik birleştirilir (üyelikler, atamalar ve liderlikler taşınır; eski kayıt pasif kalır).

## Özellikler

| Alan | Neler var |
|---|---|
| Giriş / hesap | E-posta + şifre ile giriş, hesap oluşturma, anlaşılır hata mesajları, oturum süresi dolunca girişe yönlendirme, çıkış |
| Hesabım | Sidebar'daki profil fotoğrafından açılır. Profil fotoğrafı; **Hesap Bilgisi** ve **Şifre Değiştir** sekmeleri; **Tema (Açık / Koyu)** ve **Dil (Türkçe / English)** anahtarları (hesaba kaydedilir); 2 adımlı onaylı **Hesaptan Çık** ve **Hesabı Sil** (pasif silme, şifre + onay metni) |
| Üzerimdeki Projeler | Tamamlanma yüzdesine göre (yüksekten düşüğe) sıralı kartlar; üzerine gelince / ⓘ ile proje detayı ve tamamlanma yüzdesi |
| Proje oluşturma | Ad, **tür**, **Proje Lideri**, **üyeler** ve **açıklama**; eklenen kişilere e-posta |
| Proje içi | En sağda mor **Düzenle** butonu (**Projeyi Sil** = pasif silme dahil); üyeler yalnızca **profil fotoğrafıyla** (ad tooltip'te, tıklayınca istatistik + işlemler); üyeler alanının en sağındaki **+** ile kayıtlı kişiler arasından ekleme |
| Görevler | Sade kart (başlık, #numara, etiket, avatar); üzerine gelince tüm ayrıntılar; iş yükü puanı **1, 2, 3, 5, 8, 13**; **DİĞER** etiketi (serbest etiket adı); oluştururken ve düzenlerken **alt görevler** — her alt görev ayrı bir kişiye, ana görevden **düşük puanla** atanabilir |
| Kanban | Varsayılan 3 sütun + **özel sütunlar**; tüm sütunlar (Yapılacak / Devam Ediyor / Tamamlandı dahil) yeniden adlandırılabilir, renklendirilebilir ve **silinebilir** (görevler seçilen sütuna taşınır; en az bir sütun kalır); **göz ikonu** ile daraltma; sürükle-bırak |
| Notlar | Kanban'ın üstünde **serbest metin alanı** (madde / numaralı liste, boyutlandırılabilir, otomatik kayıt); kişisel not kartları (Kanban + Tablo, 7 renk, takvim tarihi); sidebar'da Notlar'ın yanındaki **+** ile yeni **not sayfaları** |
| Takvim | Aylık görünüm + gün ajandası; **büyüt / küçült** (4 boyut); toplantı/etkinlik ve **takvime not**; **resmi tatil, dini bayram ve özel gün** ikonları; proje üyelerini davet (e-posta), davete yanıt |
| Mesajlarım | Her proje için otomatik **proje grubu** + **birebir** mesajlar; okunmamış sayısı; 3 sn'de bir yeni mesaj yoklaması |
| Kişiler | Üstte **Kişiler / Performans Analizi** sekmeleri. A–Z liste (proje sayısı, açık görev, toplam puan), **Tümü / Aktif / Pasif** filtresi; satırlarda işlem yok — üstteki **Düzenle** ile kişiye tıklayıp düzenleme (altta **Kişiyi Sil**) ve kutularla **toplu silme** (pasif). Performans grafiği: tamamlanan görev, kazanılan puan, gecikme oranı; tablo görünümü |
| Bildirimler | Teslim tarihinden 1 gün önce hatırlatma; projeye eklenme/çıkarılma ve toplantı daveti e-postaları (gönderim kayıtları) |
| Sidebar | İkon moduna daraltma + kenar tutamacıyla **genişlik ayarı**; Notlar (not sayfaları) ve Projelerim listeleri soldaki okla **gizlenip gösterilir**; tercihler hatırlanır |
| Giriş ekranı | Mor panel üzerinde canlı mini Kanban animasyonu (kart sütunlar arasında akar), şifre gücü göstergesi |

## İş Kuralları

- **Proje adı** 1–100, **görev başlığı** 1–150 karakter; baştaki/sondaki boşluklar temizlenir, yalnızca boşluktan
  oluşan değerler reddedilir. Kontrol arayüzde, sunucuda ve veritabanı `CHECK` kısıtında yapılır.
- **İş yükü puanı** saat değildir; yalnızca **1, 2, 3, 5, 8, 13** (arayüzde yalnızca bu seçenekler, sunucuda
  doğrulama, veritabanında `CHECK`). 0, 4, 6, 10 gibi değerler reddedilir. Alt görevin puanı 0 (puan verilmemiş) veya ana görevin
  puanından düşük olmalıdır.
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
- **Özel sütunlar** bir temel duruma bağlıdır (ör. "Test" → Devam Ediyor). Göreve sütun değiştirildiğinde
  durumu da güncellenir; böylece istatistik ve iş yükü kuralları değişmez. Varsayılan sütunlar silinemez;
  özel sütun silinince görevleri aynı durumun varsayılan sütununa geçer.
- **Gecikme oranı** = (teslim tarihi geçmiş açık görevler + teslim tarihinden sonra tamamlananlar) /
  teslim tarihi olan görevler.
- Takvimde projeye bağlı bir toplantıya yalnızca o projenin üyeleri davet edilebilir.

## E-posta Hatırlatmaları

`python run.py` ile arka planda bir zamanlayıcı başlar ve varsayılan olarak 5 dakikada bir **son teslim tarihi
yarın olan**, atanmış ve tamamlanmamış görevleri tarar. Her gönderim `task_notifications` tablosuna kaydedilir;
aynı görev + aynı teslim tarihi için hatırlatma bir kez gönderilir, başarısızlar sınırlı sayıda yeniden denenir.

**SMTP ayarı:** `.env.example` dosyasını `.env` olarak kopyalayıp `SMTP_*` ve `MAIL_FROM` değerlerini girin.
`SMTP_HOST` boşsa uygulama **konsol modunda** çalışır: e-postalar gönderilmez, `instance/taskmanager.log`
dosyasına yazılır. SMTP hatası uygulamayı durdurmaz; hata `mail_log` tablosuna ve log'a yazılır.
Bilgilendirme e-postaları (üyelik, davet) arka planda gönderilir (`MAIL_ASYNC=false` ile senkron).
Taramayı işletim sisteminin zamanlayıcısından da çalıştırabilirsiniz:

```bash
flask --app taskmanager send-reminders
```

## Testler

```bash
pytest                       # 158 birim/API testi: iş kuralları, yetkilendirme, geçiş (v1 → v6), laboratuvar testleri (test_unit, test_api, test_ui), bildirimler, yeni özellikler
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
görünümü kapsar. Sürüm 4 ile sidebar genişliği, tamamlanmaya göre sıralama, proje oluşturma/pasif silme,
"Mobil Uygulama v2.0" üye ekleme/çıkarma, özel sütunlar, alt görevler, notlar, takvim, mesajlar, kişiler/performans
ve 2 adımlı hesap silme testleri eklendi; sürüm 5 ile üye fotoğrafları, puan 0 / DİĞER etiketi / alt görev ataması,
varsayılan sütun silme, not sayfaları, not alanı, takvim boyutu / notları / özel günler, tema ve dil, toplu kişi silme
ve giriş ekranı testleri eklendi (toplam 37). Ekran görüntüleri `tests/e2e/screenshots/` klasörüne kaydedilir.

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
│   ├── database.py             # Bağlantı, Türkçe sıralama, sürümlü geçiş (v1 → v4), mükerrer kişi birleştirme
│   ├── schema.sql
│   ├── templates/              # index.html (uygulama), login.html (giriş)
│   └── static/
│       ├── style.css
│       ├── img/logo.svg
│       └── js/                 # app, board, dnd, forms, ui, notes, calendar, messages, people, api, validation, dom, constants, login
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
| POST | `/api/me/delete` | Hesabı sil (pasif; `password` + `confirm: "HESABIMI SİL"`) |
| PUT | `/api/me/preferences` | Dil (`tr`/`en`) ve tema (`light`/`dark`) |
| GET / POST | `/api/note-pages`, GET `/api/note-pages/default` | Not sayfaları / yeni sayfa; Notlar ekranındaki metin alanı |
| GET / PUT / DELETE | `/api/note-pages/<id>` | Not sayfası (başlık, içerik) |
| POST | `/api/people/deactivate` | Toplu pasif silme (`person_ids`, yönetici) |
| GET / POST | `/api/projects` (`?archived=1`) | Üyesi olunan projeler (tamamlanmaya göre sıralı) / yeni proje (tür, lider, üyeler, açıklama) |
| GET / PUT | `/api/projects/<id>` | Proje / düzenle (yönetici yetkisi olan) |
| POST | `/api/projects/<id>/archive`, `/restore` | Pasif sil / geri al |
| POST | `/api/projects/<id>/columns` | Özel sütun ekle |
| PUT / DELETE | `/api/columns/<id>` (`?target=<sütun>`) | Sütun adı/rengi / sütunu sil (görevler hedef sütuna taşınır) |
| PUT | `/api/columns/<id>/collapsed` | Göz ikonu (kullanıcıya özel daraltma) |
| GET / POST | `/api/people` (`?include_inactive=1`) | Kişiler (A–Z, istatistiklerle) / yeni kullanıcı (yönetici) |
| PUT | `/api/people/<id>` | Kullanıcıyı düzenle (yönetici) |
| POST | `/api/people/<id>/deactivate`, `/activate` | Pasif sil / aktif et (yönetici) |
| GET | `/api/performance` | Kişi performansı |
| GET | `/api/people/<id>/avatar` | Profil fotoğrafı |
| GET / POST | `/api/projects/<id>/members` | Üyeler / üye ekle (+ e-posta) |
| PUT / DELETE | `/api/projects/<id>/members/<person_id>` | Rol değiştir / projeden çıkar (+ e-posta) |
| GET / POST | `/api/projects/<id>/tasks` | Pano verisi (sütunlar dahil) / görev oluştur |
| PUT / DELETE | `/api/tasks/<id>` | Görevi güncelle / sil |
| PUT | `/api/tasks/<id>/status`, `/column`, `/assignee` | Durum, sütun (sürükle-bırak), atama |
| GET / POST | `/api/tasks/<id>/subtasks` | Alt görevler |
| PUT / DELETE | `/api/subtasks/<id>` | Alt görevi güncelle (başlık, `is_done`) / sil |
| GET / POST | `/api/notes` | Notlar / yeni not |
| PUT / DELETE | `/api/notes/<id>`; PUT `/api/notes/<id>/move` | Not düzenle / sil; sütun + sıra |
| GET / POST | `/api/events?start=&end=` / `/api/events` | Takvim etkinlikleri / yeni toplantı |
| PUT / DELETE | `/api/events/<id>`; PUT `/api/events/<id>/response` | Düzenle / sil (oluşturan); davete yanıt |
| GET | `/api/conversations` | Proje grupları + birebir sohbetler, okunmamış sayıları |
| POST | `/api/conversations/direct` | Birebir sohbet aç |
| GET / POST | `/api/conversations/<id>/messages` (`?after=`, `?before=`) | Mesajlar / mesaj gönder |
| GET / POST | `/api/notifications`, `/api/notifications/run` | Bildirim ve e-posta kayıtları / taramayı çalıştır |
