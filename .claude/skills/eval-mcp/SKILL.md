---
name: eval-mcp
description: Comparer le serveur MCP du worktree à celui de dev, avec un vrai assistant et une météo enregistrée. À utiliser pour toute PR qui change ce qu'un assistant lit du serveur (description d'outil, réponse, avertissement). Annonce le coût avant de lancer.
argument-hint: "[questions séparées par des virgules]"
---

# Évaluer le serveur MCP

Ce que l'évaluation mesure et comment lire son rapport : `packages/mcp-core/evals/README.md`.

1. **Annoncer le coût**, sans rien lancer :

   ```sh
   python3 .claude/skills/eval-mcp/evaluer.py
   ```

   Le script donne le nombre de réponses à payer et ce qui manque sur le poste (atlas, masque de terre, commande `claude`). `--only <questions>` réduit aux questions que le changement touche.

2. **Dire ce coût et attendre l'accord**, sauf s'il a déjà été donné pour cette évaluation. L'ensemble complet prend environ un quart d'heure.

3. **Lancer** la même commande avec `--lancer`, en arrière-plan. La référence est `origin/dev` ; avant une promotion, `--ref origin/main`.

4. **Lire le rapport en entier**, puis les réponses des contrôles qui baissent. Un contrôle plus bas sur deux passages est un doute, pas une preuve : le script rejoue de lui-même les questions douteuses. Dans la PR, donner les contrôles qui bougent dans les deux sens, pas seulement la moyenne.

Aucune requête ne part vers Open-Meteo.
