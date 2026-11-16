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
export const TAGS = ["FEATURE", "FIX", "BUG", "IMPROVEMENT", "RESEARCH", "DOCUMENTATION"];

export const LIMITS = {
  projectName: 100,
  taskTitle: 150,
  description: 2000,
  note: 1000,
  personName: 100,
  email: 254,
};

export const EMAIL_RE = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;
export const PHONE_RE = /^\+?[0-9\s\-()]{7,20}$/;
export const PHONE_DIGITS = [10, 15];

export const LEAD = "Yürütücü";
export const MEMBER = "Üye";
export const PASSWORD_MIN = 8;
export const APP_NAME = "TaskFlow";

/** Teslim tarihine bu kadar gün (veya daha az) kalan görevler "yaklaşan" olarak vurgulanır. */
export const DUE_SOON_DAYS = 3;
