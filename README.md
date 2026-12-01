# Spitch

A small game for a clearer voice.

Read a short phrase out loud. An on-device speech model writes down what it heard, and you get a clarity score. Play again to beat your best and watch your progress over time.

![Welcome screen](screenshots/ss-welcome-desktop.png)

## How it works

1. Pick a challenge. Choose shorter or longer sentences, and a smaller or larger model.
2. Press record and speak the phrase.
3. See your score, check which words were heard differently, and retry.

![Choose challenge](screenshots/ss-choose-challenge-translate-mobile.png)
![Playthrough with feedback](screenshots/ss-playthrough-translate-desktop.png)
![Word level mismatch](screenshots/ss-playthrough-mismatch-mobile.png)

## Features

- Short phrases to read and practice
- Clarity score and word level feedback
- Retry and compare with your personal best
- Difficulty by sentence length and model size
- History of recent games
- On device speech recognition, no data sent anywhere

## Privacy

Your recordings never leave your device. Scores and preferences are saved locally. There is no account and no cloud service.

## Install

Spitch ships as a Flatpak on the Luma Platform runtime.

See [docs/flatpak.md](docs/flatpak.md) for how to build and install locally:

```sh
flatpak run --filesystem=home org.flatpak.Builder --user --force-clean --install \
  .playground/local/flatpak-build flatpak/io.github.kikaraage.Spitch.json
flatpak run io.github.kikaraage.Spitch
```

## Running from source

```sh
python3 src/main.py
```

For preview flags and workarounds, see `.playground/run.toml`.

## Tech

- GTK 4 and LumaUI
- On-device speech models with sherpa-onnx
- Sentences bundled in `data/sentences/` by language

## License

MIT, see [LICENSE](LICENSE).

## Links

- Homepage: https://github.com/KiKaraage/Spitch
- Issues: https://github.com/KiKaraage/Spitch/issues
