import threading
import time
import unittest

from ogmkdev.kit.channels import NOTHING, Channel, Closed, Pipe


class ChannelTests(unittest.TestCase):
    def test_items_come_out_in_the_order_they_went_in(self):
        channel = Channel("c")
        self.assertEqual(3, channel.push_all([1, 2, 3]))
        self.assertEqual(1, channel.pull())
        self.assertEqual(2, channel.pull())
        self.assertEqual(3, channel.pull())
        self.assertIs(NOTHING, channel.pull())

    def test_none_is_an_item_and_nothing_is_not(self):
        channel = Channel()
        channel.push(None)
        self.assertIsNone(channel.pull())
        self.assertIs(NOTHING, channel.pull())
        self.assertFalse(NOTHING)

    def test_take_gives_a_quantity_and_drain_gives_all(self):
        channel = Channel(capacity=10)
        channel.push_all(range(7))
        self.assertEqual([0, 1, 2], channel.take(3))
        self.assertEqual([3, 4, 5, 6], channel.drain())
        self.assertEqual([], channel.drain())

    def test_peek_leaves_the_item(self):
        channel = Channel()
        channel.push("a")
        self.assertEqual("a", channel.peek())
        self.assertEqual(1, len(channel))
        self.assertIs(NOTHING, Channel().peek())

    def test_a_full_channel_drops_the_oldest_item_by_default(self):
        channel = Channel(capacity=3)
        channel.push_all(range(5))
        self.assertEqual([2, 3, 4], channel.drain())
        self.assertEqual(2, channel.dropped)

    def test_a_full_channel_can_refuse_the_new_item(self):
        channel = Channel(capacity=2, overflow="refuse")
        self.assertEqual(2, channel.push_all(range(5)))
        self.assertFalse(channel.push("x"))
        self.assertEqual([0, 1], channel.drain())
        self.assertEqual(4, channel.dropped)

    def test_a_full_channel_can_make_the_sender_wait_for_room(self):
        channel = Channel(capacity=1, overflow="wait")
        channel.push("a")
        self.assertFalse(channel.push("b", timeout=0.05))  # nobody makes room
        threading.Timer(0.05, channel.pull).start()
        self.assertTrue(channel.push("c", timeout=2))
        self.assertEqual(["c"], channel.drain())

    def test_a_pull_waits_for_an_item_up_to_the_timeout(self):
        channel = Channel()
        started = time.monotonic()
        self.assertIs(NOTHING, channel.pull(timeout=0.1))
        self.assertGreaterEqual(time.monotonic() - started, 0.09)
        threading.Timer(0.05, channel.push, args=("late",)).start()
        self.assertEqual("late", channel.pull(timeout=2))

    def test_a_closed_channel_refuses_items_but_gives_what_is_in(self):
        channel = Channel()
        channel.push_all([1, 2])
        channel.close()
        with self.assertRaises(Closed):
            channel.push(3)
        self.assertFalse(channel.finished)
        self.assertEqual([1, 2], channel.drain())
        self.assertTrue(channel.finished)

    def test_iterating_ends_when_the_channel_is_closed_and_empty(self):
        channel = Channel()
        channel.push_all(["a", "b"])
        threading.Timer(0.1, channel.close).start()
        self.assertEqual(["a", "b"], list(channel))

    def test_the_counters_tell_what_went_through(self):
        channel = Channel(capacity=2)
        channel.push_all([1, 2, 3])
        channel.pull()
        stats = channel.stats()
        self.assertEqual((3, 1, 1, 1), (stats["pushed"], stats["pulled"], stats["dropped"], stats["waiting"]))

    def test_the_channel_is_safe_between_threads(self):
        channel = Channel(capacity=100000)
        threads = [threading.Thread(target=lambda: channel.push_all(range(1000))) for _ in range(4)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(4000, len(channel.drain()))

    def test_a_bad_channel_is_refused(self):
        with self.assertRaises(ValueError):
            Channel(capacity=0)
        with self.assertRaises(ValueError):
            Channel(overflow="sometimes")


class PipeTests(unittest.TestCase):
    def test_what_one_end_sends_the_other_receives(self):
        a, b = Pipe("p").ends()
        a.send("question")
        self.assertEqual("question", b.recv())
        b.send_all(["x", "y"])
        self.assertEqual(["x", "y"], a.recv_all())
        self.assertIs(NOTHING, a.recv())

    def test_closing_an_end_ends_its_direction_only(self):
        pipe = Pipe()
        a, b = pipe.ends()
        a.send(1)
        a.close()
        self.assertEqual(1, b.recv())
        self.assertTrue(b.finished)
        self.assertFalse(a.finished)
        b.send(2)
        self.assertEqual(2, a.recv())

    def test_the_stats_name_both_directions(self):
        pipe = Pipe("io")
        pipe.a.send(1)
        stats = pipe.stats()
        self.assertEqual(1, stats["a_to_b"]["pushed"])
        self.assertEqual(0, stats["b_to_a"]["pushed"])


if __name__ == "__main__":
    unittest.main()
