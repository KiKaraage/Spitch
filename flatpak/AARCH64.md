# aarch64 Flatpak builds via qemu

See `../Juno/flatpak/AARCH64.md` for shared qemu setup, or the copy below.

## Prerequisites

```sh
sudo apt install qemu-user-binfmt qemu-user-static
sudo mount -t binfmt_misc none /proc/sys/fs/binfmt_misc 2>/dev/null || true
sudo systemctl restart systemd-binfmt.service || sudo service binfmt-support restart
cat /proc/sys/fs/binfmt_misc/qemu-aarch64
```

## Runtime installation (inspectable via tmux)

```sh
flatpak remote-add --user --if-not-exists luma https://dl.simplyluma.com/repo/
sudo cp /var/lib/flatpak/repo/luma.trustedkeys.gpg ~/.local/share/flatpak/repo/luma.trustedkeys.gpg

tmux new-session -d -s aarch64-sdk "flatpak install -y --user --arch=aarch64 luma runtime/org.projectluma.Sdk/aarch64/44 2>&1 | tee /tmp/aarch64-sdk.log; exec bash"
tmux capture-pane -p -t aarch64-sdk | tail -30

flatpak install -y --user --arch=aarch64 luma runtime/org.projectluma.Platform/aarch64/44
```

## Wheels

Spitch pins sherpa-onnx wheels. x86_64 manifest uses:

- `sherpa_onnx-2.0.3-cp314-cp314-manylinux2014_x86_64...` sha `449cc737...`
- `sherpa_onnx_core-2.0.3-py3-none-manylinux2014_x86_64...` sha `3c4e54ed...`

aarch64 manifest uses:

- `sherpa_onnx-2.0.3-cp314-cp314-manylinux2014_aarch64...` sha `5097d113f23f76355e5517bddfb3a3fe398aba10a6eb4d9a492f0945214b2177`
- `sherpa_onnx_core-2.0.3-py3-none-manylinux2014_aarch64...` sha `6db4c9e70d49ba38f4cd54c121a05bb63b6085b42867216086144e445ac603c1`

Both versions exist on PyPI for cp314.

## Build

```sh
tmux new-session -d -s spitch-aarch64 "cd ~/repo/Spitch && rm -rf .flatpak-builder/aarch64-build && flatpak run --filesystem=home org.flatpak.Builder --arch=aarch64 --force-clean --repo=/tmp/spitch-aarch64-repo .flatpak-builder/aarch64-build flatpak/io.github.kikaraage.Spitch-aarch64.json 2>&1 | tee /tmp/spitch-aarch64.log; exec bash"
tmux capture-pane -p -t spitch-aarch64 | tail -80
```

Or:

```sh
./flatpak/build-aarch64.sh
```

Log files:

- `/tmp/aarch64-sdk.log` — SDK download
- `/tmp/spitch-aarch64.log` — build
- Inspect live: `tmux attach -t spitch-aarch64` or `tmux capture-pane -p -t spitch-aarch64`

## Bundle

```sh
flatpak build-bundle /tmp/spitch-aarch64-repo spitch-aarch64.flatpak io.github.kikaraage.Spitch --arch=aarch64
```
