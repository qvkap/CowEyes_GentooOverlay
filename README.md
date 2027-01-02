# CowEyes_GentooOverlay

Personal Gentoo overlay maintained by qvkap.

The release updater checks AyuGram, ElyPrismLauncher, OpenCode, Vesktop and the
Thorium AVX2 Debian package every six hours. It uses authenticated GitHub API
requests with bounded retries, rejects invalid release responses, and keeps the
DIST entries for older recipes when adding a new version. A failed upstream
check is reported as a failure; other packages are still checked and successful
updates can be committed independently.

Run the checks locally with Python 3.10 or newer and Bash:

    python3 -m unittest discover -s tests -v
    python3 .github/scripts/check_overlay.py
    python3 .github/scripts/update_ebuilds.py

The updater defaults to a dry run. Set GITHUB_TOKEN or GH_TOKEN to authenticate
API requests. Use --package opencode to check one package and --apply to write
new recipes and their manifest entries. The manual GitHub workflow also has a
dry_run input. Checking an already packaged release does not rewrite its files.

Overlay checks run on pushes and pull requests. They validate the updater's
regression tests, shell syntax and metadata XML for every package, and Manifest
checksum formatting. DIST coverage is checked for the packages handled by the
updater. CI does not download every old distfile, resolve all optional
dependencies, or compile the applications.

AyuGram 7.6.0 uses the complete upstream release archive with versioned Rust
dependencies, a system CppGir generator, and separate tinyasr, tinylid, tmath and
tmarkdown libraries. Its widget helper builds with Cargo's frozen/offline mode.
The overlay also provides the matching tg_owt snapshot and SRTP 2.8.3 with
OpenSSL support; Abseil 20260107.1 or newer comes from the Gentoo repository.

Automatically copied AyuGram candidates remain masked. The updater requires
the complete source asset and records its hashes before publishing a recipe.
Review source/dependency pins and verify the build before removing a candidate's
mask from profiles/package.mask. A successful release check alone does not
establish that a new source layout builds with the previous recipe.
