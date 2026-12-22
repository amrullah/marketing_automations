# Diagrams

SVGs made with the [archify](https://github.com/tt-a1i/archify) Claude Code skill. The diagram
definitions are in `src/`. To update a diagram, edit its source, then rebuild and export it:

```bash
A=~/.claude/skills/archify/bin
node $A/archify.mjs finalize workflow docs/diagrams/src/owner-journey.workflow.json .archify/owner-journey/owner-journey.html --quality showcase
node $A/export-svg.mjs .archify/owner-journey/owner-journey.html docs/diagrams/owner-journey.svg auto
```

The type after `finalize` is the middle part of the source file name. The data model uses
`--quality standard`. `export-svg` won't overwrite an existing file, so delete the old SVG first.
The interactive HTML versions stay in the git-ignored `.archify/` folder.
