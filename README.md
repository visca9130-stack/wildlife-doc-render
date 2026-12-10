# wildlife-doc-render

Public render machines. No episode content lives here.

- Jobs arrive as sealed tickets that only these machines can open (secret ENGINE_PRIVATE_KEY).
- Episode files are read from a private repo with a read-only key.
- Pieces passed between machines are encrypted (CHUNK_KEY).
- Finished files are locked with `video_public.pem`; only the owner holds the private half.
- Runs are burned after use, and anything older than 24 hours is burned every hour.

Workflows: `render.yml`, `narrate.yml`, `prep.yml`, `burn.yml`.
