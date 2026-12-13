"""Default Phase 1 + Phase 2 tool registry builder."""

from app.core.config import Settings
from app.tools.device_tools import register_device_tools
from app.tools.google_tools import register_google_tools
from app.tools.memory_tools import register_memory_tools
from app.tools.registry import ToolRegistry
from app.tools.utility_tools import register_utility_tools
from app.tools.windows_tools import register_windows_tools


def build_default_tool_registry(settings: Settings | None = None) -> ToolRegistry:
    """Instantiate and register all Phase 1 and Phase 2 Jarvis tools."""
    registry = ToolRegistry()
    register_memory_tools(registry)
    register_utility_tools(registry)
    register_device_tools(registry)
    register_google_tools(registry)
    register_windows_tools(
        registry,
        auto_approve_readonly_powershell=(
            settings.powershell_auto_approve_readonly if settings is not None else True
        ),
    )
    return registry
