# Круглосуточный запуск на Linux

Нужны Python 3.11+, модуль `venv`, доступ к Telegram Bot API и новый токен от [@BotFather](https://t.me/BotFather). Бот подключается к Telegram исходящими HTTPS-запросами. Настраивайте один запущенный процесс на каждый токен. Для тестовой и основной установки используйте разные токены и разные каталоги данных.

## VPS с systemd

Установите Git и Python с модулем `venv` пакетным менеджером дистрибутива. Затем выполните команды на сервере с доступом к `sudo`.

```sh
sudo git clone https://github.com/BYxarek/politech-assistant.git /opt/politech-assistant
sudo python3 -m venv /opt/politech-assistant/.venv
sudo /opt/politech-assistant/.venv/bin/python -m pip install -r /opt/politech-assistant/requirements.txt
sudo install -d -m 0700 /etc/politech-assistant
sudo install -m 0600 /opt/politech-assistant/.env.example /etc/politech-assistant/bot.env
sudoedit /etc/politech-assistant/bot.env
```

Заполните `TELEGRAM_BOT_TOKEN`. Для первого входа главного администратора укажите свой числовой Telegram ID в `BOT_SUPER_ADMIN_IDS` и задайте `BOT_SUPER_ADMIN_PASSWORD`. Для обычного администратора предусмотрены `BOT_ADMIN_IDS` и `BOT_ADMIN_PASSWORD`. Путь к данным задаёт служба systemd.

```sh
sudo install -m 0644 /opt/politech-assistant/deploy/politech-assistant.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now politech-assistant
sudo systemctl status politech-assistant
sudo journalctl -u politech-assistant -n 50 --no-pager
```

Служба стартует после перезагрузки и перезапускает процесс при выходе. Данные записываются в `/var/lib/politech-assistant/`. Отправьте боту `/start`, откройте `/substitutions` и проверьте, что пришёл PDF. Затем в личном чате откройте `/admin`, войдите и назначьте ответственного через **Super Admin → Ответственный за поддержку**.

Для обновления сохраните резервную копию данных, скачайте изменения, обновите зависимости и перезапустите службу.

```sh
sudo git -C /opt/politech-assistant pull --ff-only
sudo /opt/politech-assistant/.venv/bin/python -m pip install -r /opt/politech-assistant/requirements.txt
sudo systemctl restart politech-assistant
sudo journalctl -u politech-assistant -n 50 --no-pager
```

## Виртуальный хостинг с FTP и cron

Хостинг должен разрешать исходящие HTTPS-запросы и запуск фоновых процессов через cron. Передайте исходники и каталог `assets/` по FTP в приватный каталог, например `$HOME/politech-assistant`, за пределами `www` или `public_html`.

Через терминал панели или SSH установите зависимости и создайте приватные каталоги. Для токена и паролей используйте редактор файлов в панели по HTTPS или терминал уже открытой SSH-сессии.

```sh
cd "$HOME/politech-assistant"
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
install -d -m 0700 "$HOME/.config/politech-assistant" "$HOME/.local/state/politech-assistant"
install -m 0600 .env.example "$HOME/.config/politech-assistant/bot.env"
```

Заполните `bot.env` так же, как при установке через systemd. По умолчанию данные записываются в `$HOME/.local/state/politech-assistant`. Для другого пути добавьте `BOT_DATA_DIR` в `bot.env`. Храните конфигурацию в формате присваиваний оболочки. Значения со специальными символами заключайте в одинарные кавычки.

Проверьте запуск командой `/bin/sh deploy/run-cron.sh`. Убедитесь, что бот отвечает на `/start`, затем остановите пробный процесс через Ctrl+C. Добавьте отдельную строку в `crontab -e`, подставив реальные абсолютные пути вместо `/home/ACCOUNT`.

```cron
* * * * * /usr/bin/flock -n /home/ACCOUNT/.local/state/politech-assistant/bot.lock /bin/sh /home/ACCOUNT/politech-assistant/deploy/run-cron.sh >> /home/ACCOUNT/.local/state/politech-assistant/bot.log 2>&1
```

`flock` пропускает новый запуск, пока процесс уже работает. После остановки cron запустит его на следующем цикле. Существующие задания в планировщике сохраните. Для обновления временно отключите только это задание, завершите соответствующий процесс, перенесите код и включите задание снова.

## Данные и резервные копии

`bot.db` содержит Telegram ID, права администраторов, подписки и обращения. Храните SQLite-базу, её служебные файлы и резервные копии в приватном каталоге. При переносе работающей базы используйте SQLite Backup API или остановите бот перед копированием. Следите за правами доступа к файлу конфигурации и журналам.

Если Telegram сообщает о конфликте `getUpdates`, проверьте, что на том же токене запущен один процесс и снят ранее настроенный webhook. Для переключения на новую машину сначала остановите процесс на старой.
