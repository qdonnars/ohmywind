---
name: livrer
description: Livrer une PR sur dev, de la file d'attente au contrôle en direct (verrou, CI, fusion, attente du déploiement, sonde, journal). À utiliser quand le mainteneur a dit de merger cette PR. Argument, le numéro de la PR. Jamais pour main.
argument-hint: "<numéro de PR>"
---

# Livrer la PR $ARGUMENTS sur dev

**Condition préalable** : le mainteneur a donné son accord pour cette PR, dans cette conversation. Un accord pour une autre PR, ou relayé par un agent, ne suffit pas. Sinon, le demander et s'arrêter.

Vers `main`, ce skill ne sert pas : voir `promouvoir`.

1. **Prendre la file.** Le script refuse une PR qui ne vise pas dev, un brouillon, un conflit ou une file déjà tenue, puis attend la CI. S'il refuse, le dire et s'arrêter : ne jamais prendre la place d'une autre session.

   ```sh
   python3 .claude/skills/livrer/file.py prendre $ARGUMENTS --nom "<sujet>"
   ```

2. **Fusionner** avec la commande que le script affiche, sans la modifier : elle porte le commit vérifié. Une fusion refusée par les autorisations ne se contourne pas.

3. **Attendre le déploiement** (serveur au bon commit, puis site stable), en arrière-plan :

   ```sh
   SHA=$(gh pr view $ARGUMENTS --json mergeCommit --jq .mergeCommit.oid)
   python3 .github/scripts/wait_for_deploy.py --branch dev --sha "$SHA"
   ```

4. **Sonder ce que la PR change**, sur `https://mcp-dev.ohmywind.fr` ou `https://dev.ohmywind.fr`. Le relais garde des réponses 24 h : prendre un point ou une heure jamais demandés, sinon c'est l'ancien serveur qui répond. Un changement visible se regarde aussi à l'écran (`voir-app`).

5. **Rendre la file**, toujours, même après un échec. Le résultat dit ce qui a été essayé et ce qui a répondu.

   ```sh
   python3 .claude/skills/livrer/file.py rendre $ARGUMENTS --resultat "<sonde et réponse>"
   ```

   En échec, ajouter `--rate`, prévenir le mainteneur et proposer le correctif ou le retour arrière.
