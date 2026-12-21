"""Display choice, including single-screen fallback and negative virtual coordinates."""
import sys

import pytest

from app import windowing


def test_single_display_preserves_default_position_and_launch(monkeypatch):
    monkeypatch.setattr(windowing, "secondary_work_area", lambda: None)
    assert windowing.workspace_geometry(1920, 1080, None) == "1260x830"
    assert windowing.gui_startup_info() is None


def test_workspace_uses_secondary_work_area_in_tk_units():
    assert windowing.workspace_geometry(1920, 1080, (1920, -66, 3627, 953)) == "1260x830+2135+9"
    assert windowing.workspace_geometry(1920, 1080, (-1920, 0, 0, 1032)) == "1260x830+-1598+81"
    assert windowing.workspace_geometry(1920, 1080, (0, -1080, 1920, -48)) == "1260x830+322+-999"


@pytest.mark.skipif(sys.platform != "win32", reason="Windows monitor enumeration")
def test_secondary_is_selected_by_flag_not_display_number(monkeypatch):
    import win32api
    import win32con

    primary = {"Flags": 1, "Work": (0, 0, 1920, 1032)}
    secondary = {"Flags": 0, "Work": (-1920, 0, 0, 1032)}
    displays = [secondary, primary]
    monkeypatch.setattr(win32api, "EnumDisplayMonitors", lambda: [(s, None, None) for s in displays])
    monkeypatch.setattr(win32api, "GetMonitorInfo", lambda s: s)
    assert windowing.secondary_work_area() == secondary["Work"]
    startup = windowing.gui_startup_info()
    assert startup.dwFlags & win32con.STARTF_USESHOWWINDOW
    assert startup.wShowWindow == win32con.SW_SHOWNOACTIVATE
    displays.remove(secondary)
    assert windowing.secondary_work_area() is None
