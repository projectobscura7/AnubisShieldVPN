import pytest

from app.config import DEFAULT_DEV_JWT_SECRET, settings, validate_security_settings


def test_validate_security_settings_rejects_default_key_in_production(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, 'environment', 'production')
    monkeypatch.setattr(settings, 'jwt_secret_key', DEFAULT_DEV_JWT_SECRET)
    monkeypatch.setattr(settings, 'jwt_previous_secret_keys', '')

    with pytest.raises(RuntimeError, match='Default development JWT key'):
        validate_security_settings()


def test_validate_security_settings_rejects_short_key_in_staging(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, 'environment', 'staging')
    monkeypatch.setattr(settings, 'jwt_secret_key', 'short-key')
    monkeypatch.setattr(settings, 'jwt_previous_secret_keys', '')

    with pytest.raises(RuntimeError, match='at least 24 characters'):
        validate_security_settings()


def test_validate_security_settings_accepts_strong_keys(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, 'environment', 'production')
    monkeypatch.setattr(settings, 'jwt_secret_key', 'this-is-a-very-strong-primary-secret-key')
    monkeypatch.setattr(settings, 'jwt_previous_secret_keys', 'this-is-a-very-strong-secondary-secret')

    validate_security_settings()


def test_validate_security_settings_allows_dev_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, 'environment', 'development')
    monkeypatch.setattr(settings, 'jwt_secret_key', DEFAULT_DEV_JWT_SECRET)
    monkeypatch.setattr(settings, 'jwt_previous_secret_keys', '')

    validate_security_settings()
