import argparse
import os
import sys
import time
from urllib.parse import urlsplit

import cv2
import mss
import numpy as np
from playwright.sync_api import sync_playwright


def scan_screen(region: list[int] | None) -> str | None:
    """Возвращает содержимое QR-кода или None, если код не найден."""
    with mss.mss() as screen:
        if region is None:
            monitor = screen.monitors[0]  # Все мониторы
        else:
            x, y, width, height = region
            if width <= 0 or height <= 0:
                raise ValueError("Ширина и высота области должны быть положительными.")
            monitor = {
                "left": x,
                "top": y,
                "width": width,
                "height": height,
            }

        screenshot = np.array(screen.grab(monitor))

    image = cv2.cvtColor(screenshot, cv2.COLOR_BGRA2BGR)
    detector = cv2.QRCodeDetector()

    found, values, _, _ = detector.detectAndDecodeMulti(image)
    codes = [value.strip() for value in values if value.strip()] if found else []

    if not codes:
        value, _, _ = detector.detectAndDecode(image)
        if value.strip():
            codes = [value.strip()]

    if len(codes) > 1:
        raise ValueError(
            "На экране несколько QR-кодов. Укажите нужную область через --region."
        )

    return codes[0] if codes else None


def wait_for_qr(region: list[int] | None) -> str:
    """Сканирует экран раз в секунду до обнаружения QR-кода."""
    print("Ожидаю QR-код. Проверяю экран раз в секунду. Ctrl+C — остановить.")

    while True:
        scan_started = time.monotonic()
        result = scan_screen(region)

        if result is not None:
            return result

        # Интервал между началами сканирований — не меньше 1 секунды.
        time.sleep(max(0, 1.0 - (time.monotonic() - scan_started)))


def check_url(url: str, allowed_hosts: set[str]) -> None:
    """Не разрешает отправлять пароль на посторонний или HTTP-сайт."""
    try:
        parsed = urlsplit(url)
        host = parsed.hostname
        _ = parsed.port  # Проверяет, что порт записан корректно
    except ValueError as exc:
        raise ValueError("Некорректный URL в QR-коде.") from exc

    if parsed.scheme.lower() != "https":
        raise ValueError("QR-код должен содержать HTTPS-ссылку.")

    if not host or host.lower() not in allowed_hosts:
        raise ValueError(f"Домен {host!r} не входит в список разрешённых.")

    if parsed.username is not None or parsed.password is not None:
        raise ValueError("URL со встроенными учётными данными запрещён.")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Раз в секунду искать QR-код на экране и войти на сайт."
    )
    parser.add_argument(
        "--allowed-host",
        action="append",
        required=True,
        help="Разрешённый домен без https://; параметр можно повторить.",
    )
    parser.add_argument(
        "--region",
        nargs=4,
        type=int,
        metavar=("X", "Y", "WIDTH", "HEIGHT"),
        help="Область экрана. По умолчанию — все мониторы.",
    )
    parser.add_argument(
        "--username-selector",
        default=(
            'input[name="username"], '
            'input[autocomplete="username"], '
            'input[type="email"]'
        ),
        help="CSS-селектор поля логина.",
    )
    parser.add_argument(
        "--password-selector",
        default='input[type="password"]',
        help="CSS-селектор поля пароля.",
    )
    parser.add_argument(
        "--submit-selector",
        default='button[type="submit"], input[type="submit"]',
        help="CSS-селектор кнопки входа.",
    )
    parser.add_argument(
        "--success-selector",
        help="CSS-селектор элемента, появляющегося после успешного входа.",
    )
    args = parser.parse_args()

    username = os.environ.get("BOT_USERNAME")
    password = os.environ.get("BOT_PASSWORD")

    if not username or not password:
        raise ValueError(
            "Задайте переменные окружения BOT_USERNAME и BOT_PASSWORD."
        )

    allowed_hosts = {
        host.strip().lower() for host in args.allowed_host if host.strip()
    }
    if not allowed_hosts:
        raise ValueError("Укажите хотя бы один разрешённый домен.")

    # Здесь работает цикл с проверкой экрана раз в секунду.
    url = wait_for_qr(args.region)

    # После обнаружения QR-кода цикл закончен: повторных попыток входа не будет.
    check_url(url, allowed_hosts)
    print(f"QR-код найден. Открываю {urlsplit(url).hostname}.")

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=False)

        try:
            page = browser.new_page()
            page.set_default_timeout(15_000)

            # Проверяем также переходы, если исходный адрес перенаправляет
            # браузер на другую страницу.
            def guard_navigation(route):
                request = route.request

                if (
                    request.is_navigation_request()
                    and request.frame == page.main_frame
                ):
                    try:
                        check_url(request.url, allowed_hosts)
                    except ValueError:
                        route.abort()
                        return

                route.continue_()

            page.route("**/*", guard_navigation)
            page.goto(url, wait_until="domcontentloaded", timeout=30_000)

            login_field = page.locator(args.username_selector).first
            password_field = page.locator(args.password_selector).first
            submit_button = page.locator(args.submit_selector).first

            login_field.wait_for(state="visible")
            password_field.wait_for(state="visible")
            check_url(page.url, allowed_hosts)

            login_field.fill(username)
            password_field.fill(password)
            check_url(page.url, allowed_hosts)

            submit_button.click()

            if args.success_selector:
                page.locator(args.success_selector).first.wait_for(
                    state="visible",
                    timeout=30_000,
                )
                print("Вход подтверждён указанным элементом страницы.")
            else:
                page.wait_for_timeout(3000)
                print("Форма отправлена. Успешность входа не проверялась.")

        finally:
            browser.close()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nОстановлено пользователем.")
        sys.exit(0)
    except Exception as exc:
        print(f"Ошибка: {exc}", file=sys.stderr)
        sys.exit(1)