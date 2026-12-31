#!/usr/bin/env python3
"""Boot an isolated virtual FAT volume and exercise the real Limine menu."""
import argparse
import json
import os
import shutil
import socket
import subprocess
import tempfile
import time
from pathlib import Path

from PIL import Image, ImageChops

ROOT = Path(__file__).resolve().parents[2]
SIZES = {'720p': (1280, 720), '1080p': (1920, 1080), '1440p': (2560, 1440)}
CONFIG = '''timeout: no
quiet: no
/Omarchy
    protocol: efi
    path: boot():/EFI/Linux/demo.efi
/Windows Boot Manager
    protocol: efi
    path: boot():/EFI/Microsoft/Boot/bootmgfw.efi
/Recovery
//Previous kernel
    protocol: efi
    path: boot():/EFI/Linux/previous.efi
'''


def command(stream, name, **args):
    stream.write(json.dumps({'execute': name, 'arguments': args}).encode() + b'\n')
    while True:
        response = json.loads(stream.readline())
        if 'error' in response:
            raise RuntimeError(response)
        if 'return' in response:
            return response['return']


def capture(stream, path):
    command(stream, 'screendump', filename=str(path))
    with Image.open(path) as image:
        return image.convert('RGB')


def key(stream, code):
    command(stream, 'send-key', keys=[{'type': 'qcode', 'data': code}])
    time.sleep(.3)


def inspect_menu(stream, scratch, profile, dest):
    frame = scratch / 'screen.ppm'
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        image = capture(stream, frame)
        # Two independent large registration areas on opposite sides of the plate.
        if image.size == SIZES[profile]:
            small = image.resize((128, 72))
            red, green, _ = small.getpixel((110, 35))
            if red > 85 and red > 3*green and min(small.getpixel((5, 15))) > 70:
                break
        time.sleep(.3)
    else:
        image.save(dest / f'{profile}-error.png')
        raise RuntimeError(f'{profile}: no wallpaper, actual size {image.size}; see {dest}')
    time.sleep(.4)
    first = capture(stream, frame)
    first.save(dest / f'{profile}.png')
    previous = first
    for code, state in [('down', 'windows'), ('down', 'recovery'), ('ret', 'submenu')]:
        key(stream, code)
        current = capture(stream, frame)
        current.save(dest / f'{profile}-{state}.png')
        w, h = current.size
        change = ImageChops.difference(previous, current).crop((w//3, h*2//5, w*2//3, h*3//5))
        if not change.getbbox():
            raise RuntimeError(f'no keyboard response on {state}')
        previous = current
    key(stream, 'ret')
    collapsed = capture(stream, frame)
    if ImageChops.difference(collapsed, Image.open(dest / f'{profile}-recovery.png')).getbbox():
        raise RuntimeError('collapsing Recovery did not return to the menu')
    print(f'{profile}: {first.size}, wallpaper and keyboard transitions OK: {dest}')


def boot(profile, dest, scratch):
    esp = scratch / 'esp'
    loader = esp / 'EFI/BOOT/BOOTX64.EFI'
    loader.parent.mkdir(parents=True)
    shutil.copyfile(os.getenv('LIMINE_EFI', '/usr/share/limine/BOOTX64.EFI'), loader)
    config = esp / 'limine.conf'
    config.write_text(CONFIG)
    env = {k: v for k, v in os.environ.items() if not k.startswith('SIDONIA_')}
    env.update(SIDONIA_ROOT=str(scratch), SIDONIA_ESP=str(esp), SIDONIA_CONFIG=str(config))
    subprocess.run([ROOT / 'install.sh', '--profile', profile], env=env, check=True)
    if not config.read_text().endswith(CONFIG[CONFIG.index('/Omarchy'):]):
        raise RuntimeError('fixture entries changed')
    code = os.getenv('OVMF_CODE', '/usr/share/edk2/x64/OVMF_CODE.4m.fd')
    variables = scratch / 'vars.fd'
    shutil.copyfile(os.getenv('OVMF_VARS', '/usr/share/edk2/x64/OVMF_VARS.4m.fd'), variables)
    host, guest = socket.socketpair()
    with host, guest:
        host.settimeout(10)
        fd = guest.fileno()
        args = [
            'qemu-system-x86_64', '-machine', 'q35,accel=tcg', '-m', '512',
            '-display', 'none', '-vga', 'std', '-nic', 'none', '-no-reboot',
            '-drive', f'if=pflash,format=raw,readonly=on,file={code}',
            '-drive', f'if=pflash,format=raw,file={variables}',
            '-drive', f'format=raw,file=fat:rw:{esp}',
            '-chardev', f'socket,id=control,fd={fd}',
            '-object', 'monitor-qmp,id=qmp,chardev=control',
        ]
        with subprocess.Popen(args, pass_fds=(fd,)) as vm:
            guest.close()
            try:
                with host.makefile('rwb', buffering=0) as stream:
                    if 'QMP' not in json.loads(stream.readline()):
                        raise RuntimeError('missing QMP greeting')
                    command(stream, 'qmp_capabilities')
                    inspect_menu(stream, scratch, profile, dest)
                    command(stream, 'quit')
                    vm.wait(timeout=5)
            finally:
                if vm.poll() is None:
                    vm.kill()
    if vm.returncode:
        raise RuntimeError(f'QEMU exited {vm.returncode}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--profile', choices=SIZES)
    opts = parser.parse_args()
    output = ROOT / 'tests/e2e/work'
    output.mkdir(exist_ok=True)
    for target in [opts.profile] if opts.profile else SIZES:
        with tempfile.TemporaryDirectory() as tmp:
            boot(target, output, Path(tmp))
