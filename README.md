# Anki Cards

Turn what you learn in ChatGPT or another AI chat into Anki flashcards. Ask your assistant to make a CSV, save it, and run one command to add and sync the cards to your AnkiWeb deck.

Anki Cards runs in the macOS terminal with Python 3.12. It uses macOS Keychain for one-time sign-in.

## Quick start

With Python 3.12 and [pipx](https://pipx.pypa.io/) installed, download the wheel from the GitHub release. In Terminal, run the following from the directory containing the wheel. Quit Anki desktop before running `init`.

```sh
pipx install --python python3.12 ./anki_cards-0.1.0-py3-none-any.whl
anki-cards --version
anki-cards init
anki-cards decks
```

`init` prompts for your AnkiWeb email and password with input hidden. It saves the sync key in macOS Keychain and downloads the collection to `~/Library/Application Support/anki-cards/collection/collection.anki2`. Later commands use that copy and the saved key. macOS may ask you to allow Keychain access.

`decks` lists the decks in your local copy. Use an existing deck name in the import command.

When you learn something worth reviewing, ask your assistant:

> Turn what I just learned into Anki flashcards. Return only a UTF-8 CSV with the headers `Front,Back`, one question and answer per row.

Save the output as `cards.csv` in your current directory. For a test run, you can also use this example or the sample CSV from the source archive.

```csv
Front,Back
CSV bağlantı testi 1,UTF-8 örnek kart
CSV bağlantı testi 2,İkinci örnek kart
```

```sh
anki-cards add --deck Test --input cards.csv --dry-run
anki-cards add --deck Test --input cards.csv
```

The dry run reads a temporary snapshot of the local copy. It works offline and reflects what the local copy contains, including pending additions. A real import validates the entire UTF-8 CSV and syncs incrementally before and after processing it. It adds Basic cards to the existing deck, skips exact matches, and reports matching fronts with different backs as conflicts. The existing card is preserved.

## Retry an upload

If the final sync fails after cards have been saved locally, send the pending cards with:

```sh
anki-cards sync
```

If AnkiWeb requires a full upload or download, the command reports the requested direction and stops. It keeps the local collection and any pending cards.

To check the sample import, look for **CSV bağlantı testi 1** and **CSV bağlantı testi 2** in your **Test** deck. A repeat import should add zero. [AnkiWeb Search](https://ankiweb.net/search)

## License

[AGPL-3.0-or-later](LICENSE). See [third-party notices](THIRD_PARTY_NOTICES.md) for dependency licenses.
