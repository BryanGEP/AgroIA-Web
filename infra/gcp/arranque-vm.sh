#!/bin/bash
# Script de arranque de la VM de AgroIA Web: corre como root en cada encendido.
set -euo pipefail
exec > >(tee -a /var/log/agroia-arranque.log) 2>&1
echo "== arranque $(date -Is)"
P=agroia-web-tecnm; R=us-central1; IMG=$R-docker.pkg.dev/$P/agroia
DIR=/opt/agroia; REPO=$DIR/repo
COMMIT=$(curl -s -H 'Metadata-Flavor: Google' http://metadata.google.internal/computeMetadata/v1/instance/attributes/commit || echo develop)
if ! command -v docker >/dev/null; then curl -fsSL https://get.docker.com | sh; fi
# Logs de los contenedores en Cloud Logging (además de docker logs local).
if [ ! -f /etc/docker/daemon.json ]; then
  echo '{"log-driver":"gcplogs","log-opts":{"gcp-meta-name":"agroia-vm"}}' > /etc/docker/daemon.json
  systemctl restart docker
fi
mkdir -p $DIR
if [ ! -d $REPO/.git ]; then git clone -q https://github.com/BryanGEP/AgroIA-Web.git $REPO; fi
git -C $REPO fetch -q origin && git -C $REPO checkout -q "$COMMIT"
cp $REPO/infra/gcp/vm.override.yml $REPO/vm.override.yml
s(){ gcloud secrets versions access latest --secret="$1" --project=$P; }
umask 077
mkdir -p $REPO/infra/llaves
s jwt-privada > $REPO/infra/llaves/privada.pem; s jwt-publica > $REPO/infra/llaves/publica.pem
# La privada solo la lee el usuario agroia de las imágenes (uid y gid 1000, ver los Dockerfile):
# compose la monta como secreto con el dueño y los permisos del archivo. La pública, 644.
chown 1000:1000 $REPO/infra/llaves/privada.pem && chmod 600 $REPO/infra/llaves/privada.pem
chmod 644 $REPO/infra/llaves/publica.pem
RP=$(s redis-password); MP=$(s mongo-password); SMTP_USUARIO=$(s smtp-usuario)
cat > $REPO/.env <<ENV
DJANGO_SECRET_KEY=$(s django-secret-key)
DJANGO_DEBUG=False
DJANGO_ALLOWED_HOSTS=localhost
ALMACENAMIENTO=gcs
GCS_BUCKET=agroia-web-tecnm-archivos
POSTGRES_SUPERUSER_PASSWORD=$(s postgres-superuser-password)
USUARIOS_DB_PASSWORD=$(s usuarios-db-password)
TIENDA_DB_PASSWORD=$(s tienda-db-password)
WEB_DB_PASSWORD=$(s web-db-password)
AGENTE_DB_PASSWORD=$(s agente-db-password)
REDIS_PASSWORD=$RP
REDIS_URL=redis://:$RP@redis:6379/0
EVENTOS_REDIS_URL=redis://:$RP@redis:6379/1
MONGO_PASSWORD=$MP
MONGO_URL=mongodb://agroia:$MP@mongo:27017/contenido?authSource=admin
GROQ_API_KEY=$(s groq-api-key)
EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
EMAIL_HOST=smtp.gmail.com
EMAIL_PORT=587
EMAIL_USE_TLS=True
EMAIL_HOST_USER=$SMTP_USUARIO
EMAIL_HOST_PASSWORD=$(s smtp-password)
DEFAULT_FROM_EMAIL=AgroIA <$SMTP_USUARIO>
FRONTEND_URL=https://web-479655467518.us-central1.run.app
ENV
umask 022
gcloud auth configure-docker $R-docker.pkg.dev --quiet
cd $REPO
SERV="postgres agente-db mongo redis agente svc-usuarios-eventos svc-tienda-eventos svc-contenido-eventos svc-ia-worker"
docker compose -f docker-compose.yml -f vm.override.yml pull $SERV
docker compose -f docker-compose.yml -f vm.override.yml up -d --no-build $SERV
# Base de conocimiento del agente: solo la primera vez (es idempotente, pero tarda).
if [ ! -f $DIR/.ingesta-ok ]; then
  docker compose -f docker-compose.yml -f vm.override.yml run --rm --no-deps agente python -m ingesta.cargar && touch $DIR/.ingesta-ok
fi
sleep 60
docker ps -a --format '{{.Names}}\t{{.Status}}'
echo "== listo $(date -Is)"
