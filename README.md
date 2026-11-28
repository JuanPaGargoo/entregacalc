# EntregaCalc

Calcula la fecha estimada de entrega de un paquete con reglas ficticias. Es la aplicación PaaS
de la práctica «SaaS seguro y aplicación PaaS en AWS» (actividad B): código y ciclo de
publicación propios, sin base de datos, desplegada en AWS Elastic Beanstalk.

## Reglas

| Regla | v1 | v2 |
| --- | --- | --- |
| Días base | local 1, regional 3, nacional 5 | Igual |
| Peso mayor a 20 kg | +1 día | Igual |
| Tipo de día | Naturales | Hábiles: no cuenta sábados, domingos ni los festivos ficticios 25 dic y 1 ene |
| Cambio visible | — | Desglose de los días hábiles contados |

Caso de prueba fijo: zona `regional`, 10 kg, pedido el viernes 18 dic 2026.

| Versión | Resultado esperado |
| --- | --- |
| v1 | 3 días naturales → lunes 21 dic 2026 |
| v2 | 3 días hábiles → miércoles 23 dic 2026 |
| v1 restaurada | lunes 21 dic 2026 otra vez |

## Versiones y ramas

- `main` es la línea de v1.
- `v2` es la rama con el cambio de reglas. Sale de `main` y solo cambia la versión, las reglas,
  el desglose y sus pruebas.

La versión (`APP_VERSION` en `entregacalc/version.py`) viaja dentro del código, no en la
configuración del entorno. Lo que reportan el pie de página, `/health` y `/calcular` siempre
corresponde al paquete desplegado, y restaurar v1 en Beanstalk es volver a desplegar el
paquete de v1.

## Correr en local (Windows)

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python -m flask --app application run --port 5000
```

Abre http://127.0.0.1:5000. Gunicorn no corre en Windows: en local se usa el servidor de
desarrollo de Flask y en Beanstalk, Gunicorn (ver `Procfile`).

## Pruebas

```powershell
.venv\Scripts\python -m pytest
```

Las pruebas fijan «hoy» en el 27 nov 2026, así que el caso del 18 dic sigue siendo válido sin
importar la fecha real.

## API

`GET /health` → `200 {"status": "ok", "version": "v1"}`. Nada de configuración, rutas ni
versiones de librerías.

`POST /calcular` con un cuerpo JSON:

```json
{"zona": "regional", "peso_kg": 10, "fecha_pedido": "2026-12-04"}
```

Una entrada inválida responde `400` con un mensaje claro:

- `zona`: `local`, `regional` o `nacional`.
- `peso_kg`: número entre 0.1 y 70.
- `fecha_pedido`: `AAAA-MM-DD`, no anterior a hoy ni más de 365 días después. «Hoy» se calcula
  en hora de Ciudad de México (variable `ZONA_HORARIA`), no en la UTC del servidor.
- Solo esos tres campos. Un cuerpo de más de 2 KB responde `413`.

## Scripts

| Comando | Para qué |
| --- | --- |
| `python scripts/caso_prueba.py URL` | Corre el caso fijo y lo compara con la fecha esperada para la versión que respondió |
| `python scripts/disponibilidad.py URL` | 60 consultas a `/health`, una por segundo, y el porcentaje de `200` |
| `python scripts/disponibilidad.py URL --peticiones 600 --esperar-version v1 --parar-al-recuperar` | Tiempo de recuperación: arráncalo al hacer clic en «Deploy» |
| `python scripts/empaquetar.py main` | Arma `dist/entregacalc-v1.zip` con `git archive` (con `v2`, el de v2) |

## Despliegue en Elastic Beanstalk

- Plataforma Python 3.12 en Amazon Linux 2023, entorno de instancia única (sin balanceador).
- `Procfile`: Gunicorn en `127.0.0.1:8000`, el puerto al que nginx reenvía en la plataforma
  Python.
- `.ebextensions/01-entorno.config`: dominio para HTTPS (`DOMINIO_HTTPS`), `/health` como URL
  de salud, salud mejorada y transmisión de registros a CloudWatch Logs (7 días; se borran al
  terminar el entorno, así que la evidencia se guarda antes).
- `.ebextensions/02-puerto-443.config`: abre el 443 en el grupo de seguridad de la instancia.
- `.platform/hooks/postdeploy/10_https.sh`: HTTPS con Let's Encrypt en la propia instancia.
  - Reutiliza el certificado en cada redespliegue, así v1 → v2 → v1 no pide certificados nuevos.
  - Si el DNS todavía no apunta al entorno, la app queda en HTTP y el despliegue no falla.
  - HTTP redirige a HTTPS, salvo el reto de Let's Encrypt; HTTPS envía HSTS.
  - `.platform/confighooks/` lo vuelve a aplicar tras un cambio de configuración.
  - Al pedir el certificado acepta los términos de Let's Encrypt y no registra correo.
- Antes del primer despliegue, en el proveedor DNS: `calc.juanpagargoo.dev` CNAME
  `entregacalc.us-east-2.elasticbeanstalk.com`.
- El paquete sale de `scripts/empaquetar.py`. Solo lleva lo que necesita la instancia:
  `.gitattributes` excluye pruebas, scripts y este README.

Para probar el hook sin AWS ni Let's Encrypt, con Docker encendido:

```bash
bash tests/hook_https/probar.sh
```

Levanta Amazon Linux 2023 con nginx configurado como en Beanstalk y recorre cuatro casos: sin
dominio, DNS que aún no apunta al entorno, certificado emitido y redespliegue.

## Controles de seguridad

- Validación estricta en el servidor; el cliente nunca recibe trazas de error.
- Cabeceras: CSP sin scripts en línea ni de terceros, `nosniff`, `frame-ancestors 'none'`,
  `no-referrer` y `Cache-Control: no-store` en la API.
- Cada petición deja una línea JSON en stdout con `request_id`, método, ruta, estado y
  duración, nunca el cuerpo. La respuesta lleva el mismo identificador en `X-Request-Id`.
- Sin secretos: la aplicación no usa credenciales ni base de datos.
