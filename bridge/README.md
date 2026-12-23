# astro-id Android bridge (experimental)

**Experimental, not part of astro-id 1.0.0.** astro-id 1.0.0 is a desktop release (Windows, macOS, Linux): the
command line, the page in a desktop browser (`astro-id serve`) and the Facet add-on. Phones and tablets are not
supported in 1.0.0.

`astro_id_bridge.py` is a small FastAPI server for the experimental Android app in [`../android-app/`](../android-app/README.md):
it takes an uploaded photo, runs astro-id on it from this checkout (or the one named by `ASTRO_ID_REPO`) and returns
the names as JSON. Its packages are in `requirements.txt`; they are not astro-id's own dependencies. It has no
login: never expose it beyond a network you trust. It is kept for later work.
