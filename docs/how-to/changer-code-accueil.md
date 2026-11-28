# Changer le code d'accueil de la fiche membre

Mode d'emploi (Diátaxis : *how-to*). Pour qui gère le VPS de Syntonie
(`ssh syntonie`) et la farde d'accueil de l'OpenFab.

## Quand le changer

- Le QR ou le code a fuité : photo publiée en ligne, lien posté sur un salon
  public.
- Des fiches arrivent sur `contact@syntonie.be` sans personne derrière
  (noms bidon, adresses jetables) : un robot a trouvé le code.
- Une page de la farde a disparu.

Il n'y a pas de rotation automatique : le lab n'a pas d'écran pour afficher un
QR qui change. Le code ne change que quand on le décide.

## Ce que fait le code

La fiche `https://members.syntonie.be` demande un code d'accueil
(`ACCESS_CODE`). Le QR de la page de la farde ouvre `/#c=<code>` : le code
se remplit et son champ reste caché. Il tient les robots à l'écart, pas les
humains, qui peuvent toujours demander le code à l'accueil.

Le code vit à deux endroits seulement : `/srv/members/.env` sur le VPS et la
page imprimée. Il n'est ni dans ce dépôt ni dans les journaux (la partie `#…`
d'une adresse ne part jamais au serveur).

## Étapes

1. **Choisir le nouveau code.** Lettres, chiffres et tirets, sans espace ni
   accent, par exemple trois groupes de quatre caractères. Majuscules et
   minuscules comptent pareil.

2. **L'enregistrer sur le VPS.** Depuis votre propre terminal, et pas dans une
   conversation avec un agent, pour que le code n'y reste pas. Remplacer
   `NOUVEAUCODE` :

   ```sh
   ssh syntonie "cd /srv/members && cp -p .env .env.bak-\$(date +%F) && sed -i 's/^ACCESS_CODE=.*/ACCESS_CODE=NOUVEAUCODE/' .env && docker compose up -d --force-recreate"
   ```

3. **Vérifier que le service l'a pris.**

   ```sh
   ssh syntonie "cd /srv/members && docker compose logs | grep 'inscription :' | tail -1"
   ```

   La ligne doit contenir `code d'accueil=oui`.

4. **Préparer la page A4.** Ouvrir dans un navigateur
   `https://members.syntonie.be/affiche#c=NOUVEAUCODE`, puis imprimer
   (Ctrl+P, A4, marges par défaut). La page tient sur une feuille et porte la
   date d'impression en bas.

5. **Tester avant de ranger.** Scanner le QR imprimé avec un téléphone : la
   fiche s'ouvre sans champ « Code d'accueil ». Il n'y a rien à envoyer pour
   ce test.

6. **Remplacer la page dans la farde** et détruire l'ancienne.

## Ce qui se passe pour les autres

- Quelqu'un qui remplissait la fiche avec l'ancien code voit le champ
  réapparaître avec « Ce code d'accueil n'est pas le bon » au moment
  de valider. Il demande le nouveau code à l'accueil.
- Les liens `/confirmer` de la trésorerie ne changent pas : ils dépendent
  d'une autre clé (`CONFIRM_SECRET`).
- Rien n'est stocké sur le serveur : aucune fiche n'est perdue.

## Variantes

- **Ouvrir la fiche à tous** (plus de code) : mettre `ACCESS_CODE=` (vide) à
  l'étape 2. La fiche n'affiche alors plus le champ, même sans QR.
- **Revenir au code précédent** : la commande de l'étape 2 garde une copie
  `/srv/members/.env.bak-<date>`. La recopier sur `.env`, puis
  `docker compose up -d --force-recreate`.

## Voir aussi

- `services/inscription/README.md` : le service, ses variables, son
  déploiement.
- `docs/inscription/points-de-douleur.md` : pourquoi la fiche est protégée.
