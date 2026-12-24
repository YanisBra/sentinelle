"""Lit les événements dans Kafka au fur et à mesure et les range dans PostgreSQL.

S'il s'arrête, les messages l'attendent dans Kafka. Il reprend là où il en était.
"""
import json

from kafka import KafkaConsumer

from envoi.base import connecter, ranger
from envoi.evenements import SUJET


def main():
    base = connecter()
    lecteur = KafkaConsumer(
        SUJET,
        bootstrap_servers="kafka:9092",
        group_id="suivi",  # Kafka retient, pour ce groupe, le dernier message traité
        group_instance_id="suivi-1",  # même identité après une coupure : il reprend sa place tout de suite
        enable_auto_commit=False,
        auto_offset_reset="earliest",
        value_deserializer=lambda message: json.loads(message),
    )
    print("Le suivi écoute Kafka", flush=True)
    while True:
        lots = lecteur.poll(timeout_ms=500, max_records=5000)
        evenements = [m.value for messages in lots.values() for m in messages]
        if evenements:
            ranger(base, evenements)
            # D'abord la base, ensuite Kafka : en cas de coupure entre les deux, on relit, on ne perd rien.
            lecteur.commit()


if __name__ == "__main__":
    main()
