from __future__ import annotations

from app import main


def test_docs_are_enabled_only_in_development(monkeypatch) -> None:
    monkeypatch.setattr(main.settings, "environment", "development")
    assert main._docs_are_enabled() is True

    monkeypatch.setattr(main.settings, "environment", "staging")
    assert main._docs_are_enabled() is False

    monkeypatch.setattr(main.settings, "environment", "production")
    assert main._docs_are_enabled() is False
