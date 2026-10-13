"""Scaffold-level package smoke test."""

import pytest


@pytest.mark.spec_exempt(
    reason='Packaging smoke test; no independent normative product decision.',
)
def test_package_is_importable() -> None:
    import proofread_it

    assert proofread_it.__name__ == "proofread_it"
