#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0

export LC_ALL=C
umask 077
fail() { printf 'limine-sidonia: %s\n' "$*" >&2; exit 1; }
usage_error() { printf 'limine-sidonia: %s\n' "$*" >&2; exit 2; }

# A staging root redirects *all* system paths together for offline testing.
ROOT=${SIDONIA_ROOT:-}
if [[ -n $ROOT ]]; then
    [[ $ROOT == /* && $ROOT != / && -d $ROOT && $(realpath -- "$ROOT") == "$ROOT" ]] || fail 'invalid staging root'
fi
STATE_ROOT=${SIDONIA_STATE_ROOT:-$ROOT/var/lib/limine-sidonia}
HOOK_DIR=${SIDONIA_HOOK_DIR:-$ROOT/etc/boot/hooks/post.d}
HOOK=$HOOK_DIR/85-limine-sidonia
DEFAULT_LIMINE=${SIDONIA_DEFAULT_LIMINE:-$ROOT/etc/default/limine}
COMMAND_PATH=${SIDONIA_COMMAND_PATH:-$ROOT/usr/local/bin/limine-sidonia}
RUNTIME=$ROOT/usr/local/share/limine-sidonia
ASSET_ROOT=${SIDONIA_ASSET_ROOT:-$SIDONIA_SOURCE/themes}
GENERATOR=$ROOT/usr/bin/limine-entry-tool
ESP=${SIDONIA_ESP:-}
CONFIG=${SIDONIA_CONFIG:-}
ADAPTER=${SIDONIA_REENROLL_COMMAND:-}

safe_path() {
    [[ $1 == "$ROOT"/* && $1 != / && $1 != *[$'\n\r\t']* && $(realpath -m -- "$1") == "$1" ]] || fail "unsafe path: $1"
}

lock_manager() {
    [[ -n $ROOT || $EUID == 0 ]] || fail 'run this command with sudo'
    safe_path "$STATE_ROOT/lock"
    safe_path "$STATE_ROOT/original"
    safe_path "$STATE_ROOT/backups"
    safe_path "$HOOK_DIR"
    safe_path "$RUNTIME"
    safe_path "$(dirname -- "$COMMAND_PATH")"
    if [[ -x $GENERATOR && $cmd != hook ]]; then
        safe_path "$ROOT/run/lock/boot-partition.lock"
        mkdir -p "$ROOT/run/lock"
        exec 8>>"$ROOT/run/lock/boot-partition.lock"
        flock -n 8 || fail 'boot partition is busy'
    fi
    mkdir -p -- "$STATE_ROOT"
    chmod 711 "$STATE_ROOT"
    exec 9>>"$STATE_ROOT/lock"
    flock -n 9 || fail 'another theme operation is running'
}

# Do not evaluate arbitrary shell from generator settings.
setting() {
    [[ -f $DEFAULT_LIMINE ]] || return 0
    awk -v key="$1" '$0 ~ "^[ \t]*(export[ \t]+)?" key "[ \t]*=" {
        sub(/^[^=]*=[ \t]*/, ""); sub(/[ \t]+#.*/, ""); gsub(/[\042\047 \t]/, ""); val=$0
    } END {print val}' "$DEFAULT_LIMINE"
}

sidonia_detect_layout() {
    local path configured
    local -a candidates=()
    configured=$(setting ESP_PATH)
    if [[ -z $ESP && -n $configured ]]; then ESP=$ROOT$configured; fi
    if [[ -z $ESP ]]; then
        for path in "$ROOT/boot/efi" "$ROOT/efi" "$ROOT/boot"; do
            if [[ $CONFIG && $CONFIG != "$path"/* ]]; then continue; fi
            if [[ $(findmnt -n -o FSTYPE -M "$path" 2>/dev/null) == vfat ]]; then candidates+=("$path"); fi
        done
        ((${#candidates[@]} == 1)) || fail 'missing or ambiguous FAT ESP; specify --esp and --config'
        ESP=${candidates[0]}
    fi
    safe_path "$ESP"
    [[ -d $ESP ]] || fail "missing ESP: $ESP"
    if [[ -z $ROOT ]]; then
        [[ $(findmnt -n -o FSTYPE -M "$ESP") == vfat ]] || fail 'ESP is not a mounted FAT filesystem'
    fi
    candidates=()
    for path in "$ESP"/EFI/*/limine.conf "$ESP"/boot/limine/limine.conf "$ESP"/boot/limine.conf "$ESP"/limine/limine.conf "$ESP"/limine.conf; do
        [[ -f $path ]] && candidates+=("$path")
    done
    if [[ -z $CONFIG ]]; then
        ((${#candidates[@]} == 1)) || fail 'missing or ambiguous limine.conf on ESP; specify --config'
        CONFIG=${candidates[0]}
    fi
    safe_path "$CONFIG"
    [[ -f $CONFIG && $CONFIG == "$ESP"/* ]] || fail 'config must be on selected ESP'
    case ${CONFIG#"$ESP/"} in
        limine.conf|boot/limine.conf|boot/limine/limine.conf|limine/limine.conf|EFI/limine/limine.conf|EFI/BOOT/limine.conf) ;;
        *) fail 'unsupported config location on ESP' ;;
    esac
    if [[ -n $SAVED_CONFIG && ( $CONFIG != "$SAVED_CONFIG" || $ESP != "$SAVED_ESP" ) ]]; then
        fail 'cannot switch ESP/config while a theme is active'
    fi
    # An explicit path resolves discovery uncertainty, not firmware precedence.
    # A subsequent generator run may have created a higher-priority file.
    for path in "${candidates[@]}"; do
        if [[ $path == "$CONFIG" ]]; then
            # We cannot infer the running EFI application's directory from
            # the alphabetical order of EFI/* on a mounted ESP.
            if [[ $path == "$ESP"/EFI/* ]]; then continue; fi
            break
        fi
        if [[ $CONFIG == "$ESP"/EFI/* && $path != "$ESP"/EFI/* ]]; then break; fi
        fail "ambiguous ESP: $path may shadow $CONFIG"
    done
    if [[ -x $GENERATOR && $CONFIG == "$ESP/limine.conf" ]]; then
        [[ ! $configured || $ROOT$configured == "$ESP" ]] || fail 'generator ESP mismatch'
    fi
    ASSETS=$ESP/limine-sidonia
    safe_path "$ASSETS"
    if [[ -e $ASSETS ]]; then
        [[ -f $ASSETS/.owner && $(<"$ASSETS/.owner") == limine-sidonia-v1 ]] || fail "unmanaged ESP directory: $ASSETS"
        safe_path "$ASSETS/red-sector"
    fi
    sidonia_validate_config "$CONFIG"
    grep -qE '^[[:blank:]]*/[^/]' "$CONFIG" || fail 'no boot entries in selected config'
}

configure_enrollment() {
    local enabled secure=0 file
    enabled=$(setting ENABLE_ENROLL_LIMINE_CONFIG)
    if [[ -z $ROOT ]]; then
        for file in /sys/firmware/efi/efivars/SecureBoot-*; do
            [[ -f $file ]] || continue
            secure=$(od -An -j4 -N1 -tu1 "$file" | tr -d ' ')
        done
    fi
    if [[ $ADAPTER ]]; then
        safe_path "$ADAPTER"
        [[ -f $ADAPTER && -x $ADAPTER ]] || fail 'missing enrollment adapter'
    elif [[ $secure != 0 || ( $enabled && $enabled != no ) ]]; then
        fail 'Secure Boot or config enrollment requires an explicit --reenroll-command adapter'
    elif [[ -x $HOOK_DIR/90-limine-enroll-config ]]; then
        # The stock generator may ship an unconditional post hook, even with
        # enrollment off. Only recognize the unchanged distribution loader.
        if [[ ! $HOOK_DIR/90-limine-enroll-config -ef $ROOT/usr/bin/limine-enroll-config ||
              $CONFIG != "$ESP/limine.conf" ]] ||
            ! cmp -s "$ROOT/usr/share/limine/BOOTX64.EFI" "$ESP/EFI/limine/limine_x64.efi"; then
            fail 'cannot establish enrollment status; supply --reenroll-command'
        fi
    fi
}

sidonia_reenroll() {
    [[ -n $ADAPTER ]] || return 0
    SIDONIA_CONFIG=$CONFIG SIDONIA_ESP=$ESP "$ADAPTER" 8>&- 9>&-
}

validate_assets() {
    local source=$1 profile digest
    [[ -f $source/theme.conf && -f $source/SHA256SUMS ]] || fail "missing theme metadata or checksums: $source"
    for profile in 720p 1080p 1440p; do
        [[ -f $source/$profile.png && ! -L $source/$profile.png ]] || fail 'missing wallpaper'
        digest=$(sha256sum < "$source/$profile.png")
        grep -Fxq "${digest%% *}  $profile.png" "$source/SHA256SUMS" || fail "wallpaper checksum mismatch: $profile"
    done
}
