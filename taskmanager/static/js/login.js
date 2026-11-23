// TaskFlow giriş ve hesap oluşturma ekranı.
import { Api } from "./api.js";
import { h, hydrateIcons, icon } from "./dom.js";
import { createFormErrors, passwordInput } from "./forms.js";
import { applyLanguage, applyTheme } from "./i18n.js";
import { runAction, toast } from "./ui.js";
import { validatePerson } from "./validation.js";

const $ = (id) => document.getElementById(id);

const loginPassword = passwordInput({ id: "loginPassword", autocomplete: "current-password" });
const regPassword = passwordInput({ id: "regPassword", autocomplete: "new-password", placeholder: "En az 8 karakter" });
const regPassword2 = passwordInput({ id: "regPassword2", autocomplete: "new-password", placeholder: "Şifreyi tekrar girin" });
$("loginPasswordSlot").replaceWith(loginPassword.el);
$("regPasswordSlot").replaceWith(regPassword.el);
$("regPassword2Slot").replaceWith(regPassword2.el);

// Hesabımdaki tema/dil tercihi giriş ekranında da kullanılır (son kullanılan cihaz tercihi).
try {
  applyTheme(localStorage.getItem("taskmanager.theme") || "light");
  applyLanguage(localStorage.getItem("taskmanager.language") || "tr");
} catch { /* yok say */ }

// Şifre gücü göstergesi (eğlenceli geri bildirim; asıl kural sunucuda)
const PW_LEVELS = ["Çok zayıf", "Zayıf", "İdare eder", "Güçlü", "Harika 💪"];
regPassword.input.addEventListener("input", () => {
  const v = regPassword.input.value;
  let score = 0;
  if (v.length >= 8) score += 1;
  if (/[A-Za-zÇĞİÖŞÜçğıöşü]/.test(v) && /\d/.test(v)) score += 1;
  if (/[A-ZÇĞİÖŞÜ]/.test(v) && /[a-zçğıöşü]/.test(v)) score += 1;
  if (v.length >= 12 || /[^A-Za-z0-9ÇĞİÖŞÜçğıöşü]/.test(v)) score += 1;
  const meter = $("pwMeter");
  meter.dataset.score = v ? String(score) : "";
  $("pwHint").textContent = v ? `Şifre gücü: ${PW_LEVELS[score]}` : "En az 8 karakter; en az bir harf ve bir rakam.";
});

const loginErrors = createFormErrors($("loginForm"));
const registerErrors = createFormErrors($("registerForm"));

function showTab(tab) {
  const login = tab === "login";
  $("tabLogin").setAttribute("aria-selected", String(login));
  $("tabRegister").setAttribute("aria-selected", String(!login));
  $("loginForm").hidden = !login;
  $("registerForm").hidden = login;
  (login ? $("loginEmail") : $("regName")).focus();
}

function notice(message, tone = "info") {
  const el = $("authNotice");
  el.className = `auth-notice auth-notice-${tone}`;
  el.replaceChildren(icon(tone === "error" ? "alert" : "info", 16), h("span", {}, message));
  el.hidden = false;
}

$("tabLogin").addEventListener("click", () => showTab("login"));
$("tabRegister").addEventListener("click", () => showTab("register"));

$("loginForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  $("authNotice").hidden = true;
  const email = $("loginEmail").value.trim();
  const password = loginPassword.input.value;
  const errors = {};
  if (!email) errors.email = "E-posta adresinizi girin.";
  if (!password) errors.password = "Şifrenizi girin.";
  if (!loginErrors.showAll(errors)) return;

  const button = $("loginSubmit");
  button.disabled = true;
  button.classList.add("is-loading");
  try {
    await Api.auth.login({ email, password });
    window.location.href = "/#/projects";
  } catch (err) {
    // Hangi alanın hatalı olduğu bilinçli olarak belirtilmez (hesap varlığı açığa çıkmasın).
    notice(err.message, "error");
    loginPassword.input.select();
    button.disabled = false;
    button.classList.remove("is-loading");
  }
});

$("registerForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  const data = {
    name: $("regName").value.trim(),
    email: $("regEmail").value.trim(),
    phone: $("regPhone").value.trim() || null,
    password: regPassword.input.value,
  };
  const errors = validatePerson(data, { passwordRequired: true });
  if (!errors.password && data.password !== regPassword2.input.value) errors.password_confirm = "Şifreler eşleşmiyor.";
  if (!registerErrors.showAll(errors)) return;
  const r = await runAction(() => Api.auth.register(data), { button: $("registerSubmit"), errors: registerErrors });
  if (r.ok) window.location.href = "/#/projects";
});

async function init() {
  hydrateIcons();
  const params = new URLSearchParams(window.location.search);
  if (params.get("expired")) notice("Oturumunuz sona erdi. Lütfen tekrar giriş yapın.");
  if (params.get("deleted")) notice("Hesabınız kapatıldı. Yeniden açmak için bir yöneticiye başvurun.");
  try {
    const config = await Api.auth.config();
    if (!config.allow_registration) $("tabRegister").hidden = true;
    if (config.demo) {
      const fill = h("button", {
        type: "button", class: "btn btn-secondary btn-sm",
        onclick: () => {
          $("loginEmail").value = config.demo.email;
          loginPassword.input.value = config.demo.password;
          loginErrors.clear();
          $("loginSubmit").focus();
        },
      }, "Bilgileri doldur");
      $("demoHint").replaceChildren(
        h("div", {},
          h("strong", {}, "Demo hesabı"),
          h("div", { class: "demo-cred" }, config.demo.email),
          h("div", { class: "demo-cred" }, config.demo.password),
        ),
        fill,
      );
      $("demoHint").hidden = false;
    }
  } catch (err) {
    toast(err.message, "error");
  }
  $("loginEmail").focus();
}

init();
