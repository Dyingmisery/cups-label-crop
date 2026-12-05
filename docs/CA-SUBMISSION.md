# Updating the Community Apps listing

Unraid Community Apps accepted cups-label-crop on 2026-11-24. The app is listed. Use this when updating that listing. Cutting an image release is in [PUBLISHING.md](PUBLISHING.md).

Community Apps reads the default branch:

| File | Role |
|---|---|
| `templates/cups-label-crop.xml` | Docker template. `<TemplateURL>` is this file on `main`. |
| `ca_profile.xml` | Profile at the repo root. |
| `assets/icon.png` | Icon linked from the template and the profile. |
| `README.md` | Linked from `<ReadMe>` in the template. |

Edit those on `main`. The listing picks up the change on the next catalog build.

The template image is `ghcr.io/dyingmisery/cups-label-crop:latest`. A new version tag ships through that existing line.

## Support and forum links

Leave these as they are until a forum support thread exists:

- `<Support>` in `templates/cups-label-crop.xml` is `https://github.com/Dyingmisery/cups-label-crop/issues`.
- `<Forum>` in `ca_profile.xml` stays commented out. The placeholder comment is `https://forums.unraid.net/topic/REPLACE-WITH-SUPPORT-THREAD/`.

After you have posted the thread, set `<Support>` to that URL and uncomment `<Forum>` with the same URL. Keep the GitHub issues link in the README.

## Support thread draft

Post this yourself when you want a forum thread.

**Title:** `[Support] cups-label-crop – print Vinted/InPost/Evri A4 labels as 4x6 on any label printer`

> **cups-label-crop** is a CUPS print server with AirPrint and a Label Crop queue for sellers.
>
> Print a carrier A4 or Letter PDF (Vinted, InPost, Evri, and others) to **Label Crop**. The container finds the label, crops it, turns it upright, and sends a sharp 4x6 label to your thermal printer.
>
> - Zebra, Rollo, Munbyn, SATO, DYMO, Brother, and other CUPS label printers
> - AirPrint on the same network (host networking)
> - Vendor `.deb` drivers in `appdata/cups-label-crop/drivers`, installed at every start
> - Configurable label size (4x6, 100x150 mm, 4x4), padding, and rotation
> - amd64 and arm64
> - GPL-3.0. Label detection follows [dodopus/vinted-label-4x6](https://github.com/dodopus/vinted-label-4x6)
>
> **Setup**
>
> 1. Install from Community Apps. Keep Network on host, and set an admin password.
> 2. Open the WebUI (port 631) and add your label printer with the queue name from *Target printer queue* (default `Label_Printer`). Set its default media to 4x6.
> 3. Print the carrier PDF to **Label Crop**.
>
> Remote printing over Tailscale is covered in the README. There is also an add-on installer for a CUPS server you already run.
>
> **Links:** https://github.com/Dyingmisery/cups-label-crop · Image: `ghcr.io/dyingmisery/cups-label-crop`
>
> When asking for help, please post the printer model and how it is connected, `docker logs cups-label-crop`, and the job message from the CUPS web UI. If a label is detected wrongly, an anonymised sample PDF helps. **Please do not post real labels; they contain names and addresses.**
>
> If another CUPS container already uses host networking, stop it first. Both need port 631.
