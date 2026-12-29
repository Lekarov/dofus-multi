<div align="center">

<img src="assets/icon.png" width="96" alt="DofMulti" />

# DofMulti

**Gestionnaire multi-compte pour Dofus** — bascule instantanée entre fenêtres,
clic/collage synchronisés sur tous les comptes,
invitation de groupe en un clic, recherche PNJ et parcours de récolte manuels.

![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![PyQt6](https://img.shields.io/badge/UI-PyQt6-41CD52)
![Platform](https://img.shields.io/badge/platform-Windows-lightgrey)
![Pure ctypes](https://img.shields.io/badge/Windows%20API-ctypes%20pur-orange)
![Status](https://img.shields.io/badge/status-usage%20personnel-informational)

</div>

---

Fork Python (PyQt6 + `ctypes` pur, zéro `pywin32`) d'un ancien script AHK,
repensé pour tourner en tâche de fond pendant que tu joues normalement, sans
rien piloter à ta place : tu gardes la main, l'outil accélère juste les
actions répétitives entre tes propres comptes.

> Outil personnel de confort sur **ton propre compte multi-boxé**. Il ne fait
> rien que tu ne pourrais faire toi-même à la souris/clavier, juste plus vite
> et sur toutes les fenêtres à la fois. Respecte les conditions d'utilisation
> du jeu.

## Aperçu

<table>
<tr>
<td align="center"><b>🏠 Overlay</b><br>l'essentiel, toujours sous la main</td>
<td align="center"><b>⚙️ Paramètres</b><br>synchronisation &amp; raccourcis</td>
<td align="center"><b>📖 Guide</b><br>le fonctionnement de chaque fonction</td>
</tr>
<tr>
<td></td>
<td></td>
<td></td>
</tr>
</table>

## Fonctionnalités

### 📍 PNJ & positions (v1.7)

Un nouvel onglet intégré garde l’overlay et les réglages existants :

- recherche dans 6 472 PNJ, par nom, zone ou coordonnées, sans accents et dans les cinq langues du catalogue ;
- trajets `/travel x,y`, ou copie de la position ou du nom ;
- corrections locales des positions ;
- six favoris par profil, lieux personnels et modifications par clic droit ;
- boutons distincts **Copier**, **Envoyer au principal**, **Tous les comptes** ; copier depuis cet onglet ne déclenche pas le collage automatique existant ;
- **Ctrl+Alt+P** affiche/masque l’onglet (si le raccourci n’est pas déjà enregistré par PNJ Dofus ou une autre application) ;
- thèmes, langue et opacité du mode PNJ dans Options ; retour à l’opacité normale sur les autres onglets ;
- catalogue inclus pour fonctionner hors connexion. Options permet de reprendre le catalogue local de PNJ Dofus lorsqu’il a été actualisé. Les portraits sont chargés à la demande lorsqu’Ankama fournit un rendu ; initiales affichées sinon.

Les PNJ dont la position est inconnue restent recherchables par nom ; aucun trajet n’est inventé.
Les réglages PNJ sont séparés dans `npc-settings.json`, à côté du `.ini` de DofusMulti.
Source des données : DofusDB ; référence fonctionnelle : [PNJ Dofus](https://huzounet.fr/tools/pnj).
Cette intégration réimplémente les fonctions dans l’interface PyQt du logiciel ; elle n’utilise pas l’exécutable de PNJ Dofus.

Tests : `python -m pytest tests -q`. Les tests Qt simulent les hooks, le presse-papiers et les fenêtres du jeu.

### 🏠 Overlay (vue par défaut, compacte)

- **Liste des comptes détectés** avec classe, touche de bascule dédiée, et
  statut en direct.
- **★ Personnage principal** : épingle un compte en un clic — c'est lui qui
  reçoit les `/travel` collés, et sur qui
  l'app revient avec un maintien de ² (500 ms).
- **Touche par perso** : assigne une touche à chaque compte pour le rejoindre
  directement. Ces raccourcis restent contextuels au jeu : les frappes dans les autres
  applications continuent normalement.
- **🔄 Rafraîchir** / **🧩 Réorganiser** : relit les fenêtres ouvertes, ou les
  range en mosaïque sur l'écran.
- **👥 Inviter le groupe** : le principal invite tous les comptes détectés,
  puis l'app passe sur chaque fenêtre invitée pour cliquer automatiquement
  sur ACCEPTER.
- **📋 Coller sur tous les comptes** (`F7`) : colle le presse-papier et
  valide sur toutes les fenêtres d'un coup — pratique pour taper le nom d'un
  zaap de havre-sac sur tous les comptes en même temps.

### Sélecteur de personnages

[Télécharger la dernière version Windows](https://github.com/Lekarov/dofus-multi/releases/latest)


**Maintenir &** ouvre une bande horizontale translucide, sur une seule ligne avec défilement si nécessaire, avec les aperçus Windows des sessions connectées : un clic active leur fenêtre.
Compte actif repéré en vert. Flèches puis Entrée, ou chiffres 1 à 9 pour choisir au clavier ; Relâcher & ou Échap pour fermer. Le panneau est centré sur la fenêtre Dofus active. La touche est
personnalisable dans Paramètres, avec une opacité du fond réglable de 55 à 100 %. Un bouton est aussi disponible dans Accueil.
Clique sur la classe d'un personnage dans Accueil ou sous sa vignette pour choisir
son emblème de classe : un clic sur une classe enregistre le changement. Le choix est mémorisé par personnage après déconnexion
et redémarrage. Emblèmes des 19 classes intégrés, sans téléchargement.

### ⚙️ Paramètres

- **Clic molette synchronisé** (`F12`) : clique avec la molette sur un
  élément d'une fenêtre → le même clic (gauche) est reproduit à la même
  position relative sur toutes les autres.
- **Collage auto. des `/travel`** copiés dans le presse-papier, directement
  dans le chat du principal.
- **²** : appui bref pour le compte suivant ; maintien de 500 ms pour le meneur (premier compte).

### 📖 Guide

Un onglet dédié qui explique le fonctionnement de chaque fonction, pour ne
pas avoir à rouvrir ce README en pleine partie.

## Pourquoi `ctypes` pur, pas `pywin32`

Toutes les interactions Windows (activation de fenêtre fiable même avec le
verrou de premier plan, `SendInput` avec scan code pour tromper les moteurs
genre Unity, capture de fenêtre en arrière-plan via `PrintWindow`, raccourcis
globaux) sont réimplémentées directement en `ctypes`, sans dépendance binaire
externe. Plus verbeux à écrire, mais zéro dépendance à compiler/mettre à jour.

## Installation

Prérequis : Python 3.10+, Windows.

```bash
git clone https://github.com/Lekarov/dofus-multi.git
cd dofus-multi
pip install -r requirements.txt
python main.py
```

Au premier lancement, laisse `DofusMultiManager.ini` se créer tout seul (tes
réglages, touches et calibrations y sont sauvegardés — ce fichier n'est pas
versionné, il est propre à ta machine).

### Compiler en exécutable autonome

```bash
build.bat
```

Compile avec PyInstaller (`DofusMulti.spec`, icône incluse), copie les
images nécessaires et crée un raccourci sur le Bureau.

### Tests

La logique qui ne dépend pas de Windows (parsing des titres de fenêtre,
lecture/écriture du `.ini`) a une suite de tests `pytest` — aucun compte
Dofus requis :

```bash
pip install -r requirements-dev.txt
pytest
```

## Notes techniques (pièges déjà résolus)

- **`page`/boutons avec icône+texte** : les sélecteurs par rôle accessible ne
  matchent pas certains boutons du jeu — clic par recherche directe de
  `textContent`/forme SVG via le DOM plutôt que par rôle.
- **Focus clavier du tchat** : une touche "Entrée" seule ne garantit pas
  toujours le focus réel du champ de saisie du jeu — un **clic direct** sur
  la barre de tchat avant de coller est nécessaire pour un collage fiable
  (`/invite`, `/travel`).
- **Tirets dans les pseudos** : un pseudo du type `Chirashi-Saumon` ne doit
  perdre son tiret que si celui-ci sert de séparateur de champs dans le titre
  de la fenêtre (`Pseudo - Classe - Version`), jamais s'il fait partie du nom
  — sinon les commandes `/invite`/`/travel` ciblent un pseudo invalide.
- **Hotkeys sur des chiffres** : un raccourci global sur un chiffre de la
  rangée du haut entre en conflit avec la barre de sorts du jeu (`1`-`9`) ;
  préférer le pavé numérique (`numpadX`) pour les touches par perso.
- **²** : appui bref pour le compte suivant ; maintien de 500 ms pour le meneur (premier compte).

## Avertissement

Outil à but personnel/éducatif pour fluidifier le multi-compte sur des
comptes dont tu es propriétaire. Utilise-le dans le respect des conditions
d'utilisation d'Ankama.

## Crédits

Fork de [Ornlo/dofus-multi](https://github.com/Ornlo/dofus-multi), largement
réécrit (interface à onglets, invitation de groupe fiabilisée, synchronisation
clavier multi-comptes, icône, etc.).


### Métiers et récolte

Le choix **Parcours** propose deux modes. **Trajet conseillé** charge des circuits Frigost contrôlés pour Frostiz, Tremble et Perce-Neige, seuls ou combinés (sept combinaisons). Choisir les métiers/ressources puis Préparer le trajet conseillé. Les positions et quantités viennent exclusivement de la BDD existante ; les cartes manquantes sont ajoutées et les positions non confirmées du ZIP écartées. Le circuit optimise la boucle fermée : il peut différer de l’ordre strict du plus proche utilisé par **Calcul automatique**. Le mode automatique reste disponible pour tous les autres choix.

Les circuits Frostiz/Tremble sont dérivés des cartes/transitions du pack utilisateur ; Perce-Neige est une variante du parcours Frigost complétée avec la BDD, pas un script dédié retrouvé. Après reconstruction, insertion des positions manquantes et réduction des détours, les distances de boucle estimées sont Frostiz 76 contre 92, Tremble 146 contre 180, Perce-Neige 180 contre 206. Le combiné des trois couvre 93 cartes pour 282 déplacements estimés contre 344. Aucun code Lua ni automatisation du ZIP n’est chargé. Une base de ressources changée exige une nouvelle validation du fichier de circuits, sans modification automatique de la BDD.

Ces validations portent sur les positions de la BDD et la distance par coordonnées. Les passages effectifs, prérequis d’accès et l’itinéraire choisi par /travel restent ceux du jeu ; les circuits ne sont pas encore parcourus en jeu pendant les vérifications.

Choisir plusieurs métiers, puis les ressources à rechercher dans l’onglet Métiers. **Calcul automatique** prépare un seul circuit avec toutes les cartes de ces ressources, toutes régions confondues. Les cartes proches forment un groupe : il est terminé en allant toujours à la carte restante la plus proche, puis le circuit part vers le groupe suivant le plus proche. Aucune carte n’est visitée deux fois par tour, ce qui laisse le temps aux ressources de réapparaître.

Le réglage **Cartes proches** (4 cartes d’écart par défaut) fixe l’écart maximal entre deux cartes d’un même groupe. Le circuit commence par le groupe le plus riche ; sélectionner une étape de la liste avant de démarrer permet de partir de cet endroit.

Tous les déplacements utilisent uniquement `/travel x,y`. L’overlay affiche la région, la position de l’étape envoyée et les icônes de toutes les ressources recensées sur sa carte (les ressources choisies sont cochées). Cliquer Suivant après la récolte envoie le prochain `/travel` ; après la dernière carte, retour à la première. Fermer l’overlay ou cliquer Arrêter quitte le mode récolte.

Réglage **Récolte** dans Métiers et Paramètres : activé, les déplacements et le clic molette existant concernent tous les comptes ; désactivé, le principal uniquement. Hors session de récolte, la synchronisation habituelle reste inchangée. Les clics gauches ordinaires restent manuels.

Cette version réutilise uniquement les données statiques de Dofus Farm Router : 3 046 positions exploitables, 86 ressources avec icônes, dont 73 possèdent des positions. Les autres ressources restent visibles mais désactivées. Les sélections et réglages sont enregistrés dans `harvest-settings.json` ; les cartes ambiguës, intérieures non adressables et interdites sont écartées. Le parcours utilise le plus proche voisin sur les coordonnées ; les distances sont des estimations, sans preuve du chemin réel suivi par /travel. Aucun suivi mémoire, OCR, disponibilité/repousse, déplacement ou clic de récolte automatique. La position affichée désigne l’étape envoyée, pas une position en jeu mesurée.

Les aperçus utilisent les [miniatures natives Windows DWM](https://learn.microsoft.com/en-us/windows/win32/dwm/thumbnail-ovw). Un emblème de classe sert de repli si Windows ne fournit pas d’aperçu ; une fenêtre réduite peut conserver sa dernière image. Les miniatures sont libérées à la fermeture du sélecteur.

### Mettre à jour la version Windows

Ferme DofusMulti, puis extrais `DofusMulti-v1.17.2-Windows-x64.zip` dans le dossier
de l'installation en remplaçant les fichiers du programme. Relance `DofusMulti.exe`.
Les réglages conservés dans AppData restent en place. Si tu utilises un éditeur
personnalisé, conserve ton fichier `appdata_org.local.txt` ; il ne fait pas partie du paquet distribué.
Les empreintes du téléchargement sont fournies dans `SHA256SUMS.txt`.

## Source des catalogues externes

Les fonctions PNJ et Métiers utilisent les données fournies. Pour les catalogues en ligne des quêtes et donjons, définir `DOFMULTI_CATALOG_BASE_URL` ou créer `catalogue_base_url.local.txt` à côté du programme avec l’URL HTTPS du fournisseur de catalogue. Ces réglages locaux ne doivent pas être versionnés. Relancer l’application après modification.
