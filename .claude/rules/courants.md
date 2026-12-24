---
paths:
  - "packages/data-adapters/src/openwind_data/currents/**"
  - "packages/data-adapters/tests/currents/**"
  - "docs/courants.md"
---

# Courants : ce qui ne se négocie pas

La cascade, les seuils et l'ordre des preuves sont dans `docs/courants.md` : le lire avant de changer quoi que ce soit ici, et le tenir à jour.

- **La valeur la plus proche du réel, avec un avertissement, plutôt que rien.** Seules les zones documentées comme inconnues restent vides. La seule erreur dangereuse est le mauvais sens.
- **Ne jamais modifier une donnée brute** : ni facteur, ni lissage, ni correction d'une source. Un recalcul à nous est permis s'il est nommé comme tel.
- **Juger un courant sur la force des pointes, l'heure et le sens, séparément.** L'erreur moyenne cache une amplitude fausse.
- **Deux confiances distinctes**, la force et les heures de renverse. Jamais une note unique.
- **Sans comparaison, confiance à la source** : pas d'avertissement sans preuve, et une maille large n'en est pas une.
- **La référence est la source officielle bien reproduite** (SHOM, BSH). Un site internet ne la juge pas. La confiance baisse quand deux sources de confiance se contredisent.
- Un changement se prouve sur les vrais atlas : `uv run pytest -m real_atlas` dans `packages/data-adapters`, pas seulement sur les extraits de test.
