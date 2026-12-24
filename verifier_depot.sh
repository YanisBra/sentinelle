#!/bin/sh
# À lancer avant chaque push : cherche les secrets et les fichiers privés suivis par erreur.
cd "$(dirname "$0")" || exit 1
if git ls-files | grep -E '^(donnees|page/prive)/|\.local$|^\.env'; then echo "Fichier privé suivi"; exit 1; fi
if git log -p --all | grep -nE 'sk-[A-Za-z0-9_-]{20}|ghp_[A-Za-z0-9]{20}|BEGIN [A-Z ]*PRIVATE KEY|@gmail\.com'; then echo "Secret trouvé"; exit 1; fi
echo "Rien de privé"
