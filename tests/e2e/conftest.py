import pytest


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    """Test sonucunu öğeye ekler; page fixture'ı başarısız testlerde ekran görüntüsü alır."""
    outcome = yield
    report = outcome.get_result()
    setattr(item, f"rep_{report.when}", report)
