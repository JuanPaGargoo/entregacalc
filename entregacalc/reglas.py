"""Reglas de negocio ficticias para estimar la fecha de entrega. v2: días hábiles."""

from datetime import date, timedelta

ZONAS = ("local", "regional", "nacional")
DIAS_BASE = {"local": 1, "regional": 3, "nacional": 5}
PESO_CON_DIA_EXTRA_KG = 20  # un paquete de más de 20 kg tarda un día más
FESTIVOS = {(12, 25), (1, 1)}  # ficticios: 25 dic y 1 ene de cualquier año, como (mes, día)


def dias_de_entrega(zona: str, peso_kg: float) -> int:
    """Días de la zona, más uno si el paquete pesa más de 20 kg."""
    return DIAS_BASE[zona] + (1 if peso_kg > PESO_CON_DIA_EXTRA_KG else 0)


def motivo_no_habil(dia: date) -> str | None:
    """Por qué un día no cuenta como hábil, o None si sí cuenta."""
    if dia.weekday() == 5:
        return "sábado"
    if dia.weekday() == 6:
        return "domingo"
    if (dia.month, dia.day) in FESTIVOS:
        return "festivo"
    return None


def calcular(zona: str, peso_kg: float, fecha_pedido: date) -> dict:
    """v2 cuenta días hábiles desde el día siguiente al pedido: se salta sábados, domingos y festivos."""
    dias = dias_de_entrega(zona, peso_kg)
    contados: list[date] = []
    omitidos: list[tuple[date, str]] = []
    dia = fecha_pedido
    while len(contados) < dias:
        dia += timedelta(days=1)
        motivo = motivo_no_habil(dia)
        if motivo:
            omitidos.append((dia, motivo))
        else:
            contados.append(dia)
    return {
        "dias": dias,
        "tipo_de_dia": "hábiles",
        "fecha_estimada": contados[-1],
        "dias_habiles_contados": contados,
        "dias_omitidos": omitidos,
    }
