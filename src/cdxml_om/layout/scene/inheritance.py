"""Incremental restrictions on movement inherited from an ancestor."""

from __future__ import annotations

from collections import Counter
from collections.abc import Generator
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass

from cdxml_om._generated.models import Annotation
from cdxml_om.core.models import CDXMLElement
from cdxml_om.geometry.operations.controls import INHERITANCE, controls_for
from cdxml_om.geometry.operations.controls.dependencies import MotionKind
from cdxml_om.geometry.operations.local import LocalControl
from cdxml_om.geometry.visibility import Scope, containers

from .constraints import FrameBounds, Relative
from .rules import DerivedRule, Key, Rule


@dataclass(frozen=True, slots=True)
class Requirement:
    """A rule can require measurement for some gestures or a uniform displacement."""

    blocked: MotionKind = MotionKind.NONE
    uniform: bool = False


_UNSUPPORTED = Requirement(MotionKind.ALL)
_FRAME = Requirement(MotionKind.TURN | MotionKind.SCALE | MotionKind.POINT, uniform=True)
_DRAG_ONLY = Requirement(MotionKind.TURN | MotionKind.SCALE | MotionKind.POINT)


def requirement(owner: CDXMLElement, key: Key, rule: Rule) -> Requirement | None:
    if isinstance(owner, Annotation):
        # The marker follows the owner's accepted similarity without participating in ink.
        return None
    policy = INHERITANCE.get(type(owner))
    if policy is None or policy.stationary or key is policy.required and not rule.present:
        return _UNSUPPORTED
    if isinstance(rule.control, LocalControl) and not rule.control.bounded:
        return _UNSUPPORTED
    if key is policy.fixed_frame:
        if isinstance(owner, Scope):
            if not isinstance(rule, DerivedRule) or isinstance(
                rule.control, (Relative, FrameBounds)
            ):
                return _FRAME
        elif isinstance(rule.control, LocalControl):
            if policy.paired_handles and controls_for(owner).paired_handles:
                return None
            return _DRAG_ONLY
    if pair := policy.paired_handles:
        if isinstance(owner, pair.model) and key in pair.endpoints:
            # A new endpoint can turn a stored pair of handles into a measured frame.
            return _DRAG_ONLY
    if isinstance(rule, DerivedRule):
        return _UNSUPPORTED
    if isinstance(key, str) or key not in policy.slots:
        return _DRAG_ONLY
    return None


class InheritanceIndex:
    """Count restrictions along the owning path, retaining no projected values.

    Only rules with exceptions need paths. Unlinking a rule, an undo, or changing
    a group's membership must not reclassify controls on unrelated branches.
    """

    def __init__(self) -> None:
        self._paths: dict[CDXMLElement, tuple[Scope, ...]] = {}
        self._rules: dict[CDXMLElement, dict[Key, Requirement]] = {}
        self._counts: dict[Scope, Counter[Requirement]] = {}

    def clear(self) -> None:
        self._paths.clear()
        self._rules.clear()
        self._counts.clear()

    def _count(self, path: tuple[Scope, ...], reason: Requirement, delta: int) -> None:
        for scope in path:
            totals = self._counts.setdefault(scope, Counter())
            totals[reason] += delta
            if not totals[reason]:
                del totals[reason]
                if not totals:
                    del self._counts[scope]

    @contextmanager
    def _changing(
        self, owner: CDXMLElement, path: tuple[Scope, ...]
    ) -> Generator[None, None, None]:
        """A rule and all of its ancestor counts change as one index entry.

        The outer journal restores completed replacements. A cancellation
        midway through a count still needs the exact touched counters, since
        the entry alone cannot tell how far along its path the update got.
        """
        previous = self._paths.get(owner)
        fields = self._rules[owner].copy() if previous is not None else None
        touched = dict.fromkeys((*path, *(previous or ())))
        counts = {scope: self._counts[scope].copy() for scope in touched if scope in self._counts}
        try:
            yield
        except BaseException:
            if previous is None or fields is None:
                self._paths.pop(owner, None)
                self._rules.pop(owner, None)
            else:
                self._paths[owner] = previous
                self._rules[owner] = fields
            for scope in touched:
                if scope in counts:
                    self._counts[scope] = counts[scope]
                else:
                    self._counts.pop(scope, None)
            raise

    def replace(self, owner: CDXMLElement, key: Key, rule: Rule | None) -> None:
        after = requirement(owner, key, rule) if rule else None
        row = self._rules.get(owner)
        previous = row.get(key) if row else None
        if previous == after:
            return
        path = self._paths[owner] if row is not None else tuple(containers(owner))
        with self._changing(owner, path):
            if row is None:
                row = self._rules[owner] = {}
                self._paths[owner] = path
            if previous:
                self._count(path, previous, -1)
            if after:
                row[key] = after
                self._count(path, after, 1)
            else:
                del row[key]
                if not row:
                    del self._paths[owner]
                    del self._rules[owner]

    def _move(self, owner: CDXMLElement, path: tuple[Scope, ...]) -> None:
        previous = self._paths[owner]
        if previous == path:
            return
        with self._changing(owner, path):
            for reason in self._rules[owner].values():
                self._count(previous, reason, -1)
                self._count(path, reason, 1)
            self._paths[owner] = path

    def reparent(self, owner: CDXMLElement, undo: ExitStack) -> None:
        if owner in self._paths:
            undo.callback(self._move, owner, self._paths[owner])
            self._move(owner, tuple(containers(owner)))

    def permits(self, scope: Scope, kind: MotionKind) -> bool:
        return not any(reason.blocked & kind for reason in self._counts.get(scope, ()))

    def needs_uniform(self, scope: Scope) -> bool:
        return any(reason.uniform for reason in self._counts.get(scope, ()))
