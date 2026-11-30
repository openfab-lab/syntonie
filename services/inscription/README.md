# Inscription des membres — MVP (la fiche part par e-mail)

En ligne sur <https://members.syntonie.be>, en mode test.

- `www/index.html` : la fiche, FR / NL / EN, en trois écrans : la fiche, la
  cotisation (QR de virement SEPA, 25 €, communication
  `Cotisation <année> <Nom> <Prénom>`), la confirmation. En section 02, les
  centres d'intérêt sont des cases à cocher (impression 3D, laser et CNC,
  électronique et domotique, hacking et programmation, réparation, autre).
- `www/confirmer.html` : la page de la trésorerie (voir plus bas).
- `app.py` : sert la page, valide la fiche et l'envoie à `contact@syntonie.be`
  via Resend. Python seul, aucune dépendance.

Deux garde-fous, nés de l'expérience (des inscriptions en ligne jamais payées
s'ajoutaient à la liste des membres) :

- **Un code d'accueil** (`ACCESS_CODE`, vide = fiche ouverte) tient les robots
  à l'écart. Il arrive par le QR de la farde d'accueil : la page A4
  `/affiche#c=<code>` (`www/affiche.html`) se prépare dans le navigateur et
  s'imprime. Le QR ouvre `/#c=<code>` : le champ est rempli et caché. Le code
  reste dans le fragment (#…), jamais dans les journaux ni dans ce dépôt. S'il
  fuit : nouvelle valeur dans `.env`, `docker compose up -d`, réimprimer.
- **Rien n'est envoyé avant le paiement déclaré.** La fiche part quand la
  personne clique « J'ai payé (QR ou virement) ». Il n'y a pas de terminal de
  carte : QR et virement manuel sont le même virement. Qui s'arrête au QR ne
  laisse aucune trace.
- `www/qrcode.js` : qrcode-generator 1.4.4 (Kazuhiko Arase, licence MIT), copié tel quel.

**Rien n'est stocké sur le serveur.** La fiche vit dans la boîte mail de
l'association, puis dans le CRM où elle est encodée à la main. Le numéro de
membre est attribué à l'encodage. Les journaux ne contiennent ni nom ni adresse.

La page ne charge rien d'un autre site (pas de polices Google, pas de traceur).

## Après le paiement : bienvenue et Zoho

L'e-mail reçu sur `contact@syntonie.be` se termine par un lien
`https://members.syntonie.be/confirmer#…`. Quand le virement est visible sur
le compte, la trésorerie ouvre ce lien :

1. La page montre la fiche (nom, e-mail, date). Ouvrir la page n'envoie rien :
   les antivirus des messageries ouvrent les liens tout seuls.
2. Un numéro de membre peut être saisi, s'il est déjà attribué.
3. Le bouton « Paiement vu : envoyer la bienvenue » envoie à la personne un
   e-mail dans sa langue, avec l'invitation au Discord des membres
   (`DISCORD_INVITE_URL`), réponse vers `contact@syntonie.be`.
4. La page affiche les champs du nouveau client et de la facture, prêts à
   copier dans Zoho Books, un bouton « Copier » par ligne.

Rien n'est envoyé à Zoho : la trésorerie encode, la page prépare. La facture
se crée une fois le paiement vu, il n'y a donc rien à annuler pour une
demande jamais payée. La TVA de la cotisation reste au choix de la trésorerie.

Le lien porte la fiche, signée (HMAC, `CONFIRM_SECRET`) : le serveur ne
garde toujours rien. La fiche est dans le fragment `#` de l'adresse, que le
navigateur n'envoie jamais au serveur : elle n'apparaît pas dans les journaux
de Caddy. Un lien modifié est refusé ; un lien de plus de 90 jours aussi.
Comme rien n'est enregistré, chaque clic sur le bouton envoie un e-mail : la
page le dit.

## Tester

```sh
python3 -m unittest test_app -v
```

Bibliothèque standard seule ; un faux Resend local reçoit les e-mails.

## Réglages

Dans `www/index.html`, bloc `CONFIG` : cotisation, IBAN, titulaire du compte
(`PAYEE`), lien vers le règlement intérieur, version des clauses.

Sur le VPS, `/srv/members/.env` (modèle : `.env.example`) :

| Variable | Rôle |
|---|---|
| `RESEND_API_KEY` | Clé Resend, envoi seul, limitée à `syntonie.be`. Sans elle, l'envoi répond 503. |
| `MAIL_TO` | Destinataire des fiches |
| `MAIL_FROM` | Expéditeur |
| `ACCESS_CODE` | Code d'accueil. Vide = fiche ouverte à tous. Changer la valeur puis `docker compose up -d`. |
| `TEST_MODE` | `1` : bandeau TEST sur la page, `[TEST]` dans l'objet des e-mails |
| `CONFIRM_SECRET` | Signe le lien de confirmation. À générer sur le VPS : `python3 -c 'import secrets; print(secrets.token_urlsafe(32))'`. Vide = pas de lien, pas de bienvenue. Le changer invalide les liens déjà envoyés. |
| `DISCORD_INVITE_URL` | Invitation au Discord des membres, réglée « n'expire jamais » (Discord propose 7 jours par défaut). Vide = bienvenue sans lien Discord. |
| `BASE_URL` | Adresse publique, pour le lien (défaut `https://members.syntonie.be`) |
| `FEE` | Cotisation en euros, pour la facture (défaut 25 ; garder égal à `FEE` dans `www/index.html`) |

## Déployer

Le service tourne derrière la passerelle Caddy (`openfab-lab/syntonie-gateway`,
`caddy/sites/members.caddy`), sur le réseau Docker `gateway`, sans port publié.

```sh
rsync -a --delete --exclude .env --exclude __pycache__ services/inscription/ syntonie:/srv/members/
ssh syntonie 'cd /srv/members && docker compose up -d --build'
```

## Portes d'entrée

Une seule fiche, plusieurs portes. L'adhésion est toujours enregistrée par
Syntonie ASBL (même compte, même équipe, même lien de confirmation) ; la porte
ne change que l'habillage et les textes.

| Chemin | Porte | Thème |
|---|---|---|
| `/` | OpenFab (les affiches imprimées pointent vers `/#c=<code>`) | `openfab-light` |
| `/openfab/` | OpenFab | `openfab-light` |
| `/syntonie/` | Syntonie (pas de centres d'intérêt de l'atelier) | `syntonie-light` |

La porte part avec la fiche : ligne « Porte d'entrée » dans le mail à l'équipe,
e-mail de bienvenue « Bienvenue à Syntonie » pour la porte Syntonie. La
communication du virement ne change pas (à délibérer avec la trésorerie).
Ajouter une porte : `DOORS` dans `app.py` et dans `www/index.html`.

`www/trame.css` porte les jetons de la Trame (couleurs des six thèmes, motif de
fond, polices). Les polices (Atkinson Hyperlegible, Spectral ; licence OFL) sont
servies par le service depuis `www/fonts/` : aucune requête vers Google.

## Ce que ce MVP ne fait pas

Pas de base de membres, pas de numéro automatique, pas de liaison
automatique avec Zoho, pas de suivi des paiements ni des renouvellements.
C'est voulu : ces points sont l'objet de l'étape suivante, à valider par le
collectif.
