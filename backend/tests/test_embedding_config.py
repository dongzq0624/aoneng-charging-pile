import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_embedding_defaults_are_conservative():
    settings = Settings(_env_file=None)

    assert settings.EMBEDDING_BATCH_SIZE == 8
    assert settings.EMBEDDING_ENCODE_TIMEOUT_SECONDS == 60.0


def test_embedding_encode_timeout_is_configurable_with_a_cap():
    settings = Settings(_env_file=None, EMBEDDING_ENCODE_TIMEOUT_SECONDS=90)
    assert settings.EMBEDDING_ENCODE_TIMEOUT_SECONDS == 90.0

    with pytest.raises(ValidationError):
        Settings(_env_file=None, EMBEDDING_ENCODE_TIMEOUT_SECONDS=120.1)
