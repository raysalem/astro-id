# astro-id: setup

## Install (users)
Moved to the [user guide, "Requirements and one-time setup"](GUIDE.md#2-requirements-and-one-time-setup).

## Develop
1. Clone, then `uv sync --frozen`.
2. Run the suites in [TESTING](TESTING.md).
3. Work in a branch or worktree, never in a checkout a running Facet add-on uses: the add-on restarts itself when its files change.
4. Check: clone https://github.com/raysalem/dev-notes beside this repo, then `python ../dev-notes/tools/check.py --repo .` prints `0 error(s)`.

## Configuration
| Key / file | Default | Meaning |
|---|---|---|
| `astro-id.toml` (per folder or album; an older `astro-id.json` is read) | none | notes, site, clock offset, tolerance, source (JPG/RAW), export options, `[photos]`; see [REFERENCE](REFERENCE.md) |
| `<photo>.astro-id.toml` (per photo) | none | one photo's own time, site and notes; see [GUIDE](GUIDE.md#remember-it-one-file-per-folder-one-file-per-photo) |
| Facet add-on manifest | written by `astro-id facet install` | one `addon.json` under Facet's data folder |

## Environment variables
| Name | Used for | Required |
|---|---|---|
| `ASTAP_PATH`, `ASTAP_DB` | where the solver and its star database are | no (PATH and default folders are searched) |
| `FACET_URL`, `FACET_TOKEN`, `FACET_ADDON_ID`, `FACET_LAUNCH_SECRET` | set by Facet when it starts the add-on | add-on only |
| `FACET_EDITION_PASSWORD`, `FACET_USERNAME`, `FACET_PASSWORD` | stand-alone `astro-id facet sync/serve` credentials | stand-alone Facet use only |
| `FACET_DIR` | a Facet checkout for the `facet_contract` tests | no (tests skip without it) |

Names only, never values.
