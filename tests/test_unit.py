"""Aşama 1 — Birim testleri (saf Python, veritabanı ve Flask yok).

Test edilen fonksiyonlar: taskmanager/validators.py → validate_project_name(), clean_project_name()
Bu fonksiyonlar uygulamada gerçekten kullanılır: services.py → _clean_project_name().

Çalıştırma:  python -m pytest tests/test_unit.py -v
"""

import pytest

from taskmanager.validators import PROJECT_NAME_MAX, clean_project_name, validate_project_name


# KK-01 (ad zorunlu), KK-03 (1–100 karakter), KK-07 (geçersiz girdi reddedilir)
@pytest.mark.parametrize("name, expected", [
    ("Web Sitesi", True),     # normal geçerli ad
    ("A", True),              # alt sınır: 1 karakter
    ("A" * 100, True),        # üst sınır: 100 karakter geçerli
    ("A" * 101, False),       # üst sınır + 1: 101 karakter geçersiz (KK-03)
    ("", False),              # boş ad (KK-01)
    ("   ", False),           # yalnızca boşluk -> temizlenince boş (KK-01, KK-02)
    (None, False),            # ad hiç gönderilmemiş (KK-01)
    (123, False),             # metin olmayan değer (KK-07)
], ids=["gecerli-ad", "1-karakter", "100-karakter", "101-karakter", "bos", "yalnizca-bosluk", "None", "sayi"])
def test_project_name(name, expected):
    assert validate_project_name(name) is expected


# KK-02: baştaki/sondaki boşluklar temizlenir
@pytest.mark.parametrize("raw, cleaned", [
    ("  Web Sitesi  ", "Web Sitesi"),
    ("\tMobil Uygulama\n", "Mobil Uygulama"),
    ("İç  boşluk  korunur", "İç  boşluk  korunur"),  # yalnızca kenarlar temizlenir
], ids=["kenar-bosluklari", "tab-ve-satir-sonu", "ic-bosluk-korunur"])
def test_clean_project_name_strips_edges(raw, cleaned):
    assert clean_project_name(raw) == cleaned


# KK-02 + KK-03: uzunluk, boşluklar TEMİZLENDİKTEN SONRA ölçülür
def test_length_is_measured_after_trimming():
    padded_100 = "  " + "A" * PROJECT_NAME_MAX + "  "      # 104 karakter, temizlenince 100
    assert len(padded_100) > PROJECT_NAME_MAX
    assert validate_project_name(padded_100) is True
    assert validate_project_name("  " + "A" * 101 + "  ") is False


def test_limit_constant_matches_requirement():
    # KK-03: kabul kriterindeki üst sınır 100 karakter
    assert PROJECT_NAME_MAX == 100
