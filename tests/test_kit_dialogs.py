import unittest

from ogmkdev.kit.dialogs import Choice, Confirm, Dialogs, File, Folder, Message, Scripted, Text


class DialogsTests(unittest.TestCase):
    def setUp(self):
        self.backend = Scripted()
        self.dialogs = Dialogs(self.backend)
        self.got = []

    def test_a_question_is_data_the_backend_receives(self):
        self.dialogs.text("New", "Name:", self.got.append, default="x")
        self.assertEqual([Text("New", "Name:", "x")], self.backend.shown)
        self.assertEqual(self.backend.shown, self.dialogs.asked)

    def test_text_gives_the_trimmed_answer_and_ignores_a_cancel_or_an_empty_one(self):
        self.backend.feed("  hello ", None, "   ")
        for _ in range(3):
            self.dialogs.text("t", "l", self.got.append)
        self.assertEqual(["hello"], self.got)

    def test_an_empty_line_is_an_answer_only_where_the_question_allows_it(self):
        self.backend.feed("", "  ", "", None)
        self.dialogs.text("t", "l", self.got.append)  # nothing to answer: refused
        self.dialogs.text("t", "l", self.got.append, empty=True)  # blanks make the empty answer
        self.dialogs.text("t", "l", self.got.append, empty=True)
        self.dialogs.text("t", "l", self.got.append, empty=True)  # a cancel is still no answer
        self.assertEqual(["", ""], self.got)
        self.assertFalse(self.backend.shown[0].empty)
        self.assertTrue(self.backend.shown[1].empty)

    def test_a_text_the_check_refuses_is_no_answer(self):
        check = lambda text: "no spaces" if " " in text else None
        self.backend.feed("a b", "ab")
        self.dialogs.text("t", "l", self.got.append, validate=check)
        self.dialogs.text("t", "l", self.got.append, validate=check)
        self.assertEqual(["ab"], self.got)

    def test_confirm_runs_yes_or_no(self):
        self.backend.feed(True, False, None)
        for _ in range(3):
            self.dialogs.confirm("Delete?", "Sure?", lambda: self.got.append("yes"), lambda: self.got.append("no"))
        self.assertEqual(["yes", "no", "no"], self.got)
        self.assertEqual(Confirm("Delete?", "Sure?"), self.backend.shown[0])

    def test_confirm_without_a_no_branch_does_nothing_on_cancel(self):
        self.backend.feed(False)
        self.dialogs.confirm("t", "x", lambda: self.got.append("yes"))
        self.assertEqual([], self.got)

    def test_choice_only_gives_an_option_of_the_question(self):
        self.backend.feed("b", "z")
        self.dialogs.choice("t", "l", ["a", "b"], self.got.append)
        self.dialogs.choice("t", "l", ["a", "b"], self.got.append)
        self.assertEqual(["b"], self.got)
        self.assertEqual(Choice("t", "l", ("a", "b")), self.backend.shown[0])

    def test_folder_and_file_give_the_path(self):
        self.backend.feed("/proj", "/proj/a.txt", None)
        self.dialogs.folder("Open", self.got.append, accept="Choose")
        self.dialogs.file("Save", self.got.append, save=True, name="a.txt")
        self.dialogs.file("Open", self.got.append)
        self.assertEqual(["/proj", "/proj/a.txt"], self.got)
        self.assertEqual(Folder("Open", "Choose"), self.backend.shown[0])
        self.assertEqual(File("Save", save=True, name="a.txt"), self.backend.shown[1])

    def test_a_message_is_shown_and_an_unknown_level_is_info(self):
        self.dialogs.message("Done", "Saved", "loud")
        self.assertEqual(Message("Done", "Saved", "info"), self.backend.shown[0])

    def test_the_asked_list_keeps_the_latest_fifty(self):
        for number in range(60):
            self.dialogs.message(str(number), "")
        self.assertEqual(50, len(self.dialogs.asked))
        self.assertEqual("59", self.dialogs.asked[-1].title)


if __name__ == "__main__":
    unittest.main()
