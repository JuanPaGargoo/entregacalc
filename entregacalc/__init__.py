"""EntregaCalc: fecha estimada de entrega de un paquete con reglas ficticias.

Rutas:
  GET  /          formulario
  POST /calcular  valida la entrada y devuelve la fecha estimada en JSON
  GET  /health    estado y versión, nada más
"""

import json
import logging
import os
import sys
import time
import traceback
import uuid
from collections.abc import Callable
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from flask import Flask, g, jsonify, render_template, request
from werkzeug.exceptions import HTTPException

from .formato import fecha_larga
from .reglas import ZONAS, calcular
from .validacion import DIAS_MAXIMOS_DE_ANTICIPACION, EntradaInvalida, hoy_en, validar
from .version import APP_VERSION

ZONA_HORARIA_POR_DEFECTO = "America/Mexico_City"
TAMANO_MAXIMO_PETICION = 2048  # bytes; una petición válida mide menos de 100

CABECERAS_DE_SEGURIDAD = {
    # Solo recursos propios: sin scripts en línea ni de terceros, y nadie puede incrustar la página.
    "Content-Security-Policy": (
        "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self'; "
        "connect-src 'self'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'; "
        "object-src 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
}

MENSAJES_HTTP = {
    400: "Petición inválida.",
    404: "Ruta no encontrada.",
    405: "Método no permitido en esta ruta.",
    413: "La petición es demasiado grande.",
}


class _SalidaEstandar(logging.StreamHandler):
    """Escribe en el sys.stdout vigente. En Elastic Beanstalk, lo que el proceso web escribe
    en stdout llega a /var/log/web.stdout.log y, con la transmisión activa, a CloudWatch Logs."""

    @property
    def stream(self):
        return sys.stdout

    @stream.setter
    def stream(self, _valor):
        pass


def _registro() -> logging.Logger:
    log = logging.getLogger("entregacalc")
    if not log.handlers:
        manejador = _SalidaEstandar()
        manejador.setFormatter(logging.Formatter("%(message)s"))
        log.addHandler(manejador)
        log.setLevel(logging.INFO)
        log.propagate = False
    return log


def crear_app(hoy: Callable[[], date] | None = None) -> Flask:
    """`hoy` fija la fecha en las pruebas. Sin él, es la fecha de hoy en ZONA_HORARIA."""
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = TAMANO_MAXIMO_PETICION
    app.json.ensure_ascii = False
    app.json.sort_keys = False

    zona_horaria = ZoneInfo(os.environ.get("ZONA_HORARIA", ZONA_HORARIA_POR_DEFECTO))
    obtener_hoy = hoy or (lambda: hoy_en(zona_horaria))
    log = _registro()

    @app.before_request
    def iniciar_peticion():
        g.inicio = time.perf_counter()
        # Siempre lo genera el servidor: un identificador elegido por el cliente no sirve para rastrear.
        g.request_id = uuid.uuid4().hex

    @app.after_request
    def cerrar_peticion(respuesta):
        respuesta.headers["X-Request-Id"] = g.request_id
        respuesta.headers.update(CABECERAS_DE_SEGURIDAD)
        if not request.path.startswith("/static/"):
            respuesta.headers["Cache-Control"] = "no-store"
        # Una línea JSON por petición: identificador, método, ruta, estado y duración. Nunca el cuerpo.
        log.info(json.dumps({
            "ts": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
            "request_id": g.request_id,
            "metodo": request.method,
            "ruta": request.path[:200],
            "estado": respuesta.status_code,
            "duracion_ms": round((time.perf_counter() - g.inicio) * 1000, 1),
            "version": APP_VERSION,
        }, ensure_ascii=False))
        return respuesta

    @app.get("/")
    def formulario():
        hoy_local = obtener_hoy()
        return render_template(
            "index.html",
            version=APP_VERSION,
            zonas=ZONAS,
            hoy=hoy_local.isoformat(),
            fecha_maxima=(hoy_local + timedelta(days=DIAS_MAXIMOS_DE_ANTICIPACION)).isoformat(),
        )

    @app.get("/health")
    def salud():
        # Solo el estado y la versión de la app: nada de configuración, rutas ni librerías.
        return jsonify(status="ok", version=APP_VERSION)

    @app.post("/calcular")
    def calcular_entrega():
        try:
            zona, peso_kg, fecha_pedido = validar(request.get_json(silent=True), obtener_hoy())
        except EntradaInvalida as error:
            return jsonify(error=str(error), version=APP_VERSION), 400
        resultado = calcular(zona, peso_kg, fecha_pedido)
        return jsonify(
            version=APP_VERSION,
            zona=zona,
            peso_kg=peso_kg,
            fecha_pedido=fecha_pedido.isoformat(),
            dias=resultado["dias"],
            tipo_de_dia=resultado["tipo_de_dia"],
            fecha_estimada=resultado["fecha_estimada"].isoformat(),
            fecha_estimada_texto=fecha_larga(resultado["fecha_estimada"]),
            dias_habiles_contados=[dia.isoformat() for dia in resultado["dias_habiles_contados"]],
            dias_omitidos=[
                {"fecha": dia.isoformat(), "motivo": motivo} for dia, motivo in resultado["dias_omitidos"]
            ],
        )

    @app.errorhandler(HTTPException)
    def error_http(error: HTTPException):
        respuesta = jsonify(error=MENSAJES_HTTP.get(error.code, error.name), version=APP_VERSION)
        respuesta.status_code = error.code
        if error.code == 405 and getattr(error, "valid_methods", None):
            respuesta.headers["Allow"] = ", ".join(error.valid_methods)
        return respuesta

    @app.errorhandler(Exception)
    def error_interno(error: Exception):
        # El detalle queda en el registro del servidor; el cliente solo recibe el identificador.
        log.error(json.dumps({
            "nivel": "ERROR",
            "request_id": g.get("request_id"),
            "error": type(error).__name__,
            "traza": traceback.format_exc(),
        }, ensure_ascii=False))
        return jsonify(
            error="Error interno del servidor.",
            request_id=g.get("request_id"),
            version=APP_VERSION,
        ), 500

    return app
