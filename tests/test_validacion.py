from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

import pytest

from entregacalc.validacion import EntradaInvalida, hoy_en, validar

HOY = date(2026, 11, 27)
VALIDO = {"zona": "regional", "peso_kg": 10, "fecha_pedido": "2026-12-18"}


def test_hoy_se_calcula_en_hora_de_ciudad_de_mexico():
    # 02:00 UTC del 5 dic son las 20:00 del 4 dic en Ciudad de México.
    instante = datetime(2026, 12, 5, 2, 0, tzinfo=timezone.utc)
    assert hoy_en(ZoneInfo("America/Mexico_City"), instante) == date(2026, 12, 4)


def test_entrada_valida():
    assert validar(VALIDO, HOY) == ("regional", 10.0, date(2026, 12, 18))


@pytest.mark.parametrize("fecha", ["2026-11-27", "2027-11-27"])
def test_limites_de_fecha_incluidos(fecha):
    # Hoy y exactamente 365 días después se aceptan.
    assert validar({**VALIDO, "fecha_pedido": fecha}, HOY)[2] == date.fromisoformat(fecha)


@pytest.mark.parametrize("peso_kg", [0.1, 70])
def test_limites_de_peso_incluidos(peso_kg):
    assert validar({**VALIDO, "peso_kg": peso_kg}, HOY)[1] == peso_kg


def test_fecha_con_digitos_no_ascii():
    with pytest.raises(EntradaInvalida, match="AAAA-MM-DD"):
        validar({**VALIDO, "fecha_pedido": "٢٠٢٦-١٢-٠٤"}, HOY)
