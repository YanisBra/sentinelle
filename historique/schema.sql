-- L'historique des traitements : qui, quoi, quand, et pourquoi ça a cassé.
CREATE TABLE IF NOT EXISTS marques (
    id  TEXT PRIMARY KEY,
    nom TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS traitements (
    id        TEXT PRIMARY KEY,
    marque_id TEXT NOT NULL REFERENCES marques,
    nom       TEXT NOT NULL,
    heure     TIME NOT NULL
);
CREATE TABLE IF NOT EXISTS causes (
    id      TEXT PRIMARY KEY,
    libelle TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS executions (
    id            BIGSERIAL PRIMARY KEY,
    traitement_id TEXT NOT NULL REFERENCES traitements,
    fini_le       TIMESTAMP NOT NULL,
    reussi        BOOLEAN NOT NULL,
    destinataires INTEGER,
    -- La cause n'est connue qu'après coup : c'est la correction qu'une personne a validée.
    cause_id      TEXT REFERENCES causes,
    invente       BOOLEAN NOT NULL DEFAULT FALSE,
    CHECK (reussi = (destinataires IS NOT NULL))
);
CREATE INDEX IF NOT EXISTS executions_par_traitement ON executions (traitement_id, fini_le);
