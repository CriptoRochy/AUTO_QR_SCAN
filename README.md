# QR Login Bot

Бот раз в секунду ищет QR-код на экране, открывает ссылку, заполняет форму входа и завершает работу.

## Установка

Нужен Python 3.11+. Сохраните скрипт как `qr_login.py` и выполните:

```bash
python -m pip install mss opencv-python numpy playwright
python -m playwright install chromium
```

## Запуск

**Windows PowerShell:**

```powershell
$env:BOT_USERNAME = "ваш_логин"
$env:BOT_PASSWORD = "ваш_пароль"
python qr_login.py --allowed-host e.sfu-kras.ru
```

**Linux/macOS:**

```bash
export BOT_USERNAME="ваш_логин"
export BOT_PASSWORD="ваш_пароль"
python qr_login.py --allowed-host e.sfu-kras.ru
```

Покажите QR-код на экране. Для остановки нажмите `Ctrl+C`. Если вход перенаправляет на другой домен, проверьте его и добавьте второй параметр `--allowed-host`.
