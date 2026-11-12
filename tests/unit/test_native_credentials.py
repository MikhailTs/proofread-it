"""Allocation ownership at the production Win32 credential boundary."""

import ctypes
from unittest.mock import MagicMock

import pytest

from proofread_it.providers.credentials import (
    CredentialError,
    Win32CredentialApi,
    WindowsCredentialStore,
    _CredentialW,
)


class FakeLibrary:
    def __init__(self, blob: bytes, *, succeeds: bool = True) -> None:
        self.buffer = (ctypes.c_ubyte * len(blob)).from_buffer_copy(blob)
        self.credential = _CredentialW()
        self.credential.CredentialBlobSize = len(blob)
        self.credential.CredentialBlob = ctypes.cast(
            self.buffer, ctypes.POINTER(ctypes.c_ubyte)
        )
        self.pointer = ctypes.pointer(self.credential)
        self.owned: set[int] = set()
        self.freed: list[int] = []
        self.succeeds = succeeds
        self.CredReadW = MagicMock(side_effect=self.read)
        self.CredWriteW = MagicMock()
        self.CredDeleteW = MagicMock()
        self.CredFree = MagicMock(side_effect=self.free)

    def read(self, target: str, kind: int, flags: int, output: object) -> int:
        assert (target, kind, flags) == ("ProofreadIt/Test", 1, 0)
        if not self.succeeds:
            return 0
        address = ctypes.addressof(self.credential)
        self.owned.add(address)
        ctypes.cast(output, ctypes.POINTER(ctypes.POINTER(_CredentialW)))[0] = self.pointer
        return 1

    def free(self, pointer: object) -> None:
        address = ctypes.cast(pointer, ctypes.c_void_p).value
        assert address is not None
        assert address in self.owned
        self.owned.remove(address)
        self.freed.append(address)

    def assert_released_once(self) -> None:
        assert self.freed == [ctypes.addressof(self.credential)]
        assert not self.owned
        self.CredFree.assert_called_once()


def make_api(monkeypatch: pytest.MonkeyPatch, library: FakeLibrary) -> Win32CredentialApi:
    loader = MagicMock(return_value=library)
    monkeypatch.setattr(ctypes, "WinDLL", loader, raising=False)
    api = Win32CredentialApi()
    loader.assert_called_once_with("Advapi32.dll", use_last_error=True)
    return api


@pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-065")
def test_native_read_copies_and_frees_allocation(monkeypatch: pytest.MonkeyPatch) -> None:
    blob = "credential-юникод".encode("utf-16-le")
    library = FakeLibrary(blob)
    api = make_api(monkeypatch, library)

    assert api.read_blob("ProofreadIt/Test") == blob
    library.assert_released_once()


@pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-065")
def test_native_read_frees_allocation_when_copy_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    library = FakeLibrary(b"sentinel-secret")
    api = make_api(monkeypatch, library)

    def fail_copy(*_args: object) -> bytes:
        raise RuntimeError("copy failed")

    monkeypatch.setattr(ctypes, "string_at", fail_copy)
    with pytest.raises(RuntimeError, match="copy failed") as error:
        api.read_blob("ProofreadIt/Test")
    assert "sentinel-secret" not in str(error.value)
    library.assert_released_once()


@pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-065")
def test_malformed_utf16_is_released_before_decode_error(monkeypatch: pytest.MonkeyPatch) -> None:
    sentinel = "sentinel-secret"
    library = FakeLibrary(sentinel.encode("utf-16-le") + b"\x00\xd8")
    store = WindowsCredentialStore(make_api(monkeypatch, library))

    with pytest.raises(CredentialError, match="malformed") as error:
        store.read("ProofreadIt/Test")
    assert isinstance(error.value.__cause__, UnicodeDecodeError)
    assert sentinel not in str(error.value)
    library.assert_released_once()


@pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-065")
def test_failed_native_read_without_allocation_does_not_free(monkeypatch: pytest.MonkeyPatch) -> None:
    library = FakeLibrary(b"sentinel-secret", succeeds=False)
    api = make_api(monkeypatch, library)
    monkeypatch.setattr(ctypes, "get_last_error", lambda: 5, raising=False)

    with pytest.raises(CredentialError, match="Windows error 5") as error:
        api.read_blob("ProofreadIt/Test")
    assert "sentinel-secret" not in str(error.value)
    assert not library.owned
    assert not library.freed
    library.CredFree.assert_not_called()
