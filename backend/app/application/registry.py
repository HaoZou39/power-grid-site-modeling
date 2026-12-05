from backend.app.domain.plugins import PluginRegistry
from plugins.demo.plugin import DemoAlgorithmPlugin
from plugins.routing_plugin import RoutingPlugin
from plugins.routing_reevaluation_plugin import ReevaluateRoutesPlugin
from plugins.reevaluation_plugin import ReevaluatePosesPlugin
from plugins.site_plugin import (
    BuildScenePlugin,
    CmaEsSitePlugin,
    GuidedSitePlugin,
    MultiStartAdamSitePlugin,
    PartitionedGuidedSitePlugin,
    PrepareScenePlugin,
)


def build_registry(route_favorites=None) -> PluginRegistry:
    registry = PluginRegistry()
    registry.register(DemoAlgorithmPlugin())
    registry.register(RoutingPlugin())
    registry.register(ReevaluateRoutesPlugin(route_favorites))
    registry.register(GuidedSitePlugin())
    registry.register(PartitionedGuidedSitePlugin())
    registry.register(CmaEsSitePlugin())
    registry.register(MultiStartAdamSitePlugin())
    registry.register(PrepareScenePlugin())
    registry.register(BuildScenePlugin())
    registry.register(ReevaluatePosesPlugin())
    return registry
