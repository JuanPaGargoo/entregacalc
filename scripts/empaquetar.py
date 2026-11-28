"""Arma el paquete de código para Elastic Beanstalk desde una rama o etiqueta de git.

Uso:
    python scripts/empaquetar.py main    -> dist/entregacalc-v1.zip
    python scripts/empaquetar.py v2      -> dist/entregacalc-v2.zip

Usa `git archive`, así que solo entra lo confirmado en esa referencia (nunca .env, .venv ni
cambios sin commit) y .gitattributes deja fuera pruebas y scripts. El nombre del zip sale de
APP_VERSION dentro de esa referencia, y el paquete se descarta si le falta lo que Beanstalk
necesita o si trae algo que no debe viajar.
"""

import argparse
import hashlib
import re
import subprocess
import sys
import zipfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
OBLIGATORIOS = ("application.py", "Procfile", "requirements.txt",
                "entregacalc/__init__.py", "entregacalc/version.py",
                ".ebextensions/01-entorno.config", ".ebextensions/02-puerto-443.config",
                ".platform/hooks/postdeploy/10_https.sh")
PROHIBIDOS = ("tests/", "scripts/", ".venv/", ".env", "dist/")
EJECUTABLES = (".platform/hooks/", ".platform/confighooks/")
VERSION = re.compile(r'^APP_VERSION = "(v\d+)"$', re.MULTILINE)


def git(*argumentos: str) -> str:
    return subprocess.run(["git", *argumentos], cwd=RAIZ, check=True, capture_output=True,
                          text=True, encoding="utf-8").stdout


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Paquete de EntregaCalc para Elastic Beanstalk.")
    parser.add_argument("referencia", help="rama o etiqueta de git, por ejemplo main o v2")
    parser.add_argument("--forzar", action="store_true", help="reemplaza el zip si ya existe")
    args = parser.parse_args()

    try:
        commit = git("rev-parse", "--verify", "--quiet", f"{args.referencia}^{{commit}}").strip()
    except subprocess.CalledProcessError:
        print(f"No existe la referencia {args.referencia}.", file=sys.stderr)
        return 1
    coincidencia = VERSION.search(git("show", f"{commit}:entregacalc/version.py"))
    if not coincidencia:
        print("No encontré APP_VERSION en entregacalc/version.py.", file=sys.stderr)
        return 1
    version = coincidencia.group(1)

    destino = RAIZ / "dist" / f"entregacalc-{version}.zip"
    if destino.exists() and not args.forzar:
        print(f"{destino.relative_to(RAIZ)} ya existe; usa --forzar para rehacerlo.", file=sys.stderr)
        return 1
    destino.parent.mkdir(exist_ok=True)
    git("archive", "--format=zip", f"--output={destino}", commit)

    with zipfile.ZipFile(destino) as paquete:
        nombres = sorted(n for n in paquete.namelist() if not n.endswith("/"))
        problemas = [f"falta {o}" for o in OBLIGATORIOS if o not in nombres]
        problemas += [f"no debe viajar {n}" for n in nombres if n.startswith(PROHIBIDOS)]
        for nombre in nombres:
            if nombre == "Procfile" or nombre.endswith(".sh"):
                if b"\r" in paquete.read(nombre):
                    problemas.append(f"{nombre} tiene fines de línea CRLF")
            if nombre.startswith(EJECUTABLES) and not (paquete.getinfo(nombre).external_attr >> 16) & 0o111:
                problemas.append(f"{nombre} no tiene permiso de ejecución")
    if problemas:
        destino.unlink()
        print("Paquete descartado: " + "; ".join(problemas), file=sys.stderr)
        return 1

    sha256 = hashlib.sha256(destino.read_bytes()).hexdigest()
    print(f"Paquete:    {destino.relative_to(RAIZ)}")
    print(f"Versión:    {version}  (referencia {args.referencia}, commit {commit[:7]})")
    print(f"Contenido:  {len(nombres)} archivos, {destino.stat().st_size / 1024:.1f} KB")
    print(f"SHA-256:    {sha256}")
    for nombre in nombres:
        print(f"  {nombre}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
