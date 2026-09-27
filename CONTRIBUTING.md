# Contributing

Thanks for your interest in HerpKeeper.

## Ground rules

- Open an issue before larger changes so we can agree on the approach.
- One change per pull request, with a clear description of what it does and how to test it.
- Python 3.12, type hints everywhere, `ruff check` and `ruff format` clean, `pytest` green.
- All user-facing text goes through `_()` with English source strings. Add the Czech translation in the same pull request.
- Every database schema change needs an Alembic migration.
- No secrets, tokens or real personal data in the repository. Test data must be synthetic.

## Translations

Translation catalogs live in `herpkeeper/app/locales/<language>/LC_MESSAGES/messages.po`. New languages are welcome; open an issue with the language code.

## Development

See `docs/SPEC.md`, section 11.
