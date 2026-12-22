---
name: mcp-smoke
description: Tester en direct le serveur MCP OhMyWind par un sous-agent, sur le trajet Marseille → Porquerolles avec de vraies données. Argument facultatif, `local` (défaut), `dev`, `prod` ou une URL.
argument-hint: "[local|dev|prod|URL]"
disable-model-invocation: true
---

# Test en direct du serveur MCP

Toujours déléguer à un sous-agent `general-purpose`, pour garder les réponses brutes hors de la conversation.

## Cible

- vide ou `local` : `packages/mcp-core/scripts/run_local.py` du worktree courant, en stdio
- `dev` : `https://mcp-dev.ohmywind.fr/mcp`
- `prod` : `https://mcp.ohmywind.fr/mcp`
- une URL : cette URL
- autre chose : demander

Sur une cible distante, utiliser le SDK Python `mcp` en `streamable-http`. Après un déploiement, vérifier d'abord que le nouveau code est servi : `sync-hf-space.yml` n'est vert que lorsque le Space sert le commit.

## Scénario

Départ demain matin, heure locale, avec décalage horaire (calculer la date, ne pas l'écrire en dur), `cruiser_40ft`.

1. La liste des outils est exactement celle de `docs/architecture.md`.
2. `list_boat_archetypes` : autant d'entrées que de fichiers dans `routing/polars/*.json`.
3. `get_marine_forecast` devant Marseille, sans modèle : vent en nœuds, données non vides, premier modèle AROME.
4. `plan_passage` en départ imposé : tronçons non vides, modèle résolu en un vrai nom, arrivée après le départ, niveau de 1 à 5 égal au maximum du vent et de la mer.
5. `plan_passage` avec `latest_departure` : plusieurs départs, sans classement chiffré.
6. `get_tidal_stream` au Goulet de Brest : renverses et courants présents.
7. Un départ au-delà de l'horizon d'AROME avec ce modèle imposé : erreur claire qui nomme le modèle.
8. Si un avertissement de vent sort, il donne une plage, pas un seul chiffre.

## Rapport

Moins de 300 mots : réussite ou échec par point, modèle résolu, distance, arrivée, niveau. Toute anomalie en tête, jamais noyée dans un « tout va bien ». En cas d'échec sur une cible distante, demander les journaux du Space : ils expliquent les erreurs que le client voit opaques.

Un 429 d'Open-Meteo en local vient souvent d'un banc lancé le même jour depuis la même adresse. Se rabattre sur `dev`.
