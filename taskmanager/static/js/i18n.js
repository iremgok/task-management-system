// Dil (Türkçe / İngilizce) ve tema (açık / koyu).
//
// Arayüz metinleri Türkçe yazılmıştır. İngilizce seçildiğinde bir MutationObserver, sayfadaki metin
// düğümlerini ve placeholder / aria-label / title / data-tooltip özniteliklerini sözlükle (birebir
// eşleşme + kalıplar) çevirir; Türkçe'ye dönüldüğünde özgün metinler geri yüklenir. Kullanıcı verileri
// (proje adları, görev başlıkları vb.) çevrilmez. Tercihler hesaba kaydedilir; giriş ekranı için
// localStorage'da da tutulur.

const EN = {
  // genel / sidebar
  "Üzerimdeki Projeler": "My Projects", "Notlar": "Notes", "Takvim": "Calendar", "Projelerim": "Projects",
  "Yönetim": "Management", "Kişiler": "People", "Bildirimler": "Notifications", "Mesajlarım": "Messages",
  "Hesabım": "My Account", "Yönetici": "Admin", "Kullanıcı": "User", "Henüz proje yok": "No projects yet",
  "Yeni Proje": "New Project", "Yeni Not Sayfası": "New Note Page", "Yeni Not": "New Note", "Notlarım": "My notes",
  "Menüyü Daralt": "Collapse Menu", "Menüyü Genişlet": "Expand Menu", "Menüyü Aç": "Open Menu",
  "Hesaptan Çık": "Sign Out", "Hesaptan Çık": "Sign Out", "Yükleniyor…": "Loading…", "Pano": "Board",
  "Vazgeç": "Cancel", "Kaydet": "Save", "Kapat": "Close", "Ekle": "Add", "Sil": "Delete", "Düzenle": "Edit",
  "Devam Et": "Continue", "Temizle": "Clear", "Tamam": "Done", "Ara…": "Search…", "Seçin": "Select",
  "Seçenek yok": "No options", "Sonuç yok": "No results", "Bugün": "Today", "Yarın": "Tomorrow", "Özel": "Private",
  "Değişiklikleri Kaydet": "Save Changes", "Onayla": "Confirm", "Bildirimi Kapat": "Dismiss",
  // projeler
  "Proje Oluştur": "Create Project", "Henüz projeniz yok": "You have no projects yet", "Proje Detayı": "Project Details",
  "Proje Lideri": "Project Lead", "Proje Lideri:": "Project Lead:", "Belirtilmemiş": "Not set", "Toplam Görev": "Total Tasks", "Yapılacak": "To Do",
  "Devam Eden": "In Progress", "Tamamlanan": "Completed", "Üye": "Member", "Yürütücü": "Lead", "Açık Puan": "Open Points",
  "Projeyi Düzenle": "Edit Project", "Proje Adı": "Project Name", "Proje Türü": "Project Type", "Proje Üyeleri": "Project Members",
  "Proje Açıklaması": "Project Description", "Projeyi Sil": "Delete Project", "Projeyi Pasife Al": "Deactivate Project",
  "Pasife Al": "Deactivate", "Geri Al": "Restore", "Yazılım": "Software", "Tasarım": "Design", "Pazarlama": "Marketing",
  "Araştırma": "Research", "Operasyon": "Operations", "Diğer": "Other", "Mobil": "Mobile",
  "Kişi ekleyip çıkarabilir, görev açıp kapatabilir": "Can add/remove people and open/close tasks",
  "Projeye eklenecek kişileri seçin": "Select people to add", "Projenin amacı, kapsamı ve hedefleri…": "Project goals and scope…",
  // pano
  "Görev Panosu": "Task Board", "Proje Üyeleri": "Project Members", "Toplam Açık İş": "Open Tasks", "Devam Eden İş": "In Progress",
  "Tamamlanan İş": "Completed", "Atanmamış İş": "Unassigned", "Devam Ediyor": "In Progress", "Tamamlandı": "Done",
  "Yeni Görev": "New Task", "Yeni Görev Ekle": "Add Task", "Formu Kapat": "Close Form", "Görev Oluştur": "Create Task",
  "Görev Ara veya #numara": "Search Tasks or #number", "Tüm Kişiler": "Everyone", "Tüm Etiketler": "All Tags",
  "Atanmamış": "Unassigned", "Sütun Ekle": "Add Column", "Sütunu Gizle": "Hide Column", "Sütunu Göster": "Show Column",
  "Adı ve Rengi Düzenle": "Edit Name and Color", "Sütunu Sil": "Delete Column", "Yeni Sütun": "New Column",
  "Sütunu Düzenle": "Edit Column", "Sütun Adı": "Column Name", "Görev Durumu": "Task Status", "Renk": "Color",
  "Görüntüle / Düzenle": "View / Edit", "Sütuna Taşı": "Move to Column", "Görevi Sil": "Delete Task",
  "Görevi Düzenle": "Edit Task", "Görev Başlığı": "Task Title", "Görev Açıklaması": "Description", "Görev Notu": "Note",
  "Proje Yürütücüsü": "Task Lead", "Atanacak Kişi": "Assignee", "Son Teslim Tarihi": "Due Date", "Önem Derecesi": "Priority",
  "İş Yükü Puanı": "Effort Points", "Görev Etiketi": "Tag", "Durum": "Status", "Alt Görevler": "Subtasks",
  "Alt Görev Ekle": "Add Subtask", "Alt görev ekle…": "Add subtask…", "Henüz alt görev yok": "No subtasks yet",
  "Düşük": "Low", "Orta": "Medium", "Yüksek": "High", "DİĞER": "OTHER", "Atanan": "Assignee", "Son Teslim": "Due",
  "Puan": "Points", "Önem": "Priority", "Yok": "None", "Düzenlemek için karta tıklayın": "Click the card to edit",
  "Projeye Kişi Ekle": "Add Person to Project", "Kişi Ekle": "Add Person", "Görev yok — kartları buraya sürükleyin": "No tasks — drag cards here",
  "Filtreye uyan görev yok": "No matching tasks", "Yeni görevler Yapılacak sütununda ve sıradaki numarayla başlar.": "New tasks start in To Do with the next number.",
  "Projede Yürütücü rolündeki kişiler": "Project members with the Lead role", "En fazla bir proje üyesi": "At most one project member",
  "1 gün önce e-posta hatırlatması": "Email reminder 1 day before", "Mesaj": "Message", "Yürütücü Yap": "Make Lead",
  "Üye Yap": "Make Member", "Projeden Çıkar": "Remove From Project", "Kazanılan Puan": "Points Earned", "Geciken": "Overdue",
  "Açık İş Yükü": "Open Workload", "Sistemde kayıtlı bir kişi seçin": "Select a registered person",
  "Etiket adı yazın (en fazla 30 karakter)": "Type a tag name (max 30 chars)",
  "Alt görev başlığı yazıp Enter'a basın": "Type a subtask title and press Enter",
  // notlar
  "Fikirler": "Ideas", "Yapılacaklar": "To Do", "Tamamlananlar": "Done", "Kanban": "Kanban", "Tablo": "Table",
  "Notlarda Ara": "Search Notes", "Başlık": "Title", "İçerik": "Content", "Sütun": "Column", "Güncellendi": "Updated",
  "Notu Düzenle": "Edit Note", "Rengi Değiştir": "Change Color", "Taşı": "Move", "Notu Sil": "Delete Note", "Not Rengi": "Note Color",
  "Not Ekle": "Add Note", "Takvim Tarihi": "Calendar Date", "Not Sayfası": "Note Page", "Sayfayı Sil": "Delete Page",
  "Madde Listesi": "Bullet List", "Numaralı Liste": "Numbered List", "Yazmaya başlayın…": "Start typing…",
  "Kaydedildi": "Saved", "Kaydediliyor…": "Saving…", "Sarı": "Yellow", "Yeşil": "Green", "Mavi": "Blue", "Mor": "Purple",
  "Pembe": "Pink", "Turuncu": "Orange", "Gri": "Gray",
  // takvim
  "Yeni Toplantı": "New Meeting", "Toplantı": "Meeting", "Etkinlik": "Event", "Not": "Note", "Toplantı Planla": "Plan a Meeting",
  "Bu gün için planlanmış bir şey yok.": "Nothing planned for this day.", "Önceki Ay": "Previous Month", "Sonraki Ay": "Next Month",
  "Büyüt": "Zoom in", "Küçült": "Zoom out", "Tarih": "Date", "Başlangıç": "Start", "Bitiş": "End", "Proje": "Project",
  "Davetliler": "Invitees", "Yer / Bağlantı": "Location / Link", "Açıklama": "Description", "Tür": "Type",
  "Katılıyorum": "Attending", "Katılamıyorum": "Can't attend", "Toplantılarınız ve davet edildiğiniz etkinlikler": "Your meetings and invitations",
  "Pzt": "Mon", "Sal": "Tue", "Çar": "Wed", "Per": "Thu", "Cum": "Fri", "Cmt": "Sat", "Paz": "Sun",
  "Yeni not (takvim)": "New note (calendar)", "Takvime Not Ekle": "Add Note to Calendar", "Resmi Tatil": "Public Holiday",
  "Özel Gün": "Special Day", "Dini Bayram": "Religious Holiday",
  // mesajlar
  "Proje Grupları": "Project Groups", "Birebir": "Direct", "Yeni Mesaj": "New Message", "Sohbet Ara": "Search Chats",
  "Proje grupları ve birebir mesajlar": "Project groups and direct messages", "Sohbeti Aç": "Open Chat",
  "Bir sohbet seçin veya yeni mesaj başlatın.": "Pick a chat or start a new message.", "Gönder": "Send",
  "Mesaj yazın… (Enter: gönder, Shift+Enter: yeni satır)": "Write a message… (Enter: send, Shift+Enter: new line)",
  "Henüz mesaj yok. İlk mesajı siz yazın.": "No messages yet. Write the first one.", "Siz": "You", "Pasif": "Inactive",
  // kişiler
  "Performans Analizi": "Performance Analysis", "Performans Analizi": "Performance Analysis", "Kişi Listesi": "People List",
  "Tümü": "All", "Aktif": "Active", "Yeni Kullanıcı": "New User", "Tamamlanan Görev": "Completed Tasks", "Gecikme Oranı": "Delay Rate",
  "Grafik": "Chart", "Kişiyi Sil": "Delete Person", "Kişiyi Pasife Al": "Deactivate Person", "Seçilenleri Sil": "Delete Selected",
  "Düzenlemeyi Bitir": "Finish Editing", "Kişiyi düzenlemek için üzerine tıklayın, toplu silmek için kutuları işaretleyin.": "Click a person to edit; tick boxes to delete in bulk.",
  "İsim, e-posta veya telefon ara…": "Search name, email or phone…", "Telefon yok": "No phone",
  "Kullanıcıyı Düzenle": "Edit User", "Ad Soyad": "Full Name", "E-posta": "Email", "Telefon Numarası": "Phone Number",
  "Yeni Şifre": "New Password", "Şifre": "Password", "Sistem Rolü": "System Role", "Kullanıcıyı Ekle": "Add User",
  "Gösterilecek veri yok.": "No data to show.",
  // hesabım
  "Hesap Bilgisi": "Account Info", "Şifre Değiştir": "Change Password", "Fotoğraf Yükle": "Upload Photo",
  "Fotoğrafı Değiştir": "Change Photo", "Kaldır": "Remove", "Bilgileri Kaydet": "Save Details", "Mevcut Şifre": "Current Password",
  "Yeni Şifre (Tekrar)": "Confirm New Password", "Şifreyi Değiştir": "Change Password", "Oturum ve Hesap": "Session and Account",
  "Hesabı Sil": "Delete Account", "Hesabı Sil": "Delete Account", "Görünüm ve Dil": "Appearance and Language", "Tema": "Theme",
  "Dil": "Language", "Açık": "Light", "Koyu": "Dark", "Türkçe": "Türkçe", "Bu cihazdaki oturumunuzu kapatır.": "Signs you out on this device.",
  "Hesabınız kapatılır ve giriş yapamazsınız. Görev ve proje kayıtları korunur.": "Your account is closed and you can't sign in. Task and project records are kept.",
  "PNG, JPEG, WEBP veya GIF · en fazla 2 MB": "PNG, JPEG, WEBP or GIF · max 2 MB", "Hesabımı Sil": "Delete My Account",
  "1. Bilgilendirme": "1. Information", "2. Son onay": "2. Final confirmation", "Şifreniz": "Your password",
  "Evet, hesabımdan çıkmak istiyorum": "Yes, I want to sign out", "Çıkmak istediğinizi onaylayın.": "Confirm that you want to sign out.",
  "En az 8 karakter; en az bir harf ve bir rakam.": "At least 8 characters, with a letter and a digit.",
  // bildirimler
  "E-posta Bildirimleri": "Email Notifications", "Şimdi Kontrol Et": "Check Now", "Teslim Tarihi Hatırlatmaları": "Due Date Reminders",
  "Size Gönderilen Diğer E-postalar": "Other Emails Sent to You", "Gönderildi": "Sent", "Başarısız": "Failed",
  // sunucu / toast mesajları
  "Tercihleriniz kaydedildi.": "Your preferences were saved.", "Proje güncellendi.": "Project updated.", "Not güncellendi.": "Note updated.",
  "Not eklendi.": "Note added.", "Not silindi.": "Note deleted.", "Alt görev güncellendi.": "Subtask updated.",
  "Hesap bilgileriniz güncellendi.": "Your account details were updated.", "Profil fotoğrafı güncellendi.": "Profile photo updated.",
  "Bu işlem için yönetici yetkisi gerekir.": "This action requires admin rights.", "Proje bulunamadı.": "Project not found.",
  "Oturumunuz sona erdi. Lütfen tekrar giriş yapın.": "Your session has expired. Please sign in again.",
  "E-posta veya şifre hatalı.": "Wrong email or password.", "Bu e-posta adresi zaten kayıtlı.": "This email is already registered.",
  "Görev başlığı boş olamaz.": "Task title can't be empty.", "Proje adı boş olamaz.": "Project name can't be empty.",
  "Mevcut şifre hatalı.": "Current password is wrong.", "Sunucuya ulaşılamadı. Bağlantınızı kontrol edip tekrar deneyin.": "Can't reach the server. Check your connection and try again.",
};

const PATTERNS = [
  [/^Üyesi olduğunuz (\d+) proje, tamamlanma oranına göre sıralı$/, "$1 projects you belong to, sorted by completion"],
  [/^Tamamlanma: %(\d+)$/, "Completion: $1%"],
  [/^(\d+) üye · (\d+) görev$/, "$1 members · $2 tasks"],
  [/^(\d+) puan açık iş yükü$/, "$1 points open workload"],
  [/^(\d+) puan$/, "$1 points"],
  [/^(\d+) not · Özel$/, "$1 notes · Private"],
  [/^(\d+)\/(\d+) tamamlandı · %(\d+)$/, "$1/$2 done · $3%"],
  [/^\+(\d+) daha$/, "+$1 more"],
  [/^Sistemde kayıtlı (\d+) aktif kişi, alfabetik sırada$/, "$1 active people, alphabetical"],
  [/^(\d+) proje$/, "$1 projects"],
  [/^(\d+) açık görev$/, "$1 open tasks"],
  [/^(\d+) toplam puan$/, "$1 total points"],
  [/^Seçilenleri Sil \((\d+)\)$/, "Delete Selected ($1)"],
  [/^Pasif projeler \((\d+)\)$/, "Inactive projects ($1)"],
  [/^Proje grubu · (\d+) üye$/, "Project group · $1 members"],
  [/^(.+) projesi$/, "$1 project"],
  [/^Proje Lideri: $/, "Project Lead: "],
];

const ATTRS = ["placeholder", "aria-label", "title", "data-tooltip"];
const ORIGINAL = Symbol("tr");
let lang = "tr";
let observer = null;

function translate(text) {
  if (!text) return null;
  const trimmed = text.trim();
  if (!trimmed) return null;
  let out = EN[trimmed];
  if (out === undefined) {
    for (const [re, rep] of PATTERNS) {
      if (re.test(trimmed)) { out = trimmed.replace(re, rep); break; }
    }
  }
  if (out === undefined) return null;
  return text.replace(trimmed, out);
}

function processText(node) {
  if (lang === "en") {
    const source = node[ORIGINAL] ?? node.nodeValue;
    const next = translate(source);
    if (next !== null && node.nodeValue !== next) {
      node[ORIGINAL] = source;
      node.nodeValue = next;
    }
  } else if (node[ORIGINAL] !== undefined) {
    node.nodeValue = node[ORIGINAL];
    delete node[ORIGINAL];
  }
}

function processElement(el) {
  const store = (el[ORIGINAL] ||= {});
  for (const attr of ATTRS) {
    if (!el.hasAttribute(attr)) continue;
    if (lang === "en") {
      const source = store[attr] ?? el.getAttribute(attr);
      const next = translate(source);
      if (next !== null && el.getAttribute(attr) !== next) {
        store[attr] = source;
        el.setAttribute(attr, next);
      }
    } else if (store[attr] !== undefined) {
      el.setAttribute(attr, store[attr]);
      delete store[attr];
    }
  }
}

function walk(root) {
  if (root.nodeType === Node.TEXT_NODE) { processText(root); return; }
  if (root.nodeType !== Node.ELEMENT_NODE) return;
  if (root.matches?.("input, textarea, [contenteditable], .note-pad")) return;
  processElement(root);
  const tw = document.createTreeWalker(root, NodeFilter.SHOW_TEXT | NodeFilter.SHOW_ELEMENT, {
    acceptNode: (n) => (n.nodeType === Node.ELEMENT_NODE && n.matches("textarea, script, style, .note-pad, [data-no-i18n]")
      ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT),
  });
  let n = tw.nextNode();
  while (n) {
    if (n.nodeType === Node.TEXT_NODE) processText(n); else processElement(n);
    n = tw.nextNode();
  }
}

/** Arayüz dilini uygular ("tr" | "en"). */
export function applyLanguage(next = "tr") {
  lang = next === "en" ? "en" : "tr";
  document.documentElement.lang = lang;
  try { localStorage.setItem("taskmanager.language", lang); } catch { /* yok say */ }
  walk(document.body);
  if (lang === "en" && !observer) {
    observer = new MutationObserver((records) => {
      for (const r of records) {
        if (r.type === "characterData") processText(r.target);
        else if (r.type === "attributes") processElement(r.target);
        else r.addedNodes.forEach(walk);
      }
    });
    observer.observe(document.body, { childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ATTRS });
  } else if (lang === "tr" && observer) {
    observer.disconnect();
    observer = null;
  }
}

/** Tek bir metni çevirir (ör. sekme başlığı). */
export function t(text) {
  return lang === "en" ? (translate(text) ?? text) : text;
}

export function currentLanguage() { return lang; }
export function locale() { return lang === "en" ? "en-GB" : "tr-TR"; }

/** Temayı uygular ("light" | "dark"). */
export function applyTheme(theme = "light") {
  const value = theme === "dark" ? "dark" : "light";
  document.documentElement.dataset.theme = value;
  try { localStorage.setItem("taskmanager.theme", value); } catch { /* yok say */ }
  document.querySelector('meta[name="theme-color"]')?.setAttribute("content", value === "dark" ? "#14121F" : "#F8FAFC");
}
