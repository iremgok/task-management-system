// İstemci tarafı doğrulama. Sunucudaki kurallarla aynıdır; sunucu yine de son sözü söyler.
import { EFFORT_POINTS, EMAIL_RE, LIMITS, PHONE_DIGITS, PHONE_RE, PRIORITIES, TAGS } from "./constants.js";

export function validateProjectName(name) {
  const value = (name || "").trim();
  if (!value) return "Proje adı boş olamaz.";
  if (value.length > LIMITS.projectName) return `Proje adı en fazla ${LIMITS.projectName} karakter olabilir.`;
  return null;
}

export function validatePhone(phone) {
  const value = (phone || "").trim().replace(/\s+/g, " ");
  if (!value) return null; // isteğe bağlı
  const digits = (value.match(/\d/g) || []).length;
  if (!PHONE_RE.test(value) || digits < PHONE_DIGITS[0] || digits > PHONE_DIGITS[1]) {
    return "Telefon numarası 10-15 haneli olmalı (ör. +90 532 123 45 67).";
  }
  return null;
}

/** @returns {Record<string, string>} alan -> hata mesajı */
export function validatePerson({ name, email, phone }) {
  const errors = {};
  const n = (name || "").trim();
  const e = (email || "").trim();
  if (!n) errors.name = "Ad Soyad zorunludur.";
  else if (n.length > LIMITS.personName) errors.name = `Ad Soyad en fazla ${LIMITS.personName} karakter olabilir.`;
  if (!e) errors.email = "E-posta zorunludur.";
  else if (e.length > LIMITS.email || !EMAIL_RE.test(e)) errors.email = "Geçerli bir e-posta adresi giriniz (ör. ad@alanadi.com).";
  const phoneError = validatePhone(phone);
  if (phoneError) errors.phone = phoneError;
  return errors;
}

/**
 * @param data görev formu verisi
 * @param today 'YYYY-AA-GG'
 * @param originalDue düzenlemede mevcut teslim tarihi (değişmediyse geçmiş olabilir)
 */
export function validateTask(data, { today, originalDue } = {}) {
  const errors = {};
  if (!data.title) errors.title = "Görev başlığı boş olamaz.";
  else if (data.title.length > LIMITS.taskTitle) errors.title = `Görev başlığı en fazla ${LIMITS.taskTitle} karakter olabilir.`;
  if (data.description.length > LIMITS.description) errors.description = `Açıklama en fazla ${LIMITS.description} karakter olabilir.`;
  if (data.note.length > LIMITS.note) errors.note = `Not en fazla ${LIMITS.note} karakter olabilir.`;
  if (!EFFORT_POINTS.includes(data.effort_points)) errors.effort_points = "Puan 1, 2, 3, 5, 8 veya 13 olmalıdır.";
  if (!PRIORITIES.includes(data.priority)) errors.priority = "Önem derecesi seçiniz.";
  if (!TAGS.includes(data.tag)) errors.tag = "Bir etiket seçiniz.";
  if (data.due_date) {
    if (!/^\d{4}-\d{2}-\d{2}$/.test(data.due_date)) errors.due_date = "Geçerli bir tarih giriniz.";
    else if (today && data.due_date < today && data.due_date !== originalDue) errors.due_date = "Son teslim tarihi bugünden önce olamaz.";
  }
  return errors;
}
