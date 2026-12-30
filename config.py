"""Configuración de la aplicación.

Los valores se leen de variables de entorno (o del archivo ``.env`` situado
junto a este módulo). Copia ``.env.example`` a ``.env`` y ajusta lo que necesites.
"""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


def _entero_env(nombre: str, defecto: int) -> int:
    """Lee una variable de entorno entera y cae al valor por defecto si no es válida."""
    valor = os.getenv(nombre)
    if valor is None or str(valor).strip() == "":
        return defecto
    try:
        return int(str(valor).strip())
    except ValueError:
        return defecto


def _booleano_env(nombre: str, defecto: bool = False) -> bool:
    valor = os.getenv(nombre)
    if valor is None:
        return defecto
    return str(valor).strip().lower() in {"1", "true", "yes", "si", "sí", "on"}


class Config:
    """Configuración central de Flask y de la conexión a MySQL/MariaDB."""

    # Flask
    SECRET_KEY = os.getenv(
        "SECRET_KEY", "clave-de-desarrollo-cambiala-en-produccion"
    )
    DEBUG = _booleano_env("FLASK_DEBUG", False)
    PORT = _entero_env("PORT", 5000)

    # MySQL / MariaDB (valores por defecto del ejercicio: XAMPP en el puerto 3308)
    DB_HOST = os.getenv("DB_HOST", "127.0.0.1")
    DB_PORT = _entero_env("DB_PORT", 3308)
    DB_USER = os.getenv("DB_USER", "root")
    DB_PASSWORD = os.getenv("DB_PASSWORD", "")
    DB_NAME = os.getenv("DB_NAME", "reparto_cuenta_moure")

    # Pool de conexiones y tiempos de espera
    DB_POOL_SIZE = max(1, _entero_env("DB_POOL_SIZE", 5))
    DB_CONNECT_TIMEOUT = max(1, _entero_env("DB_CONNECT_TIMEOUT", 5))
    DB_READ_TIMEOUT = max(1, _entero_env("DB_READ_TIMEOUT", 10))

    # Historial
    HISTORIAL_MAX = max(1, _entero_env("HISTORIAL_MAX", 50))


class ConfigPruebas(Config):
    """Configuración pensada para tests (no usar en producción)."""

    TESTING = True
    DEBUG = False
    SECRET_KEY = "clave-solo-para-tests"
