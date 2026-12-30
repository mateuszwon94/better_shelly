"""Provide Core's `tests.common` from pytest-homeassistant-custom-component."""

from pathlib import Path

from pytest_homeassistant_custom_component import common

# `common.__all__` lists only a few names, so a star import is not enough.
globals().update({k: v for k, v in vars(common).items() if not k.startswith("_")})

_get_fixture_path = common.get_fixture_path


def get_fixture_path(filename: str, integration: str | None = None) -> Path:
    """Look up integration fixtures in this repository."""
    if integration is None:
        return _get_fixture_path(filename)
    return Path(__file__).parent / "components" / integration / "fixtures" / filename


common.get_fixture_path = get_fixture_path
