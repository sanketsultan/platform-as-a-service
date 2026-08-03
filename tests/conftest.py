"""Global test fixtures — runs before every test module."""

import pytest

from core.events import EventBus, set_event_bus


@pytest.fixture(autouse=True)
def _clear_state():
    """Clear the shared in-memory state before each test to prevent interference."""
    # Clear resources store
    from api.routes.resources import _resources

    _resources.clear()

    # Reset event bus
    set_event_bus(EventBus())

    yield

    # Cleanup after test
    _resources.clear()
