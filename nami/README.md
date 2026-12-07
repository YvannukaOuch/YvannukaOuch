# 波 · nami

The contribution graph on my profile: the last year as windows onto Hokusai's *Great Wave*. Every
day is a square cut out of the print. Days with contributions show it in colour, quiet days only as
a grey ghost, so the busier the year, the more of the wave comes through.

草ではなく、波。 Japanese developers call the contribution squares 草, "grass". Here they are waves.

- `make_nami.py` draws `nami.svg` from my contributions. It uses only Python's standard library.
- `.github/workflows/nami.yml` runs it every day and puts the result on the `output` branch.
- `assets.json` holds the print and the outlines of every character drawn, so the SVG loads
  nothing and looks the same everywhere.

## Credits

- **Katsushika Hokusai, *Under the Wave off Kanagawa* (神奈川沖浪裏), ca. 1830–32.**
  The Metropolitan Museum of Art, H. O. Havemeyer Collection, 45434. Public domain (CC0, Open Access).
- **Fonts:** Zen Kaku Gothic New, Dela Gothic One, Shippori Mincho and Space Mono. They are under the
  SIL Open Font License, and the licences are in `LICENSES/`.
