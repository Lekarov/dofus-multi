# Changelog

Numérotation [semver](https://semver.org/) (`MAJEUR.MINEUR.PATCH`). Chaque commit qui
change le comportement de l'app bump la version dans `main.py` (`VERSION`, affichée en
bas de l'onglet Paramètres) — patch pour un correctif/réglage mineur, mineur pour une
fonctionnalité ajoutée sans casser l'existant, majeur pour un changement incompatible.
Une [release GitHub](https://github.com/Lekarov/dofus-multi/releases) n'est créée que
pour les évolutions notables, pas à chaque patch.

## [Non publié]

## 1.20.1

- Nettoyage de confidentialité : exemples neutres, retrait des références personnelles.
- Source des catalogues externes configurable hors du dépôt (variable DOFMULTI_CATALOG_BASE_URL ou fichier catalogue_base_url.local.txt).


## 1.20.0

- Outil Zaaps supprimé : onglet, mode Zaap de l'overlay voyage et option `--zaaps`.
- PNJ, quêtes et donjons envoient uniquement `/travel x,y`, sans `/zaap` avant. Les réglages « Passer par un zaap » et « Inclure le zaap conseillé » disparaissent, ainsi que les modes `/travel` et `/zaap`, devenus inutiles (« Trajet » fait le `/travel`).
- Une commande `/zaap` copiée dans le presse-papiers n'est plus envoyée au jeu.
- L'overlay voyage s'ouvre sur PNJ.

## 1.19.0

- Métiers : plus aucun zaap. Le départ et toutes les étapes utilisent seulement `/travel x,y`.
- Métiers : un seul circuit regroupe toutes les zones au lieu de cinq boucles locales au choix. Les cartes proches sont terminées d'abord, toujours au plus proche, puis le circuit part vers le groupe suivant, toutes régions confondues (Bois d'Orme : 47 cartes).
- Réglage « Taille de zone locale » et choix de boucle retirés ; il reste « Cartes proches » (4 cartes d'écart par défaut).
- Sélectionner une étape de la liste avant de démarrer fait partir le circuit de cet endroit. La région est affichée dans la liste et dans l'overlay.

## 1.18.2

- Sélecteur : maintien de é ramené à **250 ms** par défaut (quasi instantané ; un appui-éclair de sort reste en dessous et part au jeu). Réglage possible de 150 à 3000 ms.

## 1.18.1

- Sélecteur : maintien de é ramené à **1 seconde** par défaut (2 s trop long), réglable de 300 à 3000 ms dans Paramètres → Sélecteur de personnages (« Maintien avant affichage »).

## 1.18.0

- Sélecteur de personnages sur **é** (touche physique 2/é AZERTY) au lieu de & : il ne s'affiche qu'après **2 secondes** de maintien. Un appui bref est renvoyé tel quel au jeu au relâchement, le raccourci de sort reste utilisable. Un & par défaut jamais personnalisé passe à é.
- Changement de l'ordre des comptes : dans le sélecteur, cliquer-glisser une vignette (touche é toujours maintenue) la déplace en direct. L'ordre est mémorisé (`CharacterOrder`), appliqué à Accueil, ² et au meneur (le premier devient le principal s'il y en avait un). Un simple clic active toujours la session.
- Accueil : le bouton « Réorganiser » (mosaïque des fenêtres, qui ne fonctionnait plus) est remplacé par « Choisir / réorganiser », qui ouvre le sélecteur. L'ancien bouton « Choisir un personnage » en bas est retiré (doublon).

## 1.17.2

- Sessions sur une seule ligne horizontale : vignettes adaptées à la largeur du jeu et défilement horizontal à la molette ou au clavier si nécessaire.
- Personnalisation simplifiée : choisir directement parmi 19 emblèmes, un clic enregistre la classe et actualise son affichage. Portraits et choix masculin/féminin retirés.

## 1.17.1

- Sélecteur centré et dimensionné sur la fenêtre Dofus active, même si le curseur est sur un autre écran.
- Maintenir & (touche physique &/1 AZERTY) pour ouvrir ; relâcher pour fermer. Clic sur une session pour l'activer. Touche de maintien personnalisable ; répétitions ignorées et appui bref terminé avant l'ouverture sans affichage tardif.
- Le maintien de & est prioritaire sur une ancienne affectation de 1 dans la rangée du haut, sans modifier cette affectation ni celle du pavé numérique.

## 1.17.0

- Overlay translucide à opacité réglable (55–100 %), aperçus natifs Windows DWM, compte actif repéré en vert, accès direct avec les touches 1–9. Les aperçus sont libérés à la fermeture ; portrait de repli si Windows ne fournit pas d’image.
- Sélecteur de personnages : F8 par défaut, raccourci personnalisable dans Paramètres et bouton Accueil. Vignettes des comptes connectés, portrait et symbole de classe ; clic ou flèches/Entrée pour activer la fenêtre, Échap pour fermer.
- Personnalisation de classe et portrait masculin/féminin mémorisée par nom de personnage, conservée après déconnexion et redémarrage. Images locales des 19 classes reprises des données du catalogue externe, disponibles hors ligne.

## 1.16.0

- Suppression de la détection des tours, du calibrage FIN DE TOUR, de F8/F9 et des actions automatiques de début/fin de combat, prises en charge en jeu.
- ² : appui bref pour le compte suivant, maintien de 500 ms pour revenir directement au meneur (premier compte), sans parcourir les autres comptes. Répétitions ignorées et aucun changement au relâchement après maintien.

## 1.15.5

- Zaaps : suppression de la barre de raccourcis des favoris (boutons tronqués sous le profil) et des touches 1–6 associées. Les favoris (★) et le filtre « Favoris uniquement » restent.

## 1.15.4

- Métiers : dans l'overlay de récolte, « Étape actuelle » est cliquable : un clic relance le trajet vers l'étape en cours (après un arrêt manuel ou un trajet bugué), sans passer à la suivante ni compter de tour.
- Métiers : l'overlay de récolte est une fenêtre indépendante, il reste au premier plan même quand la fenêtre principale est réduite.

## 1.15.3

- Échanges : Échap physique annule toute la file, même si une autre fenêtre a le focus, sans consommer la touche. Les Échap injectés par l'application sont ignorés par l'observateur.
- Attentes, activation et préparation des clics interruptibles ; F6 annule aussi avant les gardes de diffusion. Aucun échange suivant ne démarre après annulation, relance possible explicitement.

## 1.15.2

- Métiers : cliquer sur le nom ou l'icône d'un métier/ressource coche désormais la ligne, comme la case elle-même ; le clavier reste disponible.
- Métiers : si le mode « Trajet conseillé » mémorisé ne couvre pas les ressources choisies, utilisation du calcul automatique avec explication, au lieu de bloquer le parcours. Les circuits Frigost compatibles restent conseillés.

## 1.15.1

- Clic molette synchronisé (F12) : à la fin de la séquence, le focus revient maintenant sur la fenêtre du personnage principal au lieu de rester sur la fenêtre où le clic physique a eu lieu.

## 1.15.0

- F6 (Fermer tous les panneaux) annule maintenant entièrement un échange "toutes les mules" en cours au lieu de juste perturber ses clics automatiques : la popup se fermait bien en jeu, mais la séquence continuait à cliquer dans le vide (voire enchaînait sur la mule suivante) sans jamais détecter l'annulation. Le F6 vide désormais toute la file et stoppe l'échange dès le prochain clic.

## 1.14.2

- Mode Quête (overlay et onglet) : le bouton de trajet d'un objectif affichait `[x,y]` à côté de l'icône de position, rendu cassé une fois combiné à l'icône. Remplacé par `x, y` sans crochets, lisible.
- Mode Quête : bouton "Voir sur catalogue externe" sur la fiche d'une quête ouverte, ouvre directement la page de la quête sur le site dans le navigateur.

## 1.14.1

- Onglet Quêtes : le guide d'une quête ouverte était plafonné à 420px de haut (hérité de l'overlay compact) et la carte de recherche restait affichée vide en dessous. Le guide prend maintenant tout l'espace disponible de l'onglet, et la carte de recherche se masque entièrement tant qu'une quête est ouverte.

## 1.14.0

- Refonte visuelle de toute l'interface principale (Accueil, Paramètres, PNJ, Zaaps, Métiers) : les émojis utilisés comme icônes sont remplacés par de vraies icônes SVG trait fin cohérentes (`icons.py`), les réglages sont regroupés en cartes au lieu d'un mur de widgets plats, hiérarchie de boutons (action principale en violet plein, action destructrice en rouge discret), espacement et rayons de bordure harmonisés. Premier onglet renommé "Overlay" → "Accueil" (le mot "Overlay" ne désigne plus que la fenêtre flottante).
- Correction d'un bug d'affichage introduit par la refonte : les `QLabel`/`QCheckBox`/lignes de compte avaient chacun un fond opaque hérité par défaut, visible en rectangles disgracieux sur le fond plus clair des nouvelles cartes.
- L'onglet PNJ avait son propre thème de boutons (plats, bordures, rayon différent) qui écrasait le style global de l'app ; il n'en garde plus que la recoloration de la liste (thème choisi dans Options), boutons et onglets redeviennent cohérents avec le reste.
- Overlay voyage : fenêtre désormais indépendante de la fenêtre principale (elle se faisait minimiser avec elle sous Windows, comportement des fenêtres `Tool` possédées) — reste au premier plan même quand DofusMulti est réduit, et se ferme proprement à la fermeture de l'app.
- Mode Quête de l'overlay voyage : section "Quêtes suivantes" sous les étapes (même logique que la fiche quête du site du catalogue externe, `relations.json`), cliquable pour enchaîner directement sur la suite sans repasser par la recherche.
- Nouveau mode Donjon dans l'overlay voyage et nouvel onglet "Donjons" dans l'interface principale : 74 donjons du Monde des Douze (données catalogue externe), recherche, favoris, trajet `/zaap` le plus proche + `/travel` comme pour les PNJ. Limité au Monde des Douze pour l'instant.
- Nouvel onglet "Quêtes" dans l'interface principale, pendant du mode Quête de l'overlay : recherche, guide pas-à-pas par quête (étapes, objectifs, récompenses, quêtes suivantes), un clic sur un objectif localisé envoie le trajet.
- "Favoris uniquement" (PNJ, Zaaps, Donjon, Quête, overlay et onglets principaux) ne restreint plus la recherche : il ne s'applique qu'à la vue par défaut (champ de recherche vide) ; dès qu'on tape du texte, la recherche porte sur tout, pas seulement les favoris.
- Portraits PNJ : la source d'image (`static.ankama.com`) ne répondait plus (404 systématique, source morte) ; remplacée par un cache communautaire (`static.souff.fr`) qui fonctionne, et simplifiée en un seul appel réseau par PNJ au lieu de deux.
- F6 (Fermer tous les panneaux) revient maintenant automatiquement sur la fenêtre du personnage principal une fois l'Échap envoyé partout, comme le fait déjà la fin de combat.

## 1.13.0

- Overlay voyage : la rangée de petits boutons favoris (texte tronqué, illisible) est remplacée par une case à cocher « ★ Favoris uniquement » qui filtre la liste du mode courant (Zaap/PNJ/Quête) — l'étoile sur chaque ligne reste le moyen d'ajouter/retirer un favori. Limite de favoris par profil relevée de 6 à 20 (`PersonalPlaces.MAX_FAVORITES`, partagée par l'overlay et les onglets Zaaps/PNJ existants).
- Nouveau tri par défaut (recherche vide) sur les 3 modes : les éléments réellement utilisés dans les 7 derniers jours (commande `/travel`/`/zaap` effectivement envoyée, ou quête effectivement ouverte) remontent en tête, triés par fréquence d'usage décroissante puis par date d'usage la plus récente ; le reste de la liste garde l'ordre alphabétique. Dès qu'une recherche est tapée, le tri redevient la pertinence texte habituelle.

## 1.12.2

- Overlay voyage : correction du redimensionnement, inutilisable en pratique (la zone de détection au bord/coin était entièrement dans la marge transparente invisible autour de la carte, sans aucun repère visuel). Ajout d'une vraie poignée visible dans le coin bas-droit (triangle violet, curseur de redimensionnement permanent) qui pilote elle-même le redimensionnement — plus fiable qu'une zone invisible sur la fenêtre. La détection de bord existante reste en complément.

## 1.12.1

- Overlay voyage : la fenêtre se redimensionne maintenant aussi à la souris (bord droit, bord bas, coin bas-droit — curseur qui change au survol), en plus du redimensionnement automatique au contenu. Une fois redimensionnée à la main, la taille choisie n'est plus écrasée par un changement de mode/recherche : la liste et le guide de quête remplissent l'espace disponible à la place.

## 1.12.0

- Mode Quête de l'overlay voyage : la vue détail devient un vrai guide pas-à-pas façon fiche du catalogue externe (étape par étape, description, texte de chaque objectif — plus seulement ceux avec une position connue — récompenses en objets), dans une zone défilante bornée en hauteur (adaptée au contenu, scroll au-delà) au lieu d'une liste plate de coordonnées. L'envoi `/travel` sur un objectif localisé reste un simple clic sur son bouton de position.

## 1.11.1

- Mode Quête de l'overlay voyage : chaque objectif avec un item connu (`itemIcon`, même champ que la vraie fiche catalogue externe) affiche sa petite icône d'objet (22px, mise en cache mémoire, jamais d'image cassée si indisponible) à côté de l'étape — illustration cohérente avec la vraie page web, adaptée à la taille compacte de l'overlay.

## 1.11.0

- Overlay voyage flottant et transparent (bouton 🧭 dans l'onglet Overlay) : fenêtre sans bordure, redimensionnée automatiquement selon les résultats, trois modes Zaap / PNJ / Quête avec recherche et favoris partagés avec les onglets Zaaps/PNJ existants (mêmes réglages, pas de doublon).
- Mode Quête générique : récupère en direct le catalogue de quêtes publié par le catalogue externe (`catalogue externe /apps/quetes/data`), cherche n'importe quelle quête par nom, affiche ses étapes et envoie `/travel` sur chaque position d'objectif connue — aucune quête câblée en dur.
- Clic sur une position (Zaap, PNJ ou étape de quête) : envoi direct au jeu via le mécanisme `/travel`/`/zaap` déjà en place, pas une simple copie presse-papier.

## 1.10.1

- Cadenas des raccourcis (🔒) activé par défaut au lancement : seule la touche `²` (fenêtre suivante) et ScrollLock restent actives tant qu'on ne déverrouille pas manuellement, pour ne plus intercepter les chiffres assignés aux persos.

## 1.10.0

- Choix Trajet conseillé / Calcul automatique dans Métiers, mémorisé avec les sélections.
- Sept circuits Frigost pour Frostiz, Tremble et Perce-Neige seuls ou combinés, contrôlés contre la BDD existante sans la modifier.
- Données de parcours littérales du ZIP : transitions reconstruites, positions manquantes ajoutées depuis la BDD, détours réduits. Aucun Lua ou moteur de bot embarqué.
- Couverture complète de chaque sélection ; boucle conseillée au plus égale à la distance automatique estimée. Données périmées/incohérentes refusées ; autres ressources disponibles via le calcul automatique.
- Bouton Suivant, commandes manuelles et réglage principal/tous conservés.

## 1.9.1

- Parcours strictement au plus proche point non visité, sans réorganisation qui saute des cartes voisines.
- Toutes les cartes du groupe local retenu sont incluses ; suppression des plafonds de 12 étapes et 48 candidates.
- Frigost et ressources concentrées : région complète automatiquement, sans limites locales. Affichage du mode et de la couverture.
- Sélections conservées ; ancien réglage du nombre maximum de cartes abandonné.

## 1.9.0

- Onglet Métiers : choix de plusieurs métiers et ressources, cinq propositions de boucles compactes avec accès par zaap, limites de zone/écart/nombre de cartes réglables.
- Overlay Récolte léger : position de l’étape envoyée, icônes et quantités recensées, bouton Suivant manuel avec retour au début de la boucle.
- Réglage Récolte : commandes et clic molette sur le principal ou tous les comptes, uniquement pendant une session de récolte. Aucun suivi mémoire, OCR, clic gauche automatique ou enchaînement automatique.
- Import statique de 3 046 cartes et 86 icônes depuis Farm Router ; cartes ambiguës et interdites exclues, ressources non cartographiées désactivées.
- L’étape avance après confirmation d’envoi ; aucun avancement sur absence de compte, refus ou envoi incomplet.
- Notification temporisée liée à la fenêtre pour éviter un rappel sur un widget détruit.

## 1.8.0

- Onglet Zaaps : catalogue dédié de 45 destinations, recherche, régions, six favoris par profil et copie/envoi direct de /zaap.
- Favoris Zaaps séparés des PNJ ; tailles mémorisées par onglet.

## 1.7.1 — Choix de l’icône des lieux

- Champ « Orbe » renommé « Icône », avec aperçu des pastilles colorées et noms de couleurs.
- Icône choisie visible dans la liste et les favoris des lieux personnels ; choix masqué lors d’une simple correction de position PNJ.
- Couleurs déjà enregistrées conservées, sans migration des réglages.

## 1.7.0 — PNJ et positions

- Nouvel onglet PNJ : recherche multilingue, filtres région/coordonnées, trajets et choix du zaap.
- Profils, six favoris, lieux personnels, corrections, thèmes et opacité du mode PNJ.
- Copie distincte des envois explicites au principal ou à tous les comptes ; protection contre un second envoi via le suivi du presse-papiers.
- Catalogue local inclus et rechargement depuis les données locales de PNJ Dofus, sans modifier cette application.
- Raccourci Ctrl+Alt+P pour afficher/masquer le mode PNJ ; anciens onglets et réglages conservés.

## [1.6.0] - 2026-10-06
- Le clic ACCEPTER de l'invitation de groupe peut maintenant être **calibré** (Paramètres
  → INVITATION DE GROUPE → 🎯 Calibrer le bouton ACCEPTER, un seul clic sur un vrai popup
  reçu) au lieu de dépendre uniquement de la recherche d'image — même bascule que pour
  l'échange (v1.3.0), pour la même raison : plus fiable si l'interface ou la résolution
  change. Délai réglable avant le clic (défaut 400 ms). Tant que ce n'est pas calibré,
  l'ancien comportement (recherche d'image) reste actif, rien ne casse pour les
  installations existantes.

## [1.5.0] - 2026-10-06
- La sauvegarde (`DofusMultiManager.ini`) vit maintenant dans `%APPDATA%` au lieu d'à côté
  de l'exe : `%APPDATA%\Dof\DofusMulti\` par défaut (version publiée sur GitHub), ou un
  autre nom d'éditeur via un fichier local `appdata_org.local.txt` jamais versionné (ex.
  `Maintainer`, comme Export TAC). L'ancien fichier à côté de l'exe est repris
  automatiquement au premier lancement si l'emplacement AppData est encore vide — aucune
  perte de touches/calibrages/raccourcis déjà enregistrés.

## [1.4.0] - 2026-10-06
- Délai entre deux invitations de groupe réglable (Paramètres → INVITATION DE GROUPE,
  défaut inchangé : 220 ms).

## [1.3.2] - 2026-10-06
- Correction : les champs de raccourci (touche par perso, échange unique, échange par
  compte) ne capturaient pas les combinaisons au clavier — appuyer Ctrl+5 n'affichait que
  "5" (Ctrl+chiffre n'insère pas de texte dans un champ normal). Ils capturent maintenant
  directement l'appui touche + modificateurs tenus, au lieu d'attendre une saisie tapée.

## [1.3.1] - 2026-10-06
- Attribution ajoutée à côté de la version (Paramètres) : "dev. Dof, édité par Maintainer".
- Correction : le compteur de calibrage de l'échange affichait un "5/5" figé même une fois
  passé à 7 étapes (v1.3.0) ; il suit maintenant vraiment `len(TRADE_STEPS)`.

## [1.3.0] - 2026-10-06
- Le clic ACCEPTER côté principal (étape de l'échange automatique) n'est plus cherché par
  reconnaissance d'image : c'est maintenant une position calibrée comme les autres étapes,
  avec un délai réglable avant le clic (défaut 700 ms). Plus fiable qu'une recherche
  d'image qui peut échouer silencieusement si l'interface ou la résolution a changé.
  **Le calibrage de l'échange doit être refait** (Paramètres → 🎯 Calibrer l'échange,
  maintenant 7 clics au lieu de 6 — le nouveau, "ACCEPTER", se fait sur la fenêtre du
  PRINCIPAL, pas la mule).

## [1.2.1] - 2026-10-06
- Les raccourcis d'échange acceptent des combinaisons (Ctrl+C, Alt+C, Ctrl+Shift+F5...),
  pas seulement une touche seule.
- Impossible d'assigner deux fois le même compte à un raccourci par compte, et pas plus de
  lignes que de comptes connectés.

## [1.2.0] - 2026-10-06
- Nouveaux raccourcis d'échange dans Paramètres, en plus du bouton "toutes les mules" :
  un raccourci "échange unique avec la fenêtre active" (échange juste la mule au premier
  plan), et des raccourcis par compte (un par mule choisie dans une liste, déclenchable
  depuis n'importe quelle fenêtre). Les comptes non connectés disparaissent de la liste
  sans perdre leur raccourci enregistré.

## [1.1.0] - 2026-10-06
- L'échange avec le principal enchaîne désormais toutes les mules de la file
  automatiquement (un seul clic), au lieu d'une mule à la fois ; une mule en échec reste
  en tête de file pour un reclic au lieu de perdre sa place.
- Version affichée dans l'onglet Paramètres.

## [1.0.1] - 2026-10-06
- `/travel` accepte un espace OU une virgule comme séparateur de coordonnées.

## [1.0.0] - 2026-10-02
Première version publique du fork Python (interface à onglets, invitation de groupe
fiabilisée, synchronisation clavier multi-comptes, automatisation de l'échange avec le
principal, détection du tour de combat par couleur).
