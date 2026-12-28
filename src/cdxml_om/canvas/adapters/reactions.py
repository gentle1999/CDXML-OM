"""Project and recognize a single reaction on a group or a native page."""

from __future__ import annotations

from itertools import pairwise

from cdxml_om._generated.models import Arrow, Fragment, Graphic, Node, ReactionScheme, ReactionStep
from cdxml_om._generated.models import Group as NativeGroup
from cdxml_om._generated.models import Page as NativePage
from cdxml_om._generated.models import Text as NativeText
from cdxml_om.core.models import CDXMLElement

from ..coordinates import Unit
from ..drawing import Group, Page, Surface, Text
from ..parts import Address, Member, Target
from ..reactions import Reaction
from ..shapes import Stroke, StrokeKind
from ..structure import Atom, Molecule
from .context import Projection
from .dependencies import MEMBERS, Dependencies, Relation, ports
from .readers import optional

# Roles consume descendant identities only. The registry supplies their IDs.
CREATE_READS = ports(Relation.MEMBERS)
SURFACE_MEMBERS = Dependencies(
    MEMBERS.reads,
    MEMBERS.writes | ports(ReactionStep.reaction_step_plusses),
    MEMBERS.effects,
)


def refresh_pluses(ctx: Projection, parent: Surface) -> None:
    """Relink the bound step even when ChemDraw moved its scheme to the page."""
    if not parent.__cdxml_extra_pluses__ or not (reaction := parent.reaction):
        return
    step = ctx.resolve(Target(parent, Address(Member.REACTION_STEP, 0)))
    if isinstance(step, ReactionStep):
        step.reaction_step_plusses = tuple(ctx.native(sign, NativeText) for sign in reaction.pluses)


def create(ctx: Projection, group: Group, native: NativeGroup) -> None:
    """Write roles once, after all participants have acquired native identities."""
    step = group.reaction
    if step is None or group.__cdxml_has_retained_reaction__():
        # An imported scheme is already an illustration with its original
        # links, mapping provenance and any auxiliary ChemDraw graphics.
        return

    def participants(side: tuple[Molecule, ...]) -> tuple[NativeGroup, ...]:
        groups: list[NativeGroup] = []
        for molecule in side:
            owner = molecule.parent
            if not isinstance(owner, Group) or owner.parent is not group:
                raise ValueError("each reaction participant needs its own group")
            groups.append(ctx.native(owner, NativeGroup))
        return tuple(groups)

    mapping = tuple(ctx.native(atom, Node) for pair in step.atom_map for atom in pair)
    native.reaction_schemes.create().reaction_steps.create(
        reactants=participants(step.reactants),
        products=participants(step.products),
        arrows=(ctx.native(step.arrow, Arrow),),
        reaction_step_plusses=tuple(ctx.native(sign, NativeText) for sign in step.pluses) or None,
        reaction_step_objects_below_arrow=participants(step.agents) or None,
        reaction_step_atom_map=mapping or None,
        reaction_step_atom_map_manual=mapping or None,
    )


def _participants(
    ctx: Projection, group: Surface, refs: tuple[CDXMLElement, ...]
) -> tuple[Molecule, ...] | None:
    result: list[Molecule] = []
    for ref in refs:
        if isinstance(ref, Fragment):
            direct = ctx.logical.get(ref)
            if not isinstance(direct, Molecule) or direct.parent is not group:
                return None
            result.append(direct)
            continue
        if (
            not isinstance(ref, NativeGroup)
            or len(ref.fragments) != 1
            or ref.groups
            or ref.reaction_schemes
        ):
            return None
        owner = ctx.logical.get(ref)
        molecule = ctx.logical.get(ref.fragments[0])
        if not (
            isinstance(owner, Group)
            and owner.parent is group
            and isinstance(molecule, Molecule)
            and molecule.parent is owner
        ):
            return None
        result.append(molecule)
    return tuple(result)


def _mapping(
    ctx: Projection, step: ReactionStep, left: set[Molecule], right: set[Molecule]
) -> tuple[tuple[Atom, Atom], ...] | None:
    refs = step.reaction_step_atom_map
    if not refs:
        manual, automatic = step.reaction_step_atom_map_manual, step.reaction_step_atom_map_auto
        if len(manual) % 2 or len(automatic) % 2:
            return None
        refs = manual + automatic
    if len(refs) % 2:
        return None
    pairs: list[tuple[Atom, Atom]] = []
    seen: set[Atom] = set()
    for a, b in zip(refs[::2], refs[1::2], strict=True):
        start, end = ctx.logical.get(a), ctx.logical.get(b)
        if not (
            isinstance(a, Node)
            and isinstance(b, Node)
            and isinstance(start, Atom)
            and isinstance(end, Atom)
            and start.molecule in left
            and end.molecule in right
            and start not in seen
            and end not in seen
        ):
            return None
        seen.update((start, end))
        pairs.append((start, end))
    return tuple(pairs)


def _separators(
    group: Surface, sides: tuple[tuple[Molecule, ...], ...], exclude: set[Text]
) -> list[Text | None] | None:
    """ChemDraw can retain '+' captions while dropping ReactionStepPlusses."""
    candidates = [
        text
        for text in group.children
        if isinstance(text, Text) and text.value.strip() == "+" and text not in exclude
    ]
    if not candidates:
        return []
    result: list[Text | None] = []
    band = 1.5 * group.units.stylesheet.bond_length_in(Unit.CM)

    def midpoint(molecule: Molecule) -> tuple[float, float]:
        coords = [group.world.inverse(atom.world.origin) for atom in molecule.atoms]
        xs, ys = zip(*coords, strict=True)
        return (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2

    for index, side in enumerate(sides):
        if any(not m.atoms for m in side):
            return None
        for (x1, y1), (x2, y2) in pairwise(map(midpoint, side)):
            hits = [
                sign
                for sign in candidates
                if min(x1, x2) < sign.local.origin[0] < max(x1, x2)
                and abs(sign.local.origin[1] - (y1 + y2) / 2) < band
            ]
            if len(hits) > 1 or (hits and hits[0] in result):
                return None
            if hits:
                result.append(hits[0])
            elif index < 2:
                result.append(None)
    return result


def _read(ctx: Projection, group: Group | Page, step: ReactionStep) -> Reaction | None:
    reactants = _participants(ctx, group, step.reactants)
    products = _participants(ctx, group, step.products)
    # Conditions written as captions stay ordinary text. Only molecular
    # participants acquire the agent role, even on a shared annotation row.
    conditions = step.reaction_step_objects_above_arrow + step.reaction_step_objects_below_arrow
    if len(set(conditions)) != len(conditions) or any(
        isinstance(ref, NativeText)
        and (not isinstance(label := ctx.logical.get(ref), Text) or label.parent is not group)
        for ref in conditions
    ):
        return None
    agents = _participants(
        ctx, group, tuple(ref for ref in conditions if not isinstance(ref, NativeText))
    )
    if not reactants or not products or agents is None:
        return None
    participants = (*reactants, *products, *agents)
    if len(set(participants)) != len(participants):
        return None
    arrow = _shaft(ctx, step)
    if arrow is None or arrow.parent is not group:
        return None
    pluses: list[Text] = []
    for ref in step.reaction_step_plusses:
        sign = ctx.logical.get(ref)
        if (
            not isinstance(ref, NativeText)
            or not isinstance(sign, Text)
            or sign.parent is not group
            or sign in pluses
            or ref in conditions
            or sign.value.strip() != "+"
        ):
            return None
        pluses.append(sign)
    mapping = _mapping(ctx, step, set(reactants), set(products))
    if mapping is None:
        return None

    def band(refs: tuple[CDXMLElement, ...]) -> tuple[Molecule | Text, ...]:
        items: list[Molecule | Text] = []
        for ref in refs:
            if isinstance(ref, NativeText):
                caption = ctx.logical[ref]
                assert isinstance(caption, Text)
                items.append(caption)
            else:
                molecule = ctx.logical[ref.fragments[0] if isinstance(ref, NativeGroup) else ref]
                assert isinstance(molecule, Molecule)
                items.append(molecule)
        return tuple(items)

    above = band(step.reaction_step_objects_above_arrow)
    below = band(step.reaction_step_objects_below_arrow)
    slots: list[Text | None] = [*pluses]
    if not pluses or len(pluses) < len(reactants) + len(products) - 2:
        recovered = _separators(
            group,
            (
                reactants,
                products,
                *(
                    tuple(v for v in band_items if isinstance(v, Molecule))
                    for band_items in (above, below)
                ),
            ),
            {v for v in (*above, *below) if isinstance(v, Text)},
        )
        if recovered is None:
            return None
        if all(sign in recovered for sign in pluses):
            slots = recovered
        elif any(sign is not None and sign not in pluses for sign in recovered):
            return None
    return Reaction(
        group,
        reactants,
        products,
        agents,
        arrow,
        tuple(slots),
        mapping,
        above,
        below,
    )


def _shaft(ctx: Projection, step: ReactionStep) -> Stroke | None:
    # Both a superseded graphic and its replacement can name one shaft.
    if not all(isinstance(ref, (Arrow, Graphic)) for ref in step.arrows):
        return None
    shafts = {ctx.logical.get(ref) for ref in step.arrows}
    if len(shafts) != 1:
        return None
    shaft = shafts.pop()
    return shaft if isinstance(shaft, Stroke) and shaft.kind is StrokeKind.ARROW else None


def bind(ctx: Projection, scheme: ReactionScheme, *, importing: bool) -> None:
    """Expose one step after its complete source and replacement links are captured."""
    native = scheme.parent
    if not isinstance(native, (NativeGroup, NativePage)):
        return
    if len(native.reaction_schemes) != 1 or len(scheme.reaction_steps) != 1:
        return
    step = scheme.reaction_steps[0]
    shaft = optional(lambda: _shaft(ctx, step))
    if shaft is None or not isinstance(group := shaft.parent, (Group, Page)):
        return
    # Native Save As may move the scheme out of the editable drawing group.
    if ctx.objects[group] is not native and not (
        isinstance(native, NativePage)
        and ctx.objects[group.sheet] is native
        and isinstance(group, Group)
        and not ctx.native(group, NativeGroup).reaction_schemes
    ):
        return
    if importing:
        if group.reaction or not (reaction := optional(lambda: _read(ctx, group, step))):
            return
        group.__cdxml_restore_reaction__(reaction)
    elif group.reaction is None or group.reaction.arrow is not shaft:
        return
    ctx.bind_members(group, Member.REACTION_STEP, step)
    if not importing:
        refresh_pluses(ctx, group)
