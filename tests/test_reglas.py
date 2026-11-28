from datetime import date

import pytest

from entregacalc.formato import fecha_larga
from entregacalc.reglas import calcular, dias_de_entrega, motivo_no_habil

CASO_FIJO = ("regional", 10, date(2026, 12, 18))  # viernes


def test_caso_fijo_de_la_ficha():
    resultado = calcular(*CASO_FIJO)
    assert resultado["dias"] == 3
    assert resultado["tipo_de_dia"] == "hábiles"
    assert resultado["fecha_estimada"] == date(2026, 12, 23)
    assert fecha_larga(resultado["fecha_estimada"]) == "miércoles 23 dic 2026"
    assert resultado["dias_habiles_contados"] == [date(2026, 12, 21), date(2026, 12, 22), date(2026, 12, 23)]
    assert resultado["dias_omitidos"] == [(date(2026, 12, 19), "sábado"), (date(2026, 12, 20), "domingo")]


@pytest.mark.parametrize("zona, dias", [("local", 1), ("regional", 3), ("nacional", 5)])
def test_dias_base_por_zona(zona, dias):
    assert dias_de_entrega(zona, 5) == dias


@pytest.mark.parametrize("peso_kg, dias", [(20, 1), (20.1, 2), (70, 2)])
def test_mas_de_20_kg_suma_un_dia(peso_kg, dias):
    assert dias_de_entrega("local", peso_kg) == dias


@pytest.mark.parametrize("dia, motivo", [
    (date(2026, 12, 5), "sábado"),
    (date(2026, 12, 6), "domingo"),
    (date(2026, 12, 25), "festivo"),  # viernes
    (date(2027, 1, 1), "festivo"),    # viernes
    (date(2026, 12, 8), None),        # martes normal
])
def test_motivo_no_habil(dia, motivo):
    assert motivo_no_habil(dia) == motivo


def test_navidad_no_cuenta():
    # Pedido el jueves 24 dic: el 25 es festivo y el 26 y 27 son fin de semana.
    resultado = calcular("regional", 10, date(2026, 12, 24))
    assert resultado["fecha_estimada"] == date(2026, 12, 30)
    assert (date(2026, 12, 25), "festivo") in resultado["dias_omitidos"]


def test_primero_de_enero_no_cuenta():
    # Pedido el miércoles 30 dic, nacional (5 días): no cuentan el 1, 2 y 3 de enero.
    assert calcular("nacional", 10, date(2026, 12, 30))["fecha_estimada"] == date(2027, 1, 7)


def test_pedido_en_sabado():
    # Sábado 5 dic + 1 día hábil: el domingo no cuenta, se entrega el lunes 7.
    assert calcular("local", 1, date(2026, 12, 5))["fecha_estimada"] == date(2026, 12, 7)


def test_mas_de_20_kg_suma_un_dia_habil():
    assert calcular("regional", 25, date(2026, 12, 4))["fecha_estimada"] == date(2026, 12, 10)
