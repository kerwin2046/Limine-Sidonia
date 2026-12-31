#!/usr/bin/env bash
# Limine global appearance parsing and idempotent managed-block merging.

SIDONIA_BLOCK_START='# >>> limine-sidonia managed block >>>'
SIDONIA_BLOCK_END='# <<< limine-sidonia managed block <<<'

sidonia_config_error() {
    printf 'limine-sidonia: %s\n' "$*" >&2
}

sidonia_validate_config() {
    local INPUT=${1:?config input is required}

    test -f "$INPUT" || {
        sidonia_config_error "config is missing: $INPUT"
        return 1
    }
    if LC_ALL=C grep -q $'\r' "$INPUT"; then
        sidonia_config_error "CRLF line endings are not supported in $INPUT"
        return 1
    fi

    awk -v start="$SIDONIA_BLOCK_START" -v end="$SIDONIA_BLOCK_END" '
        /^\// { entries = 1 }
        $0 == start {
            if (entries || started || ended || inside) {
                print "misplaced or duplicate managed block start" > "/dev/stderr"
                bad = 1
            }
            started++
            inside = 1
            next
        }
        $0 == end {
            if (!inside || entries) {
                print "managed block end without an open block" > "/dev/stderr"
                bad = 1
            }
            ended++
            inside = 0
            next
        }
        END {
            if (inside || started != ended || started > 1) bad = 1
            exit bad ? 1 : 0
        }
    ' "$INPUT" || {
        sidonia_config_error "invalid managed block in $INPUT"
        return 1
    }
}

# Emit only owned global appearance directives, retaining their original text.
sidonia_extract_appearance() {
    local INPUT=${1:?input is required}
    local OUTPUT=${2:?output is required}

    sidonia_validate_config "$INPUT" || return 1
    awk '
        function option_name(line,   name) {
            if (match(line, /^[A-Za-z_][A-Za-z0-9_]*[[:space:]]*:/)) {
                name = substr(line, 1, RLENGTH - 1)
                sub(/[[:space:]]*$/, "", name)
                return tolower(name)
            }
            return ""
        }
        function owned(name) {
            return name == "wallpaper" || name == "wallpaper_style" ||
                name == "backdrop" || name == "interface_resolution" ||
                name == "interface_branding" || name == "interface_branding_colour" ||
                name == "interface_branding_color" || name == "interface_help_hidden" ||
                name == "interface_help_colour" || name == "interface_help_color" ||
                name == "interface_help_colour_bright" || name == "interface_help_color_bright" ||
                name == "term_font" || name == "term_font_size" ||
                name == "term_font_scale" || name == "term_font_spacing" ||
                name == "term_palette" || name == "term_palette_bright" ||
                name == "term_background" || name == "term_foreground" ||
                name == "term_background_bright" || name == "term_foreground_bright" ||
                name == "term_margin" || name == "term_margin_gradient"
        }
        /^\// { entries = 1 }
        $0 == "# >>> limine-sidonia managed block >>>" { inside = 1; next }
        $0 == "# <<< limine-sidonia managed block <<<" { inside = 0; next }
        !entries && !inside && owned(option_name($0)) { print }
    ' "$INPUT" > "$OUTPUT"
}

sidonia_strip_appearance() {
    local INPUT=${1:?input is required}
    local OUTPUT=${2:?output is required}

    sidonia_validate_config "$INPUT" || return 1
    awk '
        function option_name(line,   name) {
            if (match(line, /^[A-Za-z_][A-Za-z0-9_]*[[:space:]]*:/)) {
                name = substr(line, 1, RLENGTH - 1)
                sub(/[[:space:]]*$/, "", name)
                return tolower(name)
            }
            return ""
        }
        function owned(name) {
            return name == "wallpaper" || name == "wallpaper_style" ||
                name == "backdrop" || name == "interface_resolution" ||
                name == "interface_branding" || name == "interface_branding_colour" ||
                name == "interface_branding_color" || name == "interface_help_hidden" ||
                name == "interface_help_colour" || name == "interface_help_color" ||
                name == "interface_help_colour_bright" || name == "interface_help_color_bright" ||
                name == "term_font" || name == "term_font_size" ||
                name == "term_font_scale" || name == "term_font_spacing" ||
                name == "term_palette" || name == "term_palette_bright" ||
                name == "term_background" || name == "term_foreground" ||
                name == "term_background_bright" || name == "term_foreground_bright" ||
                name == "term_margin" || name == "term_margin_gradient"
        }
        /^\// { entries = 1 }
        $0 == "# >>> limine-sidonia managed block >>>" { inside = 1; next }
        $0 == "# <<< limine-sidonia managed block <<<" { inside = 0; next }
        !entries && (inside || owned(option_name($0))) { next }
        { print }
    ' "$INPUT" > "$OUTPUT"
}

sidonia_theme_value() {
    local THEME_FILE=${1:?theme file required}
    local KEY=${2:?theme key required}

    awk -F= -v key="$KEY" '$1 == key { sub(/^[^=]*=/, ""); print; exit }' "$THEME_FILE"
}

sidonia_render_block() {
    local THEME_FILE=${1:?theme file required}
    local PROFILE=${2:?profile required}
    local RESOLUTION=${3:-}
    local PREFIX=${4:?resource prefix required}
    local value

    test -f "$THEME_FILE" || return 1
    case "$PROFILE" in
        720p|1080p|1440p) ;;
        *) sidonia_config_error "unsupported profile: $PROFILE"; return 1 ;;
    esac
    if test -z "$RESOLUTION"; then
        RESOLUTION="$(sidonia_theme_value "$THEME_FILE" "${PROFILE}_RESOLUTION")"
    fi
    [[ "$RESOLUTION" =~ ^[0-9]+x[0-9]+$ ]] || {
        sidonia_config_error "invalid resolution: $RESOLUTION"
        return 1
    }

    printf '%s\n' "$SIDONIA_BLOCK_START" '# Generated by limine-sidonia; do not edit.'
    printf 'wallpaper: %s/%s.png\n' "$PREFIX" "$PROFILE"
    for key in WALLPAPER_STYLE BACKDROP BRANDING BRANDING_COLOUR HELP_COLOUR \
        HELP_COLOUR_BRIGHT TERM_BACKGROUND TERM_FOREGROUND \
        TERM_FOREGROUND_BRIGHT TERM_BACKGROUND_BRIGHT TERM_PALETTE \
        TERM_PALETTE_BRIGHT TERM_MARGIN TERM_MARGIN_GRADIENT; do
        value="$(sidonia_theme_value "$THEME_FILE" "$key")"
        test -n "$value" || {
            sidonia_config_error "theme $THEME_FILE is missing $key"
            return 1
        }
        case "$key" in
            WALLPAPER_STYLE) printf 'wallpaper_style: %s\n' "$value" ;;
            BACKDROP) printf 'backdrop: %s\n' "$value" ;;
            BRANDING) printf 'interface_branding: %s\n' "$value" ;;
            BRANDING_COLOUR) printf 'interface_branding_colour: %s\n' "$value" ;;
            HELP_COLOUR) printf 'interface_help_colour: %s\n' "$value" ;;
            HELP_COLOUR_BRIGHT) printf 'interface_help_colour_bright: %s\n' "$value" ;;
            TERM_BACKGROUND) printf 'term_background: %s\n' "$value" ;;
            TERM_FOREGROUND) printf 'term_foreground: %s\n' "$value" ;;
            TERM_FOREGROUND_BRIGHT) printf 'term_foreground_bright: %s\n' "$value" ;;
            TERM_BACKGROUND_BRIGHT) printf 'term_background_bright: %s\n' "$value" ;;
            TERM_PALETTE) printf 'term_palette: %s\n' "$value" ;;
            TERM_PALETTE_BRIGHT) printf 'term_palette_bright: %s\n' "$value" ;;
            TERM_MARGIN) printf 'term_margin: %s\n' "$value" ;;
            TERM_MARGIN_GRADIENT) printf 'term_margin_gradient: %s\n' "$value" ;;
        esac
    done
    printf 'interface_resolution: %s\n' "$RESOLUTION"
    value="$(sidonia_theme_value "$THEME_FILE" "${PROFILE}_FONT_SCALE")"
    test -n "$value" || value=1x1
    printf 'term_font_scale: %s\n' "$value"
    value="$(sidonia_theme_value "$THEME_FILE" HELP_HIDDEN)"
    test -z "$value" || printf 'interface_help_hidden: %s\n' "$value"
    printf '%s\n' "$SIDONIA_BLOCK_END"
}

sidonia_merge_config() {
    local INPUT=${1:?input required}
    local OUTPUT=${2:?output required}
    local THEME_FILE=${3:?theme file required}
    local PROFILE=${4:?profile required}
    local RESOLUTION=${5:-}
    local PREFIX=${6:?resource prefix required}
    local stripped block

    sidonia_validate_config "$INPUT" || return 1
    stripped="$OUTPUT.strip.$$"
    block="$OUTPUT.block.$$"
    if ! sidonia_strip_appearance "$INPUT" "$stripped"; then
        rm -f -- "$stripped" "$block"
        return 1
    fi
    if ! sidonia_render_block "$THEME_FILE" "$PROFILE" "$RESOLUTION" "$PREFIX" > "$block"; then
        rm -f -- "$stripped" "$block"
        return 1
    fi

    awk -v block="$block" '
        !done && /^\// {
            while ((getline line < block) > 0) print line
            close(block)
            done = 1
        }
        { print }
        END {
            if (!done) while ((getline line < block) > 0) print line
        }
    ' "$stripped" > "$OUTPUT"
    local status=$?
    rm -f -- "$stripped" "$block"
    test "$status" -eq 0 || return "$status"
    sidonia_validate_config "$OUTPUT"
}

sidonia_entry_digest() {
    local INPUT=${1:?input required}
    local line

    line=$(awk '/^\// { print NR; exit }' "$INPUT")
    if test -n "$line"; then
        tail -n "+$line" "$INPUT" | sha256sum | awk '{print $1}'
    else
        printf '' | sha256sum | awk '{print $1}'
    fi
}
