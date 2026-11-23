// Türkiye resmi tatilleri, dini bayramlar ve özel günler (takvimde ikonla gösterilir).
//
// Dini bayramlar ay takvimine göre her yıl değişir; aşağıdaki başlangıç günleri Diyanet takvimine göre
// 2024–2030 için verilmiştir (2027 ve sonrası hesaplanmış takvimdir; resmi ilanla bir gün kayabilir).

const RAMAZAN = { 2024: "04-10", 2025: "03-30", 2026: "03-20", 2027: "03-09", 2028: "02-26", 2029: "02-14", 2030: "02-04" };
const KURBAN = { 2024: "06-16", 2025: "06-06", 2026: "05-27", 2027: "05-16", 2028: "05-05", 2029: "04-24", 2030: "04-13" };

const FIXED = [
  ["01-01", "Yılbaşı", "national"],
  ["02-14", "Sevgililer Günü", "special"],
  ["03-08", "Dünya Kadınlar Günü", "special"],
  ["03-18", "Çanakkale Zaferi", "special"],
  ["04-23", "Ulusal Egemenlik ve Çocuk Bayramı", "national"],
  ["05-01", "Emek ve Dayanışma Günü", "national"],
  ["05-19", "Atatürk'ü Anma, Gençlik ve Spor Bayramı", "national"],
  ["07-15", "Demokrasi ve Millî Birlik Günü", "national"],
  ["08-30", "Zafer Bayramı", "national"],
  ["10-28", "Cumhuriyet Bayramı Arifesi (yarım gün)", "national"],
  ["10-29", "Cumhuriyet Bayramı", "national"],
  ["11-10", "Atatürk'ü Anma Günü", "special"],
  ["11-24", "Öğretmenler Günü", "special"],
  ["12-31", "Yılbaşı Gecesi", "special"],
];

export const KIND_META = {
  national: { icon: "flag", label: "Resmi Tatil" },
  religious: { icon: "moon", label: "Dini Bayram" },
  special: { icon: "heart", label: "Özel Gün" },
};

const pad = (n) => String(n).padStart(2, "0");
const iso = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;

function nthSunday(year, month, n) {
  const d = new Date(year, month - 1, 1);
  const offset = (7 - d.getDay()) % 7;
  return new Date(year, month - 1, 1 + offset + (n - 1) * 7);
}

function addFeast(out, year, start, name, days) {
  if (!start) return;
  const [m, d] = start.split("-").map(Number);
  const first = new Date(year, m - 1, d);
  const eve = new Date(first);
  eve.setDate(first.getDate() - 1);
  push(out, iso(eve), `${name} Arifesi (yarım gün)`, "religious");
  for (let i = 0; i < days; i += 1) {
    const day = new Date(first);
    day.setDate(first.getDate() + i);
    push(out, iso(day), `${name} (${i + 1}. gün)`, "religious");
  }
}

function push(out, key, name, kind) {
  if (!out.has(key)) out.set(key, []);
  out.get(key).push({ name, kind, ...KIND_META[kind] });
}

const cache = new Map();

/** Yılın özel günleri: Map<'YYYY-MM-DD', [{name, kind, icon, label}]> */
export function specialDays(year) {
  if (cache.has(year)) return cache.get(year);
  const out = new Map();
  for (const [md, name, kind] of FIXED) push(out, `${year}-${md}`, name, kind);
  push(out, iso(nthSunday(year, 5, 2)), "Anneler Günü", "special");
  push(out, iso(nthSunday(year, 6, 3)), "Babalar Günü", "special");
  addFeast(out, year, RAMAZAN[year], "Ramazan Bayramı", 3);
  addFeast(out, year, KURBAN[year], "Kurban Bayramı", 4);
  cache.set(year, out);
  return out;
}

export function specialDaysOn(isoDate) {
  return specialDays(Number(isoDate.slice(0, 4))).get(isoDate) || [];
}
