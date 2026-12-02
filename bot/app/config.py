from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    bot_token: str
    admin_ids: list[int] = [5621979673]
    database_url: str = "sqlite+aiosqlite:///larpgram.db"

    # Shared secret for the LarpGram server -> bot HTTP API
    api_secret: str = "change-me"
    api_host: str = "0.0.0.0"
    api_port: int = 8088

    # TON
    ton_wallet: str = "UQDB2kkG2V_RGV8SClMrJu9bY8EiB-P386hY8w8as_dmFZZU"
    toncenter_api_key: str = ""
    ton_usd_fallback: float = 3.0

    # Economy (in internal stars; 1 star ~= $0.013, like Telegram Stars)
    star_usd: float = 0.013
    price_regular: int = 115   # ~$1.5
    price_pretty: int = 400    # ~3.5x
    daily_bonus: int = 15
    referral_bonus: int = 100
    roulette_cost: int = 10

    # Optional self-hosted Bot API server (https://github.com/tdlib/telegram-bot-api)
    telegram_api_url: str = ""

    # LarpGram server (MTProto) for uploading gift stickers from the admin panel
    larpgram_server: str = "gateway-server:20443"
    server_pubkey_path: str = "/keys/server_public.pem"
    data_dir: str = "/data"

    server_name: str = "LarpGram"
    support_username: str = ""


settings = Settings()
