"""Run the Home Assistant Core test suite against this fork.

The tests are copied from Core unchanged, so the fork has to be importable as
`homeassistant.components.shelly`.
"""

from collections.abc import Generator
from pathlib import Path
from unittest.mock import PropertyMock, patch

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
def entity_registry_enabled_by_default() -> Generator[None]:
    """Enable entities which are disabled by default (from Core's conftest)."""
    with patch(
        "homeassistant.helpers.entity.Entity.entity_registry_enabled_default",
        return_value=True,
        new_callable=PropertyMock,
    ):
        yield
