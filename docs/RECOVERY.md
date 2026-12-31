# Recovery

Before making a change, identify the active ESP and config, keep an external copy and confirm a rescue boot route. `limine-sidonia status` shows the saved selection. Use `sudo limine-sidonia status` to check for a missing block on a private ESP. Never publish full configs, disk identifiers or private kernel arguments.

## While Linux runs

1. For a bad profile use `sudo limine-sidonia rollback`. This consumes one point; it does not toggle. A refresh or an upgrade of the current selection does not consume the point. Rolling back the first application disables the theme, not the installed command.
2. To remove it, run `sudo limine-sidonia uninstall`. Use `--yes` to confirm noninteractively. The manager restores pre-theme appearance directives without replacing current boot entries, removes its assets, hook and installed files, and normally keeps backups under `/var/lib/limine-sidonia`. Modified installed files cause a refusal: inspect them before restoring the matching distributed versions. Do not delete unrelated files.
3. Only if you have a separate recovery copy, `sudo limine-sidonia uninstall --yes --purge-state` also deletes original and historical backups. It is irreversible. A lock file can remain.
4. If a hook or enrollment error occurs, **do not reboot** until the active configuration, referenced files and any enrolled hash are consistent. If automatic recovery failed, keep the printed recovery directory. It contains `config.before` from immediately before the failed edit. The adapter must also succeed on the restored bytes.

After a normal uninstall you can undo it once by running `sudo ./bin/limine-sidonia rollback` from the trusted source checkout. This reinstalls the runtime and restores the exact saved wallpaper and display options over the current entries. Purge removes this option. `apply` reuses the stored image and appearance; to pick up new artwork run the installer again.

## If the graphical menu or boot fails

Use firmware boot selection to reach a known-good loader or Linux live media. Unlock and mount the installed root and the correct ESP following your distribution's instructions. Back up the failed config before editing it. Paths below refer to the mounted installation, not the rescue environment.

- To stop theme refresh, disable execute permission on `/etc/boot/hooks/post.d/85-limine-sidonia`. Do not disable the distribution's enrollment hook.
- The first rescue copy is retained across reinstalls. For the current installation use `base.conf` in `/var/lib/limine-sidonia/` for its pre-theme appearance when available. If a wallpaper was edited externally, save your copy elsewhere and restore the managed file before uninstalling. The manager won't delete unrecognized profiles.
- Inspect `/var/lib/limine-sidonia/config` for the saved ESP/config mapping. The original snapshot is `original/config.before`; `original/appearance.conf` contains only saved display directives. Other snapshots are under `backups/`.
- Prefer repairing **only** the section between the `limine-sidonia managed block` markers before the first `/` entry. Remove that block and reinsert the saved appearance lines for the current installation there. Leave entries, timeout, default and kernel options intact.
- Restore a complete `config.before` from live media only when its entries and paths still match the installed kernels, UKIs and other systems. After updates, an older file may no longer boot. Otherwise regenerate using the installed system's normal tools with the theme hook disabled.
- Complete your normal re-enrollment/signing procedure if applicable. Verify both boot paths and the firmware fallback before leaving recovery. Once Linux runs again, uninstall or reapply from a trusted checkout. File replacement and rollback cover normal command failures, not power loss or damaged FAT volumes.
