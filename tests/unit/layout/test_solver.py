"""A retry must discard the first trial and publish its own measurements atomically."""

from dataclasses import astuple

import pytest

from cdxml_om import CDXMLDocument, MutationError
from cdxml_om.layout import Reflow
from cdxml_om.layout.engine.frames import FramePass


@pytest.mark.parametrize("tagged", [True, False], ids=["expanded", "inherited"])
@pytest.mark.parametrize("fail_at", [None, "measure", "publish"])
def test_position_retry_keeps_frame_references_private(monkeypatch, tagged, fail_at):
    # Moving this sloped bond to the target rounds one ink edge far enough
    # to require a second pass. A tag prevents whole-fragment inheritance.
    tag = '<objecttag Name="T"/>' if tagged else ""
    doc = CDXMLDocument.from_string(
        '<CDXML><page><group id="6" BoundingBox="-50 -50 180 200"><fragment id="5">'
        '<n id="1" p="96.386 103.436"/><n id="2" p="146.386 98.436"/>'
        f'<b B="1" E="2"/>{tag}</fragment></group></page></CDXML>'
    )
    host, fragment = doc.get(6), doc.get(5)
    scene = doc._fields.layout.model.scene
    original = doc.to_string(), doc.to_svg(strict=True), doc.geometry_version
    observed, accepted = [], []
    measure = Reflow.__call__
    publish = FramePass.publish

    def trial(request, lookup):
        assert host not in scene.origins
        result = measure(request, lookup)
        observed.append(lookup._pending[host])
        assert host not in scene.origins
        if fail_at == "measure" and len(observed) == 2:
            raise RuntimeError("failed second measurement")
        return result

    def commit(lookup, undo):
        publish(lookup, undo)
        accepted.append(scene.origins[host])
        if fail_at == "publish":
            raise RuntimeError("failed after installing the reference")

    monkeypatch.setattr(Reflow, "__call__", trial)
    monkeypatch.setattr(FramePass, "publish", commit)
    target = (31.858, 119.796)
    fragment.geometry.position = target
    if fail_at:
        with pytest.raises(MutationError, match="rolled back"):
            _ = fragment.geometry.position
        assert host not in scene.origins
        doc.clear_geometry_cache()
        assert (doc.to_string(), doc.to_svg(strict=True), doc.geometry_version) == original
    else:
        assert astuple(fragment.geometry.position) == pytest.approx(target, abs=0.005, rel=0)
        assert scene.origins[host] is observed[1]
        expected = doc.to_string(), doc.to_svg(strict=True)
        doc.clear_geometry_cache()
        assert (doc.to_string(), doc.to_svg(strict=True)) == expected
    assert len(observed) == 2 and observed[0] is not observed[1]
    if fail_at == "measure":
        assert not accepted
    else:
        assert len(accepted) == 1 and accepted[0] is observed[1]
