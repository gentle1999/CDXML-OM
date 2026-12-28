"""A savepoint shares its writer's caller without admitting callbacks or siblings."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from operator import attrgetter, methodcaller

import pytest
from tests.unit.incremental.transactions.scenes import scene, x, xml
from tests.unit.integrity.components.test_native_input_scope import _board, _update

from cdxml_om import CDXMLDocument, Graphic, MutationError
from cdxml_om.canvas.adapters.dependencies import SELF


@pytest.mark.parametrize("kind", ["native", "new", "imported"])
@pytest.mark.parametrize("visitor", ["task", "thread"])
@pytest.mark.parametrize("release", ["commit", "rollback"])
def test_owner_is_held_until_outer_release_even_if_a_sibling_inherits_context(
    kind, visitor, release
):
    editor, moving = scene(kind)
    original = xml(editor)

    async def exercise():
        with editor.transaction() as root:
            moving.translate(2, 0)
            root.flush()
            child = editor.begin_nested()
            moving.translate(3, 0)
            view = child.flush()
            if kind == "native":
                view = editor.copy()
            issued = xml(view)
            assert x(moving) == pytest.approx(17)

            def read_from_other_caller():
                assert xml(view) == issued
                for operation in (
                    editor.begin_nested,
                    editor.begin,
                    editor.flush,
                    editor.commit,
                    editor.rollback,
                    root.commit,
                    root.rollback,
                    root.flush,
                    lambda: moving.translate(12, 0),
                    lambda: x(moving),
                    lambda: xml(editor),
                ):
                    with pytest.raises(RuntimeError, match="thread or task"):
                        operation()
                if child.active:
                    for operation in (child.commit, child.rollback, child.flush, child.__enter__):
                        with pytest.raises(RuntimeError, match="thread or task"):
                            operation()
                with pytest.raises(RuntimeError, match="thread or task"), editor.transaction():
                    pytest.fail("another caller entered the active writer")

            async def visit():
                if visitor == "thread":
                    with ThreadPoolExecutor(1) as pool:
                        pool.submit(read_from_other_caller).result(timeout=5)
                else:
                    read_from_other_caller()

            await asyncio.create_task(visit())
            assert child.active and root.active
            getattr(child, release)()
            await asyncio.create_task(visit())
            assert x(moving) == pytest.approx(17 if release == "commit" else 14)
            root.rollback()
        assert xml(view) == issued

    asyncio.run(exercise())
    assert xml(editor) == original


@pytest.mark.parametrize("kind", ["native", "new", "imported"])
@pytest.mark.parametrize("level", ["root", "nested"])
def test_converting_a_parameter_cannot_enter_a_savepoint(kind, level):
    editor, moving = scene(kind)
    with editor.transaction() as root:
        with editor.begin_nested() if level == "nested" else nullcontext(root) as current:
            moving.translate(1, 0)

            class Amount(float):
                def __float__(self):
                    editor.begin_nested()
                    return super().__float__()

            with pytest.raises(RuntimeError, match="uncommitted operation"):
                moving.translate(Amount(4), 0)
            assert x(moving) == pytest.approx(13)
            assert current.active and editor.in_nested_transaction is current.nested
            moving.translate(2, 0)
    assert x(moving) == pytest.approx(15)


@pytest.mark.parametrize("kind", ["native", "new", "imported"])
@pytest.mark.parametrize("level", ["root", "nested"])
def test_no_savepoint_can_start_while_the_owner_is_flushing(kind, level, monkeypatch):
    editor, moving = scene(kind)
    solve = editor._transactions.solve
    observed = 0

    def solving():
        nonlocal observed
        observed += 1
        with pytest.raises(RuntimeError, match="during flush"):
            editor.begin_nested()
        return solve()

    monkeypatch.setattr(editor._transactions, "solve", solving)
    with editor.transaction() as root:
        with editor.begin_nested() if level == "nested" else nullcontext(root) as current:
            moving.translate(2, 0)
            current.flush()
            assert observed == 1 and current.active
            moving.translate(2, 0)
    assert x(moving) == pytest.approx(16)


@pytest.mark.parametrize(
    "operation", [methodcaller("begin_nested"), attrgetter("in_nested_transaction")]
)
def test_adapter_may_not_enter_or_probe_document_savepoints(operation):
    ctx, item, *_ = _board()
    before = ctx.doc.to_string()

    def apply(component, context, delta):
        context.native(component, Graphic).bold_width = 2.5
        operation(ctx.doc)

    with pytest.raises(TypeError, match="undeclared projection input"):
        _update(ctx, item, apply, SELF)
    assert ctx.doc.to_string() == before and not ctx.doc.in_transaction


@pytest.mark.parametrize("kind", ["native", "new", "imported"])
def test_foreign_editor_can_commit_while_this_owners_savepoint_is_aborted(kind):
    editor, moving = scene(kind)
    other, independent = scene(kind)
    with editor.transaction():
        moving.translate(2, 0)
        with editor.begin_nested() as child:
            moving.translate(3, 0)
            with other.transaction(), other.begin_nested():
                independent.translate(8, 0)
            child.rollback()
    assert x(moving) == pytest.approx(14)
    assert x(independent) == pytest.approx(20)


@pytest.mark.parametrize("action", ["commit", "rollback", "exit"])
def test_native_savepoints_never_admit_a_mutable_xml_handle(action):
    doc, moving = scene("native")
    with doc.transaction():
        owner = doc.get(1)
        with doc.begin_nested() as child:
            moving.translate(4, 0)
            child.flush()
            for read in (lambda: owner.raw_element, lambda: doc.tree, lambda: doc.objects.tree):
                with pytest.raises(MutationError, match="writable XML"):
                    read()
            if action != "exit":
                getattr(child, action)()
        assert x(moving) == pytest.approx(12 if action == "rollback" else 16)
    reloaded = CDXMLDocument.from_string(xml(doc))
    assert reloaded.get(1).position == owner.position


@pytest.mark.parametrize("kind", ["native", "new", "imported"])
@pytest.mark.parametrize("level", ["root", "nested"])
@pytest.mark.parametrize("callback", ["convert", "flush"])
def test_callback_cannot_capture_the_lexical_scope_of_a_manual_writer(
    kind, level, callback, monkeypatch
):
    editor, moving = scene(kind)
    root = editor.begin()
    current = root if level == "root" else editor.begin_nested()
    attempts = []

    def reuse():
        attempts.append(True)
        with pytest.raises(RuntimeError, match="uncommitted operation|during flush"), current:
            pytest.fail("callback acquired the manual writer")

    if callback == "convert":

        class Amount(float):
            def __float__(self):
                reuse()
                return super().__float__()

        moving.translate(Amount(1), 0)
    else:
        solve = editor._transactions.solve

        def solving():
            reuse()
            return solve()

        with monkeypatch.context() as hook:
            hook.setattr(editor._transactions, "solve", solving)
            moving.translate(1, 0)
            current.flush()

    assert attempts and current.active and x(moving) == pytest.approx(13)
    with current:
        moving.translate(2, 0)
    if current is not root:
        root.commit()
    assert x(moving) == pytest.approx(15) and not editor.in_transaction


@pytest.mark.parametrize("visitor", ["task", "thread"])
@pytest.mark.parametrize("opened", [False, True])
def test_frozen_links_to_live_members_follow_the_writer_but_drawings_do_not(visitor, opened):
    from tests.unit.rdkit.test_reaction_scheme import _reaction

    from cdxml_om.canvas import Canvas, EnergyProfile, Molecule

    board = Canvas(unit="pt")
    page = board.add_page(width=700, height=400)
    _reaction(page)
    profile = page.energy_profile(width=20)
    profile.path(profile.level(at=(20, 240)), profile.level(at=(90, 180)))
    if opened:
        board = Canvas.from_string(board.to_cdxml(), unit="pt")
        page = board.pages[0]
    (reaction,) = page.reactions
    (route,) = board.find(EnergyProfile)[0].paths
    bond = board.find(Molecule)[0].bonds[0]
    checks = (
        (reaction, "group"),
        (reaction, "arrow"),
        (reaction, "atom_map"),
        (reaction, "reactants"),
        (route, "levels"),
        (route, "color"),
        (bond, "order"),
        (bond, "start"),
        (bond, "visible"),
    )
    original = tuple(getattr(handle, key) for handle, key in checks)

    async def exercise():
        with board.transaction() as root:
            reaction.group.translate(2, 4)
            with board.begin_nested() as child:
                route.levels[0].translate(10, 5)
                drawing = child.flush()
                xml, svg = drawing.to_cdxml(), drawing.to_svg()

                def foreign():
                    for handle, key in checks:
                        with pytest.raises(RuntimeError, match="thread or task"):
                            getattr(handle, key)
                    assert drawing.to_cdxml() == xml and drawing.to_svg() == svg

                async def visit():
                    if visitor == "task":
                        foreign()
                    else:
                        with ThreadPoolExecutor(1) as pool:
                            pool.submit(foreign).result(timeout=5)

                await asyncio.create_task(visit())
                child.rollback()
            await asyncio.create_task(visit())
            assert root.flush().to_cdxml() != xml

    asyncio.run(exercise())
    with ThreadPoolExecutor(1) as pool:
        assert pool.submit(lambda: tuple(getattr(h, k) for h, k in checks)).result(5) == original
