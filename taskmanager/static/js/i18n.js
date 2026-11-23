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
  "Yeni proje": "New project", "Yeni not sayfası": "New note page", "Yeni not": "New note", "Notlarım": "My notes",
  "Menüyü daralt": "Collapse menu", "Menüyü genişlet": "Expand menu", "Menüyü aç": "Open menu",
  "Hesaptan çık": "Sign out", "Hesaptan Çık": "Sign Out", "Yükleniyor…": "Loading…", "Pano": "Board",
  "Vazgeç": "Cancel", "Kaydet": "Save", "Kapat": "Close", "Ekle": "Add", "Sil": "Delete", "Düzenle": "Edit",
  "Devam et": "Continue", "Temizle": "Clear", "Tamam": "Done", "Ara…": "Search…", "Seçin": "Select",
  "Seçenek yok": "No options", "Sonuç yok": "No results", "Bugün": "Today", "Yarın": "Tomorrow", "Özel": "Private",
  "Değişiklikleri kaydet": "Save changes", "Onayla": "Confirm", "Bildirimi kapat": "Dismiss",
  // projeler
  "Proje oluştur": "Create project", "Henüz projeniz yok": "You have no projects yet", "Proje detayı": "Project details",
  "Proje Lideri": "Project Lead", "Proje Lideri:": "Project Lead:", "Belirtilmemiş": "Not set", "Toplam görev": "Total tasks", "Yapılacak": "To Do",
  "Devam eden": "In progress", "Tamamlanan": "Completed", "Üye": "Member", "Yürütücü": "Lead", "Açık puan": "Open points",
  "Projeyi düzenle": "Edit project", "Proje adı": "Project name", "Proje türü": "Project type", "Proje üyeleri": "Project members",
  "Proje açıklaması": "Project description", "Projeyi Sil": "Delete Project", "Projeyi pasife al": "Deactivate project",
  "Pasife al": "Deactivate", "Geri al": "Restore", "Yazılım": "Software", "Tasarım": "Design", "Pazarlama": "Marketing",
  "Araştırma": "Research", "Operasyon": "Operations", "Diğer": "Other", "Mobil": "Mobile",
  "Kişi ekleyip çıkarabilir, görev açıp kapatabilir": "Can add/remove people and open/close tasks",
  "Projeye eklenecek kişileri seçin": "Select people to add", "Projenin amacı, kapsamı ve hedefleri…": "Project goals and scope…",
  // pano
  "Görev Panosu": "Task Board", "Proje Üyeleri": "Project Members", "Toplam Açık İş": "Open Tasks", "Devam Eden İş": "In Progress",
  "Tamamlanan İş": "Completed", "Atanmamış İş": "Unassigned", "Devam Ediyor": "In Progress", "Tamamlandı": "Done",
  "Yeni görev": "New task", "Yeni görev ekle": "Add task", "Formu kapat": "Close form", "Görev oluştur": "Create task",
  "Görev ara veya #numara": "Search tasks or #number", "Tüm kişiler": "Everyone", "Tüm etiketler": "All tags",
  "Atanmamış": "Unassigned", "Sütun ekle": "Add column", "Sütunu gizle": "Hide column", "Sütunu göster": "Show column",
  "Adı ve Rengi Düzenle": "Edit Name and Color", "Sütunu Sil": "Delete Column", "Yeni sütun": "New column",
  "Sütunu düzenle": "Edit column", "Sütun adı": "Column name", "Görev durumu": "Task status", "Renk": "Color",
  "Görüntüle / düzenle": "View / edit", "Sütuna taşı": "Move to column", "Görevi sil": "Delete task",
  "Görevi düzenle": "Edit task", "Görev başlığı": "Task title", "Görev açıklaması": "Description", "Görev notu": "Note",
  "Proje yürütücüsü": "Task lead", "Atanacak kişi": "Assignee", "Son teslim tarihi": "Due date", "Önem derecesi": "Priority",
  "İş yükü puanı": "Effort points", "Görev etiketi": "Tag", "Durum": "Status", "Alt görevler": "Subtasks",
  "Alt görev ekle": "Add subtask", "Alt görev ekle…": "Add subtask…", "Henüz alt görev yok": "No subtasks yet",
  "Düşük": "Low", "Orta": "Medium", "Yüksek": "High", "DİĞER": "OTHER", "Atanan": "Assignee", "Son teslim": "Due",
  "Puan": "Points", "Önem": "Priority", "Yok": "None", "Düzenlemek için karta tıklayın": "Click the card to edit",
  "Projeye kişi ekle": "Add person to project", "Kişi ekle": "Add person", "Görev yok — kartları buraya sürükleyin": "No tasks — drag cards here",
  "Filtreye uyan görev yok": "No matching tasks", "Yeni görevler Yapılacak sütununda ve sıradaki numarayla başlar.": "New tasks start in To Do with the next number.",
  "Projede Yürütücü rolündeki kişiler": "Project members with the Lead role", "En fazla bir proje üyesi": "At most one project member",
  "1 gün önce e-posta hatırlatması": "Email reminder 1 day before", "Mesaj": "Message", "Yürütücü yap": "Make lead",
  "Üye yap": "Make member", "Projeden çıkar": "Remove from project", "Kazanılan puan": "Points earned", "Geciken": "Overdue",
  "Açık iş yükü": "Open workload", "Sistemde kayıtlı bir kişi seçin": "Select a registered person",
  "Etiket adı yazın (en fazla 30 karakter)": "Type a tag name (max 30 chars)",
  "Alt görev başlığı yazıp Enter'a basın": "Type a subtask title and press Enter",
  // notlar
  "Fikirler": "Ideas", "Yapılacaklar": "To Do", "Tamamlananlar": "Done", "Kanban": "Kanban", "Tablo": "Table",
  "Notlarda ara": "Search notes", "Başlık": "Title", "İçerik": "Content", "Sütun": "Column", "Güncellendi": "Updated",
  "Notu düzenle": "Edit note", "Rengi değiştir": "Change color", "Taşı": "Move", "Notu sil": "Delete note", "Not rengi": "Note color",
  "Not ekle": "Add note", "Takvim tarihi": "Calendar date", "Not sayfası": "Note page", "Sayfayı sil": "Delete page",
  "Madde listesi": "Bullet list", "Numaralı liste": "Numbered list", "Yazmaya başlayın…": "Start typing…",
  "Kaydedildi": "Saved", "Kaydediliyor…": "Saving…", "Sarı": "Yellow", "Yeşil": "Green", "Mavi": "Blue", "Mor": "Purple",
  "Pembe": "Pink", "Turuncu": "Orange", "Gri": "Gray",
  // takvim
  "Yeni toplantı": "New meeting", "Toplantı": "Meeting", "Etkinlik": "Event", "Not": "Note", "Toplantı planla": "Plan a meeting",
  "Bu gün için planlanmış bir şey yok.": "Nothing planned for this day.", "Önceki ay": "Previous month", "Sonraki ay": "Next month",
  "Büyüt": "Zoom in", "Küçült": "Zoom out", "Tarih": "Date", "Başlangıç": "Start", "Bitiş": "End", "Proje": "Project",
  "Davetliler": "Invitees", "Yer / bağlantı": "Location / link", "Açıklama": "Description", "Tür": "Type",
  "Katılıyorum": "Attending", "Katılamıyorum": "Can't attend", "Toplantılarınız ve davet edildiğiniz etkinlikler": "Your meetings and invitations",
  "Pzt": "Mon", "Sal": "Tue", "Çar": "Wed", "Per": "Thu", "Cum": "Fri", "Cmt": "Sat", "Paz": "Sun",
  "Yeni not (takvim)": "New note (calendar)", "Takvime not ekle": "Add note to calendar", "Resmi tatil": "Public holiday",
  "Özel gün": "Special day", "Dini bayram": "Religious holiday",
  // mesajlar
  "Proje grupları": "Project groups", "Birebir": "Direct", "Yeni mesaj": "New message", "Sohbet ara": "Search chats",
  "Proje grupları ve birebir mesajlar": "Project groups and direct messages", "Sohbeti aç": "Open chat",
  "Bir sohbet seçin veya yeni mesaj başlatın.": "Pick a chat or start a new message.", "Gönder": "Send",
  "Mesaj yazın… (Enter: gönder, Shift+Enter: yeni satır)": "Write a message… (Enter: send, Shift+Enter: new line)",
  "Henüz mesaj yok. İlk mesajı siz yazın.": "No messages yet. Write the first one.", "Siz": "You", "Pasif": "Inactive",
  // kişiler
  "Performans Analizi": "Performance Analysis", "Performans analizi": "Performance analysis", "Kişi listesi": "People list",
  "Tümü": "All", "Aktif": "Active", "Yeni kullanıcı": "New user", "Tamamlanan görev": "Completed tasks", "Gecikme oranı": "Delay rate",
  "Grafik": "Chart", "Kişiyi Sil": "Delete Person", "Kişiyi pasife al": "Deactivate person", "Seçilenleri Sil": "Delete Selected",
  "Düzenlemeyi bitir": "Finish editing", "Kişiyi düzenlemek için üzerine tıklayın, toplu silmek için kutuları işaretleyin.": "Click a person to edit; tick boxes to delete in bulk.",
  "İsim, e-posta veya telefon ara…": "Search name, email or phone…", "Telefon yok": "No phone",
  "Kullanıcıyı düzenle": "Edit user", "Ad Soyad": "Full name", "E-posta": "Email", "Telefon numarası": "Phone number",
  "Yeni şifre": "New password", "Şifre": "Password", "Sistem rolü": "System role", "Kullanıcıyı ekle": "Add user",
  "Gösterilecek veri yok.": "No data to show.",
  // hesabım
  "Hesap Bilgisi": "Account Info", "Şifre Değiştir": "Change Password", "Fotoğraf yükle": "Upload photo",
  "Fotoğrafı değiştir": "Change photo", "Kaldır": "Remove", "Bilgileri kaydet": "Save details", "Mevcut şifre": "Current password",
  "Yeni şifre (tekrar)": "Confirm new password", "Şifreyi değiştir": "Change password", "Oturum ve hesap": "Session and account",
  "Hesabı sil": "Delete account", "Hesabı Sil": "Delete Account", "Görünüm ve dil": "Appearance and language", "Tema": "Theme",
  "Dil": "Language", "Açık": "Light", "Koyu": "Dark", "Türkçe": "Türkçe", "Bu cihazdaki oturumunuzu kapatır.": "Signs you out on this device.",
  "Hesabınız kapatılır ve giriş yapamazsınız. Görev ve proje kayıtları korunur.": "Your account is closed and you can't sign in. Task and project records are kept.",
  "PNG, JPEG, WEBP veya GIF · en fazla 2 MB": "PNG, JPEG, WEBP or GIF · max 2 MB", "Hesabımı sil": "Delete my account",
  "1. Bilgilendirme": "1. Information", "2. Son onay": "2. Final confirmation", "Şifreniz": "Your password",
  "Evet, hesabımdan çıkmak istiyorum": "Yes, I want to sign out", "Çıkmak istediğinizi onaylayın.": "Confirm that you want to sign out.",
  "En az 8 karakter; en az bir harf ve bir rakam.": "At least 8 characters, with a letter and a digit.",
  // bildirimler
  "E-posta bildirimleri": "Email notifications", "Şimdi kontrol et": "Check now", "Teslim tarihi hatırlatmaları": "Due date reminders",
  "Size gönderilen diğer e-postalar": "Other emails sent to you", "Gönderildi": "Sent", "Başarısız": "Failed",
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
