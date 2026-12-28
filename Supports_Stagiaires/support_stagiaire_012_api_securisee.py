"""Support stagiaire 012 : une API sécurisée pour servir un modèle

Objectif  : savoir qui appelle, ce qu'il a le droit de faire, et répondre le bon code.
Prérequis : supports 002 et 004.
Lancer    : python support_stagiaire_012_api_securisee.py   (aucune installation)

POURQUOI
--------
Dans l'organisation, une API donnait accès aux CV et une autre aux fonctions d'administration
SANS connexion. Le code de connexion existait, mais n'était pas branché sur les routes.

ARCHITECTURE : les contrôles, toujours dans cet ordre
-----------------------------------------------------

    requête
       |
       v
    [ 1 qui es-tu ?       ] --non--> 401  pas connecté, ou jeton expiré
       |
    [ 2 as-tu le droit ?  ] --non--> 403  connecté, mais pas autorisé
       |
    [ 3 données valides ? ] --non--> 422  texte vide, champ manquant
       |
    [ 4 le modèle répond ?] --non--> 503  modèle non chargé (jamais une réponse au hasard)
       |
       v
      200 + réponse

    Ce fichier montre le PRINCIPE avec Python seul. En entreprise, on ne réinvente pas la
    sécurité : FastAPI (Depends), PyJWT pour les jetons, argon2 ou bcrypt pour les mots de passe.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import time
from base64 import urlsafe_b64decode, urlsafe_b64encode

# Le secret vient de l'environnement. Sinon, on en crée un au hasard pour cette exécution :
# jamais une valeur par défaut écrite dans le code, que tout le monde pourrait lire.
SECRET = os.environ.get("SECRET_KEY", "").encode() or secrets.token_bytes(32)
NIVEAUX = {"stagiaire": 1, "responsable": 2, "admin": 3}


# ── Mots de passe : on garde une empreinte, jamais le mot de passe ──────────
def hacher(mot_de_passe: str) -> str:
    sel = secrets.token_bytes(16)  # un sel différent par personne : deux mots de passe égaux, deux empreintes
    return f"{sel.hex()}:{hashlib.scrypt(mot_de_passe.encode(), salt=sel, n=2**14, r=8, p=1).hex()}"


def mot_de_passe_correct(essai: str, enregistre: str) -> bool:
    sel, empreinte = enregistre.split(":")
    calcul = hashlib.scrypt(essai.encode(), salt=bytes.fromhex(sel), n=2**14, r=8, p=1).hex()
    return hmac.compare_digest(calcul, empreinte)  # compare en temps constant, contrairement à ==


# ── Jetons : le serveur signe, personne ne peut modifier ────────────────────
def signer(contenu: bytes) -> str:
    return hmac.new(SECRET, contenu, hashlib.sha256).hexdigest()


def creer_jeton(nom: str, role: str, duree_s: int = 3600) -> str:
    contenu = urlsafe_b64encode(json.dumps({"nom": nom, "role": role, "fin": time.time() + duree_s}).encode())
    return f"{contenu.decode()}.{signer(contenu)}"  # signé, mais LISIBLE : n'y mets aucun secret


def lire_jeton(jeton: str | None) -> dict | None:
    """Renvoie l'utilisateur, ou None si le jeton est absent, modifié ou expiré."""
    contenu, _, signature = (jeton or "").partition(".")
    if not hmac.compare_digest(signer(contenu.encode()).encode(), signature.encode()):
        return None
    utilisateur = json.loads(urlsafe_b64decode(contenu))
    return utilisateur if utilisateur["fin"] > time.time() else None


# ── La route ────────────────────────────────────────────────────────────────
def analyser_texte(jeton: str | None, corps: dict, modele=None, role_minimum: str = "stagiaire") -> tuple[int, dict]:
    """Renvoie (code HTTP, réponse). Chaque contrôle s'arrête dès qu'il échoue."""
    utilisateur = lire_jeton(jeton)
    if utilisateur is None:
        return 401, {"erreur": "Connecte-toi."}
    # Le rôle vient du jeton SIGNÉ, jamais d'un champ envoyé par l'utilisateur dans corps.
    if NIVEAUX.get(utilisateur["role"], 0) < NIVEAUX[role_minimum]:
        return 403, {"erreur": "Tu n'as pas les droits."}
    texte = corps.get("texte")
    if not isinstance(texte, str) or not texte.strip() or len(texte) > 5000:
        return 422, {"erreur": "texte : entre 1 et 5000 caractères."}
    if modele is None:
        return 503, {"erreur": "Modèle non chargé."}
    return 200, {"resultat": modele(texte)}


# ── EXERCICE ────────────────────────────────────────────────────────────────
class LimiteurEssais:
    """À TOI : bloquer un compte après 3 mots de passe faux de suite.

    echec(nom)      note un échec
    succes(nom)     remet le compteur de ce compte à zéro
    est_bloque(nom) True à partir de 3 échecs de suite
    """

    def echec(self, nom: str) -> None:
        raise NotImplementedError

    def succes(self, nom: str) -> None:
        raise NotImplementedError

    def est_bloque(self, nom: str) -> bool:
        raise NotImplementedError


def verifier_exercice() -> None:
    try:
        limiteur = LimiteurEssais()
        for _ in range(2):
            limiteur.echec("sara")
        assert not limiteur.est_bloque("sara"), "2 échecs ne suffisent pas"
        limiteur.succes("sara")
        for _ in range(3):
            limiteur.echec("sara")
        assert limiteur.est_bloque("sara"), "3 échecs de suite doivent bloquer"
        assert not limiteur.est_bloque("ali"), "ali n'a rien fait"
        print("Exercice : réussi !")
    except NotImplementedError:
        print("Exercice : à faire. Complète LimiteurEssais.")
    except AssertionError as erreur:
        print(f"Exercice : pas encore. {erreur}")


def main() -> None:
    enregistre = hacher("exemple-de-phrase")
    assert mot_de_passe_correct("exemple-de-phrase", enregistre) and not mot_de_passe_correct("autre", enregistre)

    def modele(texte: str) -> str:
        return "positif" if "bien" in texte else "neutre"

    stagiaire, expire = creer_jeton("sara", "stagiaire"), creer_jeton("sara", "stagiaire", duree_s=-1)
    faux_contenu = urlsafe_b64encode(json.dumps({"nom": "x", "role": "admin", "fin": time.time() + 99}).encode()).decode()
    bon = {"texte": "tout va bien"}
    for nom, attendu, reponse in [
        ("sans jeton", 401, analyser_texte(None, bon, modele)),
        ("jeton expiré", 401, analyser_texte(expire, bon, modele)),
        ("jeton fabriqué", 401, analyser_texte(f"{faux_contenu}.{'0' * 64}", bon, modele)),
        ("droits insuffisants", 403, analyser_texte(stagiaire, bon, modele, role_minimum="admin")),
        ("texte vide", 422, analyser_texte(stagiaire, {"texte": " "}, modele)),
        ("modèle absent", 503, analyser_texte(stagiaire, bon, None)),
        ("tout est correct", 200, analyser_texte(stagiaire, bon, modele)),
    ]:
        print(f"  {nom:<22} {reponse[0]}  {reponse[1]}")
        assert reponse[0] == attendu
    print()
    verifier_exercice()


if __name__ == "__main__":
    main()

# À RETENIR
#   1. Cacher un bouton dans l'interface ne protège rien : le contrôle est dans l'API.
#   2. Écris un test « sans connexion, je reçois 401 » pour CHAQUE route.
#   3. 401 = je ne sais pas qui tu es. 403 = je sais qui tu es, et c'est non.
# EN ENTRETIEN : « Où ranges-tu un mot de passe utilisateur ? et une clé d'API ? »
