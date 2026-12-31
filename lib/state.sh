#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0

read_selection() {
    local file=$1 key value
    THEME='' PROFILE='' RESOLUTION='' SAVED_ESP='' SAVED_CONFIG=''
    [[ -f $file ]] || return 0
    while IFS='=' read -r key value; do
        case $key in
            THEME) THEME=$value ;;
            PROFILE) PROFILE=$value ;;
            RESOLUTION) RESOLUTION=$value ;;
            ESP) SAVED_ESP=$value ;;
            CONFIG) SAVED_CONFIG=$value ;;
            REENROLL_COMMAND) ADAPTER=${ADAPTER:-$value} ;;
        esac
    done < "$file"
    [[ $THEME == red-sector && $PROFILE =~ ^(720|1080|1440)p$ && $SAVED_ESP && $SAVED_CONFIG ]] || fail 'invalid saved theme selection'
    ESP=${ESP:-$SAVED_ESP}
    CONFIG=${CONFIG:-$SAVED_CONFIG}
}

write_selection() {
    printf 'THEME=%s\nPROFILE=%s\nRESOLUTION=%s\nESP=%s\nCONFIG=%s\nREENROLL_COMMAND=%s\n' \
        "$THEME" "$PROFILE" "$RESOLUTION" "$ESP" "$CONFIG" "$ADAPTER"
}

# Each replacement is staged beside its destination, including on FAT. Register
# the inverse before moving anything. The boot config is always renamed over,
# never unlinked first. Paths in the journal are in memory, not shell input.
begin_transaction() {
    WORK=$(mktemp -d "$STATE_ROOT/.change.XXXXXXXX")
    declare -ga targets=() originals=() temps=() created_dirs=()
    committed=no enroll_started=no
    trap finish_transaction EXIT
    trap 'exit 1' INT TERM HUP
}

make_directory() {
    if [[ ! -d $1 ]]; then
        mkdir -- "$1"
        created_dirs+=("$1")
    fi
}

replace_file() {
    local src=$1 dst=$2 mode=${3:-600} old='' temp
    [[ ! -L $dst && ( ! -e $dst || -f $dst ) ]] || fail "unsafe destination: $dst"
    if [[ -f $dst ]]; then
        if [[ $src ]] && cmp -s -- "$src" "$dst" && [[ $mode != 755 || -x $dst ]]; then return 0; fi
        old=$(mktemp "$dst.old.XXXXXXXX")
        temps+=("$old")
        cp -p -- "$dst" "$old"
    fi
    if [[ $src ]]; then
        temp=$(mktemp "$dst.new.XXXXXXXX")
        temps+=("$temp")
        cp -- "$src" "$temp"
        if [[ $mode == esp ]]; then
            cmp -- "$src" "$temp"
            sync -f "$temp"
        else
            chmod "$mode" "$temp"
        fi
    fi
    targets+=("$dst"); originals+=("$old")
    if [[ $src ]]; then mv -fT -- "$temp" "$dst"; else rm -f -- "$dst"; fi
}

finish_transaction() {
    local rc=$? i failed=no
    trap - EXIT INT TERM HUP
    set +e
    if [[ $committed != yes ]]; then
        for ((i=${#targets[@]}-1; i>=0; i--)); do
            if [[ ${originals[i]} ]]; then
                if ! cmp -s -- "${originals[i]}" "${targets[i]}"; then
                    mv -fT -- "${originals[i]}" "${targets[i]}" || failed=yes
                fi
            else
                rm -f -- "${targets[i]}" || failed=yes
            fi
        done
        if [[ $enroll_started == yes ]]; then sidonia_reenroll || failed=yes; fi
        if [[ $failed == yes ]]; then
            printf 'Automatic recovery failed; do not reboot. Rescue files: %s\n' "$WORK" >&2
            exit 1
        fi
        rc=1
    fi
    rm -f -- "${temps[@]}"
    if [[ $committed != yes ]]; then
        for ((i=${#created_dirs[@]}-1; i>=0; i--)); do rmdir -- "${created_dirs[i]}"; done
    fi
    rm -rf -- "$WORK"
    if [[ $committed == yes ]]; then
        if [[ ${ASSETS:-} && ! -e $ASSETS/.owner ]]; then
            rmdir --ignore-fail-on-non-empty "$ASSETS/red-sector" "$ASSETS" 2>/dev/null || :
        fi
        if [[ $cmd == uninstall ]]; then finish_removal || rc=1; fi
    fi
    exit "$rc"
}

snapshot() {
    local dst=$1
    make_directory "$dst"
    replace_file "$WORK/config.before" "$dst/config.before"
    sidonia_extract_appearance "$WORK/config.before" "$WORK/appearance"
    replace_file "$WORK/appearance" "$dst/appearance.conf"
    if [[ -f $STATE_ROOT/config ]]; then replace_file "$STATE_ROOT/config" "$dst/state.before"; fi
}

prepare_config() {
    sidonia_detect_layout
    configure_enrollment
    cp -- "$CONFIG" "$WORK/config.before"
}

publish_config() {
    sidonia_validate_config "$WORK/next"
    sidonia_strip_appearance "$WORK/config.before" "$WORK/plain.before"
    sidonia_strip_appearance "$WORK/next" "$WORK/plain.after"
    cmp -s "$WORK/plain.before" "$WORK/plain.after" || fail 'non-appearance data changed'
    cmp -s -- "$CONFIG" "$WORK/config.before" || fail 'config changed concurrently'
    if ! cmp -s "$WORK/next" "$CONFIG"; then
        replace_file "$WORK/next" "$CONFIG" esp
        sync -f "$CONFIG"
        enroll_started=yes
        sidonia_reenroll || fail 're-enrollment failed; restoring previous configuration'
    fi
}

sidonia_activate() {
    local profile=$1 resolution=$2 record=$3 backup digest native
    local source=$ASSET_ROOT/red-sector
    prepare_config
    validate_assets "$source"
    native=$(sidonia_theme_value "$source/theme.conf" "${profile}_RESOLUTION")
    resolution=${resolution:-$native}
    [[ $resolution =~ ^[1-9][0-9]{0,4}x[1-9][0-9]{0,4}$ ]] || usage_error 'invalid resolution; use WIDTHxHEIGHT'
    if (( ${resolution%x*} < ${native%x*} || ${resolution#*x} < ${native#*x} )); then
        echo 'Warning: selected canvas exceeds requested resolution' >&2
    fi
    if [[ ! $THEME ]]; then
        if grep -Fxq "$SIDONIA_BLOCK_START" "$CONFIG"; then fail 'managed config without matching local state'; fi
        snapshot "$STATE_ROOT/original"
    fi
    if [[ $record == yes && ( $profile != "$PROFILE" || $resolution != "$RESOLUTION" ) ]]; then
        make_directory "$STATE_ROOT/backups"
        backup=$(mktemp -d "$STATE_ROOT/backups/point.XXXXXXXX")
        created_dirs+=("$backup")
        snapshot "$backup"
        printf '%s\n' "$backup" > "$WORK/pointer"
        replace_file "$WORK/pointer" "$STATE_ROOT/last-backup"
    fi
    THEME=red-sector PROFILE=$profile RESOLUTION=$resolution
    make_directory "$ASSETS"
    printf 'limine-sidonia-v1\n' > "$WORK/owner"
    replace_file "$WORK/owner" "$ASSETS/.owner" esp
    make_directory "$ASSETS/$THEME"
    replace_file "$source/$profile.png" "$ASSETS/$THEME/$profile.png" esp
    digest=$(b2sum < "$ASSETS/$THEME/$profile.png")
    sidonia_merge_config "$CONFIG" "$WORK/next" "$source/theme.conf" "$PROFILE" "$RESOLUTION" \
        "boot():/limine-sidonia/$THEME" "#${digest%% *}"
    publish_config
    write_selection > "$WORK/state"
    replace_file "$WORK/state" "$STATE_ROOT/config"
    {
        printf 'active selection: %s (%s, %s)\nconfig: %s\nESP: %s\n' "$THEME" "$PROFILE" "$RESOLUTION" "$CONFIG" "$ESP"
        if [[ -x $HOOK ]]; then echo 'update hook: installed'; else echo 'update hook: manual'; fi
        if [[ $ADAPTER ]]; then echo 'config enrollment: adapter'; else echo 'config enrollment: none requested'; fi
    } > "$WORK/status"
    replace_file "$WORK/status" "$STATE_ROOT/status" 644
    if [[ $quiet == no ]]; then
        printf 'Applied %s (%s at %s) to %s\n' "$THEME" "$PROFILE" "$RESOLUTION" "$CONFIG"
        if grep -Eiq '^[[:space:]]*(quiet:[[:space:]]*yes|timeout:[[:space:]]*0)[[:space:]]*$' "$CONFIG"; then
            echo 'Menu may be hidden by quiet/timeout; boot behavior was preserved.' >&2
        fi
    fi
}

restore_original() {
    local original=$STATE_ROOT/original/appearance.conf
    [[ -f $original ]] || fail 'missing original appearance snapshot'
    sidonia_merge_appearance "$CONFIG" "$WORK/next" "$original"
    publish_config
    replace_file '' "$STATE_ROOT/config"
    replace_file '' "$STATE_ROOT/status"
}

sidonia_rollback() {
    local backup
    [[ $THEME && -f $STATE_ROOT/last-backup ]] || fail 'no rollback snapshot'
    backup=$(<"$STATE_ROOT/last-backup")
    safe_path "$backup"
    [[ ${backup%/*} == "$STATE_ROOT/backups" && -f $backup/appearance.conf ]] || fail 'invalid rollback snapshot'
    if [[ -f $backup/state.before ]]; then
        read_selection "$backup/state.before"
        sidonia_activate "$PROFILE" "$RESOLUTION" no
    else
        prepare_config
        restore_original
        remove_assets
    fi
    replace_file '' "$STATE_ROOT/last-backup"
    echo 'Previous appearance restored; current boot entries preserved.'
}

remove_assets() {
    local profile
    [[ -f $ASSETS/.owner ]] || return 0
    for profile in 720p 1080p 1440p; do
        replace_file '' "$ASSETS/red-sector/$profile.png"
    done
    replace_file '' "$ASSETS/.owner"
}
