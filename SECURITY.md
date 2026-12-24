# Security policy

*[Version française plus bas](#politique-de-sécurité).*

## Reporting a vulnerability

Please report it privately, not in a public issue: **[Report a vulnerability](https://github.com/qdonnars/ohmywind/security/advisories/new)** (GitHub, "Security" tab). Write in English or French.

Useful to have: what is affected, the steps to reproduce, and what someone could do with it.

**What to expect.** One volunteer maintains OhMyWind. You should get a first answer within a week, sometimes two in summer. How long a fix takes depends on how serious it is: you will be told what is planned, and when it is online. You will be credited in the advisory if you wish. There is no bounty.

## What is covered

- the site `ohmywind.fr` and the Android and iOS apps;
- the server `mcp.ohmywind.fr` (REST API and MCP endpoint);
- the code of this repository, on `main` and `dev`. Only the version in production receives fixes.

Out of scope: flaws in the services we rely on (Open-Meteo, Hugging Face, Cloudflare, GitHub), to be reported to them.

Please test on a [local copy](CONTRIBUTING.md) rather than on the public server: it is a small shared machine that sailors use. No load tests, and no access to other people's data.

A wrong wind, tide or current is not a vulnerability, but we want to know: [open an issue](https://github.com/qdonnars/ohmywind/issues/new/choose).

---

# Politique de sécurité

## Signaler une faille

Merci de la signaler en privé, pas dans un ticket public : **[signaler une faille](https://github.com/qdonnars/ohmywind/security/advisories/new)** (GitHub, onglet « Security »). En français ou en anglais.

Ce qui aide : ce qui est touché, les étapes pour reproduire, et ce que quelqu'un pourrait en faire.

**À quoi vous attendre.** Une seule personne, bénévole, s'occupe d'OhMyWind. Vous devriez avoir une première réponse sous une semaine, parfois deux en été. Le délai de correction dépend de la gravité : nous vous dirons ce qui est prévu, puis quand c'est en ligne. Vous serez cité dans l'avis de sécurité si vous le souhaitez. Il n'y a pas de récompense.

## Ce qui est concerné

- le site `ohmywind.fr` et les applications Android et iOS ;
- le serveur `mcp.ohmywind.fr` (API et serveur MCP) ;
- le code de ce dépôt, sur `main` et `dev`. Seule la version en production reçoit des correctifs.

Hors sujet : les failles des services que nous utilisons (Open-Meteo, Hugging Face, Cloudflare, GitHub), à leur signaler directement.

Merci d'essayer sur une [copie locale](CONTRIBUTING.md) plutôt que sur le serveur public : c'est une petite machine partagée, dont des marins se servent. Pas d'essai de charge, pas d'accès aux données d'autrui.

Un vent, une marée ou un courant faux n'est pas une faille, mais nous voulons le savoir : [ouvrez un ticket](https://github.com/qdonnars/ohmywind/issues/new/choose).
