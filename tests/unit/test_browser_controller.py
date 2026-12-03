import asyncio
import yaml

from pi_controller.services.browser_controller import (
    BrowserController,
)


async def main():
    config = yaml.safe_load(
        open("config/browser.yaml")
    )["browser"]

    browser = BrowserController(
        remote_debugging_url=config["remote_debugging_url"],
        dashboard_url=config["dashboard_url"],
        navigation_timeout_seconds=config[
            "navigation_timeout_seconds"
        ],
    )

    try:
        print("Opening YouTube search...")
        await browser.open_youtube_search(
            "black holes explained"
        )

        input("Press Enter to return to RoomOS...")

        await browser.return_to_dashboard()

        print("Browser navigation test successful.")

    finally:
        await browser.close()


asyncio.run(main())