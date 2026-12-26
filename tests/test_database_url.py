import pytest

from config.database_yml import build_database_url


@pytest.mark.parametrize("scheme", ["postgres", "postgresql"])
def test_bare_postgres_url_names_the_installed_driver(monkeypatch, scheme):
    monkeypatch.setenv("DATABASE_URL", f"{scheme}://user:secret@db:5432/app")
    assert build_database_url() == "postgresql+psycopg2://user:secret@db:5432/app"


@pytest.mark.parametrize("url", ["postgresql+psycopg://user@db/app", "sqlite:///:memory:"])
def test_explicit_driver_and_other_databases_are_kept(monkeypatch, url):
    monkeypatch.setenv("DATABASE_URL", url)
    assert build_database_url() == url


def test_url_from_database_yml_names_the_driver(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    config = {"adapter": "postgresql", "username": "u", "host": "db", "port": 5432, "database": "app"}
    assert build_database_url(config) == "postgresql+psycopg2://u@db:5432/app"
