"""Plugin registry: registration, name lookup, dependency validation and entry-point discovery."""

from __future__ import annotations

from importlib.metadata import entry_points

from .contracts import AnalysisPlugin, CorpusAnalysisPlugin


class PluginRegistry:
    """First-party/external registry with optional Python entry-point discovery."""

    ENTRY_POINT_GROUP = "laclaugpt.analysis_plugins"

    def __init__(self) -> None:
        self._plugins: dict[str, AnalysisPlugin | CorpusAnalysisPlugin] = {}

    def register(self, plugin: AnalysisPlugin | CorpusAnalysisPlugin) -> None:
        plugin.spec.validate()
        if plugin.spec.name in self._plugins:
            raise ValueError(f"analysis plugin already registered: {plugin.spec.name}")
        self._plugins[plugin.spec.name] = plugin

    def get(self, name: str) -> AnalysisPlugin | CorpusAnalysisPlugin:
        try:
            return self._plugins[name]
        except KeyError as exc:
            raise KeyError(f"analysis plugin not registered: {name}") from exc

    def names(self) -> tuple[str, ...]:
        return tuple(sorted(self._plugins))

    def discover(self) -> None:
        """Load external plugins using the standard ``laclaugpt.analysis_plugins`` group."""
        discovered = entry_points()
        selected = discovered.select(group=self.ENTRY_POINT_GROUP)
        for point in selected:
            plugin = point.load()
            if isinstance(plugin, type):
                plugin = plugin()
            self.register(plugin)
