# Making it yours

Where each kind of change goes, from the most upgrade-proof to the least. When the athlete asks for a change ("show
X", "drop Y", "my zones are wrong", "add my pain score"), the agent puts it at the **first level that can do it**.

| Change | Where | At an upgrade |
|---|---|---|
| A threshold, zone, unit, the modules and sports, run-name rules | `config.json` ([config.md](config.md)) | kept |
| The plan, race plans, reviews, observations, texts about the athlete | `data/` ([data.md](data.md)) | kept |
| A note or commentary box at a place on a page | `data/insights.json` → a slot ([plugins.md](plugins.md)) | kept |
| Computed content, its own charts, a new tracker | a plugin in `plugins/` ([plugins.md](plugins.md)), often started from `examples/plugins/` | kept; checked against the new version |
| A fix or an improvement other athletes would want too | a pull request to pacecraft | yours to keep once it is merged |
| Anything else, just for this athlete | a **logged local change** to the engine (below) | re-applied by intent |

**Never edit the generated files** (`*.html`, `assets/`, the generated `data/` files listed in AGENTS.md): every
build rewrites them, so an edit there lasts until the next refresh. Every page says so in its first lines.

## Slots: where insights and plugins appear

`python3 build/build.py --slots` lists every page's slots. Every page has:

- `top`: under the title and its intro;
- `section:<id>` at the end of each section, where `<id>` is the section's anchor (the part after `#` when you
  click it in the page index): `section:v150`, `section:heart-rate-at-fixed-paces`, `section:breaks`…;
- `end`: after the last section, before Sources.

Some pages also have named slots in the middle of a section (`fitness.html` → `v150-reading`, `races.html` →
`endurance`…). A slot changes nothing until an insight or a plugin fills it. Missing one? Ask for it upstream: a new
slot is a one-line change that helps everyone.

## Logged local changes

When nothing above can do it, the engine is changed, but in a way the next upgrade can carry forward:

1. **A branch of your own.** Engine commits go on a branch called `local` (`git switch -c local` the first time);
   `main` stays equal to pacecraft, so `git log main..local` is exactly what is yours.
2. **One commit per change**, message `local: <title>`, made after the usual check (AGENTS.md → Changing the engine):
   the only differences on the pages are the ones meant.
3. **An entry in `LOCAL_CHANGES.md`** (next to AGENTS.md, on the `local` branch only, so it never conflicts):

   ```markdown
   ## Three weeks on the overview calendar (2027-02-03)
   - **What:** the overview calendar shows 3 weeks instead of 5.
   - **Why:** only the next two weeks matter to me; on the phone the rest is noise.
   - **Files:** build/pages/overview.py (`calendar_weeks`)
   - **Commits:** 1a2b3c4
   - **Check:** index.html → Calendar has 3 week rows.
   - **Upstream:** no (taste) | proposed: <pull request link> | merged in <commit>
   ```

   *What* and *Why* are what the upgrade re-applies when the code around the change has moved; *Check* is how it
   confirms the change survived.

At each upgrade (`skills/sports-upgrade`), `local` is rebased onto the new `main`:

- A **conflict** is resolved by intent, not by merging text: read the entry's What and Why and the incoming commit,
  then re-apply the intent to the new code. When it is unclear, ask the athlete.
- If the new version **already does it** (often because the change went upstream), its code is taken and the entry
  marked `merged in <commit>`, then removed at the next upgrade.
- After the rebuild, every entry's **Check** is verified on the pages.

A local change that would help others: propose it upstream as a pull request and keep the entry until it is merged.
