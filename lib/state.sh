#!/usr/bin/env bash
# State snapshots and transactional theme activation.

sidonia_write_state() {
    local DEST=$1
    umask 077
    {
        printf 'THEME=%s\n' "$THEME"
        printf 'PROFILE=%s\n' "$PROFILE"
        printf 'RESOLUTION=%s\n' "$RESOLUTION"
        printf 'ESP=%s\n' "$ESP"
        printf 'CONFIG=%s\n' "$CONFIG"
        printf 'RESOURCE_PREFIX=%s\n' "$RESOURCE_PREFIX"
        printf 'REENROLL_MODE=%s\n' "${REENROLL_MODE:-none}"
        printf 'REENROLL_COMMAND=%s\n' "${REENROLL_COMMAND:-}"
    } > "$DEST"
    chmod 0600 "$DEST"
}

sidonia_copy_assets() {
    local SOURCE="$ASSET_ROOT/$THEME"
    local DEST="$ESP/limine-sidonia/$THEME"
    local STAGE="$ESP/limine-sidonia/.${THEME}.new.$$"

    sidonia_validate_profile "$SOURCE" "$PROFILE" || return 1
    mkdir -p -- "$ESP/limine-sidonia" || return 1
    rm -rf -- "$STAGE"
    mkdir -p -- "$STAGE" || return 1
    cp -R -- "$SOURCE/." "$STAGE/" || { rm -rf -- "$STAGE"; return 1; }
    if test -e "$DEST"; then
        rm -rf -- "$DEST.old.$$"
        mv -- "$DEST" "$DEST.old.$$" || { rm -rf -- "$STAGE"; return 1; }
    fi
    if ! mv -- "$STAGE" "$DEST"; then
        test ! -e "$DEST.old.$$" || mv -- "$DEST.old.$$" "$DEST"
        rm -rf -- "$STAGE"
        return 1
    fi
    rm -rf -- "$DEST.old.$$"
}

sidonia_atomic_install() {
    local SOURCE=$1 DEST=$2 TEMP
    TEMP="$DEST.sidonia-new.$$"
    if test "${SIDONIA_TEST_FAIL:-}" = rename; then
        rm -f -- "$TEMP"
        sidonia_die "injected rename failure"
        return 1
    fi
    cp -- "$SOURCE" "$TEMP" || return 1
    chmod --reference="$DEST" "$TEMP" 2>/dev/null || chmod 0644 "$TEMP"
    chown --reference="$DEST" "$TEMP" 2>/dev/null || true
    sync -- "$TEMP" 2>/dev/null || true
    mv -f -- "$TEMP" "$DEST" || { rm -f -- "$TEMP"; return 1; }
    sync -- "$DEST" 2>/dev/null || true
}

sidonia_save_appearance() {
    local BACKUP=$1
    mkdir -p -- "$BACKUP"
    cp -p -- "$CONFIG" "$BACKUP/config.before"
    sidonia_extract_appearance "$CONFIG" "$BACKUP/appearance.conf"
    if test -f "$STATE_ROOT/config"; then
        cp -p -- "$STATE_ROOT/config" "$BACKUP/state.before"
    fi
}

sidonia_activate() {
    local NEW_THEME=$1 NEW_PROFILE=$2 NEW_RESOLUTION=$3 RECORD_ROLLBACK=${4:-yes}
    local OLD_CONFIG OLD_STATE="" BACKUP_DIR="" MERGED ENTRY_BEFORE ENTRY_AFTER
    local DEST_EXISTED=0 OLD_ASSETS="" SUCCESS=0

    THEME="$NEW_THEME"
    PROFILE="$NEW_PROFILE"
    RESOLUTION="$NEW_RESOLUTION"
    sidonia_detect_layout || return 1
    RESOURCE_PREFIX="boot():/limine-sidonia/$THEME"
    mkdir -p -- "$STATE_ROOT/backups"

    OLD_CONFIG="$(mktemp "$STATE_ROOT/config.before.XXXXXX")"
    cp -p -- "$CONFIG" "$OLD_CONFIG"
    if test -f "$STATE_ROOT/config"; then
        OLD_STATE="$(mktemp "$STATE_ROOT/state.before.XXXXXX")"
        cp -p -- "$STATE_ROOT/config" "$OLD_STATE"
    fi
    if test "$RECORD_ROLLBACK" = yes; then
        BACKUP_DIR="$STATE_ROOT/backups/$(date +%Y%m%d-%H%M%S).$$"
        sidonia_save_appearance "$BACKUP_DIR" || { rm -f -- "$OLD_CONFIG" "$OLD_STATE"; return 1; }
    fi
    ENTRY_BEFORE="$(sidonia_entry_digest "$CONFIG")"

    if ! sidonia_copy_assets; then
        rm -f -- "$OLD_CONFIG" "$OLD_STATE"
        test -z "$BACKUP_DIR" || rm -rf -- "$BACKUP_DIR"
        return 1
    fi
    MERGED="$(mktemp "$STATE_ROOT/merged.XXXXXX")"
    if ! sidonia_merge_config "$CONFIG" "$MERGED" "$ASSET_ROOT/$THEME/theme.conf" \
        "$PROFILE" "$RESOLUTION" "$RESOURCE_PREFIX"; then
        rm -f -- "$MERGED" "$OLD_CONFIG" "$OLD_STATE"
        test -z "$BACKUP_DIR" || rm -rf -- "$BACKUP_DIR"
        return 1
    fi
    ENTRY_AFTER="$(sidonia_entry_digest "$MERGED")"
    test "$ENTRY_BEFORE" = "$ENTRY_AFTER" || {
        sidonia_die "internal error: boot entry digest changed"
        rm -f -- "$MERGED" "$OLD_CONFIG" "$OLD_STATE"
        return 1
    }

    if ! sidonia_atomic_install "$MERGED" "$CONFIG"; then
        cp -p -- "$OLD_CONFIG" "$CONFIG"
        rm -f -- "$MERGED" "$OLD_CONFIG" "$OLD_STATE"
        test -z "$BACKUP_DIR" || rm -rf -- "$BACKUP_DIR"
        return 1
    fi
    rm -f -- "$MERGED"

    sidonia_write_state "$STATE_ROOT/config"
    if test -n "$BACKUP_DIR"; then
        printf '%s\n' "$BACKUP_DIR" > "$STATE_ROOT/last-backup"
        chmod 0600 "$STATE_ROOT/last-backup"
    fi
    rm -f -- "$OLD_CONFIG" "$OLD_STATE"
    printf 'Applied %s (%s%s) to %s\n' "$THEME" "$PROFILE" \
        "${RESOLUTION:+ at $RESOLUTION}" "$CONFIG"
}
