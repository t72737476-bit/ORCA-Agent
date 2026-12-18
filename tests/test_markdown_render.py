import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from orca_agent.markdown_render import highlight_code_line, render_markdown


class TestMarkdownRender(unittest.TestCase):
    def test_code_block_separated_and_colored(self):
        text = "Contoh:\n\n```python\ndef sapa(nama):\n    return 'halo'\n```\n\nSelesai."
        lines = render_markdown(text, 60)
        kinds = [k for k, _ in lines]
        self.assertIn("code_head", kinds)
        self.assertIn("code", kinds)
        self.assertIn("code_foot", kinds)
        head = [r for k, r in lines if k == "code_head"][0]
        self.assertIn("python", head[0][0])
        styles = {s for k, runs in lines if k == "code" for _, s in runs}
        self.assertIn("keyword", styles)
        self.assertIn("string", styles)
        self.assertIn("func", styles)

    def test_inline_code_and_bold(self):
        lines = render_markdown("Pakai `print()` itu **penting**.", 60)
        styles = {s for _, runs in lines for _, s in runs}
        self.assertIn("inline_code", styles)
        self.assertIn("bold", styles)

    def test_highlight_comment_number(self):
        runs = highlight_code_line("x = 42  # jawaban")
        styles = {s for _, s in runs}
        self.assertIn("number", styles)
        self.assertIn("comment", styles)

    def test_unclosed_fence_still_closes(self):
        lines = render_markdown("```bash\nls -la", 60)
        self.assertEqual(lines[-1][0], "code_foot")


if __name__ == "__main__":
    unittest.main()
