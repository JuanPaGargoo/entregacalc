"""Corre el caso de prueba fijo de la ficha contra EntregaCalc desplegado.

Uso:
    python scripts/caso_prueba.py https://calc.juanpagargoo.dev
    python scripts/caso_prueba.py http://127.0.0.1:5000

Consulta /health, envía el caso a POST /calcular y compara la fecha estimada con la esperada
para la versión que respondió. Sale con 0 si coincide, 1 si no y 2 si no hubo conexión.
Solo usa la biblioteca estándar.
"""

import argparse
import json
import sys
import urllib.error
import urllib.request

CASO = {"zona": "regional", "peso_kg": 10, "fecha_pedido": "2026-12-04"}  # viernes
ESPERADO = {"v1": "2026-12-07", "v2": "2026-12-09"}  # tabla «Caso de prueba fijo» de la ficha
TIEMPO_LIMITE_S = 10


def pedir(metodo: str, url: str, cuerpo: dict | None = None) -> tuple[int, dict, str]:
    """Devuelve (estado HTTP, JSON de la respuesta, X-Request-Id)."""
    datos = json.dumps(cuerpo).encode() if cuerpo is not None else None
    cabeceras = {"Content-Type": "application/json"} if datos else {}
    peticion = urllib.request.Request(url, data=datos, method=metodo, headers=cabeceras)
    try:
        with urllib.request.urlopen(peticion, timeout=TIEMPO_LIMITE_S) as respuesta:
            return respuesta.status, json.loads(respuesta.read()), respuesta.headers.get("X-Request-Id", "")
    except urllib.error.HTTPError as error:
        crudo = error.read()
        try:
            contenido = json.loads(crudo)
        except ValueError:
            contenido = {"error": crudo[:200].decode(errors="replace")}
        return error.code, contenido, error.headers.get("X-Request-Id", "")


def main() -> int:
    # UTF-8 también al redirigir a un archivo, para guardar la salida como evidencia.
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Caso de prueba fijo de EntregaCalc.")
    parser.add_argument("url", help="URL base, sin ruta; por ejemplo https://calc.juanpagargoo.dev")
    base = parser.parse_args().url.rstrip("/")

    try:
        estado, salud, _ = pedir("GET", f"{base}/health")
        print(f"GET  {base}/health -> {estado} {json.dumps(salud, ensure_ascii=False)}")
        estado, r, request_id = pedir("POST", f"{base}/calcular", CASO)
    except (urllib.error.URLError, TimeoutError) as error:
        print(f"No hubo conexión con {base}: {getattr(error, 'reason', error)}", file=sys.stderr)
        return 2

    print(f"POST {base}/calcular -> {estado}  (X-Request-Id: {request_id})")
    print(f"Caso: {json.dumps(CASO, ensure_ascii=False)}")
    if estado != 200:
        print(f"Error: {r.get('error')}")
        if "anterior a hoy" in str(r.get("error")):
            print("La fecha del caso ya pasó: actualiza CASO y ESPERADO aquí y en la ficha.")
        return 1

    version = r.get("version")
    esperada = ESPERADO.get(version)
    print(f"Versión que respondió: {version}")
    print(f"Fecha estimada: {r['fecha_estimada']} ({r.get('fecha_estimada_texto')}), "
          f"{r['dias']} días {r['tipo_de_dia']}")
    if r.get("dias_omitidos"):
        omitidos = ", ".join(f"{d['fecha']} ({d['motivo']})" for d in r["dias_omitidos"])
        print(f"Días que no cuentan: {omitidos}")
    print(f"Esperada para {version}: {esperada}")
    coincide = r["fecha_estimada"] == esperada
    print("Resultado: COINCIDE" if coincide else "Resultado: NO COINCIDE")
    return 0 if coincide else 1


if __name__ == "__main__":
    sys.exit(main())
