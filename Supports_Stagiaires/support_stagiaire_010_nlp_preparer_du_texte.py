"""Support stagiaire 010 : NLP, préparer du texte sans changer son sens

Objectif  : transformer des phrases en données, sans les pièges classiques.
Prérequis : support 003.
Lancer    : python support_stagiaire_010_nlp_preparer_du_texte.py   (aucune installation)

POURQUOI
--------
Trois bugs réels trouvés dans l'organisation :
  1. « formations en cuisine » menait au secteur Digital, car « cuisine » contient « ui » ;
  2. « not good » était traité comme « good », car « not » était supprimé ;
  3. le texte était nettoyé d'une façon à l'entraînement et d'une autre en production.

ARCHITECTURE : la chaîne NLP
----------------------------

    texte --> [ normaliser ] --> [ découper en mots ] --> [ vectoriser ] --> [ modèle ] --> étiquette
              minuscules,         « tokens »               mots -> nombres
              accents, espaces
              \\___________________________  __________________________/
                                          \\/
                 UNE SEULE fonction preparer(), importée par l'entraînement
                 ET par la production. Jamais deux copies.
"""

from __future__ import annotations

import re
import unicodedata

MOTS_VIDES = {"le", "la", "les", "l", "un", "une", "est", "ce", "n", "de", "du", "et", "en"}
NEGATIONS = {"pas", "jamais", "rien", "aucun", "not", "no"}  # à ne JAMAIS mettre dans les mots vides


def normaliser(texte: str) -> str:
    """Minuscules, sans accents latins, espaces simples. L'arabe et la darija restent intacts."""
    decompose = unicodedata.normalize("NFD", texte.lower())
    sans_accents = re.sub(r"(?<=[a-z])[\u0300-\u036f]+", "", decompose)
    return " ".join(unicodedata.normalize("NFC", sans_accents).split())


def preparer(texte: str) -> list[str]:
    """Normalise, découpe, enlève les mots vides, et marque les 2 mots qui suivent une négation."""
    tokens, reste_negation = [], 0
    for mot in re.findall(r"\w+", normaliser(texte)):
        if mot in NEGATIONS:
            reste_negation = 2
        elif mot not in MOTS_VIDES:
            tokens.append(f"NON_{mot}" if reste_negation else mot)
            reste_negation = max(0, reste_negation - 1)
    return tokens


# ── PIÈGE 1 : chercher un mot DANS un autre ─────────────────────────────────
def contient_naif(texte: str, mot: str) -> bool:
    return mot in texte.lower()  # « ui » est dans « cuisine »


def contient_mot(texte: str, mot: str) -> bool:
    return re.search(rf"\b{re.escape(normaliser(mot))}\b", normaliser(texte)) is not None  # \b = bord d'un mot


# ── Un mini modèle : compter les mots de chaque classe ──────────────────────
EXEMPLES = [
    ("Le produit est bon", "positif"), ("Très bon service", "positif"), ("Livraison rapide", "positif"),
    ("Ce n'est pas bon", "négatif"), ("Service nul", "négatif"), ("Jamais rapide", "négatif"),
]


def entrainer(exemples: list[tuple[str, str]]) -> dict[str, dict[str, int]]:
    comptes: dict[str, dict[str, int]] = {}
    for texte, classe in exemples:
        for token in preparer(texte):
            comptes.setdefault(token, {}).setdefault(classe, 0)
            comptes[token][classe] += 1
    return comptes


def predire(modele: dict[str, dict[str, int]], texte: str) -> str:
    scores: dict[str, int] = {}
    for token in preparer(texte):  # la MÊME fonction qu'à l'entraînement
        for classe, nombre in modele.get(token, {}).items():
            scores[classe] = scores.get(classe, 0) + nombre
    return max(scores, key=scores.__getitem__) if scores else "inconnu"  # il a le droit de ne pas savoir


# ── EXERCICE ────────────────────────────────────────────────────────────────
SECTEURS = {"digital": ["web", "ui", "python"], "tourisme": ["cuisine", "hôtel"], "industrie": ["mécanique"]}


def trouver_secteur(question: str) -> str | None:
    """À TOI : renvoie le secteur dont un mot-clé est dans la question, sinon None.

    Indice : une des deux fonctions contient_... ci-dessus est la bonne.
    """
    raise NotImplementedError


def verifier_exercice() -> None:
    try:
        for question, attendu in [("formation en cuisine", "tourisme"), ("Formation UI", "digital"),
                                  ("un hotel à Rabat", "tourisme"), ("la météo", None)]:
            assert trouver_secteur(question) == attendu, f"« {question} » doit donner {attendu}"
        print("Exercice : réussi !")
    except NotImplementedError:
        print("Exercice : à faire. Complète trouver_secteur().")
    except AssertionError as erreur:
        print(f"Exercice : pas encore. {erreur}")


def main() -> None:
    phrase = "formations en cuisine"
    print(f"« ui » dans « {phrase} » ?  naïf : {contient_naif(phrase, 'ui')}, mot entier : {contient_mot(phrase, 'ui')}")
    assert contient_naif(phrase, "ui") and not contient_mot(phrase, "ui")

    print("\nTokens :")
    for texte in ("Ce produit est bon", "Ce produit n'est pas bon"):
        print(f"  {texte:<28} {preparer(texte)}")

    modele = entrainer(EXEMPLES)
    print("\nPrédictions :")
    for texte, attendu in [("bon produit", "positif"), ("vraiment pas bon", "négatif"), ("bonjour", "inconnu")]:
        print(f"  {texte:<28} {predire(modele, texte)}")
        assert predire(modele, texte) == attendu
    print()
    verifier_exercice()


if __name__ == "__main__":
    main()

# À RETENIR
#   1. Avant de supprimer un mot, demande-toi s'il change le sens de la phrase.
#   2. Une seule fonction de préparation, partagée par l'entraînement et la production.
#   3. Les modèles comme BERT gèrent eux-mêmes les tokens : ne supprime pas les mots avant eux.
# EN ENTRETIEN : « Ton modèle est bon dans le notebook et mauvais dans l'API. Où cherches-tu ? »
