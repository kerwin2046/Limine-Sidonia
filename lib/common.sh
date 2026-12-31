#!/usr/bin/env bash
# Shared paths, errors, and sandbox-safe host detection.

SIDONIA_VERSION=0.1.0
STATE_ROOT="${SIDONIA_STATE_ROOT:-/var/lib/limine-sidonia}"
ASSET_ROOT="${SIDONIA_ASSET_ROOT:-/usr/local/share/limine-sidonia/themes}"
COMMAND_PATH="${SIDONIA_COMMAND_PATH:-/usr/local/bin/limine-sidonia}"
HOOK_DIR="${SIDONIA_HOOK_DIR:-/etc/boot/hooks/post.d}"
DEFAULT_LIMINE="${SIDONIA_DEFAULT_LIMINE:-/etc/default/limine}"
INSTALLED_LIB="${SIDONIA_INSTALLED_LIB:-/usr/local/share/limine-sidonia/lib}"

sidonia_die() {
    printf 'limine-sidonia: %s\n' "$*" >&2
    return 1
}

sidonia_require_root() {
    if test "${SIDONIA_SKIP_ROOT_CHECK:-0}" != 1 && test "${EUID:-$(id -u)}" -ne 0; then
        sidonia_die "this command modifies the boot partition; run with sudo"
    fi
}

sidonia_load_state() {
    local FILE="$STATE_ROOT/config"
    test -f "$FILE" || return 1
    # State is root-owned key=value data; never source it as shell code.
    THEME="$(awk -F= '$1=="THEME" {print substr($0, index($0,"=")+1); exit}' "$FILE")"
    PROFILE="$(awk -F= '$1=="PROFILE" {print substr($0, index($0,"=")+1); exit}' "$FILE")"
    RESOLUTION="$(awk -F= '$1=="RESOLUTION" {print substr($0, index($0,"=")+1); exit}' "$FILE")"
    test -n "${ESP:-}" || ESP="$(awk -F= '$1=="ESP" {print substr($0, index($0,"=")+1); exit}' "$FILE")"
    test -n "${CONFIG:-}" || CONFIG="$(awk -F= '$1=="CONFIG" {print substr($0, index($0,"=")+1); exit}' "$FILE")"
    REENROLL_MODE="${REENROLL_MODE:-$(awk -F= '$1=="REENROLL_MODE" {print substr($0, index($0,"=")+1); exit}' "$FILE")}"
    REENROLL_COMMAND="${REENROLL_COMMAND:-$(awk -F= '$1=="REENROLL_COMMAND" {print substr($0, index($0,"=")+1); exit}' "$FILE")}"
}

sidonia_detect_layout() {
    ESP="${ESP:-${SIDONIA_ESP:-}}"
    CONFIG="${CONFIG:-${SIDONIA_CONFIG:-}}"

    if test -z "$ESP" && test -n "$CONFIG"; then
        case "$CONFIG" in
            /boot/*) ESP=/boot ;;
            /boot/efi/*) ESP=/boot/efi ;;
            /efi/*) ESP=/efi ;;
        esac
    fi
    if test -z "$ESP" && test -f "$DEFAULT_LIMINE"; then
        local configured
        configured="$(awk -F= '/^[[:space:]]*ESP_PATH=/ {v=$2; gsub(/["[:space:]]/, "", v); print v; exit}' "$DEFAULT_LIMINE")"
        test -z "$configured" || ESP="$configured"
    fi
    if test -z "$ESP" && test "${SIDONIA_SKIP_ROOT_CHECK:-0}" = 1; then
        sidonia_die "explicit SIDONIA_ESP and SIDONIA_CONFIG are required in test sandbox mode"
    fi
    if test -z "$ESP"; then
        local candidate
        for candidate in /boot/efi /efi /boot; do
            if test -d "$candidate" && findmnt -n -o FSTYPE "$candidate" 2>/dev/null | grep -qi '^vfat$'; then
                ESP="$candidate"
                break
            fi
        done
    fi
    test -n "$ESP" || { sidonia_die "could not detect the FAT EFI system partition; use --esp"; return 1; }
    ESP="$(realpath -m -- "$ESP")"
    test -d "$ESP" || { sidonia_die "ESP directory does not exist: $ESP"; return 1; }

    if test -z "$CONFIG"; then
        local candidates=() found
        for found in "$ESP/limine.conf" "$ESP/boot/limine.conf" "$ESP/EFI/limine/limine.conf"; do
            test -f "$found" && candidates+=("$found")
        done
        if test "${#candidates[@]}" -ne 1; then
            sidonia_die "expected one limine.conf on $ESP, found ${#candidates[@]}; use --config"
            return 1
        fi
        CONFIG="${candidates[0]}"
    fi
    CONFIG="$(realpath -m -- "$CONFIG")"
    test -f "$CONFIG" || { sidonia_die "Limine config does not exist: $CONFIG"; return 1; }
    case "$CONFIG" in
        "$ESP"/*) ;;
        *) sidonia_die "Limine config must be inside the selected ESP: $CONFIG"; return 1 ;;
    esac
    case "$CONFIG" in
        "$ESP/limine.conf"|"$ESP/boot/limine.conf"|"$ESP/EFI/limine/limine.conf") ;;
        *) sidonia_die "unsupported config location for boot(): resources: $CONFIG"; return 1 ;;
    esac
    RESOURCE_PREFIX="boot():/limine-sidonia/$THEME"
}

sidonia_validate_profile() {
    local SOURCE=$1 PROFILE=$2 FONT_STEM
    test -f "$SOURCE/theme.conf" || { sidonia_die "theme metadata missing: $SOURCE/theme.conf"; return 1; }
    test -f "$SOURCE/$PROFILE.png" || { sidonia_die "wallpaper missing: $SOURCE/$PROFILE.png"; return 1; }
    test -f "$SOURCE/SHA256SUMS" || { sidonia_die "theme checksums missing: $SOURCE/SHA256SUMS"; return 1; }
    (cd -- "$SOURCE" && sha256sum --quiet -c SHA256SUMS) || {
        sidonia_die "theme asset checksum validation failed: $SOURCE"
        return 1
    }
}
