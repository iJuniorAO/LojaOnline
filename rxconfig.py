import os

import reflex as rx
from dotenv import load_dotenv

load_dotenv()

database_url = (os.getenv("DATABASE_URL") or os.getenv("DATABASE_url") or "").strip()
if database_url.startswith("postgres://"):
    database_url = "postgresql+psycopg://" + database_url[len("postgres://") :]
elif database_url.startswith("postgresql://"):
    database_url = "postgresql+psycopg://" + database_url[len("postgresql://") :]
redis_url = os.getenv("REDIS_URL")

config_kwargs: dict = {
    "app_name": "loja_mumix",
    "env_file": ".env",
    "plugins": [
        rx.plugins.SitemapPlugin(),
        rx.plugins.TailwindV4Plugin(),
        rx.plugins.RadixThemesPlugin(
            theme=rx.theme(
                appearance="light",
                accent_color="indigo",
                radius="medium",
            )
        ),
    ],
}

if database_url:
    config_kwargs["db_url"] = database_url

if redis_url:
    config_kwargs["redis_url"] = redis_url

config = rx.Config(**config_kwargs)
