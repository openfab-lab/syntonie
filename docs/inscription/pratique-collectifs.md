# Mettre en place les collectifs : journal de pratique

Commencé le 28 novembre 2026, à côté de [points-de-douleur.md](points-de-douleur.md).
C'est un constat, pas une décision : ce qu'on y apprend nourrit une
proposition au conseil des makers.

## Pourquoi cette pratique

Syntonie et OpenFab servent de terrain d'entraînement pour tout l'écosystème
Solid, de bout en bout, avec de vrais comptes :

| Rôle | Qui |
|---|---|
| Fournisseur, et collectif parent | Syntonie (`id.syntonie.be`, pod sur `pod.syntonie.be`) |
| Sous-collectif | OpenFab (`id.openfab.be`), dont Syntonie est copropriétaire du pod |
| Espace sur la carte | OpenFab, plus tard, via Maps of Making (mom-home) |
| Membre | les membres d'OpenFab, inscrits chez Syntonie, qui rejoignent OpenFab |

Chaque étape faite ici dit ce qu'elle coûte : qui la fait, combien de temps,
ce qui casse. C'est de là que viendra la réponse à « que proposer comme
service, et à quel prix ? », plutôt que d'une estimation.

## Les applications livrées avec une instance

- **backoffice** : le compte, l'agent, les collectifs (adhérer, accepter).
- **home** : l'application générique livrée avec le backoffice à chaque
  nouvelle instance. Elle guide et accueille les nouveaux venus. Elle se
  personnalise pour chaque instance et ses besoins. Premier cas concret :
  **mom-home**, pour les espaces et les réseaux de Maps of Making ; il sert
  de prototype à une future « solid-home » du catalogue.

## Quatre chemins pour créer un collectif

| Chemin | Qui écrit les fichiers | État |
|---|---|---|
| À la main | la personne, dans Pods, en suivant le how-to du backoffice | documenté |
| Tuile mom-home « Welcome your members » | home écrit `inbox/`, `config.ttl`, `membres.ttl` | construit, pour un réseau sur la carte |
| Skill `collectif` (`creation.md`) | personne d'autre que la personne : l'agent constate, rédige le brouillon, vérifie | livré avec le connecteur |
| Service du fournisseur | le fournisseur | à construire, réservé (ADR 002 de solid-kit) |

## Ce que demande `config.ttl`

Le minimum lisible par le backoffice : un sujet `a sc:Collective`,
`foaf:name`, `sc:roster`, `ldp:inbox`, chacun exactement une fois. Tout le
reste est facultatif (mots d'accueil, adresse d'invitation) ou n'existe
qu'avec un agent (partage, procédures, guide).

Ce qu'il faut demander avant d'écrire, une seule fois :

1. **Le nom court** (`#openfab`) : définitif, chaque membre l'écrit dans son
   `org:memberOf`.
2. **Le nom affiché** (`foaf:name`).
3. **Le titre et le paragraphe d'accueil** (`schema:slogan`,
   `schema:description`) : ce que voit une personne invitée.
4. **Agent ou pas** : adhésion seule, ou partage avec un agent commun.

Un fichier complet pour l'étape choisie n'est pas un fichier incomplet. Ce
qui abîme la confiance d'un nouveau venu, c'est un fichier qui nomme ce qui
n'existe pas encore, ou qu'il faut corriger juste après.

## Ce qui construit la confiance

- **Positif** : l'agent n'atteint que ce que la personne lui donne. Il ne
  peut pas écrire à la racine : poser `config.ttl` et `membres.ttl`, et
  régler leurs droits, reste le geste du propriétaire. C'est la preuve que
  le système tient sa promesse. (La tuile mom-home le fait seule, mais avec
  le compte du propriétaire, pas avec un agent.)
- **Négatif** : ces gestes sont nouveaux et ajoutent des étapes.
- **Trop d'information au mauvais moment** : des fichiers pleins de
  commentaires sur des cas futurs embrouillent. Le fichier reste court ; les
  explications vivent dans `guide/` (FAQ, glossaire) et les README, où
  l'agent les puise au bon moment. Plus tard, ce que le graphe (Oxigraph)
  accumule devient cette base de connaissance.

## L'agent commun d'un collectif

L'agent commun est celui à qui chaque membre donne la lecture du dossier
qu'il partage. En changer plus tard oblige chaque membre à repartager :
il se choisit avant le premier partage. Il est distinct de l'agent
« opérateur » de la personne qui coordonne. Cette notion n'apparaît que du
côté du collectif ; un membre n'a que son propre agent. C'est une
partie de l'accompagnement des coordinateurs, candidate au service.

## Le modèle visé (Nicolas, 2026-11-28)

- Toute nouvelle personne membre d'OpenFab s'inscrit **légalement** chez
  Syntonie (l'ASBL). Mais, côté Solid, elle rejoint par défaut le collectif
  **OpenFab**, pas celui de Syntonie.
- OpenFab est membre du collectif Syntonie : c'est la cascade. Aujourd'hui,
  aucun membre de Syntonie ne vient d'ailleurs qu'OpenFab, sa porte
  physique.
- Le roster Solid de Syntonie n'est donc pas le registre légal des membres :
  celui-ci reste chez la trésorerie (Zoho). La règle « membre de Syntonie
  d'abord » est tenue par le parcours d'inscription, pas par une
  vérification Solid.
- Parcours d'inscription à éprouver (branche ouverte dans ce dépôt) :
  `members.syntonie.be` (qui pourrait porter l'app « home » d'accueil, à
  voir), avec le choix de la partie de Syntonie, ou un chemin
  `register.openfab.be` qui oriente d'emblée vers OpenFab.
- Plus tard, fermer la cascade : un `intern-agent` pour Syntonie ; les
  membres partagent avec OpenFab, OpenFab construit des agrégats et les
  partage avec Syntonie pour des rapports anonymisés. Puis OpenFab
  s'inscrit sur Maps of Making et y gagne son `space.ttl`.
- **Reporté, cas limite** : qui administre quoi entre Syntonie et OpenFab
  (admin de l'un, de l'autre, des deux, ou un rôle aux droits plus fins),
  et si accepter un collectif doit donner la lecture du roster à tous ses
  agents. Trop d'inconnues pour l'instant.

## Questions pour le conseil

- Un réseau peut-il se mettre en collectif librement, ou est-ce un service
  (payant) du fournisseur ?
- Quelle place de stockage pour le compte d'un membre ?
- Combien de connecteurs pour un membre ? Un WebID par agent veut dire un
  connecteur par agent dans Claude : léger pour l'opérateur, lourd pour un
  membre de trois collectifs. Pistes : un connecteur, plusieurs identités au
  choix ; ou un seul agent par membre, accepté par chaque collectif.

## Journal

Colonnes : *Contrôle ?* = l'étape demande le contrôle d'un pod qui n'est pas
le sien, ou une main sur le serveur ; *Seul ?* = la personne peut-elle la
faire seule avec un guide.

| Date | Étape | Chemin | Qui | Friction, ce qui a cassé | Contrôle ? | Seul ? |
|---|---|---|---|---|---|---|
| 2026-11-24 | Compte OpenFab, pod, puis lier `id.openfab.be` | backoffice + page CSS | Nicolas + Claude | jeton à ajouter à la main dans la carte statique, puis à retirer | serveur (fichier de la carte) | non |
| 2026-11-24 | Syntonie copropriétaire du pod OpenFab | page CSS + serveur | Claude | un propriétaire CSS n'a le contrôle que sur les `.acl`, pas sur les données : chaque `.acl` modifiée à la main | serveur | non |
| 2026-11-26 | Compte Syntonie, chemin court | page CSS | Nicolas | aucune édition à la main : le pod créé avec le WebID externe | non | oui, avec le how-to |
| 2026-11-26 | Inbox, depuis You | backoffice | Nicolas | « Failed to fetch » : la carte sur `id.<domaine>` n'est pas modifiable par une app ; corrigé par `profile/about.ttl` (backoffice 0.3.2) | non | oui, depuis 0.3.2 |
| 2026-11-28 | Agent OF_claude, « May act for you » | backoffice | Nicolas | aucune : `acl:delegates` écrit dans `about.ttl` | non | oui |
| 2026-11-28 | Nouvel agent, « Choose folders » | backoffice | Nicolas | pod neuf : seul `inbox/` existe, rien à donner à l'agent ; il faut quitter le parcours, créer un dossier dans Pods, revenir (backoffice #31 : un dossier à l'agent dès sa création) | non | oui, mais détour |
| 2026-11-28 | Constat de l'agent OF_claude | skill `collectif` | OF_claude | 1re réponse : demande l'adresse de `config.ttl` (le connecteur ne dit pas quel pod ; d'habitude, les instructions du projet Claude le disent) ; 2e, avec pod et WebID : bon constat, `about.ttl` suivi par `rdfs:seeAlso` (inbox et délégation vus), rien écrit, une seule étape proposée | non | oui |
| 2026-11-28 | Brouillon de `config.ttl` | skill `collectif` | OF_claude | valide, moitié adhésion seule ; aucune question posée, mais la session était dans le projet Claude « makerspace-PR » (FAQ, réponses déjà faites) : titre et description tirés de ce contexte, en anglais. À refaire sans contexte : l'agent demande-t-il ? | non | oui, si l'agent demande d'abord |
| 2026-11-28 | Déposer `config.ttl`, public | Pods | Nicolas | aucune ; les règles gardent Syntonie copropriétaire, plus lecture publique (vérifié sans compte : 200). L'agent ne peut pas vérifier « public » lui-même : il demande une fenêtre privée | non | oui |
| 2026-11-28 | `members.ttl` (nouveau nom), « Only me », `sc:roster` modifié | Pods | Nicolas | gabarit à téléverser : on ne sait pas où le trouver → nouveau fichier + bloc à coller (backoffice #33). « Only me » = le compte connecté seul : Syntonie, copropriétaire, disparaît des règles. Hérité et « Only me » se ressemblent dans Pods. Syntonie remise à la main (lecture + écriture : elle émet les adhésions), et rien ne la propose dans « Named people » (backoffice #34) | non | oui, avec les règles attendues écrites |
| 2026-11-28 | Demande de nicolas, acceptée | backoffice | Nicolas (deux comptes) | rien de cassé ; « Agents: none » lu comme un manque (backoffice #35) ; Syntonie gardée dans les règles du roster, nicolas et son agent en lecture. À 20+ membres et leurs agents, le résumé des accès devient illisible (backoffice #34) | non | oui |
| 2026-11-28 | Moitié partage : `intern-agent`, `config.ttl` (`sc:Sharing`, `sc:agent`), lecture du roster et de `inbox/` | backoffice + Pods + règles techniques | Nicolas | choisir l'agent commun avant le premier partage ; `config.ttl` remplacé en entier (bloc à coller) ; `inbox/` demande l'éditeur de règles techniques (`acl:default`), le geste le plus technique | non | avec accompagnement |
| 2026-11-28 | Partage d'un dossier par nicolas (`shared/openfab/`, suggéré) | backoffice | Nicolas | rien de cassé ; dossier créé sur un autre serveur (pod.nicolasdb.eu), `intern-agent` en lecture, l'agent de nicolas en écriture, annonce `as:Announce` arrivée dans `inbox/` d'OpenFab | non | oui |
| 2026-11-28 | Syntonie en collectif (adhésion seule) : `config.ttl` + `members.ttl` | Pods | Nicolas | rien de cassé, deux fichiers et deux blocs à coller, environ 5 minutes une fois les frictions connues | non | oui, avec les blocs |
| 2026-11-28 | nicolas retiré d'OpenFab, puis quitte de son côté | backoffice (deux comptes) | Nicolas | propre des deux côtés (roster, règles, profil, dossier partagé) ; deux messages restent dans `inbox/` d'OpenFab, personne ne les range | non | oui |
| 2026-11-28 | Skill `collectif` v2.2, `creation.md` v1.2 : les leçons du jour (solid-css-overlay #65) | dépôt | Claude | — | — | — |
| 2026-11-28 | OpenFab rejoint Syntonie, acceptée | backoffice | Nicolas | `org:memberOf` écrit dans `about.ttl` (carte statique) ; accepter donne la lecture du roster aux deux agents d'OpenFab, sans choix ; deux longues adresses écrasent la ligne (backoffice #35) | non | oui |
