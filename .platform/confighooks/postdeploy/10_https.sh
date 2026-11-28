#!/bin/bash
# Un cambio de configuración del entorno también regenera nginx: se vuelve a aplicar HTTPS
# con el mismo script de los despliegues.
exec /var/app/current/.platform/hooks/postdeploy/10_https.sh
