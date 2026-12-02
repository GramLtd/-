# LarpGram (Private)

Приватный мессенджер на протоколе MTProto + бот авторизации.

| Часть | Папка | Статус |
|---|---|---|
| Бот авторизации (номера, оплата Stars/TON, бонусы, рефералы, админка, API для сервера) | `bot/` | ✅ готов |
| Сервер (Teamgram, вход по коду из бота, DuckDNS) | `server/` | ⏳ |
| Модуль звёзд, подарков и NFT (только внутри LarpGram) | `server/` | ⏳ |
| Клиенты Android / iOS (GitHub Actions) | `clients/` | ⏳ |

Номера LarpGram действуют только для входа в приватный сервер. Звёзды, TON-баланс, подарки и NFT
существуют только внутри LarpGram и не имеют реальной стоимости.

## Запуск бота

```bash
cd bot
cp .env.example .env   # заполнить BOT_TOKEN, POSTGRES_PASSWORD, API_SECRET (openssl rand -hex 32)
docker compose up -d --build
```

В @BotFather для бота ничего дополнительно включать не нужно: оплата Telegram Stars работает без провайдера.

## API для сервера (`127.0.0.1:8088`, заголовок `X-Api-Secret`)

| Метод | Назначение |
|---|---|
| `GET /api/phone/{phone}` | есть ли номер, владелец, бан |
| `POST /api/send_code` `{phone, code}` | отправить код входа владельцу номера |
| `POST /api/login_alert` `{phone, device}` | уведомление о входе |
| `GET /api/wallet/{phone}` | баланс звёзд и TON |
| `POST /api/wallet/charge` `{phone, stars, ton_nano}` | атомарно изменить баланс |
