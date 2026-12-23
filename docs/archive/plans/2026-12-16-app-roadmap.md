Archive: bugs now live in GitHub Issues, plans in pull-request descriptions (dev-notes 1.7.0).

# astro-id app: product ideas and roadmap (status: TBD, owner's ideas 2026-12-16)

Not built. A ranked list of what the phone app could become.

## Goal
No revenue. The aim is a good, free, open-source app that gets attention.
**No paywall, subscription, ads or pay-per-solve**: dropped on purpose.
Running cost to the owner stays near zero: the user's own desktop or laptop is the default solver;
any cloud option must be free-tier or near-zero when idle.

## Scoring
Each idea is scored 1-5 (5 = best): **Delight** (how much users love it), **Wow** (showcase and demo value, gets shared),
**Cost** (5 = near-zero running cost to the owner), **Effort** (5 = small build), **Risk** (5 = low technical risk).
**Total** = sum, max 25.

| # | Idea | Delight | Wow | Cost | Effort | Risk | Total | Phase |
|---|---|---|---|---|---|---|---|---|
| 1 | Simple GPS + time screen for a capture session (confirm site, clock offset, mount, start/end); also for satellite/ISS setups | 4 | 2 | 5 | 5 | 5 | **21** | Now (polish) |
| 2 | Phone as viewer + remote: solve on the user's home desktop/laptop over a connection (today's LAN bridge, then a secure tunnel) | 4 | 3 | 5 | 4 | 4 | **20** | Next |
| 3 | "Smart photo": capture on the phone and get an exact solve back (names, grade, labeled copy) | 5 | 5 | 4 | 3 | 3 | **20** | Next (on top of 2) |
| 4 | 2D/3D visualization across a large data set (sky map of all solved photos, 3D sky view) | 4 | 5 | 5 | 2 | 3 | **19** | Later (needs saved WCS) |
| 5 | 3D prints from aggregated photos (star dome, lithophane, relief map) | 3 | 5 | 5 | 2 | 3 | **18** | Future |
| 6 | Multi-photo stacking across a session or collection | 4 | 3 | 5 | 2 | 3 | **17** | Later (engine first) |
| 7 | Cloud solver (AWS or similar) for users with no desktop | 4 | 3 | 2 | 3 | 3 | **15** | Only if free-tier / near-zero idle cost |
| 8 | Equatorial-mount / tripod rig link: phone records geo and pointing data in line with the mount; camera-to-phone connection | 3 | 4 | 5 | 1 | 1 | **14** | Future (least favorite, most complex) |

## Notes per idea
1. **GPS + time screen.** Phone GPS and network time beat the camera's: record site, UTC time and the camera clock
   offset (photograph the phone clock with the camera), plus mount type (fixed / tracking). Feeds the smart optimizer's
   capture context (`docs/plans/2026-12-16-smart-solve.md` on branch `smart-solve`).
2. **Home solver connection.** Today: LAN bridge (`bridge/`, port 8765, no auth, LAN only). Next: pairing by QR code
   and a tunnel (Tailscale or a relay) so it works away from home. Zero running cost to the owner; the user's own PC works.
3. **Smart photo.** Phone camera or gallery shot + GPS + time sent with the photo, so the solve is exact.
4. **Visualization.** Keep each frame's WCS. Reuse Aladin Lite / HiPS (`reproject` to build a HiPS of the user's
   photos) instead of writing a 3D engine.
5. **3D prints.** STL via trimesh from the star catalog + solved frames.
6. **Stacking.** The engine already registers stack frames (`astro_id/stack.py`); reuse Siril / DeepSkyStacker
   formats rather than writing a stacker.
7. **Cloud solver.** ASTAP + catalogs in a scale-to-zero container (Cloud Run, AWS Lambda + EFS). Per-solve cost to the
   owner and privacy duties (photos carry GPS). Only with a free tier or near-zero idle cost, only after 2 shows
   demand. No paid tier.
8. **Mount rig link.** Bluetooth/Wi-Fi to the camera (vendor SDKs differ per brand) and the mount
   (INDI/ASCOM/SynScan). High effort, fragmented hardware. Parked.

## Polish backlog (current app, before any new feature)
- First test on a real phone (never done).
- Pairing instead of typing an IP; show bridge and astro-id versions in settings.
- "Report a problem" button: build the debug bundle and open the GitHub issue form.
- Use the new frame fields (sky conditions, solve hint, collection) once the engine ships them.
- Camera clock-offset helper (photo of the phone's clock).

## Reach ("best market" = attention, not pricing)
- Play Store listing: free, good screenshots, 9 languages already.
- Astro communities: Cloudy Nights, r/astrophotography, AstroBin.
- A GitHub repo worth starring: clear README, example results, MIT licence.
- A short demo video: phone photo in, named sky out.

## Recommendation
Do 1, then 2, then 3 on top of 2: the core promise (exact solve from the phone) at zero running cost.
3 plus 4 make the demo video. Decide on 7 (cloud) only with usage numbers from 2.

## Market scan
Source: Gemini pass, raw in `2026-12-16-market-scan.md` (unverified numbers; use the shape, not the figures).

- **The gap:** phone sky apps (Stellarium Mobile, SkySafari, Star Walk, SkyView) point by compass/AR, which drifts; they never solve the user's actual photo. Desktop solvers (ASTAP, Siril, PixInsight, astrometry.net) assume telescope workflows, need a PC, and fail on Moon close-ups.
- **What users complain about:** compass drift, ads that ruin night vision, paywalled catalogs, nova.astrometry.net queues and no signal at dark sites, wide-angle tripod solves failing, wrong camera clocks, Moon photos no solver handles, manual culling of hundreds of frames. astro-id already answers most of these (offline local solve, 0-100 confidence, Moon labels, keep/review/reject, clock offset).
- **Watch:** a few new phone plate-solver apps (AstroHelm, SkEye Cam, Sideris, SkySolver web) and smart-telescope apps (Seestar, Dwarf) that solve on-device. Not verified; check before claiming "first".
- **Lead demo (shippable today):** a silent 10-15 s before/after: a raw tripod star photo snaps to labels with confidence badges, then a Moon close-up gets its maria, craters and Apollo sites, then a flash of keep/review/reject. Put it at the top of the README.
- **Channels, in order:** Show HN; Cloudy Nights "New Freeware Announcements"; FOSS-friendly YouTube astro creators; GitHub topics, awesome-astrophotography lists and F-Droid; Play keywords that big apps ignore ("plate solver", "identify stars in photo", "moon crater identifier"). Reddit r/astrophotography restricts tool self-promotion: take part, do not announce.
