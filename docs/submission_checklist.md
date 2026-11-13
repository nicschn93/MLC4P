# HardwareX submission checklist (repository-relevant items)

Derived from the HardwareX Guide for Authors (retrieved 13 Nov 2026) and the HardwareX article template. Re-check against the current guide before submission. This file can be deleted before the first release.

## Before submission

- [ ] All designs under an open-hardware license (guide: "All designs must be submitted under an open hardware license"), see [LICENSE.md](../LICENSE.md)
- [ ] Design files table in `README.md` identical to the table in the manuscript (filename, file type, license, location)
- [ ] `bom/BOM.csv` complete: designator, component, number, cost per unit, total cost, source, material type
- [ ] Build instructions, operation instructions and validation reproducible by a third party (`docs/`)
- [ ] Scientific application demonstrated (mandatory for electronics articles)
- [ ] Safety section filled (`docs/safety.md`)
- [ ] Third-party material (libraries, 3D models, photos, figures) licensed for redistribution or removed; permissions in hand
- [ ] No credentials, personal data or unpublished third-party data in the git history

## Persistent archive (GitHub is NOT an approved repository for HardwareX)

HardwareX's repository instructions (Zenodo record 3944758, 2020; template 2021) list only **Mendeley Data, OSF and Zenodo** as approved repositories. GitHub/Google Drive are explicitly not permitted as the primary location because content can change after publication. A GitHub link may be added as a *second* link in the specifications table. Zenodo and OSF repositories must be public at submission; Mendeley Data may be embargoed during review. Non-commercial licenses are not accepted. Verify the current rules in the submission system / template, the sources are a few years old.

The guide applies Research-Data **Option B**: deposit data in a relevant repository, cite and link it in the article, or explain why this is not possible. Software and datasets are cited with a DOI (the guide's own example cites software on Zenodo).

- [ ] Connect the repository to Zenodo (Zenodo → GitHub → enable repo), then publish a GitHub release `v1.0.0` → Zenodo issues a DOI
- [ ] Alternatively / additionally deposit the design files on **Mendeley Data** (supported by the journal, DOI can be entered at submission, datasets are shown next to the published article)
- [ ] Add DOI to `README.md` and `CITATION.cff`, cite in the manuscript as `[software]` / `[dataset]` reference with: authors, title, repository, version, year, DOI
- [ ] Tag the release **before** submission and do not change it; continue development on `main`
- [ ] Zenodo archives only the plain git tree: no Git LFS, keep files small (GitHub warns above 50 MB, blocks above 100 MB per file)

## Manuscript items related to the files (not stored in this repo)

- Figures as separate files (`Figure_1`, `Figure_2`, …), vector as EPS/PDF, photos ≥ 300 dpi (≥ 1063 px single column / 2244 px full page), line art ≥ 1000 dpi
- Graphical abstract (required): ≥ 1328 px wide, longest side horizontal, TIFF/EPS/PDF/Office, readable at 13 cm width
- Highlights (encouraged): separate file, 3–5 bullets, ≤ 85 characters each, file name contains "highlights"
- SI units; tables and equations as editable text
- Supplementary files: submit with the manuscript, cite in text with a caption (can only be changed at revision)
- Declaration of generative AI use (section before the reference list), if AI tools were used beyond basic grammar/spelling checks
- CRediT author contribution statement; funding statement; competing-interest declaration
