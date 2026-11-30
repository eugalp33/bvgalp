# bvgalp — Bot personnel Vinted

BV DROP

Assistant de seconde main qui note les annonces Vinted selon **votre** style, vos
mensurations et votre coupe de référence, vérifie le prix et évalue le risque de
contrefaçon. Implémentation du cahier des charges (version de travail).

Python ≥ 3.11, **aucune dépendance** (pytest seulement pour les tests).

## Démarrage rapide (Windows)

1. Installer Python 3.11 ou plus récent depuis python.org, en cochant « Add python.exe to PATH ».
2. Télécharger ce dépôt (bouton vert « Code » → « Download ZIP ») et le décompresser.
3. Ouvrir le dossier, taper `powershell` dans la barre d'adresse de l'explorateur, Entrée.
4. Lancer `python -m vinted_bot profil` (ou `py -m vinted_bot profil`).

Pour une vraie annonce : copier `modele_annonce.json` dans `annonces/`, le remplir avec
le Bloc-notes, puis lancer `python -m vinted_bot analyser annonces`. La fiche apparaît
dans `fiches/`.

## Utilisation

```bash
python -m vinted_bot profil                       # résumé du profil + points à vérifier
python -m vinted_bot analyser exemples/*.json     # noter des annonces → fiches/*.md
python -m vinted_bot mesures "Tour de taille 90, cuisse 33 à plat, bas 28, longueur 104"
python -m vinted_bot recherches --categorie pantalon --marques coups_de_coeur
python -m vinted_bot meilleures -n 10             # meilleures trouvailles de l'historique
python -m pytest                                  # tests
```

- `analyser` écrit une fiche Markdown par annonce (format §11) et garde un historique
  SQLite (`data/`) : annonces déjà vues, baisses de prix. `--nouvelles-seulement` masque
  les annonces déjà vues sans changement de prix.
- `mesures` sert à coller la description d'un vendeur pour voir instantanément comment
  ses mesures se comparent à votre pantalon ARTE ou à vos mensurations.
- `recherches` génère des liens de recherche Vinted. Dans Vinted, « Sauvegarder la
  recherche » active les notifications officielles de nouvelles annonces.

## Fichiers à modifier

| Fichier | Rôle |
|---|---|
| `profil.toml` | **Qui vous êtes** : mensurations, pantalon de référence ARTE, repères de hauts, marques (coups de cœur, listes, « à découvrir »), mots-clés de style, recherches |
| `reglages.toml` | **Comment noter** : pondération /100, tolérances de coupe, seuils de prix, frais Vinted, marques très contrefaites, seuil d'alerte |

## Format d'une annonce (JSON)

Seuls `titre` et `prix` sont vraiment utiles au départ ; tout le reste affine la note.
Les mesures peuvent aussi être laissées dans `description` : le bot les extrait.

```json
{
  "id": "4829173650",
  "lien": "https://www.vinted.fr/items/…",
  "titre": "Pantalon Gramicci ripstop coupe loose",
  "marque": "Gramicci",
  "modele": null,
  "categorie": "pantalon",
  "taille_annoncee": "L",
  "prix": 45,
  "envoi": 4.5,
  "etat": "Très bon état",
  "description": "Mesures à plat : taille 45, cuisse 34, bas 28, longueur 104",
  "photos": ["…"],
  "photos_generiques": false,
  "mesures": {
    "a_plat": {"taille": 45, "cuisse": 34, "bas": 28},
    "tour_complet": {},
    "longueurs": {"totale": 104, "entrejambe": 78}
  },
  "vendeur": {"evaluations": 64, "note": 4.9, "anciennete_jours": 1100, "annonces_en_serie": false},
  "marche": {"prix_neuf": 129, "prix_neuf_actuel": null, "comparables": [55, 60, 49], "rarete": "commune"},
  "authenticite": {"logo": "ok", "etiquette": "ok", "composition": "absent", "code": "douteux"},
  "defauts": [],
  "style": {"note": 0.8, "commentaire": "rappelle l'inspiration n°3"}
}
```

- `categorie` : pantalon, haut, veste, chaussures, short, autre (détectée depuis le titre sinon).
- `authenticite` : logo, etiquette, composition, code, coutures, fermetures → `ok`,
  `absent`, `douteux` ou `incoherent`. Ces champs, comme `style`, sont prévus pour être
  remplis par une analyse des photos (manuelle aujourd'hui, par IA ensuite).

## Comment la note est calculée

| Critère | Points | Ce qui compte |
|---|---|---|
| Style | 30 | Marque (coup de cœur > liste > à découvrir > hors liste, jamais exclue) + adéquation esthétique |
| Taille & coupe | 25 | Évaluées **séparément**. Pantalons : 40 % taille (ceinture, longueur) / 60 % coupe (cuisse, bas, genou, fuselage) |
| Prix | 20 | Médiane d'annonces comparables, sinon prix neuf × décote ; frais inclus |
| Authenticité | 15 | Risque faible / À vérifier / Suspect |
| État | 10 | État Vinted, moins les défauts signalés |

Critères d'exclusion (plafonds, réglables) : **Suspect** → 35 max, écarté même si le
style et le prix sont excellents ; **taille incompatible** → 45 max (ex. un modèle déjà
porté trop serré) ; **coupe nettement plus étroite/fuselée** que l'ARTE → 49 max.

Règles du cahier des charges respectées dans le code :

- Mesures **à plat** et **tour complet** jamais mélangées : comparaison à la référence de
  même méthode ; toute conversion ×2/÷2 ou méthode devinée est signalée comme incertitude.
  Le fuselage (bas ÷ cuisse) n'est calculé que si les deux mesures ont la même méthode.
- L'étiquette (W34, L…) ne sert que d'estimation plafonnée ; le bot demande les mesures.
- Le repère C.P. Company (L bon, M trop serré) ne vaut que pour ce modèle.
- Le bot ne certifie jamais l'authenticité.
- Pas de scraping : le bot ne se connecte pas à Vinted (voir ci-dessous).

## État d'avancement (priorités du §13)

1. ✅ Profil de style et de tailles (`profil.toml`), avec contrôles de cohérence.
2. ◐ Recherche : liens de recherche par marque × catégorie ; extraction des mesures et de
   la catégorie depuis des titres / descriptions imprécis. **Pas encore** de récupération
   automatique des annonces.
3. ◐ Analyse coupe / taille complète ; authenticité à partir d'indices renseignés.
   **Pas encore** d'analyse automatique des photos ni de recherche web du modèle.
4. ✅ Notation /100, verdict, classement, fiche, message type au vendeur.
5. ◐ Historique, anti-doublons, baisses de prix, meilleures trouvailles. **Pas encore**
   de surveillance planifiée ni d'envoi d'alertes.

Le scraping automatique de Vinted n'a pas été présumé autorisé (§12) : le moyen d'obtenir
les annonces reste à décider.
