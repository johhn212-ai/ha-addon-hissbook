# Typefaces

The panel's four typefaces, shipped with the add-on so that it never loads a
font from the internet. Each weight is split into two files by the letters it
covers: `latin` (basic Latin and Western European) and `latin-ext` (among
others, the Czech letters with a háček or a kroužek). The stylesheet names
both with a `unicode-range`, so a browser downloads only the files a page
needs.

| Family | Files | Upstream | Licence |
|---|---|---|---|
| IBM Plex Sans | `ibm-plex-sans-*` — 400, 400 italic, 500, 600, 700 | [IBM/plex](https://github.com/IBM/plex) | SIL Open Font License 1.1, `LICENSE-ibm-plex-sans.txt` |
| IBM Plex Mono | `ibm-plex-mono-*` — 400, 500, 600 | [IBM/plex](https://github.com/IBM/plex) | SIL Open Font License 1.1, `LICENSE-ibm-plex-mono.txt` |
| Space Grotesk | `space-grotesk-*` — 600, 700 | [floriankarsten/space-grotesk](https://github.com/floriankarsten/space-grotesk) | SIL Open Font License 1.1, `LICENSE-space-grotesk.txt` |
| Sora | `sora-*` — 600, 700 (headings of the Velín palette) | [sora-xor/sora-font](https://github.com/sora-xor/sora-font) | SIL Open Font License 1.1, `LICENSE-sora.txt` |

The WOFF2 files are the ones the Fontsource packages `@fontsource/ibm-plex-sans`,
`@fontsource/ibm-plex-mono`, `@fontsource/space-grotesk` and `@fontsource/sora`, version 5.3.0,
publish, unchanged. The licence files are copied from the same packages.
