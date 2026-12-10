# Anki Cards v0.1.1

Turn what you learn in ChatGPT or another AI chat into flashcards. Save the assistant’s CSV and use Anki Cards to add and sync it to an existing AnkiWeb deck from the macOS terminal.

This patch updates the sample cards and manual walkthrough to use English.

- Sign in once with `anki-cards init`. The sync key is stored in macOS Keychain.
- List decks with `anki-cards decks` and preview imports offline with `anki-cards add --dry-run`.
- Add Basic cards with incremental sync. Duplicate fronts are skipped and conflicting backs are reported.
- Retry a failed upload with `anki-cards sync`. A full-upload or full-download request stops the command.

This release supports Python 3.12 on macOS and pins Anki to 26.9.5.

**Release files**

- `anki_cards-0.1.1-py3-none-any.whl`
- `anki_cards-0.1.1.tar.gz`
