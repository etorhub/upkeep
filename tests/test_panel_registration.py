"""Panel URLs change when the shipped JavaScript changes."""

import asyncio
import importlib.util
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import AsyncMock


def test_panel_upgrade_registers_a_new_module_url(tmp_path, monkeypatch):
    package = ModuleType("upkeep_panel_test")
    package.__path__ = []
    constants = ModuleType("upkeep_panel_test.const")
    constants.ICONS_API_URL = "/upkeep_static/upkeep-icons.js"
    constants.ICONS_FILENAME = "panel/dist/upkeep-icons.js"
    constants.PANEL_API_PATH = "/upkeep_static"
    constants.PANEL_API_URL = "/upkeep_static/main.js"
    constants.PANEL_FILENAME = "panel/dist/main.js"
    constants.PANEL_ICON_FALLBACK = "mdi:home-roof"
    constants.PANEL_NAME = "upkeep-panel"
    constants.PANEL_TITLE = "Upkeep"
    constants.PANEL_URL = "upkeep"
    constants.sidebar_icon = lambda entry: "mdi:home-roof"

    register = AsyncMock()
    modules = {
        "upkeep_panel_test": package,
        "upkeep_panel_test.const": constants,
        "homeassistant": ModuleType("homeassistant"),
        "homeassistant.components": ModuleType("homeassistant.components"),
        "homeassistant.components.http": ModuleType("homeassistant.components.http"),
        "homeassistant.config_entries": ModuleType("homeassistant.config_entries"),
        "homeassistant.core": ModuleType("homeassistant.core"),
    }
    modules["homeassistant.components"].frontend = SimpleNamespace()
    modules["homeassistant.components"].panel_custom = SimpleNamespace(async_register_panel=register)
    modules["homeassistant.components.http"].StaticPathConfig = lambda *args, **kwargs: (args, kwargs)
    modules["homeassistant.config_entries"].ConfigEntry = object
    modules["homeassistant.core"].HomeAssistant = object
    for name, module in modules.items():
        monkeypatch.setitem(sys.modules, name, module)

    path = Path(__file__).resolve().parents[1] / "custom_components/upkeep/panel.py"
    spec = importlib.util.spec_from_file_location("upkeep_panel_test.panel", path)
    assert spec and spec.loader
    panel = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(panel)
    panel.__file__ = str(tmp_path / "panel.py")
    bundle = tmp_path / constants.PANEL_FILENAME
    bundle.parent.mkdir(parents=True)

    async def executor(func):
        return func()

    hass = SimpleNamespace(
        data={},
        http=SimpleNamespace(async_register_static_paths=AsyncMock()),
        async_add_executor_job=executor,
    )
    entry = SimpleNamespace(options={}, data={})

    async def register_bundle(content):
        bundle.write_text(content, encoding="utf-8")
        await panel.async_register_panel(hass, entry)
        return register.call_args.kwargs["module_url"]

    first = asyncio.run(register_bundle("old panel"))
    unchanged = asyncio.run(register_bundle("old panel"))
    upgraded = asyncio.run(register_bundle("new panel"))
    assert first.startswith("/upkeep_static/main.js?v=")
    assert unchanged == first
    assert upgraded != first
