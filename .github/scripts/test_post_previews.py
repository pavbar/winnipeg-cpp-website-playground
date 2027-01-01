"""Run with python3 .github/scripts/test_post_previews.py and Hugo on PATH."""

from contextlib import chdir
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from post_previews import select_posts


class PreviewSelection(unittest.TestCase):
    def test_workflow_sample_and_explicit_changes(self):
        workflow = ".github/workflows/hugo-test.yaml"
        with TemporaryDirectory() as site, chdir(site):
            env = dict(os.environ, HUGO_BASEURL="http://localhost/")
            Path("hugo.toml").write_text('title = "Preview test"')
            posts = Path("content/posts")
            posts.mkdir(parents=True)
            for name, field in [
                ("draft", "draft = true"),
                ("scheduled", "publishDate = 2099-01-01"),
                ("expired", "expiryDate = 2001-01-01"),
            ]:
                (posts / f"{name}.md").write_text(f"+++\ndate = 2000-01-01\n{field}\n+++\n")
            self.assertEqual(select_posts({workflow}, env), ([], []))
            (posts / "live.md").write_text("+++\ndate = 1999-01-01\n+++\n")
            sample, flags = select_posts({workflow}, env)
            self.assertEqual([p["path"] for p in sample], ["content/posts/live.md"])
            self.assertEqual(flags, [])
            changes = {"content/posts/draft.md", "content/posts/scheduled.md"}
            selected, flags = select_posts(changes | {workflow}, env)
            self.assertEqual({p["path"] for p in selected}, changes)
            self.assertIn("-D", flags)
            self.assertIn("-F", flags)
            self.assertEqual(select_posts({"docs/CONTENT_GUIDE.md"}, env), ([], []))


if __name__ == "__main__":
    unittest.main()
