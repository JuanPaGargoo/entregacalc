"""Punto de entrada WSGI. Gunicorn (ver Procfile) carga `application` de este módulo."""

from entregacalc import crear_app

application = crear_app()
