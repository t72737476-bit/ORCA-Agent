import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from orca_agent.input_editor import InputEditor


class TestInputEditor(unittest.TestCase):
    def test_paste_multiline_not_sent(self):
        e = InputEditor()
        e.insert("baris satu\nbaris dua\nbaris tiga")
        self.assertTrue(e.is_multiline)
        self.assertEqual(e.cursor, len(e.buf))

    def test_backspace_and_delete(self):
        e = InputEditor()
        e.set("halo")
        e.backspace()
        self.assertEqual(e.buf, "hal")
        e.cursor = 0
        e.delete()
        self.assertEqual(e.buf, "al")

    def test_delete_word_start_end(self):
        e = InputEditor()
        e.set("satu dua tiga")
        e.delete_word_before()
        self.assertEqual(e.buf, "satu dua ")
        e.delete_to_start()
        self.assertEqual(e.buf, "")
        e.set("abc def")
        e.cursor = 3
        e.delete_to_end()
        self.assertEqual(e.buf, "abc")

    def test_cursor_moves(self):
        e = InputEditor()
        e.set("satu\ndua tiga")
        e.move_home()
        self.assertEqual(e.cursor, 5)
        e.move_up()
        self.assertEqual(e.cursor, 0)
        e.move_down()
        self.assertEqual(e.cursor, 5)


if __name__ == "__main__":
    unittest.main()
