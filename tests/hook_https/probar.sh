#!/bin/bash
# Prueba el hook de HTTPS (.platform/hooks/postdeploy/10_https.sh) en un contenedor de
# Amazon Linux 2023 con nginx configurado como en Beanstalk. No toca AWS ni Let's Encrypt:
# get-config, certbot y systemctl se sustituyen por versiones de prueba y el certificado es
# autofirmado.
#
# Uso, con Docker encendido:   bash tests/hook_https/probar.sh
set -euo pipefail
export MSYS_NO_PATHCONV=1  # Git Bash en Windows: no convertir rutas del contenedor

AQUI="$(cd "$(dirname "$0")" && pwd)"
RAIZ="$(cd "$AQUI/../.." && pwd)"
DOMINIO=calc.juanpagargoo.dev
NOMBRE=entregacalc-prueba-hook
HTTP=http://127.0.0.1:18080
TMP="$(mktemp -d)"
trap 'docker rm -f "$NOMBRE" >/dev/null 2>&1 || true; rm -rf "$TMP"' EXIT

ruta() { if command -v cygpath >/dev/null; then cygpath -m "$1"; else echo "$1"; fi; }
en() { docker exec "$NOMBRE" bash -c "$1"; }
hook() { en "/var/app/current/.platform/hooks/postdeploy/10_https.sh"; }
https() { curl -sk --resolve "$DOMINIO:18443:127.0.0.1" "$@"; }

aprobadas=0
fallidas=0
comprobar() {
  local descripcion="$1"; shift
  if "$@" >/dev/null 2>&1; then
    echo "  OK     $descripcion"; aprobadas=$((aprobadas + 1))
  else
    echo "  FALLA  $descripcion"; fallidas=$((fallidas + 1))
  fi
}
contiene() { grep -q -- "$2" <<<"$1"; }
estado() { curl -s -o /dev/null -w '%{http_code}' "$1"; }
llamadas_certonly() { en "grep -c '^certonly' /prueba/llamadas_certbot || true"; }

echo "Preparando el contenedor (Amazon Linux 2023 + nginx)..."
openssl req -x509 -newkey rsa:2048 -nodes -days 2 -subj "/CN=$DOMINIO" \
  -addext "subjectAltName=DNS:$DOMINIO" \
  -keyout "$(ruta "$TMP")/privkey.pem" -out "$(ruta "$TMP")/fullchain.pem" 2>/dev/null
docker rm -f "$NOMBRE" >/dev/null 2>&1 || true
docker run -d --name "$NOMBRE" -p 127.0.0.1:18080:80 -p 127.0.0.1:18443:443 \
  amazonlinux:2023 sleep infinity >/dev/null
en "dnf install -y -q nginx >/dev/null && mkdir -p /etc/nginx/conf.d/elasticbeanstalk \
    /opt/elasticbeanstalk/bin /opt/certbot/bin /var/app/current /prueba"
docker cp "$(ruta "$AQUI/nginx.conf")" "$NOMBRE:/etc/nginx/nginx.conf"
docker cp "$(ruta "$AQUI/00_application.conf")" "$NOMBRE:/etc/nginx/conf.d/elasticbeanstalk/00_application.conf"
docker cp "$(ruta "$AQUI/backend.conf")" "$NOMBRE:/etc/nginx/conf.d/backend_prueba.conf"
docker cp "$(ruta "$RAIZ/.platform/nginx/conf.d/elasticbeanstalk/10_acme.conf")" \
  "$NOMBRE:/etc/nginx/conf.d/elasticbeanstalk/10_acme.conf"
docker cp "$(ruta "$RAIZ/.platform")" "$NOMBRE:/var/app/current/.platform"
docker cp "$(ruta "$TMP/fullchain.pem")" "$NOMBRE:/prueba/fullchain.pem"
docker cp "$(ruta "$TMP/privkey.pem")" "$NOMBRE:/prueba/privkey.pem"

# Beanstalk da permiso de ejecución a los hooks de la plataforma; aquí se hace a mano.
en "chmod +x /var/app/current/.platform/hooks/postdeploy/*.sh /var/app/current/.platform/confighooks/postdeploy/*.sh"
en "cat > /opt/elasticbeanstalk/bin/get-config <<'EOF'
#!/bin/bash
# get-config de prueba: DOMINIO_HTTPS sale de /prueba/dominio.
cat /prueba/dominio 2>/dev/null
EOF
cat > /opt/certbot/bin/certbot <<'EOF'
#!/bin/bash
# certbot de prueba: no contacta a Let's Encrypt.
echo \"\$*\" >> /prueba/llamadas_certbot
if [ \"\$1\" = --version ]; then echo 'certbot 5.10.0'; exit 0; fi
if [ \"\$1\" = certonly ]; then
  [ -f /prueba/certbot_falla ] && { echo 'reto HTTP-01 rechazado' >&2; exit 1; }
  while [ \$# -gt 0 ]; do [ \"\$1\" = -d ] && dominio=\"\$2\"; shift; done
  mkdir -p /etc/letsencrypt/live/\$dominio
  cp /prueba/fullchain.pem /prueba/privkey.pem /etc/letsencrypt/live/\$dominio/
  exit 0
fi
exit 2
EOF
cat > /usr/local/bin/systemctl <<'EOF'
#!/bin/bash
# systemctl de prueba: el contenedor no tiene systemd.
[ \"\$1 \$2\" = 'reload nginx' ] && exec nginx -s reload
exit 0
EOF
chmod +x /opt/elasticbeanstalk/bin/get-config /opt/certbot/bin/certbot /usr/local/bin/systemctl
touch /prueba/llamadas_certbot
nginx"

echo
echo "1. Sin DOMINIO_HTTPS"
en ": > /prueba/dominio"
salida="$(hook || true)"
comprobar "el hook avisa que no hay dominio" contiene "$salida" "no está definido"
comprobar "la app responde por HTTP" test "$(estado "$HTTP/health")" = 200

echo "2. Con dominio, pero el DNS todavía no apunta al entorno"
en "echo $DOMINIO > /prueba/dominio && touch /prueba/certbot_falla"
salida="$(hook || true)"
comprobar "el hook explica que Let's Encrypt no emitió" contiene "$salida" "no emitió el certificado"
comprobar "la app sigue respondiendo por HTTP, sin redirigir" test "$(estado "$HTTP/health")" = 200
comprobar "no hay HTTPS todavía" test "$(https -o /dev/null -w '%{http_code}' "https://$DOMINIO:18443/health")" = 000

echo "3. Let's Encrypt emite el certificado"
en "rm /prueba/certbot_falla"
pedidos_antes="$(llamadas_certonly)"
salida="$(hook || true)"
comprobar "el hook confirma HTTPS activo" contiene "$salida" "HTTPS activo"
comprobar "HTTPS llega a la app" test "$(https "https://$DOMINIO:18443/health")" = "app ok"
comprobar "HTTPS envía HSTS" contiene "$(https -D - -o /dev/null "https://$DOMINIO:18443/health")" "Strict-Transport-Security"
comprobar "HTTP redirige con 301" test "$(estado "$HTTP/health")" = 301
comprobar "la redirección va al dominio con HTTPS" contiene \
  "$(curl -s -o /dev/null -w '%{redirect_url}' "$HTTP/health")" "https://$DOMINIO/health"
en "mkdir -p /var/www/letsencrypt/.well-known/acme-challenge && echo reto > /var/www/letsencrypt/.well-known/acme-challenge/prueba"
comprobar "el reto de Let's Encrypt se sirve por HTTP, sin redirigir" \
  test "$(curl -s "$HTTP/.well-known/acme-challenge/prueba")" = reto
comprobar "se pidió un solo certificado" test "$(llamadas_certonly)" = "$((pedidos_antes + 1))"

echo "4. Redespliegue (v1 -> v2 -> v1): Beanstalk regenera nginx y el hook vuelve a correr"
en "rm -f /etc/nginx/conf.d/https.conf /etc/nginx/conf.d/00_redirigir_https.conf \
    /etc/nginx/conf.d/elasticbeanstalk/90_redirigir_https.conf && nginx -s reload"
salida="$(hook || true)"
comprobar "reutiliza el certificado existente" contiene "$salida" "Reutilizo el certificado"
comprobar "no pidió otro certificado" test "$(llamadas_certonly)" = "$((pedidos_antes + 1))"
comprobar "HTTPS sigue activo" test "$(https "https://$DOMINIO:18443/health")" = "app ok"
salida="$(en /var/app/current/.platform/confighooks/postdeploy/10_https.sh || true)"
comprobar "el hook de cambios de configuración también lo reaplica" contiene "$salida" "HTTPS activo"

echo
echo "Resultado: $aprobadas comprobaciones correctas, $fallidas fallidas."
[ "$fallidas" -eq 0 ]
