"""Interactive management for the configured Windows generic credential."""

import argparse
import getpass
import sys
import warnings
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import NoReturn

from proofread_it.config.loader import ConfigurationError, load_settings
from proofread_it.providers.credentials import (
    CredentialError,
    CredentialStore,
    WindowsCredentialStore,
)


class _CredentialArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        # Invalid arguments can themselves contain a secret; never echo them.
        self.print_usage(sys.stderr)
        self.exit(2, f"{self.prog}: error: invalid arguments\n")


def _parser() -> argparse.ArgumentParser:
    parser = _CredentialArgumentParser(prog="proofread-it-credential")
    parser.add_argument("--settings", required=True, type=Path)
    parser.add_argument("action", choices=("set", "remove"))
    return parser


def _standard_input_is_console() -> bool:
    stream = sys.stdin
    try:
        if stream is None or not stream.isatty():
            return False
        if sys.platform != "win32":
            return True

        import ctypes
        import msvcrt

        handle = msvcrt.get_osfhandle(stream.fileno())
        mode = ctypes.c_uint32()
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.GetConsoleMode.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32)]
        kernel32.GetConsoleMode.restype = ctypes.c_int
        return bool(kernel32.GetConsoleMode(handle, ctypes.byref(mode)))
    except (AttributeError, OSError, ValueError):
        return False


def main(
    argv: Sequence[str] | None = None,
    *,
    store: CredentialStore | None = None,
    prompt: Callable[[str], str] = getpass.getpass,
) -> int:
    """Set or remove the configured generic credential without printing its value."""
    options = _parser().parse_args(argv)
    try:
        try:
            settings = load_settings(options.settings)
        except ConfigurationError:
            raise ConfigurationError("Cannot load credential settings.") from None
        if settings.credential.source != "windows_credential_manager":
            raise ConfigurationError(
                "settings.credential.source must be 'windows_credential_manager' "
                "for credential management"
            )
        target = settings.credential.target
        if target is None:
            raise ConfigurationError("settings.credential.target is required")

        selected_store = WindowsCredentialStore() if store is None else store
        if options.action == "set":
            try:
                if prompt is getpass.getpass and not _standard_input_is_console():
                    raise CredentialError("Hidden input is unavailable; no credential was stored.")
                with warnings.catch_warnings():
                    warnings.simplefilter("error", getpass.GetPassWarning)
                    api_key = prompt("OpenAI API key: ")
            except (getpass.GetPassWarning, OSError, EOFError) as error:
                raise CredentialError("Hidden input is unavailable; no credential was stored.") from error
            selected_store.write(target, api_key)
            del api_key
            print(f"Stored Windows credential {target!r} for the current user.")
        else:
            selected_store.delete(target)
            print(f"Removed Windows credential {target!r} for the current user.")
    except (ConfigurationError, CredentialError) as error:
        print(str(error), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
