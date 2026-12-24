---
name: archetype-bench
description: Relire le contrat du domaine voile (archétypes, polaires, score de complexité, état de la mer, modèles météo) avant de toucher à `packages/data-adapters/src/openwind_data/routing/`, à `adapters/openmeteo.py` ou à un appelant de `plan_passage`. À utiliser de soi-même au début de tout changement de calcul de passage.
---

# Contrat du domaine voile

Les règles générales sont dans `CLAUDE.md` (« Règles du moteur »). Ici, ce qui se casse sans qu'on le voie. Les seuils et les listes ne sont pas recopiés : lire la source.

| Sujet | Source |
|---|---|
| Archétypes et bornes du moteur | `routing/archetypes.py`, une polaire par fichier dans `routing/polars/` |
| Bandes de vent, niveaux, avertissements | `routing/complexity.py` |
| Bandes et noms de la mer, clapot, vent contre courant | `routing/sea_state.py` |
| Codes et gabarits des avertissements | `routing/notices.py` |
| Modèles, portée, repli | `adapters/openmeteo.py` (`AUTO_FALLBACK_CHAIN`, `AUTO_REACH_HOURS`) |
| Ce que le calcul fait et ne fait pas | `packages/web/src/content/methodologie.md` |

## Invariants

- `lookup_polar(polar, tws_kn, twa_deg)` : interpolation bilinéaire, bornée aux bords de la grille. L'angle attendu est dans `[0, 180]`.
- Niveau d'un passage = `max(vent, mer)`. **Jamais de moyenne.**
- Un avertissement donne une **plage** (« 22-25 »), par `_compact_range`, jamais le seul maximum.
- Le niveau se calcule sur la valeur arrondie telle qu'affichée (`as_printed`) : le chiffre lu et le niveau ne peuvent pas se contredire.
- `sea_level` et `sea_flag` sont posés sur chaque tronçon par le moteur. Aucun client ne les recalcule.
- `Mer formée` au niveau 3 est un choix de produit, pas une erreur : les bulletins disent « agitée ».
- La correction de vagues (`use_wave_correction`) est active par défaut. La désactiver ou la régler est une décision produit.
- Un avertissement ajouté = un code dans `notices.py`, plus `plan.notice.<code>` dans les cinq langues (un test de parité le vérifie).

## Ajouter un archétype

La polaire seule ne suffit pas : l'archétype est aussi énuméré côté web (réglages du bateau, traductions) et dans des tests et des valeurs de référence. Chercher le nom d'un archétype existant dans tout le dépôt et traiter chaque occurrence.
