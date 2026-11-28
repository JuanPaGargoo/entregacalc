#!/bin/bash
# HTTPS con Let's Encrypt en la instancia (entorno de instancia única, sin balanceador).
#
# Corre al final de cada despliegue, cuando Beanstalk ya regeneró la configuración de nginx:
#   1. Sin DOMINIO_HTTPS, el entorno se queda solo con HTTP.
#   2. Si esta instancia ya tiene un certificado para el dominio, lo reutiliza: v1 -> v2 -> v1
#      no pide certificados nuevos ni gasta el límite de emisiones de Let's Encrypt.
#   3. Si no lo tiene, lo pide con el reto HTTP-01, que necesita el puerto 80 abierto y el
#      registro DNS del dominio apuntando ya a este entorno.
#   4. Escribe el servidor HTTPS de nginx y la redirección de HTTP a HTTPS, comprueba la
#      configuración con nginx -t y recarga nginx.
# Si algo falla, la aplicación sigue respondiendo por HTTP y el despliegue no se marca como
# fallido. Lo que pasó queda en /var/log/eb-hooks.log.
set -uo pipefail

CERTBOT_VERSION="5.10.0"
CERTBOT=/opt/certbot/bin/certbot
WEBROOT=/var/www/letsencrypt
NGINX=/etc/nginx
GENERADOS=(
  "$NGINX/conf.d/https.conf"
  "$NGINX/conf.d/00_redirigir_https.conf"
  "$NGINX/conf.d/elasticbeanstalk/90_redirigir_https.conf"
)

aviso() { echo "[https] $*"; }

quitar_https() {
  rm -f "${GENERADOS[@]}"
  nginx -t -q && systemctl reload nginx
}

solo_http() {
  aviso "$1 El entorno queda solo con HTTP."
  quitar_https
  exit 0
}

instalar_certbot() {
  local python=""
  for candidato in python3.12 python3.13 python3.11 python3.10; do
    if command -v "$candidato" >/dev/null; then python="$(command -v "$candidato")"; break; fi
  done
  [ -n "$python" ] || return 1
  rm -rf /opt/certbot
  "$python" -m venv /opt/certbot &&
    /opt/certbot/bin/pip install --quiet --disable-pip-version-check "certbot==$CERTBOT_VERSION"
}

DOMINIO="$(/opt/elasticbeanstalk/bin/get-config environment -k DOMINIO_HTTPS 2>/dev/null || true)"
[ -n "$DOMINIO" ] || solo_http "DOMINIO_HTTPS no está definido."
# El dominio termina dentro de la configuración de nginx: solo se acepta un nombre DNS limpio.
[[ "$DOMINIO" =~ ^[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+$ ]] ||
  solo_http "DOMINIO_HTTPS no es un nombre de dominio válido."
CERTIFICADO="/etc/letsencrypt/live/$DOMINIO"

if ! "$CERTBOT" --version 2>&1 | grep -qx "certbot $CERTBOT_VERSION"; then
  aviso "Instalando certbot $CERTBOT_VERSION en /opt/certbot."
  instalar_certbot || solo_http "No se pudo instalar certbot (necesita Python 3.10 o posterior)."
fi

mkdir -p "$WEBROOT"
if [ -s "$CERTIFICADO/fullchain.pem" ] && [ -s "$CERTIFICADO/privkey.pem" ]; then
  aviso "Reutilizo el certificado de $DOMINIO que ya está en la instancia."
else
  aviso "Pido a Let's Encrypt un certificado para $DOMINIO."
  "$CERTBOT" certonly --webroot -w "$WEBROOT" -d "$DOMINIO" \
    --non-interactive --agree-tos --register-unsafely-without-email ||
    solo_http "Let's Encrypt no emitió el certificado. ¿El DNS de $DOMINIO ya apunta a este entorno?"
fi

# Servidor HTTPS: mismas ubicaciones que el del puerto 80 (proxy a Gunicorn en 127.0.0.1:8000).
sed "s/__DOMINIO__/$DOMINIO/g" > "$NGINX/conf.d/https.conf" <<'NGINX'
# Generado por .platform/hooks/postdeploy/10_https.sh
server {
    listen 443 ssl;
    server_name __DOMINIO__;

    ssl_certificate     /etc/letsencrypt/live/__DOMINIO__/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/__DOMINIO__/privkey.pem;
    ssl_protocols       TLSv1.2 TLSv1.3;
    ssl_session_cache   shared:SSL:1m;
    ssl_session_timeout 1h;

    add_header Strict-Transport-Security "max-age=31536000" always;

    include conf.d/elasticbeanstalk/*.conf;
}
NGINX

# Redirección de HTTP a HTTPS, salvo el reto de Let's Encrypt. La condición depende del
# esquema, así que el mismo archivo incluido en el servidor HTTPS no redirige.
cat > "$NGINX/conf.d/00_redirigir_https.conf" <<'NGINX'
# Generado por .platform/hooks/postdeploy/10_https.sh
map "$scheme$request_uri" $redirigir_https {
    default                                 0;
    "~^http/\.well-known/acme-challenge/"   0;
    "~^http/"                               1;
}
NGINX
sed "s/__DOMINIO__/$DOMINIO/g" > "$NGINX/conf.d/elasticbeanstalk/90_redirigir_https.conf" <<'NGINX'
# Generado por .platform/hooks/postdeploy/10_https.sh
if ($redirigir_https) {
    return 301 https://__DOMINIO__$request_uri;
}
NGINX

if nginx -t -q; then
  systemctl reload nginx
  aviso "HTTPS activo en https://$DOMINIO; HTTP redirige a HTTPS."
else
  solo_http "La configuración HTTPS de nginx no pasó nginx -t."
fi
