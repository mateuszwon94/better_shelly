"""Run the Home Assistant Core test suite against this fork.

The tests are copied from Core unchanged, so the fork has to be importable as
`homeassistant.components.shelly`.
"""

from pathlib import Path

import homeassistant.components
import pytest

homeassistant.components.__path__.insert(
    0, str(Path(__file__).parents[1] / "custom_components")
)


@pytest.fixture(autouse=True)
def ignore_missing_translations() -> list[str]:
    """Accept Core's parametrization; translations are not checked here."""
    return []


@pytest.fixture
def custom_integrations_enabled() -> bool:
    """Load the fork only as the built-in integration set up above."""
    return False
