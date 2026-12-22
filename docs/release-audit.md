# Release artifact and source audit

English | [简体中文](zh-CN/release-audit.md)

The release build creates a runtime wheel and a source distribution from the
same checkout. The wheel contains the `cdxml_om` runtime package and normal
wheel metadata. The sdist contains that runtime source plus `README.md`,
`LICENSE`, `pyproject.toml`, generated `PKG-INFO`, and Hatchling's small
`.gitignore` marker. Neither archive may contain tests, fixtures, notebooks,
developer tools, canonical schema inputs, or specification source bytes.
`tools/check_package.py` enforces these allowlists and installs the exact wheel
and sdist in separate isolated environments before running the runtime smoke
test.

The audit build for version `0.1.0.dev0` on 2026-10-07 contained:

| Artifact | Total files | Runtime source files | Other allowed files | Compressed size |
| --- | ---: | ---: | ---: | ---: |
| Wheel | 257 | 253 | 4 wheel metadata/license files | 307,516 bytes |
| Sdist | 258 | 253 | 5 root metadata/readme/license/ignore files | 170,773 bytes |

The isolated smoke test installed these exact CDXML-OM artifacts. Network access
was unavailable, so it seeded the permitted `lxml` dependency from a temporary
wheel reconstructed from the local UV cache's extracted distribution; all 173
hashed entries in the cached `RECORD` were verified before use. The reconstructed
dependency wheel was not treated as byte-identical to an upstream wheel.
The exact artifacts passed the isolated smoke on Python 3.11.13, 3.12.11,
3.13.9, and 3.14.0. The build and sdist installation used the cached Hatchling
backend without build isolation because the environment could not access an
index; runtime smoke environments still contained only the installed project
artifact and `lxml`.

Both archives contained zero DTD, tests, corpus fixtures, notebooks, schema
inputs, or development-tool files. Recheck the built artifacts for each
release; the checked-in allowlists are the enforceable contract, while these
counts and sizes are the recorded baseline for this build.

The DTD is used by schema compiler, coverage, and evidence tooling in a full
checkout. Generated package code is static, and importing the installed runtime
does not require the DTD, schema YAML, or development tools. A minimal sdist is
therefore installable without the DTD; it does not provide the repository's
schema development commands. The checkout copy and its pinned SHA-256 remain
useful for reproducible source review and generation.

## Vendor DTD status

The vendored file is identified at
[`schema/sources/README.md`](../schema/sources/README.md) as a snapshot from
Revvity's CDXML endpoint. Its header identifies the old ChemDraw DTD revision
but contains no license grant. The repository's MIT license covers project
authored material and does not establish rights for the DTD. The available
repository evidence therefore does not establish permission to redistribute
the DTD.

Wheel and sdist allowlists now omit the DTD bytes. The Git repository still
contains the snapshot, so GitHub source archives and public source checkout
remain outside that package-content mitigation. Rights review or an authorized
source-acquisition arrangement is an external release prerequisite. This is a
record of repository evidence, not a legal conclusion.

If a developer needs to restore a missing local snapshot, the source readme
documents an explicit download to `/tmp`, SHA-256 verification, and copy into a
full checkout. The package runtime never downloads or opens it.

## Repository protection

No GitHub repository settings were changed during this audit. Configure
protection for the default branch to require pull requests and successful CI
checks for every supported Python version, and to prevent force pushes and
branch deletion. Keep release tags under a separate `v*` tag ruleset limited to
release maintainers, as described in the
[release workflow guide](releasing.md). Apply settings in GitHub after review;
the checked-in workflow cannot enable repository protection by itself.
