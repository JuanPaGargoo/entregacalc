"""Fechas en texto, en español, sin depender del idioma configurado en el servidor."""

from datetime import date

DIAS_SEMANA = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
MESES = ("ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic")


def fecha_larga(fecha: date) -> str:
    """date(2026, 12, 7) → «lunes 7 dic 2026»."""
    return f"{DIAS_SEMANA[fecha.weekday()]} {fecha.day} {MESES[fecha.month - 1]} {fecha.year}"
