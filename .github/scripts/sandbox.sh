#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Quentin Donnars
#
# Ferme la machine de l'agent, juste avant de le lancer. Irréversible pour la
# durée du job : sudo disparaît à la fin.
#
#   1. Isolation : avec bubblewrap, Claude Code lance chaque commande sans vue
#      sur les autres processus. Sinon une commande lirait le jeton Claude dans
#      /proc.
#   2. Réseau : HTTPS vers les domaines ci-dessous, rien d'autre. Un nom absent
#      de la liste ne se résout pas, une adresse que ce filtre n'a pas résolue
#      lui-même est refusée.
#   3. Plus de Docker ni de sudo : rien de tout cela ne peut être défait.
#
# Limites connues : GitHub reste ouvert, la machine en a besoin, et des sites
# partagent l'adresse des nôtres derrière Cloudflare. C'est une seconde
# barrière ; la première est que ce job n'a aucun droit d'écriture.
#
# Un domaine vaut pour ses sous-domaines. Répété sur une vraie machine par
# .github/workflows/agent-sandbox.yml.
set -euo pipefail

DOMAINS=(
  # Claude, et son installation par l'action
  api.anthropic.com claude.ai downloads.claude.ai
  # GitHub : la machine elle-même, l'action, les artifacts
  github.com githubusercontent.com
  productionresultssa{0..19}.blob.core.windows.net
  # Dépendances
  registry.npmjs.org pypi.org files.pythonhosted.org
  # Ce que l'app appelle quand l'agent la regarde
  mcp-dev.ohmywind.fr open-meteo.com photon.komoot.io
  tiles.openfreemap.org tiles.openseamap.org
  tile.openstreetmap.org nominatim.openstreetmap.org
  ows.emodnet-bathymetry.eu
)

echo "::group::Outils"
sudo apt-get update -qq
sudo apt-get install -y -qq --no-install-recommends bubblewrap socat nftables dnsmasq-base
echo "::endgroup::"

# Ubuntu interdit sinon à bubblewrap de créer ses espaces isolés.
sudo sysctl -qw kernel.apparmor_restrict_unprivileged_userns=0 2>/dev/null || true
id dnsmasq &>/dev/null || sudo useradd --system dnsmasq

upstream=$({ cat /run/systemd/resolve/resolv.conf /etc/resolv.conf 2>/dev/null || true; } |
  awk '/^nameserver/ && $2 !~ /^127\./ { print $2; exit }')
[ -n "$upstream" ] || { echo "::error::serveur DNS introuvable"; exit 1; }

sudo nft -f - <<'RULES'
table inet sortie {
  set v4 { type ipv4_addr; }
  set v6 { type ipv6_addr; }
  chain out {
    type filter hook output priority 0; policy drop;
    oif lo accept
    ct state established,related accept
    # Les services de la machine. L'agent ne peut pas devenir root.
    meta skuid 0 accept
    meta skuid dnsmasq meta l4proto { tcp, udp } th dport 53 accept
    ip daddr @v4 tcp dport 443 accept
    ip6 daddr @v6 tcp dport 443 accept
    reject
  }
}
RULES

args=()
for d in "${DOMAINS[@]}"; do
  args+=("--server=/$d/$upstream" "--nftset=/$d/4#inet#sortie#v4,6#inet#sortie#v6")
done
sudo dnsmasq --no-resolv --no-hosts --listen-address=127.0.0.1 --bind-interfaces \
  --user=dnsmasq --cache-size=0 "${args[@]}"
# Souvent un lien vers un fichier que le système réécrit.
if [ -L /etc/resolv.conf ]; then sudo rm /etc/resolv.conf; fi
echo "nameserver 127.0.0.1" | sudo tee /etc/resolv.conf >/dev/null

sudo systemctl stop docker.socket docker containerd 2>/dev/null || true
sudo rm -f /etc/sudoers.d/runner

# Le job s'arrête ici si une seule protection manque.
status=0
check() {
  local what=$1
  shift
  if "$@" &>/dev/null; then echo "ok      $what"; else echo "::error::$what : non"; status=1; fi
}
reach() { curl -sS -o /dev/null -m 15 "$@"; }
not() { ! "$@"; }
isolated() { [ "$(bwrap --dev-bind / / --unshare-pid --proc /proc sh -c 'ls -d /proc/[0-9]* | wc -l')" -lt 10 ]; }
check "les commandes sont isolées" isolated
check "GitHub est joignable" reach https://api.github.com/zen
check "Claude est joignable" reach https://api.anthropic.com/
check "un site hors liste est bloqué" not reach https://example.com/
check "une adresse directe est bloquée" not reach https://1.1.1.1/
check "le DNS direct est bloqué" not bash -c 'exec 3<>/dev/tcp/8.8.8.8/53'
check "plus de sudo" not sudo -n true
check "plus de Docker" not docker info
exit "$status"
