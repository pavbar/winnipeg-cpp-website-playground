"""Build an offline gallery for changed posts, including drafts and scheduled posts."""

import base64
import csv
from datetime import datetime
from functools import partial
from html import escape
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading

VIEWS = {"Desktop": (1440, 1000), "Mobile": (390, 844)}


def select_posts(changes, env):
    def list_posts(scope):
        listing = subprocess.check_output(["hugo", "list", scope], env=env, text=True)
        return [page for page in csv.DictReader(io.StringIO(listing))
                if page["kind"] == "page" and page["section"] == "posts"]

    selected = [p for p in list_posts("all") if p["path"] in changes]
    if selected:
        return selected, ["-D", "-F", "-E"]

    if changes.intersection({".github/scripts/post_previews.py", ".github/workflows/hugo-test.yaml"}):
        # Use the normal published build for a workflow-only sample, including its navigation.
        published = list_posts("published")
        if published:
            latest = max(published, key=lambda p: datetime.fromisoformat(p["date"].replace("Z", "+00:00")))
            return [latest], []
    return [], []


def capture(browser, url, output):
    for device, (width, height) in VIEWS.items():
        for theme in ("light", "dark"):
            label = f"{device} · {theme} · {width} × {height}"
            page = browser.new_page(viewport={"width": width, "height": height},
                                    color_scheme=theme)
            response = page.goto(url)
            if not response or not response.ok:
                raise RuntimeError(f"Cannot load {url}")
            page.locator("article").first.wait_for()
            page.wait_for_function("theme => document.documentElement.dataset.theme === theme",
                                   arg=theme)
            page.evaluate("""async () => {
                await document.fonts.ready;
                await Promise.all([...document.images].map(image => {
                    image.loading = 'eager';
                    return image.decode();
                }));
            }""")
            image = page.screenshot(full_page=True, animations="disabled", type="jpeg", quality=88)
            data = base64.b64encode(image).decode("ascii")
            print(f'<h3>{label}</h3><img alt="{label}" src="data:image/jpeg;base64,{data}">', file=output)
            page.close()


def main(base, head, destination):
    changes = set(subprocess.check_output([
        "git", "diff", "--name-only", "-z", "--diff-filter=ACMR", f"{base}...{head}"
    ], text=True).split("\0"))
    with tempfile.TemporaryDirectory() as site, ThreadingHTTPServer(
        ("127.0.0.1", 0), partial(SimpleHTTPRequestHandler, directory=site)
    ) as server:
        origin = f"http://127.0.0.1:{server.server_port}/"
        env = dict(os.environ, HUGO_BASEURL=origin)
        posts, flags = select_posts(changes, env)
        if not posts:
            print("No post previews requested.")
            return

        from playwright.sync_api import sync_playwright

        subprocess.run(["hugo", "--minify", *flags, "-d", site], env=env, check=True)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        with sync_playwright() as driver, Path(destination).open("w", encoding="utf-8") as output:
            browser = driver.chromium.launch()
            print("""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Post previews</title>
<style>body{font:16px system-ui;margin:2vw;background:#eef1f5;color:#152336}
img{max-width:100%;box-shadow:0 2px 12px #15233624}h2{margin-top:2em}</style>
<h1>Post previews</h1>""", file=output)
            for number, post in enumerate(posts, 1):
                url = post["permalink"]
                if not url.startswith(origin):
                    raise ValueError("Expected a local post URL")
                print(f'<h2>Post {number} · {escape(post["title"])}</h2><code>{escape(post["path"])}</code>', file=output)
                capture(browser, url, output)
            browser.close()
        server.shutdown()
        if "GITHUB_OUTPUT" in os.environ:
            with open(os.environ["GITHUB_OUTPUT"], "a") as output:
                print("posts=" + json.dumps(list(range(1, len(posts) + 1))), file=output)


if __name__ == "__main__":
    main(*sys.argv[1:])
