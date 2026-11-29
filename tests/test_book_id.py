import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


class BookIdInputTests(unittest.TestCase):
    def run_library(self, *entries):
        script = Path(__file__).resolve().parent.parent / "Library.py"
        with tempfile.TemporaryDirectory() as directory:
            run = subprocess.run(
                [sys.executable, str(script)],
                cwd=directory,
                input="\n".join(entries) + "\n",
                text=True,
                capture_output=True,
                timeout=10,
            )
        self.assertEqual(run.returncode, 0, run.stderr)
        return run.stdout

    def test_borrow_recovers_from_letters_in_book_id(self):
        output = self.run_library("2", "S1", "abc", "2", "S1", "1", "4")
        self.assertIn("Invalid Book ID. Enter a whole number.", output)
        self.assertEqual(output.count("Book borrowed. Due:"), 1)

    def test_return_recovers_from_decimal_book_id(self):
        output = self.run_library("2", "S1", "1", "3", "S1", "1.5", "3", "S1", "1", "4")
        self.assertIn("Invalid Book ID. Enter a whole number.", output)
        self.assertEqual(output.count("Book returned"), 1)
