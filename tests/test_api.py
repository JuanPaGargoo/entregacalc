import json
import re

import pytest

VERSION_ESPERADA = "v2"
CASO_FIJO = {"zona": "regional", "peso_kg": 10, "fecha_pedido": "2026-12-18"}


def con(**cambios):
    return {**CASO_FIJO, **cambios}


def test_health_solo_estado_y_version(cliente):
    respuesta = cliente.get("/health")
    assert respuesta.status_code == 200
    assert respuesta.get_json() == {"status": "ok", "version": VERSION_ESPERADA}


def test_caso_fijo_de_la_ficha(cliente):
    respuesta = cliente.post("/calcular", json=CASO_FIJO)
    assert respuesta.status_code == 200
    cuerpo = respuesta.get_json()
    assert cuerpo["version"] == VERSION_ESPERADA
    assert cuerpo["dias"] == 3
    assert cuerpo["tipo_de_dia"] == "hábiles"
    assert cuerpo["fecha_estimada"] == "2026-12-23"
    assert cuerpo["fecha_estimada_texto"] == "miércoles 23 dic 2026"
    assert cuerpo["dias_habiles_contados"] == ["2026-12-21", "2026-12-22", "2026-12-23"]
    assert cuerpo["dias_omitidos"] == [
        {"fecha": "2026-12-19", "motivo": "sábado"},
        {"fecha": "2026-12-20", "motivo": "domingo"},
    ]


def test_pedido_de_hoy_se_acepta(cliente):
    assert cliente.post("/calcular", json=con(fecha_pedido="2026-11-27")).status_code == 200


def test_formulario_muestra_la_version(cliente):
    respuesta = cliente.get("/")
    assert respuesta.status_code == 200
    html = respuesta.get_data(as_text=True)
    assert f'id="version">{VERSION_ESPERADA}<' in html
    assert 'min="2026-11-27"' in html


INVALIDAS = [
    (con(zona="internacional"), "zona debe ser"),
    (con(zona=["regional"]), "zona debe ser"),
    (con(peso_kg=0), "entre 0.1 y 70"),
    (con(peso_kg=0.05), "entre 0.1 y 70"),
    (con(peso_kg=70.5), "entre 0.1 y 70"),
    (con(peso_kg=10**400), "entre 0.1 y 70"),
    (con(peso_kg="10"), "debe ser un número"),
    (con(peso_kg=True), "debe ser un número"),
    (con(peso_kg=None), "debe ser un número"),
    (con(fecha_pedido="04/12/2026"), "AAAA-MM-DD"),
    (con(fecha_pedido="20261204"), "AAAA-MM-DD"),
    (con(fecha_pedido="2026-02-30"), "no es una fecha válida"),
    (con(fecha_pedido="2026-11-26"), "anterior a hoy"),
    (con(fecha_pedido="2027-11-28"), "más de un año"),
    (con(fecha_pedido="9999-12-31"), "más de un año"),
    ({"zona": "regional", "peso_kg": 10}, "Falta el campo fecha_pedido"),
    (con(admin=True), "Solo se aceptan"),
    ([CASO_FIJO], "objeto JSON"),
    ("regional", "objeto JSON"),
]


@pytest.mark.parametrize("cuerpo, mensaje", INVALIDAS)
def test_entrada_invalida_da_400_con_mensaje(cliente, cuerpo, mensaje):
    respuesta = cliente.post("/calcular", json=cuerpo)
    assert respuesta.status_code == 400
    assert mensaje in respuesta.get_json()["error"]


@pytest.mark.parametrize("literal", ["NaN", "Infinity", "-Infinity", "1e400"])
def test_peso_no_finito(cliente, literal):
    cuerpo = '{"zona": "regional", "peso_kg": %s, "fecha_pedido": "2026-12-18"}' % literal
    respuesta = cliente.post("/calcular", data=cuerpo, content_type="application/json")
    assert respuesta.status_code == 400
    assert respuesta.get_json()["error"] == "peso_kg debe ser un número."


@pytest.mark.parametrize("datos, tipo", [
    ({"zona": "regional"}, None),               # formulario, no JSON
    ("{", "application/json"),                  # JSON mal formado
])
def test_cuerpo_que_no_es_json(cliente, datos, tipo):
    respuesta = cliente.post("/calcular", data=datos, content_type=tipo)
    assert respuesta.status_code == 400
    assert "objeto JSON" in respuesta.get_json()["error"]


def test_peticion_demasiado_grande(cliente):
    cuerpo = '{"zona": "%s"}' % ("x" * 3000)
    respuesta = cliente.post("/calcular", data=cuerpo, content_type="application/json")
    assert respuesta.status_code == 413
    assert respuesta.get_json()["error"] == "La petición es demasiado grande."


def test_ruta_inexistente(cliente):
    respuesta = cliente.get("/admin")
    assert respuesta.status_code == 404
    assert respuesta.get_json() == {"error": "Ruta no encontrada.", "version": VERSION_ESPERADA}


def test_metodo_no_permitido(cliente):
    respuesta = cliente.get("/calcular")
    assert respuesta.status_code == 405
    assert "POST" in respuesta.headers["Allow"]


@pytest.mark.parametrize("ruta", ["/", "/health"])
def test_cabeceras_de_seguridad(cliente, ruta):
    cabeceras = cliente.get(ruta).headers
    assert "script-src 'self'" in cabeceras["Content-Security-Policy"]
    assert "frame-ancestors 'none'" in cabeceras["Content-Security-Policy"]
    assert cabeceras["X-Content-Type-Options"] == "nosniff"
    assert cabeceras["Referrer-Policy"] == "no-referrer"
    assert cabeceras["Cache-Control"] == "no-store"


def test_archivos_estaticos(cliente):
    for archivo in ("app.js", "estilos.css"):
        respuesta = cliente.get(f"/static/{archivo}")
        assert respuesta.status_code == 200
        respuesta.close()


def test_cada_peticion_tiene_su_request_id(cliente):
    primero = cliente.get("/health").headers["X-Request-Id"]
    segundo = cliente.get("/health").headers["X-Request-Id"]
    assert re.fullmatch(r"[0-9a-f]{32}", primero)
    assert primero != segundo


def test_el_cliente_no_elige_el_request_id(cliente):
    elegido = "a" * 32
    assert cliente.get("/health", headers={"X-Request-Id": elegido}).headers["X-Request-Id"] != elegido


def test_registro_de_la_peticion_sin_el_cuerpo(cliente, capsys):
    respuesta = cliente.post("/calcular", json=CASO_FIJO)
    lineas = [json.loads(linea) for linea in capsys.readouterr().out.splitlines() if linea.startswith("{")]
    registro = lineas[-1]
    assert registro["request_id"] == respuesta.headers["X-Request-Id"]
    assert (registro["metodo"], registro["ruta"], registro["estado"]) == ("POST", "/calcular", 200)
    assert registro["version"] == VERSION_ESPERADA
    assert "regional" not in json.dumps(registro)
