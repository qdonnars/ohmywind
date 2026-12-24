---
name: promouvoir
description: Mettre dev en production, contrôles, merge commit, purge du cache, tag et release. Lancé seulement par le mainteneur.
argument-hint: "<version, par exemple 1.17.0>"
disable-model-invocation: true
---

# Mettre la version $ARGUMENTS en production

La procédure est `docs/releases.md` (« À chaque promotion ») : la lire d'abord. Ici, l'ordre, les contrôles et les arrêts.

1. **Préparer** : dater les deux journaux, monter la version (points 1 et 2 de `docs/releases.md`) dans une PR vers dev, puis ouvrir la PR de dev vers main.
2. **Contrôler** : `python3 .claude/skills/promouvoir/verifier.py avant $ARGUMENTS`. Il ne modifie rien. Corriger tout ce qu'il annonce `MANQUE`.
3. **Recette** : `docs/qa/user-journeys.md` contre dev, et `eval-mcp` contre `origin/main` si le serveur MCP a changé.
4. **S'arrêter et demander l'accord.** Donner le numéro de la PR, ce qui change pour l'utilisateur, ce qui n'a pas été vérifié. Avoir lancé ce skill n'est pas l'accord de fusion.
5. **Fusionner en merge commit, jamais en squash** : `gh pr merge <PR> --merge --match-head-commit <sha>`. Une confirmation est demandée : elle est voulue.
6. **Attendre**, puis contrôler main :

   ```sh
   git fetch origin
   python3 .github/scripts/wait_for_deploy.py --branch main --sha "$(git rev-parse origin/main)"
   python3 .claude/skills/promouvoir/verifier.py apres $ARGUMENTS
   ```

7. **Purger le cache Cloudflare** de la zone ohmywind.fr, une fois le nouveau site servi et pas avant. C'est au mainteneur de le faire dans le tableau de bord (Caching, Purge Everything) : le lui demander et attendre sa réponse.
8. **Contrôler en direct**, après la purge : `python3 .github/scripts/probe.py --api https://mcp.ohmywind.fr --site https://ohmywind.fr`, la page d'accueil, un trajet calculé, un courant à une heure jamais demandée, et ce que la version annonce en premier.
9. **Tag, release, fiche des stores** : points 4 à 6 de `docs/releases.md`. Le tag publie aussi la fiche du registre MCP.

Si un contrôle en direct échoue, le dire tout de suite et proposer le retour arrière (`git revert -m 1 <merge>` dans une PR). Pas de tag sur une version qui ne marche pas.
