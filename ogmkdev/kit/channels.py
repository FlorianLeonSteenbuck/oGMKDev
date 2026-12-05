"""Channels: data goes through one item at a time, in both directions, and nobody is called back.

A ``Channel`` is a bounded queue. The sender ``push``es items, the receiver ``pull``s them when it wants them; there is
no listener to register and no event to wait for. What a receiver asks for is a quantity: ``pull`` one item, or ``drain``
what is there, or ``take`` up to a number of items. Items are never grouped into batches by the channel and they are not
requests (intents) that say what to do: they are the data itself, whatever the two ends agree on.

A ``Pipe`` is two channels that make a conversation: what one end sends the other end receives. ``Pipe.ends()`` gives
the two ends, and each end has ``send`` and ``recv``.

A channel that is full drops the oldest item (``overflow="drop-oldest"``, the default, so a slow reader sees the latest
data), refuses the new one (``"refuse"``: ``push`` answers False), or waits for room for up to a timeout (``"wait"``).
Every channel counts what went through it, which is what an overview shows.
"""

from __future__ import annotations

import threading
import time
from collections import deque
from typing import Any, Deque, Iterable, Iterator, List, Optional, Tuple

OVERFLOWS = ("drop-oldest", "refuse", "wait")


class Closed(Exception):
    """Raised by ``push`` and ``send`` on a channel that was closed."""


class _Nothing:
    """What ``pull`` answers when there is no item (None is a legal item)."""

    def __repr__(self) -> str:
        return "NOTHING"

    def __bool__(self) -> bool:
        return False


NOTHING = _Nothing()


class Channel:
    """A bounded queue of items, safe between threads."""

    def __init__(self, name: str = "", capacity: int = 1000, overflow: str = "drop-oldest") -> None:
        if capacity < 1:
            raise ValueError("a channel holds at least one item")
        if overflow not in OVERFLOWS:
            raise ValueError(f"overflow is one of {OVERFLOWS}")
        self.name = name
        self.capacity = capacity
        self.overflow = overflow
        self._items: Deque[Any] = deque()
        self._condition = threading.Condition()
        self._closed = False
        self.pushed = 0   # items that went in
        self.pulled = 0   # items that were taken out
        self.dropped = 0  # items lost: the oldest one of a full channel, or a refused one

    # ------------------------------------------------------------------------------------------- the sender

    def push(self, item: Any, timeout: float = 0.0) -> bool:
        """Puts an item in. True when it is in; False when a full channel refused it (or the wait ran out). Raises
        Closed on a closed channel."""
        with self._condition:
            if self._closed:
                raise Closed(self.name)
            if len(self._items) >= self.capacity:
                if self.overflow == "drop-oldest":
                    self._items.popleft()
                    self.dropped += 1
                elif self.overflow == "refuse":
                    self.dropped += 1
                    return False
                else:
                    deadline = time.monotonic() + timeout
                    while len(self._items) >= self.capacity and not self._closed:
                        left = deadline - time.monotonic()
                        if left <= 0 or not self._condition.wait(left):
                            self.dropped += 1
                            return False
                    if self._closed:
                        raise Closed(self.name)
            self._items.append(item)
            self.pushed += 1
            self._condition.notify_all()
            return True

    def push_all(self, items: Iterable[Any]) -> int:
        """Pushes the items one by one; how many went in."""
        return sum(1 for item in items if self.push(item))

    def close(self) -> None:
        """No item goes in any more. What is in can still be pulled; then the channel is finished."""
        with self._condition:
            self._closed = True
            self._condition.notify_all()

    # ----------------------------------------------------------------------------------------- the receiver

    def pull(self, timeout: float = 0.0) -> Any:
        """The next item, or NOTHING when there is none (after waiting up to ``timeout`` seconds for one)."""
        with self._condition:
            if not self._items and timeout > 0 and not self._closed:
                deadline = time.monotonic() + timeout
                while not self._items and not self._closed:
                    left = deadline - time.monotonic()
                    if left <= 0 or not self._condition.wait(left):
                        break
            if not self._items:
                return NOTHING
            item = self._items.popleft()
            self.pulled += 1
            self._condition.notify_all()
            return item

    def take(self, count: int) -> List[Any]:
        """Up to ``count`` items, the oldest first, without waiting."""
        taken: List[Any] = []
        with self._condition:
            while self._items and len(taken) < count:
                taken.append(self._items.popleft())
            self.pulled += len(taken)
            if taken:
                self._condition.notify_all()
        return taken

    def drain(self) -> List[Any]:
        """Everything that is there now, the oldest first, without waiting."""
        return self.take(self.capacity)

    def peek(self) -> Any:
        """The next item, which stays; NOTHING when there is none."""
        with self._condition:
            return self._items[0] if self._items else NOTHING

    def __iter__(self) -> Iterator[Any]:
        """The items as they come, until the channel is closed and empty. Blocks while it waits."""
        while True:
            item = self.pull(timeout=0.1)
            if item is not NOTHING:
                yield item
            elif self.finished:
                return

    # -------------------------------------------------------------------------------------------- the state

    def __len__(self) -> int:
        with self._condition:
            return len(self._items)

    @property
    def closed(self) -> bool:
        return self._closed

    @property
    def finished(self) -> bool:
        """Closed and empty: nothing will come any more."""
        with self._condition:
            return self._closed and not self._items

    def stats(self) -> dict:
        with self._condition:
            return {"name": self.name, "waiting": len(self._items), "capacity": self.capacity, "pushed": self.pushed,
                    "pulled": self.pulled, "dropped": self.dropped, "closed": self._closed}


class End:
    """One end of a pipe: it sends into one channel and receives from the other."""

    def __init__(self, name: str, outgoing: Channel, incoming: Channel) -> None:
        self.name = name
        self.outgoing = outgoing
        self.incoming = incoming

    def send(self, item: Any, timeout: float = 0.0) -> bool:
        return self.outgoing.push(item, timeout)

    def send_all(self, items: Iterable[Any]) -> int:
        return self.outgoing.push_all(items)

    def recv(self, timeout: float = 0.0) -> Any:
        return self.incoming.pull(timeout)

    def recv_all(self) -> List[Any]:
        return self.incoming.drain()

    def close(self) -> None:
        """Ends what this end sends; what the other end sent can still be received."""
        self.outgoing.close()

    @property
    def finished(self) -> bool:
        return self.incoming.finished

    def __iter__(self) -> Iterator[Any]:
        return iter(self.incoming)


class Pipe:
    """Two channels that make a conversation between two parties, ``a`` and ``b``."""

    def __init__(self, name: str = "", capacity: int = 1000, overflow: str = "drop-oldest") -> None:
        self.name = name
        self.a_to_b = Channel(f"{name}>", capacity, overflow)
        self.b_to_a = Channel(f"{name}<", capacity, overflow)
        self.a = End("a", self.a_to_b, self.b_to_a)
        self.b = End("b", self.b_to_a, self.a_to_b)

    def ends(self) -> Tuple[End, End]:
        return self.a, self.b

    def close(self) -> None:
        self.a_to_b.close()
        self.b_to_a.close()

    def stats(self) -> dict:
        return {"name": self.name, "a_to_b": self.a_to_b.stats(), "b_to_a": self.b_to_a.stats()}
