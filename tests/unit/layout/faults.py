"""Observe placement publication within the logical edit transaction."""

from cdxml_om.geometry.coordinates.state import ComponentState


def observe_placements(monkeypatch, callback):
    publish = ComponentState.install

    def observed(state, field, source, inherited_spelling):
        publish(state, field, source, inherited_spelling)
        callback(field.owner, field.property_id)

    monkeypatch.setattr(ComponentState, "install", observed)
