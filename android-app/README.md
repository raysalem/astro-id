# astro-id Android app (experimental)

**Experimental, not part of astro-id 1.0.0.** astro-id 1.0.0 is a desktop release (Windows, macOS, Linux): the
command line, the page in a desktop browser (`astro-id serve`) and the Facet add-on. Phones and tablets are not
supported in 1.0.0, and this app is not built, tested or released with it.

This folder holds a Kotlin (Jetpack Compose) client that sends a photo to the bridge in [`../bridge/`](../bridge/README.md),
which runs astro-id on a computer, and shows the names it returns. It is kept for later work.

The APK build workflow (`.github/workflows/android-apk.yml`) runs only when started by hand
(`gh workflow run android-apk.yml`); it no longer runs on push.
