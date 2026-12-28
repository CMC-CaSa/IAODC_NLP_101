"""Support stagiaire 020 : application en industrie, trier les réclamations clients (NLP)

Objectif  : assembler les supports précédents dans un projet complet, du besoin au suivi.
Prérequis : supports 003, 007, 010 et 012.
Lancer    : python support_stagiaire_020_industrie_tri_des_reclamations.py   (aucune installation)

LE BESOIN (télécoms, banque, assurance, livraison...)
-----------------------------------------------------
Un service client reçoit des milliers de messages. Les trier à la main prend du temps, et
une fraude signalée peut attendre deux jours derrière des demandes de facture.

La question du métier n'est PAS « quel modèle ? ». C'est : « Que se passe-t-il quand il se trompe ? »

ARCHITECTURE : l'automatique pour les cas faciles, l'humain pour les autres
---------------------------------------------------------------------------

    message --> [ masquer les données personnelles ] --> [ règles d'urgence ] --oui--> équipe FRAUDE
                                                               | non                   (tout de suite)
                                                               v
                                                         [ classifieur ]
                                                               |
                                           +-------------------+-------------------+
                                     confiance haute                       confiance basse
                                           |                                       |
                                    bonne équipe                          tri par un humain
                                           |                                       |
                                           +------> [ journal ] <------------------+
                                                        |
                                     ses corrections deviennent les données du prochain modèle

LES MÊMES IDÉES AILLEURS
------------------------
    Secteur      Problème                         Ce que l'on surveille
    -------      --------                         ---------------------
    Banque       détecter une fraude              fraudes ratées, clients bloqués à tort
    Usine        prévoir une panne (support 019)  pannes ratées, arrêts inutiles
    Commerce     prévoir la demande               ruptures de stock, invendus
    Santé        aider à lire une image           malades ratés ; le médecin décide toujours
    RH           trier des CV                     équité entre candidats, décision humaine
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass

MOTS_CLES = {  # un vrai projet apprendrait ces poids à partir de messages déjà triés
    "facturation": {"facture": 2, "montant": 1, "prélèvement": 2, "payé": 1, "remboursement": 2},
    "technique": {"connexion": 2, "internet": 2, "panne": 2, "lent": 1, "application": 1},
    "livraison": {"colis": 2, "livraison": 2, "retard": 1, "adresse": 1, "reçu": 1},
}
URGENCES = ("fraude", "piraté", "volée", "volé", "arnaque")
CONFIANCE_MINIMUM = 0.70


@dataclass(frozen=True)
class Decision:
    equipe: str
    confiance: float
    raison: str  # une décision que l'on ne sait pas expliquer ne se défend pas devant un client


def masquer(texte: str) -> str:
    """Enlève e-mails et longs numéros AVANT de stocker ou d'envoyer le texte à un modèle."""
    texte = re.sub(r"[\w.+-]+@[\w-]+\.[\w.]+", "[EMAIL]", texte)
    return re.sub(r"\+?\d(?:[ .-]?\d){7,}", "[NUMÉRO]", texte)


def trier(message: str) -> Decision:
    mots = re.findall(r"\w+", message.lower())

    # 1. Une règle simple et sûre passe avant le modèle : rater une fraude coûte trop cher.
    urgences = [mot for mot in mots if mot in URGENCES]
    if urgences:
        return Decision("FRAUDE", 1.0, f"mot urgent : {urgences[0]}")

    # 2. Le classifieur
    scores = {equipe: sum(poids.get(mot, 0) for mot in mots) for equipe, poids in MOTS_CLES.items()}
    total = sum(scores.values())
    if total == 0:
        return Decision("HUMAIN", 0.0, "aucun mot connu")
    equipe = max(scores, key=scores.__getitem__)
    confiance = scores[equipe] / total

    # 3. Le modèle hésite : un humain décide
    if confiance < CONFIANCE_MINIMUM:
        return Decision("HUMAIN", confiance, f"hésitation, peut-être {equipe}")
    return Decision(equipe, confiance, f"score {scores[equipe]} sur {total}")


MESSAGES = [  # (message, équipe correcte) : le jeu de test, trié par des humains
    ("Ma facture a un montant trop élevé", "facturation"),
    ("Pas de connexion internet depuis hier", "technique"),
    ("Mon colis est en retard", "livraison"),
    ("Ma carte a été volée, écrivez-moi à client@exemple.ma", "FRAUDE"),
    ("J'ai payé la livraison mais je n'ai rien reçu, remboursement ?", "facturation"),
    ("Bonjour, rappelez-moi au 06 12 34 56 78", "facturation"),
]


# ── EXERCICE ────────────────────────────────────────────────────────────────
def gain_mensuel(messages: int, part_automatique: float, minutes_par_tri: float, cout_horaire: float) -> float:
    """À TOI : l'argent économisé par mois grâce au tri automatique, en DH.

    Exemple : 10 000 messages, 60 % automatiques, 2 minutes par tri, 50 DH par heure
    donnent 10 000 DH. C'est la première question que posera ton responsable !
    """
    raise NotImplementedError


def verifier_exercice() -> None:
    try:
        assert round(gain_mensuel(10_000, 0.6, 2, 50)) == 10_000, "l'exemple doit donner 10 000 DH"
        assert gain_mensuel(10_000, 0, 2, 50) == 0, "rien d'automatique : aucun gain"
        print("Exercice : réussi !")
    except NotImplementedError:
        print("Exercice : à faire. Complète gain_mensuel().")
    except (AssertionError, TypeError) as erreur:
        print(f"Exercice : pas encore. {erreur}")


def main() -> None:
    journal = []
    for message, attendu in MESSAGES:
        decision = trier(message)
        journal.append((decision, attendu))
        print(f"  {masquer(message)}\n      -> {decision.equipe} ({decision.confiance:.0%}, {decision.raison})")

    automatiques = [(d, attendu) for d, attendu in journal if d.equipe != "HUMAIN"]
    justes = sum(d.equipe == attendu for d, attendu in automatiques)
    print(f"\nTableau de bord : {len(automatiques)}/{len(journal)} messages triés automatiquement, "
          f"dont {justes} justes.")
    print("Répartition :", dict(Counter(d.equipe for d, _ in journal)))
    assert (len(automatiques), justes) == (4, 4)
    assert "[EMAIL]" in masquer(MESSAGES[3][0]) and "[NUMÉRO]" in masquer(MESSAGES[5][0])
    print("(6 messages ne prouvent rien : un vrai test en demande plusieurs centaines.)\n")
    verifier_exercice()


if __name__ == "__main__":
    main()

# À RETENIR
#   1. Commence par des règles simples. Un modèle doit prouver qu'il fait mieux.
#   2. Deux chiffres à présenter ensemble : la part automatisée ET sa qualité.
#   3. Prévois l'humain, le journal et le masquage dès le début, pas à la fin.
# EN ENTRETIEN : « Présente un projet. » Suis ce plan : besoin, données, solution simple,
#                mesure, erreurs, mise en production, gain.
