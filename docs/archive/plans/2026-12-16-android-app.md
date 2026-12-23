Archive: bugs now live in GitHub Issues, plans in pull-request descriptions (dev-notes 1.7.0).

# Android app and bridge (status: TABLED 2026-12-16)

Owner tabled this to focus on smart solve. Resume from here.

## State
- Branch `android-app` (from main). App in `android-app/`, bridge in `bridge/`, CI in `.github/workflows/android-apk.yml`.
- Source generated in Google AI Studio, imported as is; bridge fixed to the real `astro-id solve`/`moon` options.
- 9 languages (en fr de it es pt zh ja ko), same codes, names and order as the astro-id panel and Facet.
- Builds locally: JDK 17 + Android SDK 35 + Gradle 8.11.1 (`gradle testDebugUnitTest assembleDebug` in `android-app/`, `local.properties` points at the SDK). 1 unit test passes.
- Version id `astro-id-android-0.1.0-<sha>`: top bar shows 0.1.0, settings shows the full id.
- Bridge: `ASTRO_ID_REPO=<astro-id checkout> uv run --with fastapi --with "uvicorn[standard]" --with python-multipart uvicorn bridge.astro_id_bridge:app --host 0.0.0.0 --port 8765`. Verified a solve on examples/04 (112 objects, grade keep).

## Not done
- Never tested on a phone.
- Bridge has no auth: LAN only, never expose to the internet.
- Merge with round2-hunt2/integrate, rebase on smart-solve outputs (sky conditions, capture context), and the report-a-problem bundle.
- dev-notes review pass not run.
