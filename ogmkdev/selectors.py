"""CSS selectors and XPath expressions that find an element of an XML, SVG or HTML document.

They are made of what the elements are called: their tags, ids, classes and attributes. They are never made of the
place an element has among its siblings (no ``:nth-child``, no ``[2]``, no counting of children): such a selector breaks
as soon as an element is added in front of it, and it is not what a generator is for.

Four forms for each element, in CSS and in XPath:

* unique: the shortest form that selects only this element: its id, its tag, a class or an attribute, or a few of them
  together, and when that is not enough one of its ancestors in front (``#main .item``, ``form input[name="q"]``);
* explicit: the path from the root, tag by tag (``svg > defs > linearGradient``, ``/svg/defs/linearGradient``): the structure;
* implicit: what the element and its ancestors are called: the ids and classes of the elements that have them, with
  descendant steps (``#main.page .item``, ``//div[@id='main']//p``); an element without id and class is called by its tag
  and its attributes;
* full: the path from the root with, at every step, the tag and the names of the element: its id, classes and attributes
  (``svg > defs > linearGradient#grad``).

Every form selects the element. The unique form selects only the element when the document tells it from the others by
its names. Elements that look the same (the items of a list that have no id, class or attribute of their own) cannot be
told apart without counting: each form then selects all of them. :func:`counts` says how many elements a form selects,
and the menu shows the number when it is more than one.

What the forms select is decided by this module (:func:`matching`), by the same rules that the rendered selector and
expression have: the tag, the id, every class and every attribute of a step must be the element's, a child step must be
the child of the step before it, and any other step an ancestor of it.
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional, Sequence, Set, Sized, Tuple

from .markup import Element

# attributes that say nothing about which element it is: the id and the classes have places of their own, the style is
# what is drawn, and a namespace declaration is no property of the element
_NOT_NAMES = frozenset({"id", "class", "style", "xmlns"})
# a value that is longer, or has a line break, is no name (path data, embedded images, scripts)
_LONGEST_VALUE = 60
# how many classes and attributes the search for the unique form combines, and how many attributes the full form writes
_CLASSES_TRIED = 5
_ATTRIBUTES_TRIED = 4
_FULL_ATTRIBUTES = 3
# the unique form combines up to this many names of the element, and up to this many of an ancestor
_NAMES_OF_ELEMENT = 3
_NAMES_OF_ANCHOR = 2
_ANCHORS_TRIED = 6  # descriptions of an ancestor that are tried in front of the element
_ANCESTORS_TRIED = 12

# the attributes that people put into markup to find an element, those that say what it is or where it leads, best first
_HOOKS = ("data-testid", "data-test-id", "data-test", "data-cy", "data-qa", "data-id", "name")
_MEANING = ("type", "role", "for", "href", "src", "xlink:href", "title", "alt", "placeholder", "value", "rel", "action",
            "key", "ref", "label")

Feature = Tuple[str, object]  # ("tag", tag), ("id", id), ("class", name) or ("attr", (name, value))


@dataclass(frozen=True)
class Step:
    tag: Optional[str]                              # None: any element (CSS only)
    id: str = ""
    classes: Tuple[str, ...] = ()
    attributes: Tuple[Tuple[str, str], ...] = ()    # (name, value): the attribute has exactly this value
    child: bool = False                             # True: a child of the previous step (the root for the first); else a descendant


def _rank(name: str) -> int:
    if name in _HOOKS:
        return _HOOKS.index(name)
    if name in _MEANING:
        return 10 + _MEANING.index(name)
    if name.startswith(("data-", "aria-")):
        return 40
    return 50


def names_of(element: Element) -> List[Tuple[str, str]]:
    """The attributes that call an element by a name, other than its id and its classes, best first: the hooks that
    people put into markup (``data-testid``, ``name``), then those that say what the element is or where it leads
    (``type``, ``role``, ``href``), then the others in document order."""
    found = []
    for position, (name, value) in enumerate(element.attributes.items()):
        if name in _NOT_NAMES or name.startswith("xmlns:"):
            continue
        if len(value) > _LONGEST_VALUE or "\n" in value or "\r" in value:
            continue
        found.append((_rank(name), position, name, value))
    found.sort()
    return [(name, value) for _rank_of, _position, name, value in found]


def chain(elements: Sequence[Element], index: int) -> List[Element]:
    """The elements from the root down to the element with that index."""
    path: List[Element] = []
    current: Optional[int] = index
    while current is not None:
        path.append(elements[current])
        current = elements[current].parent
    return list(reversed(path))


# ----------------------------------------------------------------------- matching

def _features(step: Step) -> List[Feature]:
    found: List[Feature] = []
    if step.tag is not None:
        found.append(("tag", step.tag))
    if step.id:
        found.append(("id", step.id))
    found.extend(("class", name) for name in step.classes)
    found.extend(("attr", pair) for pair in step.attributes)
    return found


def _has(element: Element, feature: Feature) -> bool:
    kind, value = feature
    if kind == "tag":
        return element.tag == value
    if kind == "id":
        return element.id == value
    if kind == "class":
        return value in element.classes
    name, wanted = value  # type: ignore[misc]
    return element.attributes.get(name) == wanted


def _step_matches(element: Element, step: Step) -> bool:
    return all(_has(element, feature) for feature in _features(step))


def _matches(elements: Sequence[Element], element: Element, steps: Sequence[Step], k: int) -> bool:
    step = steps[k]
    if not _step_matches(element, step):
        return False
    if k == 0:
        return element.parent is None if step.child else True
    parent = element.parent
    if step.child:
        return parent is not None and _matches(elements, elements[parent], steps, k - 1)
    while parent is not None:
        if _matches(elements, elements[parent], steps, k - 1):
            return True
        parent = elements[parent].parent
    return False


def matching(elements: Sequence[Element], steps: Sequence[Step]) -> List[int]:
    """The indexes of the elements that the steps select, in document order."""
    if not steps:
        return []
    last = len(steps) - 1
    return [element.index for element in elements if _matches(elements, element, steps, last)]


class _Names:
    """The elements that have each name (tag, id, class, attribute), so that a step finds the elements it selects by
    intersecting these sets and a longer form is only checked for those. The sets are made when they are first needed.
    The elements are in document order, so the elements below an element are the ones after it up to `last[index]`."""

    def __init__(self, elements: Sequence[Element]) -> None:
        self.elements = elements
        self._sets: Dict[Feature, Set[int]] = {}
        self._below: Dict[Tuple[frozenset, bool], List[bool]] = {}
        self.last = list(range(len(elements)))  # the last element of the subtree of each element
        for index in range(len(elements) - 1, 0, -1):
            parent = elements[index].parent
            if parent is not None and self.last[parent] < self.last[index]:
                self.last[parent] = self.last[index]

    def having(self, feature: Feature) -> Set[int]:
        found = self._sets.get(feature)
        if found is None:
            found = {element.index for element in self.elements if _has(element, feature)}
            self._sets[feature] = found
        return found

    def of(self, step: Step) -> frozenset:
        """The elements that a single step selects."""
        features = _features(step)
        if not features:
            return frozenset(element.index for element in self.elements)
        sets = sorted((self.having(feature) for feature in features), key=len)
        return frozenset(set.intersection(*sets))

    def selected(self, steps: Sequence[Step], among: Iterable[int]) -> List[int]:
        """Those of the elements `among` (which the last step selects) that the whole of the steps selects."""
        return [index for index in among if _matches(self.elements, self.elements[index], steps, len(steps) - 1)]

    def below(self, anchors: frozenset, only_children: bool) -> List[bool]:
        """For each element whether it is below one of the `anchors` (a child of one of them when `only_children`)."""
        key = (anchors, only_children)
        found = self._below.get(key)
        if found is None:
            size = len(self.elements)
            if only_children:
                found = [element.parent in anchors for element in self.elements]
            else:
                started = [0] * (size + 1)
                for index in anchors:
                    started[index + 1] += 1
                    started[self.last[index] + 1] -= 1
                found, running = [], 0
                for index in range(size):
                    running += started[index]
                    found.append(running > 0)
            self._below[key] = found
        return found


# ----------------------------------------------------------------------- step forms

def _full_steps(path: Sequence[Element], flavour: str) -> List[Step]:
    return [_everything(element, child=True) for element in path]


def _everything(element: Element, child: bool = False) -> Step:
    return Step(tag=element.tag, id=element.id, classes=element.classes,
                attributes=tuple(names_of(element)[:_FULL_ATTRIBUTES]), child=child)


def _explicit_steps(path: Sequence[Element], flavour: str) -> List[Step]:
    return [Step(tag=e.tag, child=True) for e in path]


def _implicit_steps(path: Sequence[Element], flavour: str) -> List[Step]:
    target = path[-1]
    steps: List[Step] = []
    for element in path:
        called = bool(element.id or element.classes)
        if element is not target and not called:
            continue
        if called:
            steps.append(Step(tag=element.tag if flavour == "xpath" else None, id=element.id, classes=element.classes))
        else:  # the element itself, which has neither id nor class: by its tag and its best attributes
            steps.append(Step(tag=element.tag, attributes=tuple(names_of(element)[:_NAMES_OF_ANCHOR])))
    return steps


def _describe(element: Element, flavour: str, names: int) -> List[Step]:
    """The ways to describe one element by up to `names` of its names, from the shortest and plainest to the longest: the
    id, the tag, the classes, the tag with a class or an attribute, and so on, and last everything the element is called.
    In XPath every step has the tag; in CSS an attribute is written with the tag or with a class, never alone."""
    features: List[Feature] = []
    if element.id:
        features.append(("id", element.id))
    features.append(("tag", element.tag))
    features.extend(("class", name) for name in element.classes[:_CLASSES_TRIED])
    features.extend(("attr", pair) for pair in names_of(element)[:_ATTRIBUTES_TRIED])

    found: List[Step] = []
    seen: Set[Step] = set()

    def add(chosen: Sequence[Feature]) -> None:
        kinds = {kind for kind, _value in chosen}
        if flavour == "css" and "attr" in kinds and not kinds & {"tag", "id", "class"}:
            return
        tag = element.tag if flavour == "xpath" or "tag" in kinds else None
        step = Step(tag=tag,
                    id=next((value for kind, value in chosen if kind == "id"), ""),  # type: ignore[misc]
                    classes=tuple(value for kind, value in chosen if kind == "class"),  # type: ignore[misc]
                    attributes=tuple(value for kind, value in chosen if kind == "attr"))  # type: ignore[misc]
        if step not in seen:
            seen.add(step)
            found.append(step)

    for size in range(1, names + 1):
        for chosen in itertools.combinations(features, size):
            add(chosen)
    everything = _everything(element)
    if flavour == "css" or everything.tag is not None:
        if everything not in seen:
            found.append(everything)
    return found


def _size(step: Step) -> int:
    return len(_features(step))


def _by_selection(steps: Sequence[Step], names: _Names) -> List[Tuple[Step, frozenset]]:
    """The steps that select different elements, each with the elements it selects (the plainest of those that select
    the same ones is kept): what a step in front of another can do depends on the elements it selects, not on how it says so."""
    found: Dict[frozenset, Step] = {}
    for step in steps:
        found.setdefault(names.of(step), step)
    return [(step, selected) for selected, step in found.items()]


def _unique(elements: Sequence[Element], path: Sequence[Element], flavour: str,
            names: Optional[_Names] = None) -> List[Step]:
    """The shortest steps that select only the element, or, when the names of the document do not tell it from others,
    those that select the fewest elements (the shortest of them)."""
    names = names or _Names(elements)
    target = path[-1]
    best: Tuple[int, List[Step]] = (len(elements) + 1, [])

    def consider(steps: List[Step], selected: Sized) -> bool:
        nonlocal best
        if len(selected) == 1:  # the element is always one of those that its own names select
            best = (1, steps)
            return True
        if len(selected) < best[0]:
            best = (len(selected), steps)
        return False

    # the element alone
    own = _describe(target, flavour, _NAMES_OF_ELEMENT)
    for step in own:
        if consider([step], names.of(step)):
            return best[1]

    # with one of its ancestors in front, the nearest first; the ancestor is a child of the one before it when it is the parent
    ways = _by_selection(own, names)
    for depth in range(1, min(len(path), _ANCESTORS_TRIED + 1)):
        anchors = _by_selection(_describe(path[-1 - depth], flavour, _NAMES_OF_ANCHOR), names)[:_ANCHORS_TRIED]
        pairs = sorted(((a, t) for a in anchors for t in ways), key=lambda pair: _size(pair[0][0]) + _size(pair[1][0]))
        for (anchor, anchored), (step, selected) in pairs:
            for as_child in ((False, True) if depth == 1 else (False,)):
                below = names.below(anchored, as_child)
                steps = [anchor, Step(step.tag, step.id, step.classes, step.attributes, child=as_child)]
                if consider(steps, [index for index in selected if below[index]]):
                    return best[1]

    # the path from the root, as far down as it takes: the elements with everything they are called
    full = _full_steps(path, flavour)
    pool = names.of(full[-1])
    for length in range(2, len(full) + 1):
        tail = list(full[len(full) - length:])
        if length < len(full):
            tail[0] = Step(tail[0].tag, tail[0].id, tail[0].classes, tail[0].attributes, child=False)
        if consider(tail, names.selected(tail, pool)):
            return best[1]
    return best[1] or full


# ----------------------------------------------------------------------- rendering

def _literal(value: str) -> str:
    """An XPath string literal (a value with both kinds of quotes is put together with concat)."""
    if "'" not in value:
        return f"'{value}'"
    if '"' not in value:
        return f'"{value}"'
    return "concat(" + ", \"'\", ".join(f"'{part}'" for part in value.split("'")) + ")"


def css_ident(value: str) -> str:
    """A name as CSS has it in a selector, with what is no part of a name written as an escape (``a:b`` is ``a\\:b``)."""
    out = []
    for position, char in enumerate(value):
        code = ord(char)
        plain = char in "-_" or "0" <= char <= "9" or "a" <= char <= "z" or "A" <= char <= "Z" or code >= 0x80
        if code == 0:
            out.append("�")
        elif code < 0x20 or code == 0x7F or ("0" <= char <= "9" and (position == 0 or (position == 1 and value[0] == "-"))):
            out.append(f"\\{code:x} ")
        elif position == 0 and char == "-" and len(value) == 1:
            out.append("\\-")
        elif plain:
            out.append(char)
        else:
            out.append("\\" + char)
    return "".join(out)


def _css_string(value: str) -> str:
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def render_css(steps: Sequence[Step]) -> str:
    text = ""
    for index, step in enumerate(steps):
        if index:
            text += " > " if step.child else " "
        name = css_ident(step.tag) if step.tag else ""
        if step.id:
            name += "#" + css_ident(step.id)
        for class_name in step.classes:
            name += "." + css_ident(class_name)
        for attribute, value in step.attributes:
            name += f"[{css_ident(attribute)}={_css_string(value)}]"
        text += name or "*"
    return text


def render_xpath(steps: Sequence[Step]) -> str:
    text = ""
    for step in steps:
        name = step.tag or "*"
        if step.id:
            name += f"[@id={_literal(step.id)}]"
        for class_name in step.classes:
            name += f"[contains(concat(' ', normalize-space(@class), ' '), {_literal(' ' + class_name + ' ')})]"
        for attribute, value in step.attributes:
            name += f"[@{attribute}={_literal(value)}]"
        text += ("/" if step.child else "//") + name
    return text


# ----------------------------------------------------------------------- public

FORM_LABELS = (("unique", "unique"), ("explicit", "explicit"), ("implicit", "implicit"), ("full", "full"))


def forms(elements: Sequence[Element], index: int, flavour: str, names: Optional[_Names] = None) -> Dict[str, List[Step]]:
    """The steps of the four forms of the selector (``css``) or the expression (``xpath``) for one element."""
    names = names or _Names(elements)
    path = chain(elements, index)
    return {
        "unique": _unique(elements, path, flavour, names),
        "explicit": _explicit_steps(path, flavour),
        "implicit": _implicit_steps(path, flavour),
        "full": _full_steps(path, flavour),
    }


def _render(flavour: str, steps: Sequence[Step]) -> str:
    return render_css(steps) if flavour == "css" else render_xpath(steps)


def variants(elements: Sequence[Element], index: int, flavour: str) -> Dict[str, str]:
    """The four forms of the selector (``css``) or the expression (``xpath``) for one element, as text."""
    return {name: _render(flavour, steps) for name, steps in forms(elements, index, flavour).items()}


def selectors(elements: Sequence[Element], index: int) -> Dict[str, Dict[str, str]]:
    """Both families: {"css": {...}, "xpath": {...}}."""
    return {"css": variants(elements, index, "css"), "xpath": variants(elements, index, "xpath")}


def _count(names: _Names, steps: Sequence[Step]) -> int:
    return len(names.selected(steps, names.of(steps[-1])))


def counts(elements: Sequence[Element], index: int) -> Dict[str, Dict[str, int]]:
    """How many elements each form selects, in the shape of :func:`selectors`: 1 when the form selects only the element."""
    names = _Names(elements)
    return {flavour: {name: _count(names, steps) for name, steps in forms(elements, index, flavour, names).items()}
            for flavour in ("css", "xpath")}


def menu_items(elements: Sequence[Element], index: int, location: str) -> List[Tuple[str, str]]:
    """(label, text) pairs for the context menu: the selectors, the expressions and the element's
    id, class, tag and location. Each text is what a click copies. A form that selects more than the element says how many."""
    names = _Names(elements)
    element = elements[index]
    items: List[Tuple[str, str]] = []
    for flavour, title in (("css", "CSS"), ("xpath", "XPath")):
        made = forms(elements, index, flavour, names)
        for key, name in FORM_LABELS:
            text = _render(flavour, made[key])
            number = _count(names, made[key])
            more = f"   ({number} elements)" if number > 1 else ""
            items.append((f"{title} {name}:  {text}{more}", text))
    if element.id:
        items.append((f"Copy id:  {element.id}", element.id))
    if element.classes:
        items.append((f"Copy class:  {' '.join(element.classes)}", " ".join(element.classes)))
    items.append((f"Copy tag:  {element.tag}", element.tag))
    items.append((f"Copy location:  {location}", location))
    return items
