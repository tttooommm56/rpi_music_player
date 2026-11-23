#!/usr/bin/env bash
# Installation du lecteur et du convertisseur sur Raspberry Pi OS Lite (F13).
# Idempotent. Usage : sudo ./deploy/install.sh [--with-ytdlp-timer]
set -euo pipefail

APP_USER="pi"
PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DEPLOY_DIR="$PROJECT_DIR/deploy"
UNIT_DIR="/etc/systemd/system"
POLKIT_RULE="/etc/polkit-1/rules.d/49-musicplayer-poweroff.rules"
BOOT_CONFIG="/boot/firmware/config.txt"
WITH_YTDLP_TIMER=0

PACKAGES=(python3-pygame python3-evdev python3-gpiozero python3-lgpio
          python3-mutagen python3-numpy ffmpeg fonts-dejavu-core pipx polkitd)

log() { printf '==> %s\n' "$*"; }
warn() { printf 'ATTENTION : %s\n' "$*" >&2; }
die() { printf 'ERREUR : %s\n' "$*" >&2; exit 1; }

for arg in "$@"; do
    case "$arg" in
        --with-ytdlp-timer) WITH_YTDLP_TIMER=1 ;;
        *) die "option inconnue : $arg" ;;
    esac
done

[ "$(id -u)" -eq 0 ] || die "exécuter avec sudo : sudo $0"
id "$APP_USER" >/dev/null 2>&1 || die "l'utilisateur $APP_USER n'existe pas"
USER_HOME="$(getent passwd "$APP_USER" | cut -d: -f6)"

# 1. Paquets
log "Installation des paquets"
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y "${PACKAGES[@]}"

# 2. yt-dlp (pipx, pour l'utilisateur pi)
if [ -x "$USER_HOME/.local/bin/yt-dlp" ]; then
    log "yt-dlp déjà installé"
else
    log "Installation de yt-dlp"
    runuser -u "$APP_USER" -- env HOME="$USER_HOME" pipx install yt-dlp
fi

# 3. Dossiers (chemins lus dans config.toml)
read_path() {
    python3 - "$PROJECT_DIR/config.toml" "$1" "$2" <<'PY'
import sys, tomllib
with open(sys.argv[1], "rb") as f:
    print(tomllib.load(f).get("paths", {}).get(sys.argv[2], sys.argv[3]))
PY
}
INBOX="$(read_path inbox "$USER_HOME/inbox")"
MUSIC="$(read_path music "$USER_HOME/music")"
STATE_DIR="$(read_path state_dir "$USER_HOME/.local/state/musicplayer")"
log "Création de $INBOX, $MUSIC et $STATE_DIR"
for dir in "$INBOX" "$MUSIC" "$STATE_DIR"; do
    install -d -o "$APP_USER" -g "$APP_USER" "$dir"
done

# 4. Groupes
for group in video input gpio audio; do
    if getent group "$group" >/dev/null; then
        usermod -aG "$group" "$APP_USER"
    else
        warn "groupe $group introuvable"
    fi
done

# 5. Vérification de la configuration matérielle (sans modification)
if [ ! -f "$BOOT_CONFIG" ]; then
    warn "$BOOT_CONFIG introuvable, configuration matérielle non vérifiée"
else
    grep -Eq '^\s*dtparam=audio=on' "$BOOT_CONFIG" \
        || warn "dtparam=audio=on absent de $BOOT_CONFIG (pas de son sur la prise jack)"
    grep -Eiq '^\s*dtoverlay=.*(ili9341|piscreen|waveshare|tft|mipi|fbtft)' "$BOOT_CONFIG" \
        || warn "aucun overlay d'écran SPI reconnu dans $BOOT_CONFIG (/dev/fb1 absent ?)"
fi

# 6. Unités systemd
install_unit() {
    local src="$1" dest="$UNIT_DIR/$(basename "$1")" tmp
    tmp="$(mktemp)"
    sed "s#@PROJECT_DIR@#$PROJECT_DIR#g" "$src" > "$tmp"
    if ! cmp -s "$tmp" "$dest"; then
        install -m 644 "$tmp" "$dest"
        CHANGED_UNITS+=("$(basename "$dest")")
    fi
    rm -f "$tmp"
}

CHANGED_UNITS=()
log "Installation des unités systemd"
install_unit "$DEPLOY_DIR/musicplayer.service"
install_unit "$DEPLOY_DIR/musicconverter.service"

# 7. Extinction sans mot de passe (polkit)
if ! cmp -s "$DEPLOY_DIR/49-musicplayer-poweroff.rules" "$POLKIT_RULE"; then
    log "Installation de la règle polkit d'extinction"
    install -D -m 644 "$DEPLOY_DIR/49-musicplayer-poweroff.rules" "$POLKIT_RULE"
fi

if [ "$WITH_YTDLP_TIMER" -eq 1 ]; then
    install_unit "$DEPLOY_DIR/ytdlp-update.service"
    install_unit "$DEPLOY_DIR/ytdlp-update.timer"
fi

systemctl daemon-reload
for unit in musicplayer musicconverter; do
    systemctl enable "$unit.service"
    if systemctl is-active --quiet "$unit.service" \
        && printf '%s\n' "${CHANGED_UNITS[@]:-}" | grep -qx "$unit.service"; then
        systemctl restart "$unit.service"
    else
        systemctl start "$unit.service"
    fi
done
[ "$WITH_YTDLP_TIMER" -eq 1 ] && systemctl enable --now ytdlp-update.timer

# 8. SFTP (SSH)
if systemctl is-active --quiet ssh; then
    log "Service ssh actif (SFTP disponible)"
else
    warn "service ssh inactif : sudo systemctl enable --now ssh"
fi

log "Terminé. Un redémarrage est recommandé (nouveaux groupes) : sudo reboot"
