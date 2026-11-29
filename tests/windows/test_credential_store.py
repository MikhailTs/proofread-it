"""Explicit native Windows Credential Manager round-trip verification."""

import re
from uuid import uuid4

import pytest

from proofread_it.providers.credentials import CredentialError, WindowsCredentialStore


@pytest.mark.spec(
    "spec://proofreader/DESKTOP-ASSISTANT#PR-064",
    "spec://proofreader/DESKTOP-ASSISTANT#PR-073",
)
@pytest.mark.credential_store
def test_generic_credential_round_trip_uses_a_temporary_target() -> None:
    target = f"ProofreadIt/Test/{uuid4()}"
    sentinel = f"credential-store-sentinel-{uuid4()}"
    replacement = f"credential-store-replacement-{uuid4()}"
    store = WindowsCredentialStore()
    created = False
    try:
        store.write(target, sentinel)
        created = True

        assert store.read(target) == sentinel
        store.write(target, replacement)
        assert store.read(target) == replacement
    finally:
        if created:
            store.delete(target)
    with pytest.raises(CredentialError, match=re.escape(f"credential {target!r} was not found")):
        store.read(target)
