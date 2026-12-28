"""Films web/clip.html frame by frame and writes a video ready for a post.

Usage (the server must be running):
  uv run --with playwright python -m scripts.record_clip GAME_ID out.mp4 --chromium /path/to/chrome
"""
from __future__ import annotations

import argparse
import asyncio
import subprocess
import tempfile
from pathlib import Path

from playwright.async_api import Browser, async_playwright

FPS = 30
SIZE = {"width": 1080, "height": 1350}
MAX_SECONDS = 90
WORKERS = 3
COVER_FRAME = 36  # both kings and names are in place


async def open_clip(browser: Browser, url: str):
    page = await browser.new_page(viewport=SIZE)
    await page.goto(url)
    await page.wait_for_selector("body[data-ready], body[data-failed]", timeout=15_000)
    failed = await page.evaluate("document.body.dataset.failed")
    if failed:
        raise RuntimeError(f"the clip page failed: {failed}")
    return page


async def step(page) -> bool:
    """Move one frame forward. True once the clip is over."""
    return await page.evaluate(f"advanceClip({1000 / FPS}).then(() => document.body.dataset.done === 'yes')")


async def count_frames(browser: Browser, url: str) -> int:
    page = await open_clip(browser, url)
    for frame in range(MAX_SECONDS * FPS):
        if await step(page):
            await page.close()
            return frame
    raise RuntimeError(f"the clip is longer than {MAX_SECONDS}s")


async def film(browser: Browser, url: str, first: int, last: int, folder: Path) -> None:
    page = await open_clip(browser, url)
    for frame in range(last):
        await step(page)
        if frame >= first:
            await page.screenshot(path=folder / f"{frame:05}.jpg", type="jpeg", quality=95)
    await page.close()


async def cover(browser: Browser, url: str, out: Path) -> None:
    """The opener as a picture, to upload as the post's thumbnail"""
    page = await open_clip(browser, url)
    for _ in range(COVER_FRAME):
        await step(page)
    await page.screenshot(path=out)
    await page.close()


async def record(url: str, chromium: str | None, folder: Path, cover_path: Path) -> int:
    async with async_playwright() as tools:
        browser = await tools.chromium.launch(executable_path=chromium)
        total = await count_frames(browser, url)
        edges = [total * i // WORKERS for i in range(WORKERS + 1)]
        await asyncio.gather(*(film(browser, url, a, b, folder) for a, b in zip(edges, edges[1:])))
        await cover(browser, url, cover_path)
        await browser.close()
    return total


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("game")
    parser.add_argument("out", type=Path)
    parser.add_argument("--chromium", default=None)
    parser.add_argument("--port", type=int, default=8123)
    parser.add_argument("--draft", action="store_true", help="fall back to Jev 1.13's scores, and say so on screen")
    args = parser.parse_args()
    url = f"http://127.0.0.1:{args.port}/clip.html?record=1&game={args.game}" + ("&draft=1" if args.draft else "")
    with tempfile.TemporaryDirectory() as folder:
        total = asyncio.run(record(url, args.chromium, Path(folder), args.out.with_suffix(".png")))
        subprocess.run(
            ["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(FPS), "-i", f"{folder}/%05d.jpg",
             "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "17", "-preset", "medium", "-movflags", "+faststart",
             str(args.out)], check=True)
    print(f"{args.out}: {total / FPS:.1f}s, {args.out.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
