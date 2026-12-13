"""Starts iSpy. Used by start.bat (or run: python launch.py).
On Windows it also fixes two console problems:
- colours: Streamlit's coloured text showed up as junk like '<-[0m'
- freezing: clicking inside the black window turns on 'Select' mode, which pauses the whole app
  (and any book being written) until you press Esc. That mode is switched off here."""
import os
import sys


def fix_windows_console():
    if os.name != "nt":
        return
    try:
        import ctypes
        k = ctypes.windll.kernel32
        mode = ctypes.c_uint32()
        h_in = k.GetStdHandle(-10)
        if k.GetConsoleMode(h_in, ctypes.byref(mode)):
            # QuickEdit off (0x40), keep extended flags (0x80): a stray click can no longer pause the app
            k.SetConsoleMode(h_in, (mode.value & ~0x0040) | 0x0080)
        h_out = k.GetStdHandle(-11)
        if k.GetConsoleMode(h_out, ctypes.byref(mode)):
            k.SetConsoleMode(h_out, mode.value | 0x0004)  # understand colour codes
        k.SetConsoleTitleW("iSpy - keep this window open")
    except Exception:
        pass


if __name__ == "__main__":
    fix_windows_console()
    here = os.path.dirname(os.path.abspath(__file__))
    os.chdir(here)
    print("Starting iSpy. Your browser will open in a moment.")
    print("Keep this window open while you use the app; close it to stop iSpy.\n")
    from streamlit.web import cli
    sys.argv = ["streamlit", "run", os.path.join(here, "app.py"), "--server.address=localhost",
                "--browser.gatherUsageStats=false", "--server.headless=false"] + sys.argv[1:]
    sys.exit(cli.main())
