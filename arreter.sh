#!/bin/sh
# Arrête Airflow et PostgreSQL. Les données restent.
cd "$(dirname "$0")" && docker compose stop
