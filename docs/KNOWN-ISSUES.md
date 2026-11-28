# Known issues

## Result window copy shortcut on the Russian keyboard layout

**Status** Open. Observed on Windows 11 build 26300 at revision `02669e5`.

In the result window, select text in `Explanation` or `Result` and press `Ctrl+C` with the Russian keyboard layout active. The clipboard keeps its previous contents. With the English layout, the shortcut copies the selected text. The Tkinter bindings match a Latin `c`, which Tk did not report for the same shortcut on the Russian layout.

To copy the complete corrected text in either layout, use `Copy result`. To copy a selection from either field, switch to the English layout first.

The behavior was observed with both direct and `#Include` startup. The project owner accepted `MAN-PR-012` with this caveat for `spec://proofreader/DESKTOP-ASSISTANT#PR-012`. See [the manual result](../specs/verification.toml).
