## What and why

## Checks

- [ ] `uv run pytest -q`
- [ ] `uv run ruff check .` and `uv run ruff format --check .`
- [ ] Pictures regenerated (`scripts/make_images.py`, `scripts/screenshots.py`) if the drawing changed
- [ ] `CHANGELOG.md` updated for user-visible changes
- [ ] No new requests to the receiver (only the two battery GETs pass the gate), or they are documented in `docs/protocol.md`
- [ ] The real volume was not changed without the listener's agreement
