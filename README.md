# Idea Radar

Businesses one person can run with AI, scored and backed by proof. A scheduled Claude task adds one or two every morning.

- `docs/` is the site, served by GitHub Pages. `docs/data/ideas.json` holds the ideas.
- `scripts/collect.py` lists what is new in the feeds named in `data/sources.json`.
- `scripts/ideas.py` checks and adds ideas. It opens each source and refuses an idea if the quoted words are not there.
- `.claude/skills/idea-radar-update/SKILL.md` is what the morning task follows. Edit it to change what counts as a good idea.

See it locally: `python3 -m http.server -d docs 8000`. Run the tests: `python3 -m unittest discover -s tests`.
