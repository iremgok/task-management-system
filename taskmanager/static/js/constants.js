// Sunucu tarafındaki iş kurallarıyla (services.py) birebir aynı sabitler.
export const STATUSES = ["Yapılacak", "Devam Ediyor", "Tamamlandı"];
export const STATUS_META = {
  "Yapılacak": { key: "todo", icon: "circle" },
  "Devam Ediyor": { key: "doing", icon: "clock" },
  "Tamamlandı": { key: "done", icon: "check-circle" },
};
export const DONE = "Tamamlandı";

export const PRIORITIES = ["Düşük", "Orta", "Yüksek"];
export const PRIORITY_KEY = { "Düşük": "low", "Orta": "mid", "Yüksek": "high" };

export const EFFORT_POINTS = [1, 2, 3, 5, 8, 13];
/** Alt görev puanı: 0 = puan verilmemiş. */
export const SUBTASK_POINTS = [0, ...EFFORT_POINTS];
export const TAGS = ["FEATURE", "FIX", "BUG", "IMPROVEMENT", "RESEARCH", "DOCUMENTATION", "OTHER"];
/** Etiketin görünen adı; "OTHER" = DİĞER (görevde serbest metinle yazılır). */
export function tagLabel(tag, custom) {
  if (tag === "OTHER") return custom ? custom.toLocaleUpperCase("tr-TR") : "DİĞER";
  return tag;
}

export const LIMITS = {
  projectName: 100,
  projectDescription: 1000,
  taskTitle: 150,
  subtaskTitle: 150,
  description: 2000,
  note: 1000,
  personName: 100,
  email: 254,
  columnName: 40,
  noteTitle: 100,
  noteContent: 2000,
  eventTitle: 150,
  eventDescription: 1000,
  eventLocation: 200,
  message: 2000,
};

export const PROJECT_TYPES = ["Yazılım", "Web", "Mobil", "Tasarım", "Pazarlama", "Araştırma", "Operasyon", "Diğer"];

/** Pano sütunu renk paleti (soft tonlar). */
export const COLUMN_COLORS = [
  { value: "#EEF2F8", label: "Arduvaz" }, { value: "#FCF5E8", label: "Kehribar" }, { value: "#ECF6F0", label: "Nane" },
  { value: "#EDE9FE", label: "Lila" }, { value: "#E0F2FE", label: "Gök" }, { value: "#FCE7F3", label: "Pembe" },
  { value: "#FEF3C7", label: "Limon" }, { value: "#FFE4E6", label: "Gül" }, { value: "#F1F5F9", label: "Gri" },
  { value: "#E0E7FF", label: "Çivit" },
];

export const NOTE_STATUSES = ["Fikirler", "Yapılacaklar", "Tamamlananlar"];
export const NOTE_COLORS = [
  { value: "yellow", label: "Sarı" }, { value: "green", label: "Yeşil" }, { value: "blue", label: "Mavi" },
  { value: "purple", label: "Mor" }, { value: "pink", label: "Pembe" }, { value: "orange", label: "Turuncu" },
  { value: "gray", label: "Gri" },
];
export const EVENT_KINDS = ["Toplantı", "Etkinlik"];
export const DELETE_CONFIRM_TEXT = "HESABIMI SİL";

export const EMAIL_RE = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;
export const PHONE_RE = /^\+?[0-9\s\-()]{7,20}$/;
export const PHONE_DIGITS = [10, 15];

export const LEAD = "Yürütücü";
export const MEMBER = "Üye";
export const PASSWORD_MIN = 8;
export const APP_NAME = "TaskFlow";

/** Teslim tarihine bu kadar gün (veya daha az) kalan görevler "yaklaşan" olarak vurgulanır. */
export const DUE_SOON_DAYS = 3;
