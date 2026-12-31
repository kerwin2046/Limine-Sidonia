# Limine Sidonia v1 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build an installable open-source Limine theme manager with one original sci-fi theme, safe config merging, rollback, and Omarchy regeneration support.

**Architecture:** Bash CLI and libraries own only documented global appearance keys. A marked block is merged into the current `limine.conf`; boot entries and unrelated globals are never regenerated. Snapshots store appearance state rather than stale whole boot configs. An Omarchy post-generation hook reapplies the block before config-hash enrollment.

**Tech Stack:** Bash 5, standard Unix utilities, Python 3 `unittest` for development tests, Limine config syntax, QEMU/OVMF for boot verification.

**Spec:** `docs/superpowers/specs/2026-12-31-limine-sidonia-design.md`

## Global Constraints

- Never modify boot entry text, order, commands, kernel parameters, timeout, or default selection.
- Global appearance options must be before the first top-level `/` menu entry.
- Own only: `wallpaper`, `wallpaper_style`, `backdrop`, `interface_resolution`, `interface_branding`, `interface_branding_colour`/`color`, `interface_help_hidden`, `interface_help_colour`/`color`, `interface_help_colour_bright`/`color_bright`, `term_font`, `term_font_size`, `term_font_scale`, `term_font_spacing`, `term_palette`, `term_palette_bright`, `term_background`, `term_foreground`, `term_background_bright`, `term_foreground_bright`, `term_margin`, and `term_margin_gradient`.
- Runtime requires Bash, coreutils, `flock`, `sha256sum`, and Limine; Python/Pillow/QEMU are development-only.
- Real mutations require root; tests redirect every system path into a temporary sandbox.
- No `limine-install`, `efibootmgr`, partition, EFI-variable, kernel-cmdline, encryption, or Secure Boot key changes.
- Automatic regeneration support in v1 is Omarchy/`limine-entry-tool` only; other distros use manual `apply`.
- No host boot configuration is changed by tests. Real installation is a separate explicit user action.
- Keep commits focused. Use the session's selective commit support when committing in the shared workspace.

## Review Focus

1. **Duplicate or externally edited appearance options:** repeated apply must not duplicate keys or let stale distro values override the theme; test regeneration with Omarchy defaults restored.
2. **Malformed managed block or multiple config candidates:** fail closed instead of editing an entry-local block or a shadowed config; test missing end marker, two start markers, and ambiguous ESP discovery.
3. **Rollback after kernel updates:** restore old appearance without restoring stale entries; test changing the entry section between `set` and `rollback`.
4. **Hash enrollment/Secure Boot:** never leave an unenrolled edited config behind silently; test missing enrollment support and injected enrollment failure.
5. **FAT/ESP constraints:** reject unsafe resource paths and preserve config bytes outside the global appearance preamble; test spaces/`#` in names, CRLF input, and a full/non-writable destination simulated by a failed atomic write.

---

### Task 1: Appearance parser and idempotent config merge

**Files:**
- Create: `lib/config.sh`
- Test: `tests/test_config.py`
- Create: `tests/fixtures/omarchy.conf`, `tests/fixtures/generic.conf`

**Interfaces:**
- Produces:
  - `sidonia_extract_appearance INPUT OUTPUT` — saves only owned global lines, including comments? No: saves the directive lines, not unrelated comments; returns nonzero on malformed markers.
  - `sidonia_strip_appearance INPUT OUTPUT` — removes managed blocks and owned global directives before the first entry; copies every other byte unchanged.
  - `sidonia_merge_config INPUT OUTPUT THEME_FILE PROFILE RESOLUTION RESOURCE_PREFIX` — strips old appearance and inserts one rendered block immediately before the first entry (or at EOF if there are no entries).
  - `sidonia_validate_config CONFIG` — checks one well-formed block when present, marker order, global placement, and nonempty entry structure; returns nonzero with a precise error.
  - `sidonia_entry_digest CONFIG` — SHA-256 of the byte sequence from the first top-level entry onward.
- `THEME_FILE` is shell-safe `key=value` metadata; `RESOURCE_PREFIX` is a FAT-safe Limine path such as `boot():/limine-sidonia/red-sector`.

- [ ] **Step 1: Write failing parser tests**

Use `unittest` and invoke Bash functions through a small helper. Include assertions for:

```python
self.assertIn("wallpaper: boot():/limine-sidonia/red-sector/background.png", merged)
self.assertEqual(merged.count("# >>> limine-sidonia managed block >>>"), 1)
self.assertEqual(merged.count("interface_branding:"), 1)
self.assertEqual(entry_digest(original), entry_digest(merged))
self.assertEqual(merged, apply_twice(merged))
self.assertNotIn("interface_branding: Omarchy Bootloader", stripped)
self.assertIn("timeout: 1", merged)  # timeout is not owned
self.assertIn("/Omarchy", merged)
self.assertIn("  cmdline: root=/dev/mapper/root quiet", merged)
```

Add tests for local entry options surviving unchanged, CRLF detection/rejection with a clear error, missing end marker, duplicate start marker, and no top-level entry.

- [ ] **Step 2: Run tests and verify failure**

Run: `python3 -m unittest tests.test_config -v`
Expected: FAIL because `lib/config.sh` does not exist.

- [ ] **Step 3: Implement the line-oriented parser**

Track `before_entries` by recognizing a top-level entry line beginning with `/` at column zero. Recognize both British `colour` and American `color` spellings. Match option names case-insensitively, as Limine does. Remove only owned keys in the global preamble; never remove an indented/local option. Preserve line order of saved directives and use temporary output files, not in-place writes.

Render values from `THEME_FILE`:

```text
ID=red-sector
NAME=Red Sector
WALLPAPER_STYLE=centered
BACKDROP=08090b
BRANDING=SIDONIA // RED SECTOR
BRANDING_COLOUR=e8e6df
HELP_COLOUR=8b8f96
HELP_COLOUR_BRIGHT=e23636
TERM_BACKGROUND=b008090b
TERM_FOREGROUND=d8d8d2
TERM_FOREGROUND_BRIGHT=ffffff
TERM_BACKGROUND_BRIGHT=cc15171c
TERM_PALETTE=08090b;c83232;7f8a7a;c7a76c;667b96;a06b8c;6f8f96;b8b8b2
TERM_PALETTE_BRIGHT=555b63;ef5350;9fb39a;e0bd7d;829abb;c184a8;8bb3bc;ffffff
TERM_MARGIN=96
TERM_MARGIN_GRADIENT=8
720p_RESOLUTION=1280x720
720p_FONT_SCALE=1x1
1080p_RESOLUTION=1920x1080
1080p_FONT_SCALE=1x1
1440p_RESOLUTION=2560x1440
1440p_FONT_SCALE=2x2
```

For v1 use Limine's built-in CP437 font; do not claim a custom font. Omit `term_font*` unless a later theme defines one. `wallpaper` points to `<RESOURCE_PREFIX>/<PROFILE>.png`. Emit `interface_resolution` and `term_font_scale` from the selected profile or explicit resolution override.

- [ ] **Step 4: Run parser tests**

Run: `python3 -m unittest tests.test_config -v`
Expected: all tests PASS, including idempotence and unchanged entry digest.

- [ ] **Step 5: Commit the parser**

Commit only `lib/config.sh`, `tests/test_config.py`, and `tests/fixtures/`.

### Task 2: Sandboxed discovery, state, and transactional `set/apply`

**Files:**
- Create: `lib/common.sh`, `lib/state.sh`, `bin/limine-sidonia`
- Test: `tests/test_manager.py`

**Interfaces:**
- Consumes: all functions from Task 1.
- Produces:
  - `sidonia_detect_layout` — sets `ESP`, `CONFIG`, `THEME_ROOT`, `STATE_ROOT`, `HOOK_DIR`, `DEFAULT_LIMINE`, `REENROLL_CMD` from validated environment overrides or host detection.
  - `sidonia_load_state` / `sidonia_write_state` — read/write `THEME`, `PROFILE`, `RESOLUTION`, `ESP`, `CONFIG`, `RESOURCE_PREFIX`, `REENROLL_MODE`.
  - `sidonia_save_appearance BACKUP_DIR` — copies current config and `appearance.conf`; never copies kernel/UKI files.
  - `sidonia_activate THEME PROFILE RESOLUTION ROLLBACK_MODE` — validate, copy assets, merge, verify, atomically replace, sync, and update state.
  - CLI: `list`, `status`, `set`, `apply`; unsupported/missing arguments exit 2, operational errors exit 1.

- [ ] **Step 1: Write integration tests for detection and activation**

Create a sandbox with `boot/limine.conf`, `state/`, `esp/limine-sidonia/`, and a fake `sha256sum`-compatible real utility. Invoke the CLI with `SIDONIA_STATE_ROOT`, `SIDONIA_ASSET_ROOT`, `SIDONIA_ESP`, `SIDONIA_CONFIG`, `SIDONIA_COMMAND_PATH`, and `SIDONIA_HOOK_DIR` redirected.

Assert:

```python
result = run("set", "red-sector", "--profile", "1080p", "--resolution", "2560x1600")
assert result.returncode == 0
assert state["THEME"] == "red-sector"
assert state["RESOLUTION"] == "2560x1600"
assert (esp / "limine-sidonia/red-sector/1080p.png").is_file()
assert entry_digest(before) == entry_digest(active_config)
assert run("apply").returncode == 0
assert active_config.read_text().count("limine-sidonia managed block") == 2
```

Test default profile resolution, invalid `WIDTHxHEIGHT`, missing theme, ambiguous ESP, config outside the selected ESP, non-FAT-safe explicit paths, no-root refusal outside the sandbox, and failure before rename leaving the original config byte-identical. Inject failure using `SIDONIA_TEST_FAIL=rename` or an equivalent test-only seam documented in the test helper.

- [ ] **Step 2: Confirm tests fail**

Run: `python3 -m unittest tests.test_manager -v`
Expected: FAIL because the manager/state modules do not exist.

- [ ] **Step 3: Implement detection and activation**

Source `lib/config.sh` relative to the installed manager location. Acquire `flock` on `$STATE_ROOT/lock`. Resolve `CONFIG` and verify it is under `ESP`; derive the Limine volume prefix from the config location only for the supported `$ESP/limine.conf`, `$ESP/boot/limine.conf`, and `$ESP/EFI/limine/limine.conf` layouts. Use `boot():` for files on the boot volume; reject layouts for which that prefix would be wrong instead of guessing.

Copy theme assets to `$ESP/limine-sidonia/<theme>/`, validate the profile PNG and `SHA256SUMS`, then merge into a temp file beside the active config. Preserve mode/ownership where possible, `fsync`/`sync`, and rename. Save rollback state only for explicit `set`/first install, not `apply`. On failure restore the prior config and state and remove newly copied assets.

- [ ] **Step 4: Run manager tests**

Run: `python3 -m unittest tests.test_manager -v`
Expected: PASS.

- [ ] **Step 5: Commit the manager**

Commit only Task 2 files.

### Task 3: Rollback, uninstall, status, and re-enrollment

**Files:**
- Modify: `bin/limine-sidonia`, `lib/state.sh`
- Test: `tests/test_lifecycle.py`

**Interfaces:**
- Consumes: `sidonia_activate`, snapshots, and state from Task 2.
- Produces: `sidonia_rollback`, `sidonia_uninstall`, `sidonia_reenroll`, and CLI `rollback`/`uninstall [--yes] [--purge-state]`.
- Snapshot format: `appearance.conf` contains the previous owned directives; `state` contains previous selection; `config.before` is retained only for manual rescue; `last-backup` points to one directory.

- [ ] **Step 1: Write lifecycle tests**

Cover:

```python
run("set", "red-sector", "--profile", "720p")
old_entries = replace_entry_title_and_cmdline(active_config)
run("set", "red-sector", "--profile", "1440p")
current_entries = entry_section(active_config)
run("rollback")
assert "1280x720" in active_config.read_text()
assert entry_section(active_config) == current_entries
assert run("rollback").returncode != 0  # pointer consumed, no toggle loop
```

Also assert:

- `uninstall` restores original branding/palette but preserves the newly changed entry section.
- Default uninstall retains `original/` and backups; `--purge-state` without `--yes` fails in non-interactive mode.
- `status` reports active theme/profile, config path, hook state, and enrollment mode without requiring root.
- A simulated `reenroll-command` failure makes `set` nonzero and restores the previous config; a failed restore prints the manual recovery path.
- Detected enrollment without a supported command blocks mutation with exit 1 and no config change.

- [ ] **Step 2: Confirm the new tests fail**

Run: `python3 -m unittest tests.test_lifecycle -v`
Expected: FAIL on missing commands/behavior.

- [ ] **Step 3: Implement lifecycle operations**

For rollback, merge `appearance.conf` from the backup into the current config and restore previous selected state only after success; then remove `last-backup`. For uninstall, merge the original appearance snapshot, remove the managed block and owned keys when the snapshot is empty, remove only Sidonia-owned ESP directories and hook symlink/file, and remove `/usr/local` manager files through the top-level installer manifest. Never delete `original/` by default.

Detect `ENABLE_ENROLL_LIMINE_CONFIG=yes` and `/usr/bin/limine-enroll-config` in the Omarchy post-hook chain. Default `REENROLL_MODE=hook` when the standard `90-limine-enroll-config` exists; otherwise require an explicit `SIDONIA_REENROLL_COMMAND` or `--reenroll-command`. Do not invent host-specific enrollment behavior.

- [ ] **Step 4: Run lifecycle and manager tests**

Run: `python3 -m unittest tests.test_lifecycle tests.test_manager -v`
Expected: PASS.

- [ ] **Step 5: Commit lifecycle support**

### Task 4: Source installer and Omarchy regeneration hook

**Files:**
- Create: `install.sh`, `bin/limine-sidonia-hook`, `lib/hook.sh` if needed
- Test: `tests/test_installer.py`

**Interfaces:**
- Consumes: CLI and state behavior.
- Produces:
  - `sudo ./install.sh [THEME] [--profile ...] [--resolution ...] [--no-apply]`
  - installed `/usr/local/bin/limine-sidonia`, `/usr/local/share/limine-sidonia/lib/`, and `/usr/local/share/limine-sidonia/install-manifest`.
  - Omarchy hook `/etc/boot/hooks/post.d/85-limine-sidonia` pointing to the installed hook when that hook directory exists.
  - Hook exit contract: no active state = 0; successful apply = 0; appearance failure = warning + 0 so kernel updates continue; lock contention = warning + 0.

- [ ] **Step 1: Write installer/hook tests**

Using the sandbox and a fake root install prefix, assert:

- first `--no-apply` installs files and does not alter a representative config;
- a second install preserves the rollback pointer;
- hook order names sort as `85-limine-sidonia` before `90-limine-enroll-config`;
- after restoring an Omarchy-generated config without the theme block, the hook reapplies it;
- hook failure does not remove entries and returns 0;
- an unmanaged existing `85-limine-sidonia` is refused rather than overwritten;
- uninstall removes only paths listed in `install-manifest`.

- [ ] **Step 2: Run tests and verify failure**

Run: `python3 -m unittest tests.test_installer -v`
Expected: FAIL because installer/hook are absent.

- [ ] **Step 3: Implement installation**

Stage files in a temporary directory, verify theme checksums, then install with root ownership and `0755` executables/`0644` data files. Resolve the source directory independent of the caller's cwd. Install the hook only for the supported `limine-entry-tool` layout. On upgrade preserve state and invoke `apply`, not `set`.

- [ ] **Step 4: Run all fast tests and syntax checks**

Run: `bash -n install.sh bin/limine-sidonia bin/limine-sidonia-hook lib/*.sh && python3 -m unittest discover -s tests -p 'test_*.py' -v`
Expected: PASS; if ShellCheck is installed, `shellcheck install.sh bin/limine-sidonia bin/limine-sidonia-hook lib/*.sh` also exits 0.

- [ ] **Step 5: Commit installer integration**

### Task 5: Original Red Sector artwork, profiles, and previews

**Files:**
- Create: `themes/red-sector/theme.conf`, `themes/red-sector/720p.png`, `1080p.png`, `1440p.png`, `SHA256SUMS`
- Create: `tools/render_wallpapers.py`, `tools/requirements.txt` only if Pillow is used
- Create: `previews/red-sector.png`
- Test: extend `tests/test_manager.py` with real asset validation

**Interfaces:**
- Consumes: metadata keys defined in Task 1.
- Produces: three PNG wallpapers and checksums consumed by `sidonia_activate`.

- [ ] **Step 1: Write asset tests**

Assert PNG dimensions exactly match the profile canvas, each file is below 4 MiB, `sha256sum -c SHA256SUMS` succeeds, and no alpha channel or unsupported color type is used. Test a corrupted file fails activation before the active config changes.

- [ ] **Step 2: Generate the first visual prototype**

Use the original composition from the design: near-black background, off-white technical geometry on the left, signal-red anchor on the right, subtle grid/registration details, and a darker central menu area. Keep all important texture outside the central text rectangle. Render all three sizes from one vector-like drawing script rather than upscaling a 720p image. Do not copy Sidonia PNGs or trademarks.

- [ ] **Step 3: Inspect and tune readability**

View the 1440p image and a simulated menu overlay. Check that white/red accents do not compete with selected and unselected entries. Record the exact palette in `theme.conf`.

- [ ] **Step 4: Regenerate checksums and run asset/manager tests**

Run: `python3 -m unittest tests.test_manager -v`
Expected: PASS with real assets.

- [ ] **Step 5: Commit artwork and generator**

Include font notices only if a custom font is later added; v1 uses the built-in font and requires no font bundle.

### Task 6: QEMU boot proof, documentation, and release checks

**Files:**
- Create: `tests/e2e/qemu_menu.py`, `tests/e2e/esp/` fixtures generated at runtime
- Create: `README.md`, `docs/RECOVERY.md`, `docs/COMPATIBILITY.md`, `LICENSE`, `NOTICE.md`, `.gitignore`
- Modify: `docs/superpowers/specs/...` only if verification changes a documented limitation

**Interfaces:**
- Consumes: installed CLI and real Limine package files.
- Produces: reproducible `make test`/`make test-e2e` commands and recovery instructions.

- [ ] **Step 1: Write the QEMU smoke test**

Build a temporary ESP containing `/EFI/BOOT/BOOTX64.EFI` from `/usr/share/limine/`, a fixture `limine.conf` with harmless EFI/fixture entries, and the generated theme resources. Use copied OVMF CODE/VARS and QEMU; do not mount or modify `/boot`. Capture a screenshot through QMP or the monitor and assert the firmware reaches Limine by checking for the configured branding or menu pixels. Keep a manual screenshot command for visual inspection.

- [ ] **Step 2: Run the boot test and inspect screenshots**

Run: `python3 tests/e2e/qemu_menu.py --profile 1440p`
Expected: Limine menu appears with wallpaper and all fixture entries; no panic, config-hash error, or entry-local global options. Repeat for 720p and 1080p when firmware modes permit.

- [ ] **Step 3: Write user documentation**

Document supported versions, dependencies, quick start, profiles, explicit resolution override, Omarchy hook behavior, manual apply on other distros, rollback versus uninstall, state retention, Secure Boot enrollment, and the fact that this is not Sidonia GRUB and has no cards/animation. Recovery instructions must tell users to restore `config.before`/`original` only from live media and not overwrite a newer config blindly.

- [ ] **Step 4: Run the complete fast suite and static checks**

Run: `python3 -m unittest discover -s tests -p 'test_*.py' -v && bash -n install.sh bin/limine-sidonia bin/limine-sidonia-hook lib/*.sh`
Expected: PASS. Run ShellCheck too when available.

- [ ] **Step 5: Perform final review and commit**

Review the complete diff against the spec, verify no secrets or host-specific machine IDs/UUIDs entered fixtures, and commit documentation/e2e files. Do not install on the development machine until the user explicitly authorizes that separate system change.

## Self-review result

- Spec coverage: parser/state/CLI → Tasks 1–3; installer/hook/enrollment → Tasks 3–4; profiles/artwork → Task 5; testing/recovery/licensing → Task 6.
- The design's optional custom bitmap font is intentionally narrowed to Limine's built-in font for v1; no PF2/TTF conversion is implied.
- Rollback, automatic apply, upgrade, and purge semantics match the approved review decisions.
- Test names and state keys are consistent across tasks. Exact parser implementation and image drawing coordinates remain builder choices.
