#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0

# Manifest entries are identifiers, never paths supplied to rm by a file.
files=(bin/limine-sidonia bin/limine-sidonia-hook lib/{config,common,state,install}.sh themes/red-sector/{theme.conf,SHA256SUMS,720p.png,1080p.png,1440p.png} LICENSE NOTICE.md)
manifest=$RUNTIME/install-manifest

managed_file() {
    local id=$1 dst=$2 src=${3:-} mode=${4:-644} sum
    if [[ -e $dst || -L $dst ]]; then
        [[ -f $dst && ! -L $dst && -f $manifest ]] || fail "not managed: $dst"
        sum=$(sha256sum < "$dst")
        grep -Fxq "${sum%% *}  $id" "$manifest" || fail "foreign or modified file: $dst"
    fi
    if [[ $src ]]; then
        replace_file "$src" "$dst" "$mode"
        sum=$(sha256sum < "$dst")
        printf '%s  %s\n' "${sum%% *}" "$id" >> "$WORK/manifest"
    elif [[ -f $dst ]]; then
        replace_file '' "$dst"
    fi
}

runtime_install() {
    local item mode dir
    validate_assets "$SIDONIA_SOURCE/themes/red-sector"
    [[ ! -L $manifest ]] || fail 'unsafe manifest'
    if [[ -d $RUNTIME && ! -f $manifest ]]; then fail "unmanaged runtime: $RUNTIME"; fi
    (umask 022; mkdir -p -- "${COMMAND_PATH%/*}" "${RUNTIME%/*}")
    make_directory "$RUNTIME"
    chmod 755 "$RUNTIME"
    for dir in bin lib themes themes/red-sector; do
        safe_path "$RUNTIME/$dir"
        make_directory "$RUNTIME/$dir"
        chmod 755 "$RUNTIME/$dir"
    done
    for item in "${files[@]}"; do
        mode=644
        if [[ $item == bin/* ]]; then mode=755; fi
        managed_file "$item" "$RUNTIME/$item" "$SIDONIA_SOURCE/$item" "$mode"
    done
    cat > "$WORK/launcher" <<'LAUNCHER'
#!/usr/bin/env bash
exec "${SIDONIA_ROOT:-}/usr/local/share/limine-sidonia/bin/limine-sidonia" "$@"
LAUNCHER
    managed_file launcher "$COMMAND_PATH" "$WORK/launcher" 755
    if [[ -x $GENERATOR && -d $HOOK_DIR && ( -z $CONFIG || $CONFIG == "$ESP/limine.conf" ) ]]; then
        managed_file hook "$HOOK" "$SIDONIA_SOURCE/bin/limine-sidonia-hook" 755
    elif [[ -f $manifest ]] && grep -q '  hook$' "$manifest"; then
        managed_file hook "$HOOK"
    fi
    replace_file "$WORK/manifest" "$manifest" 644
    ASSET_ROOT=$RUNTIME/themes
}

runtime_remove() {
    local item
    [[ -f $manifest ]] || return 0
    [[ ! -L $manifest ]] || fail 'unsafe manifest'
    if grep -q '  hook$' "$manifest"; then managed_file hook "$HOOK"; fi
    managed_file launcher "$COMMAND_PATH"
    for item in "${files[@]}"; do
        safe_path "$RUNTIME/$item"
        managed_file "$item" "$RUNTIME/$item"
    done
    replace_file '' "$manifest"
}

uninstall() {
    if [[ $yes != yes ]]; then
        [[ -t 0 ]] || usage_error 'noninteractive uninstall requires --yes'
        read -r -p "Remove theme and manager (purge recovery copies: $purge)? [y/N] " answer
        [[ $answer == [yY] ]] || exit 1
    fi
    if [[ $THEME ]]; then
        prepare_config
        if [[ $purge != yes ]]; then save_point; fi
        restore_original
        remove_assets
    elif [[ ! -f $manifest && ! -d $STATE_ROOT/original ]]; then
        fail 'no installation found'
    fi
    runtime_remove
    if [[ $purge == yes ]]; then replace_file '' "$STATE_ROOT/last-backup"; fi
}

# Only empty owned directories may disappear. The lock inode must remain stable.
finish_removal() {
    local dir
    for dir in "$RUNTIME"/{themes/red-sector,themes,lib,bin} "$RUNTIME"; do
        if [[ -d $dir ]]; then rmdir --ignore-fail-on-non-empty "$dir"; fi
    done
    if [[ $purge == yes ]]; then
        rm -rf -- "$STATE_ROOT/original" "$STATE_ROOT/backups"
        echo 'Removed theme and recovery copies.'
    else
        echo "Removed theme. Recovery files retained under $STATE_ROOT."
    fi
}
