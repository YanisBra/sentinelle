@echo off
rem Arrete Airflow, Kafka et PostgreSQL. Les donnees restent.
cd /d "%~dp0"
docker compose stop
