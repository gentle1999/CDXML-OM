"""Tests for ordered DTD content-model matching and insertion primitives."""

from __future__ import annotations

from itertools import product

import pytest

from cdxml_om.core.content_model import PCDATA_TOKEN, ContentModel, Occurrence


def _concat(
    left: set[tuple[str, ...]], right: set[tuple[str, ...]], limit: int
) -> set[tuple[str, ...]]:
    return {
        first + second for first in left for second in right if len(first) + len(second) <= limit
    }


def _language(model: ContentModel, alphabet: tuple[str, ...], limit: int) -> set[tuple[str, ...]]:
    """Small bounded-language oracle independent of the NFA implementation."""
    if model.kind == "element":
        base = {(model.name,)}
    elif model.kind == "pcdata":
        base = {tuple(PCDATA_TOKEN for _ in range(length)) for length in range(limit + 1)}
    elif model.kind == "empty":
        base = {()}
    elif model.kind == "any":
        base = {word for length in range(limit + 1) for word in product(alphabet, repeat=length)}
    elif model.kind == "seq":
        base = {()}
        for child in model.children:
            base = _concat(base, _language(child, alphabet, limit), limit)
    else:
        base = set().union(*(_language(child, alphabet, limit) for child in model.children))

    if model.occurrence == "once":
        return base
    if model.occurrence == "opt":
        return base | {()}

    repeated = {()}
    words = {()} if model.occurrence == "mult" else set()
    for _ in range(limit):
        repeated = _concat(repeated, base, limit)
        words.update(repeated)
    return words


def _is_subsequence(tokens: tuple[str, ...], word: tuple[str, ...]) -> bool:
    token_index = 0
    for item in word:
        if token_index < len(tokens) and tokens[token_index] == item:
            token_index += 1
    return token_index == len(tokens)


def _token_sequences(alphabet: tuple[str, ...], limit: int) -> list[tuple[str, ...]]:
    return [word for length in range(limit + 1) for word in product(alphabet, repeat=length)]


def _element(name: str, occurrence: Occurrence = "once") -> ContentModel:
    return ContentModel("element", occurrence=occurrence, name=name)


def _latest_oracle_gap(
    language: set[tuple[str, ...]],
    tokens: tuple[str, ...],
    child: str,
    count: int = 1,
) -> int | None:
    candidates = [tokens[:gap] + (child,) * count + tokens[gap:] for gap in range(len(tokens) + 1)]
    for gap in range(len(tokens), -1, -1):
        if candidates[gap] in language:
            return gap
    for gap in range(len(tokens), -1, -1):
        if any(_is_subsequence(candidates[gap], word) for word in language):
            return gap
    return None


def test_small_nested_languages_match_independent_enumeration_oracle() -> None:
    models = (
        ContentModel(
            "seq",
            children=(
                _element("a"),
                ContentModel(
                    "or",
                    children=(
                        _element("b"),
                        ContentModel("seq", children=(_element("c"), _element("d", "opt"))),
                    ),
                ),
            ),
        ),
        ContentModel(
            "seq",
            children=(
                ContentModel("or", occurrence="mult", children=(_element("a"), _element("b"))),
                _element("c", "plus"),
            ),
        ),
        ContentModel(
            "or",
            children=(
                ContentModel("seq", children=(_element("a"), _element("b", "opt"))),
                ContentModel("seq", children=(_element("b"), _element("a", "plus"))),
            ),
        ),
        ContentModel(
            "seq",
            children=(
                ContentModel("pcdata", occurrence="opt"),
                ContentModel("or", occurrence="mult", children=(_element("a"), _element("b"))),
            ),
        ),
    )
    alphabet = ("a", "b", "c", "d", "#PCDATA")
    streams = _token_sequences(alphabet, 3)
    for model in models:
        language = _language(model, alphabet, 8)
        for tokens in streams:
            assert model.accepts(tokens) == (tokens in language), (model, tokens)
            assert model.is_viable(tokens) == any(
                _is_subsequence(tokens, word) for word in language
            ), (model, tokens)
            for child in alphabet:
                assert model.choose_insertion_gap(tokens, child, count=2) == _latest_oracle_gap(
                    language, tokens, child, 2
                )
                expected = _latest_oracle_gap(language, tokens, child)
                assert model.choose_insertion_gap(tokens, child) == expected, (
                    model,
                    tokens,
                    child,
                )


def test_latest_legal_gap_prefers_full_acceptance_and_choice_is_exclusive() -> None:
    ambiguous = ContentModel(
        "or",
        children=(
            ContentModel("seq", children=(_element("a"), _element("b"))),
            ContentModel("seq", children=(_element("b"), _element("a"))),
        ),
    )
    assert ambiguous.choose_insertion_gap(("a",), "b") == 1
    assert ambiguous.accepts(("a", "b"))

    exclusive = ContentModel("or", children=(_element("a"), _element("b")))
    assert not exclusive.is_viable(("a", "b"))
    assert exclusive.choose_insertion_gap(("a",), "b") is None

    incomplete = ContentModel("seq", children=(_element("a"), _element("b"), _element("c")))
    assert incomplete.is_viable(("a", "c"))
    assert incomplete.choose_insertion_gap(("a", "c"), "b") == 1


def test_pcdata_empty_and_any_models() -> None:
    pcdata = ContentModel("pcdata")
    assert pcdata.accepts(())
    assert pcdata.accepts((PCDATA_TOKEN,))
    assert pcdata.accepts((PCDATA_TOKEN, PCDATA_TOKEN))
    assert not pcdata.accepts(("text",))
    assert pcdata.is_viable(())

    empty = ContentModel("empty")
    assert empty.accepts(())
    assert not empty.accepts(("child",))
    assert empty.choose_insertion_gap((), "child") is None

    any_model = ContentModel("any")
    assert any_model.accepts(("unknown-extension", PCDATA_TOKEN, "node"))
    assert any_model.is_viable(("node", "another-node"))
    assert any_model.choose_insertion_gap(("node",), "child") == 1


def test_large_repeated_choice_uses_iterative_matching() -> None:
    choice = ContentModel(
        "or",
        occurrence="mult",
        children=tuple(ContentModel("element", name=f"item-{index}") for index in range(12)),
    )
    model = ContentModel("seq", children=(choice, ContentModel("element", name="end")))
    tokens = tuple(f"item-{index % 12}" for index in range(50_000))
    assert model.is_viable(tokens)
    assert not model.accepts(tokens)
    gap = model.choose_insertion_gap(tokens, "end")
    assert gap == len(tokens)
    assert model.accepts(tokens[:gap] + ("end",) + tokens[gap:])


def test_content_model_is_immutable_and_rejects_malformed_nodes() -> None:
    children = [ContentModel("element", name="a")]
    model = ContentModel("seq", children=children)  # type: ignore[arg-type]
    children.append(ContentModel("element", name="b"))
    assert model.children == (ContentModel("element", name="a"),)
    assert hash(model)

    with pytest.raises(ValueError, match="require a non-empty name"):
        ContentModel("element")
    with pytest.raises(ValueError, match="at least one child"):
        ContentModel("or")
