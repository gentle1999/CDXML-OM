"""Project editable reaction groups into ChemDraw's page-level exchange form."""

from __future__ import annotations

from cdxml_om._generated.models import (
    Annotation,
    Arrow,
    Fragment,
    Graphic,
    Group,
    Page,
    ReactionStep,
    Text,
)
from cdxml_om.core.document import CDXMLDocument
from cdxml_om.core.markers import Hint
from cdxml_om.core.models import CDXMLElement


def _check_wrapper(group: Group) -> None:
    # A group with its own formatting, metadata or foreign attributes is an
    # authored object. Never discard it in order to make a step look flat.
    # Native Save As stamps bounds and layers even on our plain wrappers.
    allowed: tuple[str, ...] = (Group.id.property_id, Group.z.property_id)
    if any(row.keyword == Hint.AXES for row in group.annotations):
        allowed += (Group.bounding_box.property_id,)
    elif group.z:
        raise ValueError("cannot flatten a reaction group with additional properties")
    if group.has_extra_data(*allowed) or any(row.keyword != Hint.AXES for row in group.annotations):
        raise ValueError("cannot flatten a reaction group with additional properties")


def _participants(document: CDXMLDocument, group: Group | Page, step: ReactionStep) -> None:
    wrappers: list[Group] = []

    def fragments(refs: tuple[CDXMLElement, ...]) -> tuple[CDXMLElement, ...]:
        members: list[CDXMLElement] = []
        for ref in refs:
            if not isinstance(ref, Group):
                members.append(ref)
                continue
            _check_wrapper(ref)
            if (
                ref.parent is not group
                or len(ref.fragments) != 1
                or any(not isinstance(c, (Fragment, Annotation)) for c in ref.children)
            ):
                raise ValueError("a reaction participant must wrap exactly one molecule")
            wrappers.append(ref)
            members.append(ref.fragments[0])
        return tuple(members)

    # Replace the references before removing their group targets. The atom
    # pairs already point to nodes and therefore survive both regroupings.
    step.reactants = fragments(step.reactants)
    step.products = fragments(step.products)
    if step.reaction_step_objects_above_arrow:
        step.reaction_step_objects_above_arrow = fragments(step.reaction_step_objects_above_arrow)
    if step.reaction_step_objects_below_arrow:
        step.reaction_step_objects_below_arrow = fragments(step.reaction_step_objects_below_arrow)
    for wrapper in dict.fromkeys(wrappers):
        document.ungroup(wrapper)


def _saved_group(page: Page, step: ReactionStep) -> Group | None:
    """Recover our drawing wrapper when ChemDraw hoisted just the scheme."""
    shafts = step.arrows
    if not shafts or not isinstance(group := shafts[0].parent, Group):
        return None
    if not any(row.keyword == Hint.AXES for row in group.annotations):
        return None
    roles = {
        *step.reactants,
        *step.products,
        *step.reaction_step_plusses,
        *shafts,
        *step.reaction_step_objects_above_arrow,
        *step.reaction_step_objects_below_arrow,
    }
    for ref in shafts:
        if isinstance(ref, Graphic) and isinstance(ref.superseded_by, Arrow):
            roles.add(ref.superseded_by)
    host = group.parent
    while isinstance(host, Group):
        host = host.parent
    if any(ref.parent is not group for ref in roles) or host is not page:
        raise ValueError("cannot flatten a reaction with participants outside its drawing group")
    for item in group.children:
        if item in roles or isinstance(item, Annotation):
            continue
        if isinstance(item, Graphic) and item.superseded_by in roles:
            continue
        if isinstance(item, Text) and item.plain_text.strip() == "+":
            continue
        raise ValueError("cannot flatten a reaction inside a group with unrelated members")
    return group


def flatten_reaction_groups(document: CDXMLDocument) -> None:
    """Modify only the detached export. Keep page schemes and other groups intact."""
    reactions: dict[Group, ReactionStep] = {}
    participants: list[tuple[Page, ReactionStep]] = []
    ancestors: dict[Group, None] = {}
    for scheme in document.reaction_schemes:
        group = scheme.parent
        if isinstance(group, Page):
            if len(group.reaction_schemes) != 1 or len(scheme.reaction_steps) != 1:
                continue
            step = scheme.reaction_steps[0]
            wrapper = _saved_group(group, step)
            if wrapper is None:
                if any(
                    isinstance(ref, Group)
                    and any(row.keyword == Hint.AXES for row in ref.annotations)
                    for ref in (*step.reactants, *step.products)
                ):
                    participants.append((group, step))
                continue
            group = wrapper
        elif isinstance(group, Group) and len(group.reaction_schemes) != 1:
            raise ValueError("cannot flatten a group with multiple reaction steps")
        if not isinstance(group, Group):
            continue
        if group in reactions or len(scheme.reaction_steps) != 1:
            raise ValueError("cannot flatten a group with multiple reaction steps")
        _check_wrapper(group)
        reactions[group] = scheme.reaction_steps[0]
        parent = group.parent
        while isinstance(parent, Group):
            ancestors[parent] = None
            parent = parent.parent
        if not isinstance(parent, Page):
            raise ValueError("expected a reaction on a page")
    if not reactions and not participants:
        return
    for parent in ancestors:
        _check_wrapper(parent)
        if parent in reactions or any(
            not isinstance(item, Annotation) and item not in reactions and item not in ancestors
            for item in parent.children
        ):
            raise ValueError("cannot flatten a reaction inside a group with unrelated members")
    with document.transaction():
        for page, step in participants:
            _participants(document, page, step)
        for outer in ancestors:
            document.ungroup(outer)
        for group, step in reactions.items():
            _participants(document, group, step)
            document.ungroup(group)
