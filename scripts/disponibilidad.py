"""Mide la disponibilidad de EntregaCalc consultando /health a intervalos regulares.

Disponibilidad (paso 5 de la ficha): 60 consultas, una por segundo, y el porcentaje de 200.
    python scripts/disponibilidad.py https://calc.juanpagargoo.dev

Tiempo de recuperación (paso 4): arráncalo en el momento en que haces clic en «Deploy» de v1.
Reporta los segundos que pasaron hasta el primer 200 que responde con esa versión.
    python scripts/disponibilidad.py https://calc.juanpagargoo.dev --peticiones 600 --esperar-version v1 --parar-al-recuperar

Con --csv guarda cada consulta para la evidencia. Solo usa la biblioteca estándar.
"""

import argparse
import csv
import json
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime


def consultar(url: str, tiempo_limite: float) -> tuple[int, str, int]:
    """Devuelve (estado HTTP o 0 si no hubo respuesta, versión reportada, milisegundos)."""
    inicio = time.monotonic()
    version = ""
    try:
        with urllib.request.urlopen(url, timeout=tiempo_limite) as respuesta:
            estado = respuesta.status
            try:
                version = json.loads(respuesta.read()).get("version", "")
            except (ValueError, AttributeError):
                pass
    except urllib.error.HTTPError as error:
        estado = error.code
    except (urllib.error.URLError, TimeoutError, OSError):
        estado = 0
    return estado, version, round((time.monotonic() - inicio) * 1000)


def main() -> int:
    # UTF-8 también al redirigir a un archivo, para guardar la salida como evidencia.
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Disponibilidad y tiempo de recuperación de /health.")
    parser.add_argument("url", help="URL base, sin ruta")
    parser.add_argument("--peticiones", type=int, default=60, help="cuántas consultas (60 por omisión)")
    parser.add_argument("--intervalo", type=float, default=1.0, help="segundos entre consultas")
    parser.add_argument("--tiempo-limite", type=float, default=3.0, help="segundos de espera por consulta")
    parser.add_argument("--esperar-version", help="mide cuándo aparece el primer 200 con esta versión")
    parser.add_argument("--parar-al-recuperar", action="store_true", help="termina al ver esa versión")
    parser.add_argument("--csv", help="guarda cada consulta en este archivo")
    args = parser.parse_args()

    url = args.url.rstrip("/") + "/health"
    filas = []
    recuperado_en = None
    inicio = time.monotonic()
    print(f"Consultando {url} ({args.peticiones} veces, cada {args.intervalo:g} s). Ctrl+C para cortar.")
    try:
        for n in range(1, args.peticiones + 1):
            espera = inicio + (n - 1) * args.intervalo - time.monotonic()
            if espera > 0:
                time.sleep(espera)
            estado, version, ms = consultar(url, args.tiempo_limite)
            segundo = time.monotonic() - inicio
            hora = datetime.now().strftime("%H:%M:%S")
            filas.append({"n": n, "hora": hora, "segundo": round(segundo, 1),
                          "estado": estado, "version": version, "ms": ms})
            texto_estado = str(estado) if estado else "sin respuesta"
            print(f"{n:>4}  {hora}  t={segundo:6.1f} s  {texto_estado:>13}  {version or '-':>3}  {ms:>5} ms",
                  flush=True)
            if (args.esperar_version and recuperado_en is None
                    and estado == 200 and version == args.esperar_version):
                recuperado_en = segundo
                print(f"      primer 200 con version {args.esperar_version}", flush=True)
                if args.parar_al_recuperar:
                    break
    except KeyboardInterrupt:
        print("\nCortado a mano; el resumen cubre lo medido.")

    if not filas:
        return 1
    correctas = sum(1 for fila in filas if fila["estado"] == 200)
    print()
    print(f"Consultas: {len(filas)} · respuestas 200: {correctas} · "
          f"disponibilidad: {100 * correctas / len(filas):.1f} %")
    if args.esperar_version:
        if recuperado_en is None:
            print(f"Recuperación: ningún 200 con version {args.esperar_version} en la ventana medida.")
        else:
            print(f"Recuperación: {args.esperar_version} respondió 200 a los {recuperado_en:.1f} s del inicio.")
    if args.csv:
        with open(args.csv, "w", newline="", encoding="utf-8") as archivo:
            escritor = csv.DictWriter(archivo, fieldnames=list(filas[0]))
            escritor.writeheader()
            escritor.writerows(filas)
        print(f"Detalle guardado en {args.csv}")
    return 1 if args.esperar_version and recuperado_en is None else 0


if __name__ == "__main__":
    sys.exit(main())
