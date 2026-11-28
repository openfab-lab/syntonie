# Inscription des membres : la situation actuelle

Recueilli auprès de Nicolas le 10 novembre 2026, pour préparer une
proposition au conseil des makers d'OpenFab. C'est un constat, pas une
décision : toute évolution du processus est une proposition à délibérer.

## Comment ça marche aujourd'hui

1. La personne remplit et signe la fiche papier à l'accueil.
2. La fiche est scannée, envoyée en copie à la personne et à
   `contact@syntonie.be`, puis classée dans une farde.
3. La personne chargée de la trésorerie relève ces e-mails, encode le membre
   dans Zoho Books dès que possible et envoie une facture.
4. L'adhésion suit l'année civile (1er janvier au 31 décembre). La vérification
   des cotisations se fait une fois par an, en début d'année. Les relances sont
   faites par la trésorerie.

Environ 25 à 30 membres. Le chiffre exact n'est connu que de la trésorerie.

## Ce qui coince

| Constat | Conséquence |
|---|---|
| Scan et transfert faits à la main | Travail répété à chaque inscription |
| La facture et le compte sont créés avant le paiement | Si la personne promet un virement et ne le fait pas, il faut annuler la facture et le compte |
| Zoho Books est la seule source pour savoir qui est en ordre | Personne ne peut vérifier seul : on demande à la trésorerie |
| Toute l'information passe par une seule personne | Pas de chiffre, pas de réponse quand elle n'est pas là |
| La méthode d'inscription est appliquée avec une rigueur variable | Des fiches manquent ou arrivent en retard |
| L'accès aux machines se fait par confiance | Personne ne sait qui est formé à quoi, ni qui est en ordre |
| Vérification une fois par an | Un choix assumé pour réduire la charge, mais une adhésion échue reste invisible le reste de l'année |

Les mineurs posent peu de problèmes : un seul cas, contresigné par un parent.

## Ce que le collectif craint

- **Le changement lui-même**, plus que la perte du papier.
- **Un système que seule une personne comprend.** Réponse proposée : une
  documentation claire, pour les bénévoles comme pour la trésorerie.
- **Une erreur dans la comptabilité.** La réparer est redouté. Toute liaison
  avec Zoho se ferait avec la trésorerie, et seulement après validation.

Le coût n'est pas un frein : le VPS et les services en ligne existent déjà.

## Pistes à présenter

- **Étape 1, en test depuis le 10 novembre 2026** : la fiche en ligne
  (`members.syntonie.be`) envoie directement la fiche à `contact@syntonie.be`
  et affiche un QR de virement. Plus de scan.
- **Question pour la trésorerie** : facturer seulement une fois le paiement
  reçu ? Une demande non payée s'éteindrait d'elle-même, sans rien à annuler.
- **Étape 2, à démontrer** : chaque membre a son espace de données (pod) ;
  rejoindre OpenFab est une demande que le collectif accepte quand les
  conditions sont remplies (informations minimales, règlement accepté,
  cotisation reçue). L'accueil voit lui-même qui est en ordre ; l'accès à une
  machine dépend de l'adhésion et de la formation reçue.
- **Plus loin** : temps machine prépayé, accès dans d'autres fablabs du
  réseau, reconnaissance des compétences.

## Décisions et questions ouvertes

- **Pas de cash pour la cotisation** (décidé) : QR ou virement manuel
  uniquement, c'est le même virement. Il n'y a pas de terminal de carte à
  l'OpenFab. La trace bancaire sert de preuve.
- **Confirmation à la personne** (proposé le 27 novembre 2026, en test) :
  rien à l'envoi de la fiche ; un e-mail de bienvenue, avec l'invitation au
  Discord des membres, quand la trésorerie a vu le paiement sur le compte. Elle
  l'envoie d'un clic depuis le lien reçu avec la fiche.
- **Zoho Books** (proposé, en test) : la même page prépare les champs du
  client et de la facture, à copier. La facture naît après le paiement, rien à
  annuler. Aucune écriture automatique dans Zoho : une liaison par l'API ne se
  ferait qu'avec l'accord de la trésorerie.
- **À fournir : l'invitation Discord**, réglée pour ne jamais expirer. Un lien
  qui circule laisse entrer n'importe qui : à surveiller, ou à remplacer plus
  tard par une invitation à usage unique.
- **À décider : l'adresse de la fiche.** `members.syntonie.be` est long à
  écrire ou à dicter à l'accueil. Pistes : un nom plus court, un QR code
  affiché à l'accueil, un lien depuis le site. Changer d'adresse demande un
  enregistrement DNS et un fichier de site dans la passerelle, rien de plus.
