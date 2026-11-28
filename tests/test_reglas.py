from datetime import date

import pytest

from entregacalc.formato import fecha_larga
from entregacalc.reglas import calcular, dias_de_entrega

CASO_FIJO = ("regional", 10, date(2026, 12, 18))  # viernes


def test_caso_fijo_de_la_ficha():
    resultado = calcular(*CASO_FIJO)
    assert resultado["dias"] == 3
    assert resultado["tipo_de_dia"] == "naturales"
    assert resultado["fecha_estimada"] == date(2026, 12, 21)
    assert fecha_larga(resultado["fecha_estimada"]) == "lunes 21 dic 2026"


@pytest.mark.parametrize("zona, dias", [("local", 1), ("regional", 3), ("nacional", 5)])
def test_dias_base_por_zona(zona, dias):
    assert dias_de_entrega(zona, 5) == dias


@pytest.mark.parametrize("peso_kg, dias", [(20, 1), (20.1, 2), (70, 2)])
def test_mas_de_20_kg_suma_un_dia(peso_kg, dias):
    assert dias_de_entrega("local", peso_kg) == dias


def test_v1_cuenta_fines_de_semana():
    # Sábado 5 dic + 1 día natural = domingo 6 dic.
    assert calcular("local", 1, date(2026, 12, 5))["fecha_estimada"] == date(2026, 12, 6)
