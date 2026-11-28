"""Validación de la entrada de POST /calcular. Todo lo que manda el cliente pasa por aquí."""

import math
import re
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from .reglas import ZONAS

CAMPOS = ("zona", "peso_kg", "fecha_pedido")
PESO_MIN_KG = 0.1
PESO_MAX_KG = 70
DIAS_MAXIMOS_DE_ANTICIPACION = 365
# Solo dígitos ASCII: date.fromisoformat también aceptaría 20261204, 2026-W49-5 o dígitos
# de otros alfabetos, y la API documenta un único formato.
FORMATO_FECHA = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


class EntradaInvalida(ValueError):
    """La petición no cumple las reglas. El mensaje se devuelve tal cual al cliente."""


def hoy_en(zona_horaria: ZoneInfo, ahora: datetime | None = None) -> date:
    """Fecha de hoy en la zona horaria del negocio. El servidor en AWS corre en UTC, y a las
    18:00 de Ciudad de México ya es el día siguiente en UTC."""
    ahora = ahora or datetime.now(tz=zona_horaria)
    return ahora.astimezone(zona_horaria).date()


def validar(datos: object, hoy: date) -> tuple[str, float, date]:
    """Devuelve (zona, peso_kg, fecha_pedido) o lanza EntradaInvalida con un mensaje claro."""
    if not isinstance(datos, dict):
        raise EntradaInvalida("Envía un objeto JSON con zona, peso_kg y fecha_pedido.")
    if set(datos) - set(CAMPOS):
        raise EntradaInvalida("Solo se aceptan los campos zona, peso_kg y fecha_pedido.")
    for campo in CAMPOS:
        if campo not in datos:
            raise EntradaInvalida(f"Falta el campo {campo}.")

    zona = datos["zona"]
    if not isinstance(zona, str) or zona not in ZONAS:
        raise EntradaInvalida("zona debe ser local, regional o nacional.")

    peso = datos["peso_kg"]
    # bool es subclase de int en Python: true no debe pasar como 1 kg.
    if isinstance(peso, bool) or not isinstance(peso, (int, float)):
        raise EntradaInvalida("peso_kg debe ser un número.")
    # El JSON de Python acepta NaN e Infinity. Un entero enorme se compara sin convertirlo a float.
    if isinstance(peso, float) and not math.isfinite(peso):
        raise EntradaInvalida("peso_kg debe ser un número.")
    if not PESO_MIN_KG <= peso <= PESO_MAX_KG:
        raise EntradaInvalida("peso_kg debe estar entre 0.1 y 70 kg.")

    texto = datos["fecha_pedido"]
    if not isinstance(texto, str) or not FORMATO_FECHA.fullmatch(texto):
        raise EntradaInvalida("fecha_pedido debe tener el formato AAAA-MM-DD.")
    try:
        fecha = date.fromisoformat(texto)
    except ValueError:
        raise EntradaInvalida("fecha_pedido no es una fecha válida.") from None
    if fecha < hoy:
        raise EntradaInvalida("fecha_pedido no puede ser anterior a hoy.")
    # Además evita fechas absurdas como 9999-12-31, que desbordarían al sumar los días.
    if fecha > hoy + timedelta(days=DIAS_MAXIMOS_DE_ANTICIPACION):
        raise EntradaInvalida("fecha_pedido no puede ser más de un año después de hoy.")

    return zona, float(peso), fecha
