#!/bin/sh
# Démarre la version complète. Pour arrêter : Ctrl+C, puis ./arreter.sh
cd "$(dirname "$0")" || exit 1
mkdir -p donnees
if ! docker info >/dev/null 2>&1; then
  echo "Ouverture de Docker"
  open -g -a Docker
  until docker info >/dev/null 2>&1; do sleep 1; done
fi
# Au réveil, Docker répond avant de voir ses images : sans cette attente, il les retélécharge.
essais=0
until docker image inspect postgres:16-alpine >/dev/null 2>&1 || [ $essais -ge 15 ]; do
  sleep 1
  essais=$((essais + 1))
done
[ $essais -lt 15 ] || echo "Premier lancement : téléchargement des outils, plusieurs minutes"
echo "Démarrage d'Airflow, environ 30 secondes"
docker compose up -d --wait && exec python3 -u serveur.py
