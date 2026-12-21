# my-skills

Personal collection of graduated, battle-tested Agent Skills by Ray (`bigbitbox`).  
Compatible with Hermes Agent, Claude Code, Codex, Cursor, and any `SKILL.md`-compatible agent harness.

## Skills

| Skill | Description | Requirements |
|---|---|---|
| [`ui-callout`](skills/ui-callout/SKILL.md) | Locate UI controls and annotate screenshots with high-contrast boxes, arrows, numbered badges, CJK callout pills, and spotlight dimming. | Python 3.10+ & Pillow (`pip install pillow` or `uv run --with pillow`) |
| [`hci-align`](skills/hci-align/SKILL.md) | Interaction-alignment gate & fast zero-dependency prototyping (**L1**) before touching production UI/CLI/bot code. | None (optional Node.js for `node --check` & headless browser for screenshot checks) |
| [`craft-ui`](skills/craft-ui/SKILL.md) | Elevate validated prototypes from "generic AI web page" to daily-driver product craft (**L2**: `cft`/`cft2`) and ship-ready polish (**L3**: `cft3`). | None (optional Node.js & Playwright for multi-theme visual verification) |

### How They Fit Together

```text
hci-align (L1: align mental model & layout via fast throwaway HTML/mock)
   └──▶ craft-ui (L2: strip scaffolding, multi-style tactile craft → L3: final breakpoints & ship)
           └──▶ ui-callout (annotated visual walkthroughs, feature tours & change showcases)
```

---

## Install

**Install all skills via `skills` CLI (Claude Code / Codex / Cursor / etc.):**

```bash
npx skills add bigbitbox/my-skills
```

**Install individual skills via Hermes Agent:**

```bash
hermes skills install bigbitbox/my-skills/skills/ui-callout
hermes skills install bigbitbox/my-skills/skills/hci-align
hermes skills install bigbitbox/my-skills/skills/craft-ui
```

**Or clone and symlink directly:**

```bash
git clone https://github.com/bigbitbox/my-skills.git
ln -s "$(pwd)/my-skills/skills/ui-callout" ~/.agents/skills/ui-callout
ln -s "$(pwd)/my-skills/skills/hci-align"  ~/.agents/skills/hci-align
ln -s "$(pwd)/my-skills/skills/craft-ui"   ~/.agents/skills/craft-ui
```

---

## `ui-callout`

> When you ask an agent *"Where is this setting?"*, *"Which button should I click?"*, or simply reply `uicall`, it captures the UI, grounds exact element bounds (AX / DOM / SVG / 0–1000 grid fallback), renders a CleanShot-style callout image, visually self-checks for alignment and overlap, and delivers it inline.

![ui-callout example](assets/ui-callout-example.png)

### Highlights

- **Coordinate-grounded, never blind-guessed**: Native support for `px`, `norm1000`, `norm1`, `window` (desktop AX bounds), and `css` (DOM `getBoundingClientRect` + Retina 2× scaling).
- **0–1000 grid fallback**: Built-in `--grid` overlay for user-supplied screenshots, Canvas apps, or apps where AX trees shouldn't be read.
- **High-contrast vector-crisp rendering**: 2× supersampled anti-aliased rounded boxes, circles, white-halo leader arrows, step badges, spotlight dimming, smart auto-avoiding pill labels, and automatic CJK font discovery across macOS, Linux, and Windows.
- **Mandatory visual self-check loop**: Instructs the agent to inspect every rendered screenshot before sending and re-render if anything clips or overlaps.

### Standalone CLI Usage

`skills/ui-callout/scripts/annotate.py` can also be invoked directly without an agent:

```bash
# Annotate a screenshot
uv run --with pillow python skills/ui-callout/scripts/annotate.py input.png output.png \
  --spec-json '{
    "coord_space": "norm1000",
    "title": "Enable Proxy Settings",
    "items": [
      {"type": "box", "bbox": [755, 65, 955, 138], "step": 1, "label": "Click Settings", "color": "red"}
    ]
  }'

# Render a 0..1000 coordinate grid for manual or vision-assisted positioning
uv run --with pillow python skills/ui-callout/scripts/annotate.py input.png grid.png --grid
```

---

## `hci-align` & `craft-ui`

A progressive 3-tier UI/UX workflow that keeps fast exploration separate from high-craft polish:

- **L1 (`hci-align`)**: Stops the agent from jumping straight into production UI code. Diagnoses whether friction is **mental model / flow**, **information hierarchy**, **interaction friction**, or **visuals**, then iterates rapidly in a single-file throwaway HTML/CLI/bot prototype until you sign off.
- **L2 (`craft-ui`, triggered by `cft` / `cft2`)**: Inherits the approved L1 skeleton verbatim, strips demo scaffolding, forbids generic dark-gray SaaS card skins, and builds 2–4 genuinely distinct material/typography/tactile style directions with a corner switcher + headless multi-theme visual verification.
- **L3 (`craft-ui`, triggered by `cft3`)**: Locks the winning style, removes prototype switchers, completes breakpoints/light-dark/edge states/IME safety (`isComposing`), and verifies each viewport independently before shipping.

## Development & Tests

```bash
uv run --with pillow python -m unittest discover -s tests -v
```

## License

[MIT](LICENSE)
