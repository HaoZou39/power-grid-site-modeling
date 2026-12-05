"""Resolve scene-owned map edits while the caller holds the scene lock."""

from backend.app.infrastructure.route_favorites import with_route_favorites


def bind_workspace_geometry(scene_name, config, regions, favorites, *, review=False):
    if regions is not None:
        config = regions.bind(scene_name, "routing", config)
    if favorites is not None:
        from plugins.routing_reevaluation_plugin import ReevaluateRoutesConfig
        config = with_route_favorites(config, favorites, ReevaluateRoutesConfig if review else None)
    return config
