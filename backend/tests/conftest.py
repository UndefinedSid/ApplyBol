import os
import pytest

from app.core.config import get_settings


@pytest.fixture(autouse=True, scope="session")
def force_mock_providers():
    """Ensure unit tests run deterministically in mock mode regardless of local .env."""
    os.environ["ASR_PROVIDER"] = "mock"
    os.environ["LLM_PROVIDER"] = "mock"
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()
