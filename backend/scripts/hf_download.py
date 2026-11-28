"""
Récupère des livres du Projet Gutenberg depuis la copie publiée sur Hugging Face
(dataset manu/project_gutenberg), quand le site gutenberg.org est indisponible.

Produit exactement ce que produisaient catalog.py + download.py :
  - database/books/<gutenberg_id>.txt   : texte brut, en-tête et licence Gutenberg compris
  - database/books/catalogue.json           : gutenberg_id, title, author, langue, url
La suite de la chaîne (nettoyage, table books, index...) ne change pas.

Usage, depuis backend/ :
    pip install datasets
    python -m scripts.hf_download --objectif 2000 --sortie ../data/books
"""

import argparse
import json
import re
from pathlib import Path

from datasets import load_dataset

DEBUT = re.compile(r"\*\*\* ?START OF (THE|THIS) PROJECT GUTENBERG", re.IGNORECASE)
FIN = re.compile(r"\*\*\* ?END OF (THE|THIS) PROJECT GUTENBERG", re.IGNORECASE)


def champ_entete(texte, nom):
    """Valeur d'une ligne d'en-tête Gutenberg, par exemple 'Title: Moby Dick'."""
    m = re.search(rf"^{nom}:\s*(.+)$", texte[:5000], re.MULTILINE)
    return m.group(1).strip() if m else None


def nombre_de_mots(texte):
    """Mots entre les marqueurs START et END : même règle que le filtre des 10 000 mots."""
    d, f = DEBUT.search(texte), FIN.search(texte)
    if not (d and f):
        return 0  # format ancien sans marqueurs : écarté, le nettoyage ne saurait pas le traiter
    return len(texte[d.end():f.start()].split())


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--objectif", type=int, default=2000, help="nombre de livres à garder")
    p.add_argument("--sortie", default="../database/books", help="dossier database/books")
    args = p.parse_args()

    sortie = Path(args.sortie)
    (sortie).mkdir(parents=True, exist_ok=True)

    # streaming=True : les fichiers sont lus au fur et à mesure, on s'arrête dès que
    # l'objectif est atteint, sans télécharger les 25 Go du dataset anglais.
    ds = load_dataset("manu/project_gutenberg", split="en", streaming=True)

    # Catalogue existant : on le garde et on le complète, sans doublon.
    # --objectif est le nombre TOTAL de livres visé, livres déjà présents compris.
    fichier_catalogue = sortie / "catalogue.json"
    catalogue = []
    if fichier_catalogue.exists():
        catalogue = json.loads(fichier_catalogue.read_text(encoding="utf-8"))
        fichier_catalogue.with_suffix(".json.bak").write_text(
            fichier_catalogue.read_text(encoding="utf-8"), encoding="utf-8")  # copie de secours
        print(f"Catalogue existant : {len(catalogue)} livres conservés (copie dans catalogue.json.bak)")
    vus = {int(livre["gutenberg_id"]) for livre in catalogue}
    lus = 0
    for ligne in ds:
        lus += 1
        # Les identifiants ont la forme "41496-8" (numéro Gutenberg + variante du fichier).
        gid = int(ligne["id"].split("-")[0])
        if gid in vus:
            continue  # le dataset contient des doublons
        vus.add(gid)

        texte = ligne["text"]
        if nombre_de_mots(texte) < 10_000:
            continue

        titre = champ_entete(texte, "Title")
        if not titre:
            continue  # sans titre, le livre serait inutilisable dans l'interface
        (sortie / f"{gid}.txt").write_text(texte, encoding="utf-8")
        catalogue.append({
            "gutenberg_id": gid,
            "title": titre,
            "author": champ_entete(texte, "Author"),
            "langue": "en",
            "url": f"https://huggingface.co/datasets/manu/project_gutenberg (id {ligne['id']})",
        })
        if len(catalogue) % 100 == 0:
            print(f"{len(catalogue)} livres gardés sur {lus} lus")
        if len(catalogue) >= args.objectif:
            break

    (sortie / "catalogue.json").write_text(
        json.dumps(catalogue, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Terminé : {len(catalogue)} livres gardés sur {lus} lus, dans {sortie}")


if __name__ == "__main__":
    main()
