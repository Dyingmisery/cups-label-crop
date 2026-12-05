# Cutting a release

The image is already published and public:

`ghcr.io/dyingmisery/cups-label-crop`

linux/amd64 and linux/arm64. Releases so far:

| Tag | Date |
|---|---|
| v0.1.0 | 2026-11-24 |
| v0.1.1 | 2026-11-30 |

Image tags in use are `latest`, `0.1`, and `0.1.1`. v0.1.0 also published image tag `0.1.0`. `latest` is published from `main`. `0.1` is published from the newest `v0.1.*` tag.

Use this when cutting the next release. Listing updates for Unraid Community Apps are in [CA-SUBMISSION.md](CA-SUBMISSION.md).

## What CI does

[`.github/workflows/docker.yml`](../.github/workflows/docker.yml) runs on pull requests, on pushes to `main`, and on `v*` tags.

Tests run first: shellcheck, `addon/SHA256SUMS` up to date, the template and profile XML, the container end-to-end tests, and the add-on safety matrix. Publishing waits until those pass. Pull requests stop after the tests.

A push to `main` publishes `ghcr.io/dyingmisery/cups-label-crop:latest`.

A `v*` tag publishes:

- Image tags for the full version (`0.1.2`), the major.minor (`0.1`), and a short `sha-` tag. `latest` moves when that commit is on `main`.
- A GitHub release, created with generated notes when the release does not already exist.
- Two release assets from `git archive`: `cups-label-crop-<tag>.tar.gz` and `cups-label-crop-<tag>.tar.gz.sha256`. The tarball unpacks to `cups-label-crop-<tag>/` (for example `cups-label-crop-v0.1.1/`).

The README add-on steps download those assets from [the latest release](https://github.com/Dyingmisery/cups-label-crop/releases/latest) and run `sha256sum -c` on the `.sha256` file. Keep the asset names CI writes. Leave that README block as it is when you tag.

## Cut the next one

From a clone with push access, after the change is on `main` and the workflow on that commit is green:

```bash
git tag -a v0.1.2 -m "cups-label-crop 0.1.2"
git push origin v0.1.2
```

Use the version you are cutting. `v0.1.2` above is only the example of the next tag. Watch the tag workflow. When it finishes, that version and `0.1` are on GHCR, and the release has the tarball plus its checksum.

Edit the generated release notes when readers need an explanation. The v0.1.1 notes explain the full-size mock test label.

The same checks are in the README [Development](../README.md#development) section. Run those before tagging when you want the result locally first.

Unraid users pick up `latest` with the Docker Update button. The Community Apps template keeps pointing at `latest`.
