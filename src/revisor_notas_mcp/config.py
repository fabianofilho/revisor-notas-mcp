"""Configuração lida do ambiente (.env)."""

from __future__ import annotations

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Config(BaseSettings):
    """Só o necessário: este projeto não persiste nada."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    log_level: str = Field(default="INFO")


def carregar_config() -> Config:
    return Config()
