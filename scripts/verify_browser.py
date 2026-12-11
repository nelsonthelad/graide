"""Exercise the real scan UI and test that stale prices cannot reappear."""

import argparse
import asyncio
from pathlib import Path

from playwright.async_api import async_playwright, expect

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "src/graide/app/static/examples"


def price_fixture(name):
    return {
        "card": {"name": name},
        "raw": {"median_usd": 1},
        "grades": [],
        "other_matches": [],
    }


async def check_price_requests(page):
    slow = asyncio.Event()
    held = asyncio.Event()
    finished = asyncio.Event()

    async def respond(route):
        query = route.request.post_data_json["card"]
        if query == "Slow":
            held.set()
            await slow.wait()
            await route.fulfill(json=price_fixture("Earlier card"))
            finished.set()
        elif query == "Missing":
            await route.fulfill(status=422, json={"message": "No price found."})
        else:
            await route.fulfill(json=price_fixture(query))

    await page.route("**/prices", respond)
    card = page.locator("#price-card")
    button = page.get_by_role("button", name="Look up prices")
    result = page.locator("#price-result")
    name = page.locator("#price-card-name")

    await card.fill("First card")
    await button.click()
    await expect(name).to_have_text("First card")
    await card.fill("Missing")
    await expect(result).to_be_hidden()
    await button.click()
    await expect(page.locator("#price-message")).to_have_text("No price found.")
    await expect(result).to_be_hidden()

    await card.fill("Slow")
    await button.click()
    await asyncio.wait_for(held.wait(), timeout=5)
    await card.fill("Latest card")
    await button.click()
    await expect(name).to_have_text("Latest card")
    # Wait for the delayed fetch and its response handler before checking the display.
    async with page.expect_response(
        lambda response: (
            response.url.endswith("/prices")
            and response.request.post_data_json["card"] == "Slow"
        )
    ) as old_response:
        slow.set()
        await asyncio.wait_for(finished.wait(), timeout=5)
    await (await old_response.value).finished()
    await page.evaluate(
        "new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))"
    )
    await expect(name).to_have_text("Latest card")


async def verify(origin, screenshots):
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch()
        page = await browser.new_page(
            viewport={"width": 1440, "height": 960}, reduced_motion="reduce"
        )
        await page.goto(origin)
        await expect(
            page.get_by_role("heading", name="Grade your Pokémon card.")
        ).to_be_visible()
        if screenshots:
            screenshots.mkdir(parents=True, exist_ok=True)
            await page.screenshot(path=screenshots / "home.jpg", quality=88)

        await page.get_by_role("button", name="Start a scan").click()
        await expect(
            page.get_by_role("heading", name="Scan with your phone")
        ).to_be_visible()
        if screenshots:
            await page.screenshot(path=screenshots / "scan.jpg", quality=88)

        for side in ("front", "back"):
            slot = page.locator(f"fieldset[data-side='{side}'] input[type=file]")
            await slot.set_input_files(EXAMPLES / f"riolu-{side}.jpg")
        await page.get_by_role("button", name="Grade card").first.click()
        await expect(
            page.get_by_role("heading", name="Predicted PSA grade")
        ).to_be_visible(timeout=120_000)
        grade = (await page.locator("#grade").inner_text()).removeprefix("PSA ")
        assert grade in {"6 or below", "7", "8", "9", "10"}, grade

        if screenshots:
            await page.screenshot(path=screenshots / "result.jpg", quality=88)
            await page.locator("#evidence").screenshot(
                path=screenshots / "evidence.jpg", quality=88
            )
        link = page.get_by_role("link", name="Download results (PDF)")
        async with page.expect_download() as download:
            await link.click()
        pdf = await (await download.value).path()
        assert pdf.read_bytes().startswith(b"%PDF-")
        if screenshots:
            await (await download.value).save_as(screenshots / "result.pdf")

        await check_price_requests(page)
        await browser.close()
        print(f"Browser checks passed. Example grade: {grade}. PDF downloaded.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8000/")
    parser.add_argument("--screenshots", type=Path)
    args = parser.parse_args()
    asyncio.run(verify(args.url, args.screenshots))
