# LarpGram

Приватный мессенджер на базе [MyTelegram](https://github.com/loyldg/mytelegram) (сервер, совместимый с клиентами Telegram) и бот авторизации.

Номера (+7 бесплатно, +888 и +999 платно) нужны **только для входа в приватный сервер LarpGram**. Это не настоящие номера, и в обычном Telegram они не работают. Звёзды, подарки и NFT существуют только внутри LarpGram.

| Часть | Где | Статус |
|---|---|---|
| Бот: номера, звёзды/TON, бонусы, рефералы, админка | `bot/` | ✅ |
| Сервер: MyTelegram + патч LarpGram (вход по коду из бота, +888/+999, подарки/NFT/звёзды) | `server/` | ✅ проверено на стенде |
| Подарки: стартовая коллекция + загрузка своих через админку | `server/gifts/`, `bot/app/handlers/gifts_admin.py` | ✅ |
| Клиенты Android (APK) / iOS (IPA без подписи) | `clients/`, `.github/workflows/` | сборка в GitHub Actions |

## Установка на VPS (Ubuntu 22.04, от root)

```bash
git clone -b claude/gallant-hawking-o0j2mu https://github.com/gramltd/- /opt/larpgram
bash /opt/larpgram/server/install.sh
```

Установщик спросит (ввод скрыт) токен бота от @BotFather и токен DuckDNS. Все остальные секреты и RSA-ключ сервера он сгенерирует сам; они хранятся только на VPS (`/opt/larpgram/.secrets`, `/opt/larpgram/keys`). Первая сборка идёт 10–20 минут.

Управление: `larpgram ps`, `larpgram logs -f bot`, `larpgram restart`.

Наружу открываются только порты MTProto (20443, 20543, 20643, 20644) и WebSocket (30443, 30444). API бота слушает только `127.0.0.1:8088`.

## Клиенты

APK и IPA собираются в GitHub Actions из форков MyTelegram (`loyldg/mytelegram-android`, `loyldg/mytelegram-ios`, ветка `layer232`) с патчами `clients/android/patch_android.py` и `clients/ios/patch_ios.py`: название LarpGram, иконка, адрес `larpgram.duckdns.org`, ключ сервера, коды +888/+999, без подписей к подаркам. Android ставится рядом с обычным Telegram (`org.larpgram.messenger`).

**После установки сервера** замените `clients/server_public.pem` ключом, который напечатал `install.sh` (на GitHub: файл → ✏️ → вставить → Commit в ветку `claude/gallant-hawking-o0j2mu`). Сборки запустятся сами; готовые файлы появятся в Releases (`android-N`, `ios-N`). Сейчас в файле лежит тестовый ключ, и собранные с ним приложения к вашему серверу не подключатся.

- **Android:** скачать `LarpGram.apk` из Releases и установить (разрешить установку из неизвестных источников).
- **iOS:** скачать `LarpGram.ipa` и установить через Sideloadly, AltStore или ESign: они подпишут его вашим Apple ID.
- **Ключ подписи APK (желательно):** создайте keystore (`keytool -genkeypair -v -keystore larp.jks -alias larpgram -keyalg RSA -keysize 2048 -validity 10000`) и добавьте в Settings → Secrets → Actions секреты `ANDROID_KEYSTORE_B64` (`base64 -w0 larp.jks`) и `ANDROID_KEYSTORE_PASSWORD`. Без них APK подписывается публичным тестовым ключом из форка.

## Подарки и NFT

- Отправка подарков за звёзды с баланса в боте, показ в профиле, обмен на звёзды, лимитированные тиражи.
- Улучшение до NFT: модель, узор и фон со случайной редкостью, номер `#N`, передача другому пользователю.
- **Админка → 🎁 Подарки и NFT**: отправьте боту анимированный стикер `.tgs`, укажите название, цену, цену улучшения и тираж. Модели NFT добавляются так же. Фоны: `/backdrop`, цены: `/giftprice`, тираж: `/giftlimit`, выключить/включить: кнопка или `/giftsoff` и `/giftson`.

Известное ограничение: подпись к подарку пока не поддерживается. Закрытый session-server MyTelegram падает на таком запросе, поэтому в клиентах LarpGram поле подписи будет скрыто.

## API бота для сервера (`127.0.0.1:8088`, заголовок `X-Api-Secret`)

`/api/phone/{phone}`, `/api/send_code`, `/api/wallet/{phone}`, `/api/wallet/charge`, `/api/gifts/*`, `/api/admin/*`.
