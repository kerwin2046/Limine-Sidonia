.PHONY: test test-e2e check render
SCRIPTS := install.sh bin/limine-sidonia bin/limine-sidonia-hook $(wildcard lib/*.sh)

check:
	@set -e; for script in $(SCRIPTS); do bash -n "$$script"; done
	@if command -v shellcheck >/dev/null; then shellcheck -x install.sh bin/*; else echo 'ShellCheck unavailable'; fi

test: check
	python3 -m unittest discover -s tests -p 'test_*.py' -v

test-e2e:
	python3 tests/e2e/qemu_menu.py

render:
	python3 tools/render_wallpapers.py
