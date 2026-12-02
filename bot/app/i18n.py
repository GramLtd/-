DISCLAIMER = {
    "ru": "ℹ️ <i>Номер действует только для входа в приватный сервер LarpGram. "
          "Это не номер Telegram и не номер оператора связи: звонить и писать SMS на него нельзя.</i>",
    "en": "ℹ️ <i>This number only works for signing in to the private LarpGram server. "
          "It is not a Telegram number or a carrier number: it cannot receive calls or SMS.</i>",
}

ASSETS_NOTE = {
    "ru": "<i>Звёзды, TON-баланс, подарки и NFT существуют только внутри LarpGram, "
          "не выводятся в Telegram и не имеют реальной стоимости.</i>",
    "en": "<i>Stars, TON balance, gifts and NFTs exist only inside LarpGram, "
          "cannot be moved to Telegram and have no real-world value.</i>",
}

T = {
    "ru": {
        "start": "🖤 <b>LarpGram</b>\n<i>приватный мессенджер</i>\n\n👋 Привет, {name}!\n\n"
                 "<b>── ТВОЙ НОМЕР ──</b>\n<code>{phone}</code>\n\n"
                 "Номер готов для входа в LarpGram. Код входа придёт в этот чат.\n\n{disc}",
        "banned": "⛔ Доступ заблокирован.",
        "btn_get": "📲 Получить номер", "btn_shop": "🛍 Магазин номеров",
        "btn_my": "📱 Мои номера", "btn_profile": "👤 Профиль",
        "btn_bonus": "🎁 Бонусы", "btn_refs": "👥 Рефералы",
        "btn_settings": "⚙️ Настройки", "btn_admin": "🛠 Админ-панель",
        "btn_back": "‹ Назад", "btn_topup": "💳 Пополнить звёзды",
        "my": "❄️ <b>Мои номера</b>\n\n{list}\n\nКод входа приходит в этот чат автоматически.\n\n{disc}",
        "my_empty": "У тебя пока нет номеров.",
        "how_code": "❓ <b>Как войти</b>\n\n1. Установи LarpGram (Private).\n2. Введи свой номер.\n"
                    "3. Код придёт сюда, в этот чат.\n4. Введи код в приложении.",
        "btn_how": "❓ Как получить код", "btn_refresh": "🔄 Обновить", "btn_buy_new": "💼 Купить номер",
        "shop": "🛍 <b>Магазин номеров</b>\n\nПлатные номера: <b>+888</b> и <b>+999</b>.\n"
                "Обычный — <b>{reg} ⭐</b>, красивый — <b>{pretty} ⭐</b>.\n\n{disc}",
        "shop_pick": "Выбери номер <b>+{prefix}</b> ({kind}) или впиши свой свободный номер сообщением:",
        "kind_reg": "обычный", "kind_pretty": "красивый",
        "btn_888": "📱 +888", "btn_999": "📱 +999",
        "btn_reg": "Обычные · {p} ⭐", "btn_pretty": "💎 Красивые · {p} ⭐",
        "btn_more": "🎲 Другие", "btn_custom": "✍️ Свой номер",
        "custom_ask": "Отправь желаемый номер, например <code>+888 0123 4567</code> или <code>+999 123 4567</code>.",
        "custom_bad": "Неверный формат. +888 0XXX XXXX или +999 XXX XXXX.",
        "custom_taken": "Этот номер уже занят.",
        "buy": "🧾 <b>Покупка номера</b>\n\n<code>{phone}</code> · {kind}\nЦена: <b>{price} ⭐</b> (≈ {ton} TON)\n"
               "Твой баланс: {bal} ⭐\n\n{disc}\n\nВыбери способ оплаты:",
        "btn_pay_bal": "⭐ С баланса LarpGram", "btn_pay_xtr": "⭐ Telegram Stars", "btn_pay_ton": "💎 TON",
        "no_balance": "Недостаточно звёзд на балансе.",
        "taken_meanwhile": "Увы, номер только что заняли. Выбери другой.",
        "bought": "✅ Номер <code>{phone}</code> твой!\n\n{disc}",
        "ton_pay": "💎 <b>Оплата TON</b>\n\nОтправь <b>{amount} TON</b> на адрес:\n<code>{wallet}</code>\n"
                   "Комментарий (обязательно): <code>{comment}</code>\n\nСсылка откроет кошелёк с уже заполненными данными. "
                   "После перевода нажми «Проверить». Счёт действует 30 минут.",
        "btn_open_wallet": "💎 Открыть кошелёк", "btn_check": "🔄 Проверить оплату",
        "ton_wait": "Платёж пока не найден. Подожди минуту и проверь снова.",
        "ton_expired": "Счёт истёк. Создай новый.",
        "profile": "👤 <b>Профиль</b>\n\nID: <code>{id}</code>\nНомеров: {count}\n"
                   "⭐ Звёзды: <b>{stars}</b>\n💎 TON: <b>{ton}</b>\n👥 Рефералов: {refs}\n\n{note}",
        "topup": "💳 <b>Пополнение звёзд LarpGram</b>\n\nВыбери пакет:",
        "topup_ton": "💎 Пополнить TON-баланс", "topup_ton_ask": "Выбери сумму пополнения TON-баланса:",
        "topup_done": "✅ Зачислено: {amount}",
        "bonus": "🎁 <b>Бонусный центр</b>\n\n<b>── БАЛАНС ──</b>\n{stars} ⭐\n\n👥 Рефералов: {refs}\n"
                 "🎁 Ежедневно: {daily} ⭐\n🎡 Рулетка: {cost} ⭐ за спин",
        "btn_daily": "🎁 Забрать ежедневный бонус", "btn_roulette": "🎡 Крутить рулетку",
        "daily_ok": "🎁 +{n} ⭐ зачислено!", "daily_wait": "⏳ Следующий бонус через {h} ч {m} мин.",
        "roulette_res": "🎡 Выпало: <b>{prize} ⭐</b>", "roulette_lose": "🎡 Пусто. Повезёт в следующий раз!",
        "refs": "👥 <b>Реферальная программа</b>\n\nПриглашено: <b>{n}</b>\n💎 Бонус за друга: <b>{bonus} ⭐</b>\n\n"
                "🔗 <b>Твоя ссылка</b>\n<code>{link}</code>\n\nНаграда придёт, когда друг запустит бота.",
        "btn_share": "📤 Поделиться ссылкой", "share_text": "Заходи в приватный LarpGram!",
        "ref_new": "👥 По твоей ссылке пришёл новый пользователь: +{n} ⭐",
        "settings": "⚙️ <b>Настройки</b>",
        "btn_notify": "🔔 Уведомления: {v}", "yes": "да", "no": "нет",
        "code": "🔐 <b>Код входа в LarpGram</b>\n\nНомер: <code>{phone}</code>\nКод: <code>{code}</code>\n\n"
                "Никому не сообщай этот код.",
        "login_alert": "🔔 Выполнен вход в LarpGram с номера <code>{phone}</code>.\nУстройство: {device}",
    },
    "en": {
        "start": "🖤 <b>LarpGram</b>\n<i>private messenger</i>\n\n👋 Hi, {name}!\n\n"
                 "<b>── YOUR NUMBER ──</b>\n<code>{phone}</code>\n\n"
                 "Ready to sign in to LarpGram. The login code will arrive in this chat.\n\n{disc}",
        "banned": "⛔ Access blocked.",
        "btn_get": "📲 Get number", "btn_shop": "🛍 Number shop",
        "btn_my": "📱 My numbers", "btn_profile": "👤 Profile",
        "btn_bonus": "🎁 Bonuses", "btn_refs": "👥 Referrals",
        "btn_settings": "⚙️ Settings", "btn_admin": "🛠 Admin panel",
        "btn_back": "‹ Back", "btn_topup": "💳 Top up stars",
        "my": "❄️ <b>My numbers</b>\n\n{list}\n\nLogin codes arrive in this chat automatically.\n\n{disc}",
        "my_empty": "You have no numbers yet.",
        "how_code": "❓ <b>How to sign in</b>\n\n1. Install LarpGram (Private).\n2. Enter your number.\n"
                    "3. The code arrives here.\n4. Enter it in the app.",
        "btn_how": "❓ How to get the code", "btn_refresh": "🔄 Refresh", "btn_buy_new": "💼 Buy number",
        "shop": "🛍 <b>Number shop</b>\n\nPaid numbers: <b>+888</b> and <b>+999</b>.\n"
                "Regular — <b>{reg} ⭐</b>, pretty — <b>{pretty} ⭐</b>.\n\n{disc}",
        "shop_pick": "Pick a <b>+{prefix}</b> number ({kind}) or send any free number as a message:",
        "kind_reg": "regular", "kind_pretty": "pretty",
        "btn_888": "📱 +888", "btn_999": "📱 +999",
        "btn_reg": "Regular · {p} ⭐", "btn_pretty": "💎 Pretty · {p} ⭐",
        "btn_more": "🎲 More", "btn_custom": "✍️ Custom number",
        "custom_ask": "Send the number you want, e.g. <code>+888 0123 4567</code> or <code>+999 123 4567</code>.",
        "custom_bad": "Wrong format. +888 0XXX XXXX or +999 XXX XXXX.",
        "custom_taken": "This number is taken.",
        "buy": "🧾 <b>Buy number</b>\n\n<code>{phone}</code> · {kind}\nPrice: <b>{price} ⭐</b> (≈ {ton} TON)\n"
               "Your balance: {bal} ⭐\n\n{disc}\n\nChoose payment method:",
        "btn_pay_bal": "⭐ LarpGram balance", "btn_pay_xtr": "⭐ Telegram Stars", "btn_pay_ton": "💎 TON",
        "no_balance": "Not enough stars.",
        "taken_meanwhile": "Sorry, the number was just taken. Pick another one.",
        "bought": "✅ <code>{phone}</code> is yours!\n\n{disc}",
        "ton_pay": "💎 <b>TON payment</b>\n\nSend <b>{amount} TON</b> to:\n<code>{wallet}</code>\n"
                   "Comment (required): <code>{comment}</code>\n\nThe link opens your wallet prefilled. "
                   "Tap “Check” after paying. Invoice is valid for 30 minutes.",
        "btn_open_wallet": "💎 Open wallet", "btn_check": "🔄 Check payment",
        "ton_wait": "Payment not found yet. Wait a minute and check again.",
        "ton_expired": "Invoice expired. Create a new one.",
        "profile": "👤 <b>Profile</b>\n\nID: <code>{id}</code>\nNumbers: {count}\n"
                   "⭐ Stars: <b>{stars}</b>\n💎 TON: <b>{ton}</b>\n👥 Referrals: {refs}\n\n{note}",
        "topup": "💳 <b>Top up LarpGram stars</b>\n\nChoose a pack:",
        "topup_ton": "💎 Top up TON balance", "topup_ton_ask": "Choose TON top-up amount:",
        "topup_done": "✅ Credited: {amount}",
        "bonus": "🎁 <b>Bonus center</b>\n\n<b>── BALANCE ──</b>\n{stars} ⭐\n\n👥 Referrals: {refs}\n"
                 "🎁 Daily: {daily} ⭐\n🎡 Roulette: {cost} ⭐ per spin",
        "btn_daily": "🎁 Claim daily bonus", "btn_roulette": "🎡 Spin roulette",
        "daily_ok": "🎁 +{n} ⭐ credited!", "daily_wait": "⏳ Next bonus in {h} h {m} min.",
        "roulette_res": "🎡 You won <b>{prize} ⭐</b>", "roulette_lose": "🎡 Nothing this time!",
        "refs": "👥 <b>Referral program</b>\n\nInvited: <b>{n}</b>\n💎 Bonus per friend: <b>{bonus} ⭐</b>\n\n"
                "🔗 <b>Your link</b>\n<code>{link}</code>\n\nReward arrives when your friend starts the bot.",
        "btn_share": "📤 Share link", "share_text": "Join private LarpGram!",
        "ref_new": "👥 A new user joined via your link: +{n} ⭐",
        "settings": "⚙️ <b>Settings</b>",
        "btn_notify": "🔔 Notifications: {v}", "yes": "on", "no": "off",
        "code": "🔐 <b>LarpGram login code</b>\n\nNumber: <code>{phone}</code>\nCode: <code>{code}</code>\n\n"
                "Do not share this code with anyone.",
        "login_alert": "🔔 New LarpGram login for <code>{phone}</code>.\nDevice: {device}",
    },
}


def t(lang: str, key: str, **kw) -> str:
    lang = lang if lang in T else "ru"
    kw.setdefault("disc", DISCLAIMER[lang])
    kw.setdefault("note", ASSETS_NOTE[lang])
    return T[lang][key].format(**kw)
