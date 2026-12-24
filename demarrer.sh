#!/bin/sh
# Démarre la version complète. Pour arrêter : Ctrl+C, puis ./arreter.sh
cd "$(dirname "$0")" || exit 1
mkdir -p donnees
if ! docker info >/dev/null 2>&1; then
  echo "Ouverture de Docker"
  open -g -a Docker
  until docker info >/dev/null 2>&1; do sleep 1; done
fi
echo "Démarrage d'Airflow, environ 30 secondes"
docker compose up -d --wait && exec python3 -u serveur.py
