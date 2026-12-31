"""Shared fixtures."""

import pytest


@pytest.fixture(autouse=True)
def _custom_integrations(request):
    """Let Home Assistant load this integration in tests that use it."""
    if "hass" in request.fixturenames:
        request.getfixturevalue("enable_custom_integrations")


@pytest.fixture
def mock_bluetooth_adapters():
    """Replace a fixture that needs Bluetooth libraries this integration doesn't use."""
    yield
