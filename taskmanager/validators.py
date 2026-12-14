"""Veritabanından ve Flask'tan bağımsız, saf doğrulama fonksiyonları.

Proje adı kuralı (kabul kriterleri KK-01, KK-02, KK-03):
* Ad zorunludur; yalnızca metin (str) kabul edilir.
* Baştaki ve sondaki boşluklar temizlenir.
* Temizlenmiş ad 1–100 karakter olmalıdır.

services.py proje oluşturma/düzenleme sırasında bu fonksiyonları kullanır; arayüzdeki
static/js/validation.js → validateProjectName() ve veritabanındaki CHECK kısıtı aynı kuralı uygular.
"""

PROJECT_NAME_MIN = 1
PROJECT_NAME_MAX = 100


def clean_project_name(name):
    """Adın baştaki/sondaki boşluklarını temizler. Metin değilse None döner."""
    if not isinstance(name, str):
        return None
    return name.strip()


def validate_project_name(name):
    """Proje adı geçerliyse True, değilse False döner (hata fırlatmaz)."""
    cleaned = clean_project_name(name)
    return cleaned is not None and PROJECT_NAME_MIN <= len(cleaned) <= PROJECT_NAME_MAX
