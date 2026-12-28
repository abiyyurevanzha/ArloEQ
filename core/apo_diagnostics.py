"""Read-only Equalizer APO installation and active Windows audio device diagnostics."""

from __future__ import annotations

import logging
import sys
from dataclasses import dataclass, field
from pathlib import Path

logger = logging.getLogger(__name__)

DEFAULT_DEVICE_SELECTOR_PATH = Path(r"C:\Program Files\EqualizerAPO\DeviceSelector.exe")
DEFAULT_CONFIGURATOR_PATH = Path(r"C:\Program Files\EqualizerAPO\Configurator.exe")


@dataclass
class APODiagnostics:
    """Snapshot of Equalizer APO configuration health."""

    healthy: bool
    config_txt_path: str = ""
    config_includes_profile: bool = False
    config_includes_peace: bool = False
    active_devices: list[str] = field(default_factory=list)
    hooked_active_devices: list[str] = field(default_factory=list)
    device_selector_path: str = ""
    issues: list[str] = field(default_factory=list)


def _find_device_selector() -> str:
    for candidate in (DEFAULT_DEVICE_SELECTOR_PATH, DEFAULT_CONFIGURATOR_PATH):
        if candidate.exists():
            return str(candidate)
    return ""


def _read_registry_devices() -> tuple[list[str], list[str]]:
    """Return (active_render_device_names, hooked_active_device_names) on Windows."""
    if sys.platform != "win32":
        return [], []

    try:
        import winreg
    except ImportError:
        return [], []

    hooked_guids: set[str] = set()
    try:
        with winreg.OpenKey(
            winreg.HKEY_LOCAL_MACHINE,
            r"SOFTWARE\EqualizerAPO\Child APOs",
            0,
            winreg.KEY_READ,
        ) as key:
            idx = 0
            while True:
                try:
                    hooked_guids.add(winreg.EnumKey(key, idx).lower())
                    idx += 1
                except OSError:
                    break
    except OSError:
        pass

    active_devices: list[str] = []
    hooked_active: list[str] = []

    render_root = r"SOFTWARE\Microsoft\Windows\CurrentVersion\MMDevices\Audio\Render"
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, render_root, 0, winreg.KEY_READ) as root:
            idx = 0
            while True:
                try:
                    guid = winreg.EnumKey(root, idx)
                    idx += 1
                except OSError:
                    break

                try:
                    with winreg.OpenKey(root, guid, 0, winreg.KEY_READ) as dev_key:
                        state, _ = winreg.QueryValueEx(dev_key, "DeviceState")
                    if state != 1:  # DEVICE_STATE_ACTIVE
                        continue

                    iface = ""
                    adapter = ""
                    with winreg.OpenKey(root, rf"{guid}\Properties", 0, winreg.KEY_READ) as props:
                        try:
                            iface = str(
                                winreg.QueryValueEx(
                                    props, "{a45c254e-df1c-4efd-8020-67d146a850e0},2"
                                )[0]
                            )
                        except OSError:
                            pass
                        try:
                            adapter = str(
                                winreg.QueryValueEx(
                                    props, "{b3f8fa53-0004-438e-9003-51a46e139bfc},6"
                                )[0]
                            )
                        except OSError:
                            pass

                    label = f"{iface} ({adapter})" if iface and adapter else (iface or adapter or guid)
                    active_devices.append(label)
                    if guid.lower() in hooked_guids:
                        hooked_active.append(label)
                except OSError:
                    continue
    except OSError as exc:
        logger.debug("Registry render device scan failed: %s", exc)

    return active_devices, hooked_active


def check_apo_health(apo_profile_path: str | Path) -> APODiagnostics:
    """Inspect Equalizer APO config.txt and Windows registry hooks without modifying anything."""
    profile_path = Path(apo_profile_path)
    config_txt = profile_path.parent / "config.txt"
    selector = _find_device_selector()

    issues: list[str] = []
    includes_profile = False
    includes_peace = False

    if config_txt.exists():
        try:
            text = config_txt.read_text(encoding="utf-8-sig", errors="replace")
            target_name = profile_path.name.lower()
            for raw_line in text.splitlines():
                line = raw_line.strip()
                if not line or line.startswith("#"):
                    continue
                low = line.lower()
                if low.startswith("include:"):
                    included = low.split(":", 1)[1].strip()
                    if included == target_name or included.endswith("\\" + target_name):
                        includes_profile = True
                    if included == "peace.txt" or included.endswith("\\peace.txt"):
                        includes_peace = True
        except OSError as exc:
            issues.append(f"Cannot read {config_txt}: {exc}")
    else:
        issues.append(f"Equalizer APO config.txt not found at {config_txt}.")

    if config_txt.exists() and not includes_profile:
        issues.append(
            f"config.txt does not include '{profile_path.name}'. Add: Include: {profile_path.name}"
        )

    if includes_peace:
        issues.append(
            "config.txt still includes 'peace.txt' (may cause double-EQ with ArloEQ)."
        )

    active_devices, hooked_active = _read_registry_devices()
    if sys.platform == "win32" and active_devices and not hooked_active:
        issues.append(
            "Equalizer APO is NOT enabled on any active playback device. "
            "Open DeviceSelector.exe as Admin, check your Headphones/Speakers, and restart Windows."
        )

    return APODiagnostics(
        healthy=(len(issues) == 0),
        config_txt_path=str(config_txt),
        config_includes_profile=includes_profile,
        config_includes_peace=includes_peace,
        active_devices=active_devices,
        hooked_active_devices=hooked_active,
        device_selector_path=selector,
        issues=issues,
    )
