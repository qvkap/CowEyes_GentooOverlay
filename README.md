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
regression tests, ebuild shell syntax, metadata XML and DIST coverage/checksum
format for the packages handled by the updater. They do not download every old
distfile, resolve all optional dependencies, or compile the applications.

AyuGram 7.6.0 is masked: its automatically copied 7.2.9 recipe references removed
CMake/rlottie files and does not handle the newer Rust, Markdown and speech
dependencies. New automatically copied AyuGram candidates are also masked.
Update the packaging and verify the build before removing a candidate's mask
from profiles/package.mask. A successful release check alone is not evidence
that a new upstream source layout builds with the previous recipe.
