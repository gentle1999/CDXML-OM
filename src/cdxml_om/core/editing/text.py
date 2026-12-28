"""Preserve the text between XML children, including mixed CDATA sections."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from uuid import uuid4

from lxml import etree


@dataclass(frozen=True, slots=True)
class TextGap:
    """Leading text or one tail, independent of the child occupying its slot.

    lxml exposes these as decoded strings. Reassigning a string cannot recreate
    interleaved CDATA sections. Keep those fragments as XML nodes and transfer
    them with strip_tags, which retains the text nodes inside its argument.
    """

    value: str | None
    _fragment: etree.Element | None = None

    @classmethod
    def leading(cls, parent: etree.Element) -> TextGap:
        if parent.text is None or b"<![CDATA[" not in etree.tostring(parent, with_tail=False):
            return cls(parent.text)
        fragment = deepcopy(parent)
        del fragment[:]
        fragment.tail = None
        fragment.attrib.clear()
        return cls(parent.text, fragment)

    @classmethod
    def tail(cls, child: etree.Element) -> TextGap:
        if child.tail is None or b"<![CDATA[" not in etree.tostring(child):
            return cls(child.tail)
        fragment = etree.Element("text")
        fragment.append(deepcopy(child))
        etree.strip_elements(
            fragment, "*", etree.Comment, etree.ProcessingInstruction, etree.Entity, with_tail=False
        )
        return cls(child.tail, fragment)

    def restore(self, parent: etree.Element, previous: etree.Element | None = None) -> None:
        value = self.value if self._fragment is None else None
        if previous is None:
            parent.text = value
        else:
            previous.tail = value
        if self._fragment is not None:
            self._insert(parent, previous)

    def append(
        self, parent: etree.Element, previous: etree.Element | None, before: TextGap
    ) -> None:
        if self._fragment is not None or before._fragment is not None:
            self._insert(parent, previous)
        else:
            TextGap((before.value or "") + (self.value or "")).restore(parent, previous)

    def _insert(self, parent: etree.Element, previous: etree.Element | None) -> None:
        # A fresh, unqualified tag prevents matching any vendor extension.
        tag = f"_cdxml_text_{uuid4().hex}"
        if self._fragment is None:
            fragment = parent.makeelement(tag)
            fragment.text = self.value
        else:
            fragment = deepcopy(self._fragment)
            fragment.tag = tag
        try:
            if previous is None:
                parent.insert(0, fragment)
            else:
                previous.addnext(fragment)
        finally:
            etree.strip_tags(parent, tag)
