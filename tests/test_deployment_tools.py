from pathlib import Path

import pytest
from pydantic import ValidationError

from app.config import Settings, settings
from scripts.export_live_data import export_live_data


def test_production_settings_reject_the_development_secret():
    with pytest.raises(ValidationError, match="SECRET_KEY must be configured"):
        Settings(_env_file=None, app_env="production")


def test_production_settings_accept_a_configured_secret():
    configured = Settings(
        _env_file=None,
        app_env="production",
        secret_key="configured-test-secret",
    )

    assert configured.secret_key == "configured-test-secret"


def test_export_refuses_to_overwrite_seed_data():
    with pytest.raises(
        ValueError,
        match="must not overwrite the seed data directory",
    ):
        export_live_data(Path(settings.data_dir))
