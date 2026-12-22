"""Ordered DTD content-model matching primitives.

This module knows only the importer vocabulary and child-name tokens. Callers
remain responsible for deciding which XML nodes participate in the token stream
and for mapping an insertion gap back to a retained XML tree.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from functools import lru_cache
from itertools import chain
from typing import Literal

ContentKind = Literal["element", "seq", "or", "pcdata", "empty", "any"]
Occurrence = Literal["once", "opt", "mult", "plus"]
PCDATA_TOKEN = "#PCDATA"

_CONTENT_KINDS = frozenset({"element", "seq", "or", "pcdata", "empty", "any"})
_OCCURRENCES = frozenset({"once", "opt", "mult", "plus"})


@dataclass(frozen=True, slots=True)
class ContentModel:
    """An immutable node in a parsed DTD content model.

    ``name`` is the exact child-element token for ``element`` nodes. Text is
    represented by :data:`PCDATA_TOKEN`. Occurrence applies to the node as a
    whole, including sequence and choice nodes.
    """

    kind: ContentKind
    occurrence: Occurrence = "once"
    name: str | None = None
    children: tuple[ContentModel, ...] = ()

    def __post_init__(self) -> None:
        # Normalize at the boundary so hashing and the compiler cache remain
        # safe even when a caller supplies a list despite the tuple annotation.
        object.__setattr__(self, "children", tuple(self.children))
        if self.kind not in _CONTENT_KINDS:
            raise ValueError(f"unsupported content-model kind: {self.kind!r}")
        if self.occurrence not in _OCCURRENCES:
            raise ValueError(f"unsupported content-model occurrence: {self.occurrence!r}")
        if self.kind == "element":
            if not self.name:
                raise ValueError("element content-model nodes require a non-empty name")
            if self.children:
                raise ValueError("element content-model nodes cannot have children")
        elif self.name is not None:
            raise ValueError(f"{self.kind} content-model nodes cannot have a name")
        if self.kind in {"pcdata", "empty", "any"} and self.children:
            raise ValueError(f"{self.kind} content-model nodes cannot have children")
        if self.kind == "or" and not self.children:
            raise ValueError("choice content-model nodes require at least one child")

    def accepts(self, tokens: Iterable[str]) -> bool:
        """Return whether tokens are a complete ordered match for this model."""
        automaton = _compile(self)
        states = _closure(automaton, (automaton.start,), allow_skips=False)
        for token in tokens:
            states = _step(automaton, states, token, allow_skips=False)
            if not states:
                return False
        return automaton.end in states

    def is_viable(self, tokens: Iterable[str]) -> bool:
        """Return whether tokens preserve order in some valid model sequence.

        This is useful while a document is incomplete: required known children
        may still be absent, but existing children must remain an ordered
        subsequence of at least one complete content-model word.
        """
        automaton = _compile(self)
        states = _closure(automaton, (automaton.start,), allow_skips=True)
        for token in tokens:
            states = _step(automaton, states, token, allow_skips=True)
            if not states:
                return False
        return automaton.end in states

    def choose_insertion_gap(self, tokens: Iterable[str], child: str) -> int | None:
        """Choose the latest legal child insertion gap, preferring full matches.

        A returned gap is an index from ``0`` through ``len(tokens)``. The
        latest full-accepting candidate wins; if no candidate completely
        matches yet, the latest candidate that preserves viability wins.
        ``None`` means the child cannot be inserted while preserving order.
        Prefix and suffix automaton states are computed once, so all candidate
        gaps take O(n) matcher steps for a fixed content model.
        """
        sequence = tuple(tokens)
        append_gap = len(sequence)
        if self.accepts(chain(sequence, (child,))):
            return append_gap

        automaton = _compile(self)
        prefix_full = _prefix_states(automaton, sequence, allow_skips=False)
        suffix_full = _suffix_states(automaton, sequence, allow_skips=False)

        for gap in range(len(sequence), -1, -1):
            after_child = _step(automaton, prefix_full[gap], child, allow_skips=False)
            if after_child.intersection(suffix_full[gap]):
                return gap

        prefix_viable = _prefix_states(automaton, sequence, allow_skips=True)
        suffix_viable = _suffix_states(automaton, sequence, allow_skips=True)
        for gap in range(len(sequence), -1, -1):
            after_child = _step(automaton, prefix_viable[gap], child, allow_skips=True)
            if after_child.intersection(suffix_viable[gap]):
                return gap
        return None


@dataclass(frozen=True, slots=True)
class _Transition:
    token: str | None
    target: int


@dataclass(frozen=True, slots=True)
class _Automaton:
    start: int
    end: int
    epsilon: tuple[tuple[int, ...], ...]
    transitions: tuple[tuple[_Transition, ...], ...]
    reverse_epsilon: tuple[tuple[int, ...], ...]
    reverse_transitions: tuple[tuple[tuple[int, str | None], ...], ...]


class _Builder:
    def __init__(self) -> None:
        self.epsilon: list[list[int]] = []
        self.transitions: list[list[_Transition]] = []

    def state(self) -> int:
        index = len(self.epsilon)
        self.epsilon.append([])
        self.transitions.append([])
        return index

    def add_epsilon(self, start: int, end: int) -> None:
        self.epsilon[start].append(end)

    def add_transition(self, start: int, token: str | None, end: int) -> None:
        self.transitions[start].append(_Transition(token, end))

    def node(self, model: ContentModel) -> tuple[int, int]:
        if model.kind == "element":
            start, end = self.state(), self.state()
            self.add_transition(start, model.name, end)
            return self.occurrence(model, start, end)
        if model.kind == "pcdata":
            start, end = self.state(), self.state()
            # A parsed DTD #PCDATA node denotes a text run, and callers may
            # expose zero, one, or several runs for empty/mixed-content XML.
            self.add_epsilon(start, end)
            self.add_transition(start, PCDATA_TOKEN, start)
            return self.occurrence(model, start, end)
        if model.kind == "any":
            start, end = self.state(), self.state()
            self.add_epsilon(start, end)
            self.add_transition(start, None, start)
            return self.occurrence(model, start, end)
        if model.kind == "empty":
            start, end = self.state(), self.state()
            self.add_epsilon(start, end)
            return self.occurrence(model, start, end)

        start, end = self.state(), self.state()
        child_fragments = [self.node(child) for child in model.children]
        if model.kind == "seq":
            cursor = start
            for child_start, child_end in child_fragments:
                self.add_epsilon(cursor, child_start)
                cursor = child_end
            self.add_epsilon(cursor, end)
        else:
            for child_start, child_end in child_fragments:
                self.add_epsilon(start, child_start)
                self.add_epsilon(child_end, end)
        return self.occurrence(model, start, end)

    def occurrence(self, model: ContentModel, start: int, end: int) -> tuple[int, int]:
        if model.occurrence == "once":
            return start, end
        wrapper_start, wrapper_end = self.state(), self.state()
        self.add_epsilon(wrapper_start, start)
        self.add_epsilon(end, wrapper_end)
        if model.occurrence in {"opt", "mult"}:
            self.add_epsilon(wrapper_start, wrapper_end)
        if model.occurrence in {"mult", "plus"}:
            self.add_epsilon(end, start)
        return wrapper_start, wrapper_end

    def freeze(self, start: int, end: int) -> _Automaton:
        reverse_epsilon: list[list[int]] = [[] for _ in self.epsilon]
        reverse_transitions: list[list[tuple[int, str | None]]] = [[] for _ in self.transitions]
        for source, targets in enumerate(self.epsilon):
            for target in targets:
                reverse_epsilon[target].append(source)
        for source, transitions in enumerate(self.transitions):
            for transition in transitions:
                reverse_transitions[transition.target].append((source, transition.token))
        return _Automaton(
            start=start,
            end=end,
            epsilon=tuple(tuple(targets) for targets in self.epsilon),
            transitions=tuple(tuple(items) for items in self.transitions),
            reverse_epsilon=tuple(tuple(sources) for sources in reverse_epsilon),
            reverse_transitions=tuple(tuple(items) for items in reverse_transitions),
        )


@lru_cache(maxsize=512)
def _compile(model: ContentModel) -> _Automaton:
    builder = _Builder()
    start, end = builder.node(model)
    return builder.freeze(start, end)


def _closure(
    automaton: _Automaton, states: Iterable[int], *, allow_skips: bool, reverse: bool = False
) -> frozenset[int]:
    epsilon = automaton.reverse_epsilon if reverse else automaton.epsilon
    reached = set(states)
    stack = list(reached)
    while stack:
        state = stack.pop()
        for target in epsilon[state]:
            if target not in reached:
                reached.add(target)
                stack.append(target)
        if allow_skips:
            if reverse:
                for source, _token in automaton.reverse_transitions[state]:
                    if source not in reached:
                        reached.add(source)
                        stack.append(source)
            else:
                for transition in automaton.transitions[state]:
                    target = transition.target
                    if target not in reached:
                        reached.add(target)
                        stack.append(target)
    return frozenset(reached)


def _matches(transition_token: str | None, token: str) -> bool:
    return transition_token is None or transition_token == token


def _step(
    automaton: _Automaton, states: Iterable[int], token: str, *, allow_skips: bool
) -> frozenset[int]:
    targets = {
        transition.target
        for state in states
        for transition in automaton.transitions[state]
        if _matches(transition.token, token)
    }
    return _closure(automaton, targets, allow_skips=allow_skips)


def _prefix_states(
    automaton: _Automaton, tokens: tuple[str, ...], *, allow_skips: bool
) -> tuple[frozenset[int], ...]:
    states = _closure(automaton, (automaton.start,), allow_skips=allow_skips)
    prefixes = [states]
    for token in tokens:
        states = _step(automaton, states, token, allow_skips=allow_skips)
        prefixes.append(states)
    return tuple(prefixes)


def _suffix_states(
    automaton: _Automaton, tokens: tuple[str, ...], *, allow_skips: bool
) -> tuple[frozenset[int], ...]:
    """Return NFA states from which each token suffix can reach acceptance."""
    suffixes: list[frozenset[int]] = [frozenset() for _ in range(len(tokens) + 1)]
    suffixes[-1] = _closure(automaton, (automaton.end,), allow_skips=allow_skips, reverse=True)
    for index in range(len(tokens) - 1, -1, -1):
        token = tokens[index]
        sources = {
            source
            for target in suffixes[index + 1]
            for source, transition_token in automaton.reverse_transitions[target]
            if _matches(transition_token, token)
        }
        suffixes[index] = _closure(automaton, sources, allow_skips=allow_skips, reverse=True)
    return tuple(suffixes)
