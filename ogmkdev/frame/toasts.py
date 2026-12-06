"""The toasts of the things under the mouse, shown next to it (GTK 4): a card with a title and a text, a stripe of the colour of its
kind (an error is red, a warning orange, a hint grey, the others the accent of the frame), the places it leads on to as links and
what can be done as buttons.

``ogmkdev.kit.interact`` has the boxes (``Toast``, ``Link``, ``Action``) and the way through them (``Trail``); this is the one place
that knows how they look. A link of a toast that leads on to another toast shows that one in the same place, with Back and Forward
at the top (click through the documentation); a link that names a place (``/p/src/Cart.php:5``) opens it, and one that is an address
opens it in the browser. A toast with ``fields`` (a template) shows its text with the places that are filled in marked, in a box of
its own size (``big``).

A popover is the whole of it: it has no window, takes no focus, and is made when the toasts come and taken away when they go (the
editor it is parented to must not be destroyed with a popover left in it). The mouse may go from the word into the popover to click
a link: the popover stays while the mouse is in it, and goes a moment after the mouse has left both.
"""

from __future__ import annotations

from typing import Any, Callable, List, Optional, Sequence

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gdk, Gio, GLib, Gtk, Pango  # noqa: E402

from ogmkdev import langcolors  # noqa: E402
from ogmkdev.kit.interact import Action, Field, Link, Place, Ref, Toast, Trail  # noqa: E402
from .documentation import place_of  # noqa: E402

GRACE_MS = 350           # how long the toasts wait for the mouse that left the text, which may be on its way into one
BELOW = 14               # pixels between the mouse and the card: the card does not cover the word
WIDE = 520               # the width of a big toast
TALL = 360               # the height a big toast grows to before it scrolls
CARD_TEXT_WIDTH = 70     # characters in a line of a small toast
FIELD_BACKGROUND = "#80808040"
REF_SCHEME = "ref:"      # the address of a word of the text that leads on: the number of its ``Ref``


def marked(text: str, fields: Sequence[Field] = (), refs: Sequence[Ref] = ()) -> str:
    """The text as Pango markup: the places of a template (``fields``: where each starts and stops in characters) underlined and
    tinted, and the words that lead on (``refs``) as links, named by their number (``ref:2``) with the place they lead to as their
    tip. The places that are not inside the text, and those that lie in another are left out."""
    spans = [(field.start, field.stop, None) for field in fields] + [(ref.start, ref.stop, number) for number, ref in enumerate(refs)]
    out: List[str] = []
    at = 0
    for start, stop, number in sorted(spans, key=lambda item: (item[0], item[1])):
        start, stop = max(start, at), min(stop, len(text))
        if start >= stop:
            continue
        out.append(GLib.markup_escape_text(text[at:start]))
        piece = GLib.markup_escape_text(text[start:stop])
        if number is None:
            out.append(f'<span underline="single" background="{FIELD_BACKGROUND}">{piece}</span>')
        else:
            target = refs[number].link.target
            tip = f' title="{GLib.markup_escape_text(target)}"' if target else ""
            out.append(f'<a href="{REF_SCHEME}{number}"{tip}>{piece}</a>')
        at = stop
    out.append(GLib.markup_escape_text(text[at:]))
    return "".join(out)


def open_address(address: str) -> None:
    """Opens an address in the browser of the desktop; with none the link just stays where it is."""
    try:
        Gio.AppInfo.launch_default_for_uri(address, None)
    except GLib.Error:
        pass


class ToastPopup:
    """The popover of the toasts of the application. ``area_of(path)`` gives the widget of the editor of a file that the places of
    the mouse are in, ``navigator`` opens a place, ``blocked()`` says whether the user is being asked something (a dialog is open):
    no toast comes up then."""

    def __init__(self, area_of: Callable[[str], Optional[Gtk.Widget]], navigator: Any,
                 blocked: Callable[[], bool] = lambda: False, pressed: Callable[[], None] = lambda: None) -> None:
        self._area_of = area_of
        self._navigator = navigator
        self._blocked = blocked
        self._pressed_in_area = pressed  # told when the editor is clicked (the host does not want a toast on that word any more)
        self.popover: Optional[Gtk.Popover] = None
        self.trail: Optional[Trail] = None
        self.place: Optional[Place] = None
        self._area: Optional[Gtk.Widget] = None
        self._area_gone = 0          # the handler that lets the popover go when the editor is destroyed
        self._press: Optional[Gtk.GestureClick] = None  # the click in the editor that takes the popover away
        self._floor = (0, 0)         # the size the toasts of this popover have had at least: reading on does not shrink the box
        self._others: List[Toast] = []  # the toasts that come with the first one, shown while the trail is at its start
        self._inside = False         # the mouse is in the popover
        self._grace = 0              # the timer of the mouse that left

    # ----------------------------------------------------------------------------------------------- what the host asks

    @property
    def visible(self) -> bool:
        return self.popover is not None

    def show(self, place: Place, toasts: Sequence[Toast]) -> bool:
        """Shows the toasts next to the mouse at ``place`` (the more serious first), in the popover that is up if it is for
        the same place; whether they are shown. Not while a dialog is open, and not for an editor that is not shown."""
        if not toasts or self._blocked():
            return False
        area = self._area_of(place.path)
        if area is None or not area.get_mapped():
            return False
        if self.popover is not None and (self._area is not area or self.place is None
                                         or (self.place.path, self.place.line, self.place.word_start) != (
                                             place.path, place.line, place.word_start)):
            self._close()
        self._cancel_grace()
        self.place = place
        self.trail = Trail(toasts[0])
        self._others = list(toasts[1:])
        opened = self.popover is None
        if opened:
            self._open(area, place)
        self._fill()
        if opened and self.popover is not None:
            self.popover.popup()
        return True

    def hide(self, grace: bool = False) -> None:
        """Takes the toasts away. With ``grace`` the mouse only left the text: they stay a moment, and when the mouse is in them
        then they stay while it is."""
        if self.popover is None:
            return
        if grace:
            if self._grace == 0:
                self._grace = GLib.timeout_add(GRACE_MS, self._grace_over)
            return
        self._close()

    def close(self) -> None:
        """The application ends: the popover goes before the editor it is in."""
        self._close()

    # ------------------------------------------------------------------------------------------------------ the popover

    def _open(self, area: Gtk.Widget, place: Place) -> None:
        popover = Gtk.Popover()
        popover.add_css_class("ogmkdev-toast-popover")
        popover.set_autohide(False)
        popover.set_has_arrow(False)
        popover.set_focusable(False)
        popover.set_position(Gtk.PositionType.BOTTOM)
        popover.set_halign(Gtk.Align.START)
        popover.set_offset(0, BELOW)
        rectangle = Gdk.Rectangle()
        rectangle.x, rectangle.y, rectangle.width, rectangle.height = int(place.x), int(place.y), 1, 1
        popover.set_pointing_to(rectangle)
        motion = Gtk.EventControllerMotion()
        motion.connect("enter", self._entered)
        motion.connect("leave", self._left)
        popover.add_controller(motion)
        popover.set_parent(area)
        self.popover, self._area = popover, area
        self._area_gone = area.connect("destroy", lambda *_: self._close())
        press = Gtk.GestureClick()  # the editor's own click is not taken: this only looks
        press.set_button(0)
        press.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        press.connect("pressed", self._pressed)
        area.add_controller(press)
        self._press = press

    def _close(self) -> None:
        self._cancel_grace()
        popover, area = self.popover, self._area
        self.popover = self._area = self.trail = self.place = None
        self._others = []
        self._inside = False
        if area is not None and self._area_gone:
            try:
                area.disconnect(self._area_gone)
            except (TypeError, GLib.Error):
                pass
        self._area_gone = 0
        self._floor = (0, 0)
        press, self._press = self._press, None
        if area is not None and press is not None:
            area.remove_controller(press)
        if popover is not None:
            popover.popdown()
            if popover.get_parent() is not None:
                popover.unparent()

    def _entered(self, *_args: Any) -> None:
        self._inside = True
        self._cancel_grace()

    def _left(self, *_args: Any) -> None:
        self._inside = False
        self.hide(grace=True)

    def _grace_over(self) -> bool:
        self._grace = 0
        if not self._inside and self.has_pointer():
            self._inside = True  # it lost the mouse by replacing its content, which is still on it
        if not self._inside:
            self._close()
        return False

    def has_pointer(self) -> bool:
        """Whether the mouse is on the popover now. The popover says it has been left whenever its content is replaced under the
        mouse (a click on a link), and says nothing more until the mouse moves, so where the mouse is decides. The editor under
        the popover says the same then, that the mouse came to a word of it: that is not for the toasts to answer."""
        popover = self.popover
        display = Gdk.Display.get_default()
        seat = display.get_default_seat() if display is not None else None
        pointer = seat.get_pointer() if seat is not None else None
        if popover is None or pointer is None:
            return False
        surface = popover.get_surface()
        return surface is not None and pointer.get_surface_at_position()[0] is surface

    def _pressed(self, gesture: Gtk.GestureClick, *_args: Any) -> None:
        """The editor was clicked (what the click does is the editor's own): the toast is not wanted any more, here nor on this
        word. A click in the popover is its own business: it is a window of its own but its events also reach the editor."""
        event = gesture.get_current_event()
        surface = event.get_surface() if event is not None else None
        if self.popover is not None and surface is not None and surface is self.popover.get_surface():
            return
        self._pressed_in_area()
        self._close()

    def _cancel_grace(self) -> None:
        if self._grace:
            GLib.source_remove(self._grace)
            self._grace = 0

    # ------------------------------------------------------------------------------------------------------ the content

    def _fill(self) -> None:
        """Makes the content of the popover: the toast that the trail is at (and the others that came with it, while it is at the
        start), and the way back and forward when the trail has gone on."""
        if self.popover is None or self.trail is None:
            return
        stack = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        if self.popover.get_visible():
            # a link was followed under the mouse: the next toast is at least as big as this one, or the mouse that clicked in the
            # lower part of a long text would be left outside of a short one, and the box would jump with every click
            self._floor = (max(self._floor[0], self.popover.get_width()), max(self._floor[1], self.popover.get_height()))
            stack.set_size_request(*self._floor)
        trail = self.trail
        if trail.can_back or trail.can_forward:
            stack.append(self._steps(trail))
        for toast in [trail.current] + (self._others if not trail.can_back else []):
            stack.append(self._card(toast))
        self.popover.set_child(stack)
        if self.popover.get_visible():
            self.popover.present()  # another size: without it a popover that is up goes away (the window system cannot move it)

    def _steps(self, trail: Trail) -> Gtk.Widget:
        bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=2)
        bar.add_css_class("ogmkdev-toast-trail")
        for icon, tip, enabled, go in (("go-previous-symbolic", "Back", trail.can_back, self._back),
                                       ("go-next-symbolic", "Forward", trail.can_forward, self._forward)):
            button = Gtk.Button.new_from_icon_name(icon)
            button.add_css_class("flat")
            button.set_tooltip_text(tip)
            button.set_sensitive(enabled)
            button.connect("clicked", lambda _button, go=go: go())
            bar.append(button)
        return bar

    def _card(self, toast: Toast) -> Gtk.Widget:
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        card.add_css_class("ogmkdev-toast")
        card.add_css_class(f"ogmkdev-toast-{toast.kind}")
        if toast.language:
            card.add_css_class(langcolors.css_class(toast.language))  # its stripe is the colour of the language
        if toast.title:
            title = Gtk.Label(label=toast.title, xalign=0, wrap=True, wrap_mode=Pango.WrapMode.WORD_CHAR,
                              max_width_chars=CARD_TEXT_WIDTH + 10)
            title.add_css_class("ogmkdev-toast-title")
            card.append(title)
        if toast.body:
            card.append(self._text(toast))
        if toast.links:
            card.append(self._links(toast.links))
        if toast.actions:
            card.append(self._actions(toast.actions))
        if toast.big:
            card.add_css_class("ogmkdev-toast-big")
            card.set_size_request(WIDE, -1)
        return card

    def _text(self, toast: Toast) -> Gtk.Widget:
        code = bool(toast.fields) or toast.kind == "template"
        label = Gtk.Label(xalign=0, yalign=0, wrap=not code, wrap_mode=Pango.WrapMode.WORD_CHAR,
                          max_width_chars=-1 if code or toast.big else CARD_TEXT_WIDTH)
        if toast.fields or toast.refs:
            label.set_markup(marked(toast.body, toast.fields, toast.refs))
            label.connect("activate-link", self._activate, toast.refs)
        else:
            label.set_text(toast.body)
        label.add_css_class("ogmkdev-toast-body")
        if code:
            label.add_css_class("ogmkdev-toast-code")
        if not toast.big:
            return label
        scrolled = Gtk.ScrolledWindow()
        scrolled.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        scrolled.set_propagate_natural_height(True)
        scrolled.set_propagate_natural_width(True)
        scrolled.set_max_content_height(TALL)
        scrolled.set_child(label)
        return scrolled

    def _activate(self, _label: Gtk.Label, address: str, refs: Sequence[Ref]) -> bool:
        """A word of the text that leads on was clicked (the label gives the address of its link): what it leads to is shown."""
        number = address[len(REF_SCHEME):] if address.startswith(REF_SCHEME) else ""
        if not number.isdigit() or int(number) >= len(refs):
            return False
        self._follow(refs[int(number)].link)
        return True

    def _links(self, links: Sequence[Link]) -> Gtk.Widget:
        flow = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=3, column_spacing=6, row_spacing=0,
                           homogeneous=False, halign=Gtk.Align.START)  # at the left edge, each as wide as its name
        flow.add_css_class("ogmkdev-toast-links")
        for link in links:
            button = Gtk.Button(label=link.label)
            button.add_css_class("flat")
            button.add_css_class("ogmkdev-toast-link")
            if link.target:
                button.set_tooltip_text(link.target)
            button.connect("clicked", lambda _button, link=link: self._follow(link))
            flow.append(button)
        return flow

    def _actions(self, actions: Sequence[Action]) -> Gtk.Widget:
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        row.add_css_class("ogmkdev-toast-actions")
        for action in actions:
            button = Gtk.Button(label=action.label)
            button.add_css_class("flat")
            button.connect("clicked", lambda _button, action=action: self._act(action))
            row.append(button)
        return row

    # ----------------------------------------------------------------------------------------------------- what is clicked

    def _follow(self, link: Link) -> None:
        """A link: the toast it leads on to is shown in the place of this one; a link that has none goes to its place, or opens
        its address."""
        if self.trail is not None and self.trail.follow(link) is not None:
            self._fill()
            return
        place = place_of(link.target)
        if place is not None:
            self._close()
            self._navigator.open_place(place[0], place[1], 1)
        elif "://" in link.target:
            open_address(link.target)

    def _act(self, action: Action) -> None:
        self._close()  # first: what it opens may take the focus, and the popover must not be left behind
        try:
            action.run()
        except Exception:  # an action that fails does not take the frame with it
            import traceback

            traceback.print_exc()

    def _back(self) -> None:
        if self.trail is not None and self.trail.back() is not None:
            self._fill()

    def _forward(self) -> None:
        if self.trail is not None and self.trail.forward() is not None:
            self._fill()
