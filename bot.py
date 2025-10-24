import asyncio
import json
import logging

import requests
from telegram import Bot

from config import CHAT_ID, MESSAGE_TEMPLATE, TELEGRAM_BOT_TOKEN

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


def fetch_appointment_slots(
    desk: str = "AM", product_key: str = "BIO", persons: int = 1, debug: bool = False
) -> dict:
    url = f"https://oap.ind.nl/oap/api/desks/{desk}/slots"

    params = {"productKey": product_key, "persons": persons}

    headers = {
        "Accept": "application/json",
        "Accept-Language": "en-US,en;q=0.9",
        "Content-Type": "application/json",
        "Referer": "https://oap.ind.nl/oap/en/",
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36",
        "oap-locale": "en",
        "Sec-Fetch-Dest": "empty",
        "Sec-Fetch-Mode": "cors",
        "Sec-Fetch-Site": "same-origin",
    }

    response = requests.get(url, params=params, headers=headers)

    if debug:
        print(f"Status Code: {response.status_code}")
        print(f"Content-Type: {response.headers.get('Content-Type', 'N/A')}")
        print(f"Response body (first 500 chars): {response.text[:500]}")

    response.raise_for_status()

    content_type = response.headers.get("Content-Type", "")
    if "application/json" not in content_type:
        raise ValueError(f"Expected JSON response but got Content-Type: {content_type}")

    response_text = response.text
    if response_text.startswith(")]}',"):
        response_text = response_text[5:]

    return json.loads(response_text)


def extract_dates(
    desk: str = "AM", product_key: str = "BIO", persons: int = 1
) -> list[str]:
    data = fetch_appointment_slots(desk=desk, product_key=product_key, persons=persons)

    if data.get("status") != "OK":
        return []

    slots = data.get("data", [])
    dates = sorted(set(slot["date"] for slot in slots))

    return dates


async def send_telegram_message(bot: Bot, chat_id: str, dates: list[str]):
    dates_formatted = "\n".join(f"  • {date}" for date in dates)
    message = MESSAGE_TEMPLATE.format(dates=dates_formatted)

    try:
        await bot.send_message(chat_id=chat_id, text=message)
        logger.info(f"Sent Telegram notification with {len(dates)} dates")
    except Exception as e:
        logger.error(f"Failed to send Telegram message: {e}")


async def monitor_slots(
    chat_id: str,
    desk: str = "AM",
    product_key: str = "BIO",
    persons: int = 1,
    check_interval: int = 60,
):
    bot = Bot(token=TELEGRAM_BOT_TOKEN)
    previous_dates = set()

    logger.info("Starting slot monitoring...")
    logger.info(f"Check interval: {check_interval} seconds")
    logger.info(
        f"Parameters: desk={desk}, product_key={product_key}, persons={persons}"
    )

    while True:
        try:
            current_dates = extract_dates(
                desk=desk, product_key=product_key, persons=persons
            )
            current_dates_set = set(current_dates)

            if current_dates:
                logger.info(
                    f"Found {len(current_dates)} available dates: {', '.join(current_dates)}"
                )
            else:
                logger.info("No available dates found")

            if previous_dates:
                new_dates = current_dates_set - previous_dates
                removed_dates = previous_dates - current_dates_set

                if new_dates:
                    logger.warning(
                        f"🆕 NEW DATES DETECTED: {', '.join(sorted(new_dates))}"
                    )
                    logger.info(f"Sending Telegram message to {chat_id}\n\n\n")
                    await send_telegram_message(bot, chat_id, sorted(current_dates))

                if removed_dates:
                    logger.info(
                        f"Dates no longer available: {', '.join(sorted(removed_dates))}"
                    )
            else:
                logger.info("Initial scan complete. Monitoring for changes...")

            previous_dates = current_dates_set

        except requests.exceptions.RequestException as e:
            logger.error(f"Error fetching appointment slots: {e}")
        except ValueError as e:
            logger.error(f"Error parsing response: {e}")
        except Exception as e:
            logger.error(f"Unexpected error: {e}")

        await asyncio.sleep(check_interval)


async def main_async():

    await monitor_slots(
        chat_id=CHAT_ID,
        desk="AM",
        product_key="BIO",
        persons=1,
        check_interval=60,  # Check every 60 seconds
    )


def main():
    try:
        asyncio.run(main_async())
    except KeyboardInterrupt:
        logger.info("Monitoring stopped by user")


if __name__ == "__main__":
    main()
