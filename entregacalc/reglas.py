"""Reglas de negocio ficticias para estimar la fecha de entrega. v1: días naturales."""

from datetime import date, timedelta

ZONAS = ("local", "regional", "nacional")
DIAS_BASE = {"local": 1, "regional": 3, "nacional": 5}
PESO_CON_DIA_EXTRA_KG = 20  # un paquete de más de 20 kg tarda un día más


def dias_de_entrega(zona: str, peso_kg: float) -> int:
    """Días de la zona, más uno si el paquete pesa más de 20 kg."""
    return DIAS_BASE[zona] + (1 if peso_kg > PESO_CON_DIA_EXTRA_KG else 0)


def calcular(zona: str, peso_kg: float, fecha_pedido: date) -> dict:
    """v1 cuenta días naturales: todos los días del calendario, desde el día siguiente al pedido."""
    dias = dias_de_entrega(zona, peso_kg)
    return {
        "dias": dias,
        "tipo_de_dia": "naturales",
        "fecha_estimada": fecha_pedido + timedelta(days=dias),
    }
