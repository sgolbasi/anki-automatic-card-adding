# Anki Cards

> Use `anki-cards` to add **pourtant** to my **French** deck as a structured flashcard that includes the usage note we just discussed.

Ask your local coding assistant right in the conversation where you learned something. It uses the chat to write the card and runs `anki-cards` to sync it to your existing AnkiWeb deck.

Anki Cards runs in the macOS terminal with Python 3.12. It uses macOS Keychain for one-time sign-in.

## One-time setup

With Python 3.12 and pipx installed, download the `.whl` file from the v0.1.1 release. In Terminal, run the following from the directory containing the wheel. Quit Anki desktop before running `init`. [pipx](https://pipx.pypa.io/) · [Download v0.1.1](https://github.com/sgolbasi/anki-automatic-card-adding/releases/tag/v0.1.1)

```sh
pipx install --python python3.12 ./anki_cards-0.1.1-py3-none-any.whl
anki-cards --version
anki-cards init
anki-cards decks
```

`init` prompts for your AnkiWeb email and password with input hidden. It saves the sync key in macOS Keychain and downloads the collection to `~/Library/Application Support/anki-cards/collection/collection.anki2`. Later commands use that copy and the saved key. macOS may ask you to allow Keychain access.

## Import a CSV manually

If your chat can only generate text, ask it for a CSV:

> Turn what I just learned into Anki flashcards. Return only a UTF-8 CSV with the headers `Front,Back`, one question and answer per row.

Save the output as `cards.csv` in your current directory. For a test run, you can also use this example or the sample CSV from the source archive.

```csv
Front,Back
What is active recall?,Retrieving information from memory without looking at the answer.
What is spaced repetition?,Reviewing information at increasing intervals.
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

To check the sample import, look for **What is active recall?** and **What is spaced repetition?** in your **Test** deck. A repeat import should add zero. [AnkiWeb Search](https://ankiweb.net/search)

## License

[AGPL-3.0-or-later](LICENSE). See [third-party notices](THIRD_PARTY_NOTICES.md) for dependency licenses.
