# Mac signing and notarization setup

Mac release tags now require Developer ID signing and Apple notarization for
both arm64 and x64, separately for GUI and CLI. Normal main/PR builds remain unsigned development artifacts.
Existing v0.1.3 and earlier downloads remain unsigned; this change does not alter
published packages. The first notarized release requires the setup below and a
new version/tag after its signed packages pass verification.

## 1. Create the Developer ID Application certificate

On your Mac, sign into your Apple Developer account as the Account Holder (or
use an existing valid Developer ID Application certificate you control).

1. Open **Keychain Access → Certificate Assistant → Request a Certificate From
   a Certificate Authority**. Enter your email and a key name, leave the CA email
   empty, and save the certificate signing request (CSR) to disk.
2. Open [Apple Developer → Certificates](https://developer.apple.com/account/resources/certificates/list),
   click **+**, and choose **Developer ID Application**. Upload the CSR and
   download the certificate. This is different from Apple Development, Apple
   Distribution, Mac App Distribution, and Developer ID Installer.
3. Double-click the downloaded `.cer` on the same Mac that created the CSR.
   In Keychain Access, select **login → My Certificates**. Expand the
   **Developer ID Application: … (TEAMID)** entry and confirm a private key
   appears underneath it.
4. Export that certificate **with its private key** as `PixelForge-DeveloperID.p12`.
   Protect the export with a strong password and retain it securely.
5. Copy your ten-character **Team ID** from your Apple Developer membership details.

If no private key is shown or `.p12` export is unavailable, this Mac does not have
that certificate's private key. Import the original certificate/key pair or create
a new CSR and certificate. A `.cer` file alone cannot sign software.

Apple's guides: [Developer ID certificates](https://developer.apple.com/help/account/certificates/create-developer-id-certificates)
and [create a CSR](https://developer.apple.com/help/account/certificates/create-a-certificate-signing-request).

## 2. Create the notarization API key

1. Open [App Store Connect](https://appstoreconnect.apple.com/) → **Users and
   Access → Integrations → App Store Connect API → Team Keys**.
2. The Account Holder may need to request API access first. Generate a dedicated
   team key named **Pixel Forge Notarization**, with the **Developer** role.
   Creating team keys requires Account Holder/Admin access.
3. Download the `.p8` private key and store it securely. Apple only allows this
   download once. Copy the **Key ID** and the team's **Issuer ID**.

Use a **team API key** for this workflow; individual keys use a different
notarytool authentication shape. Team keys can access multiple apps, so keep
this key dedicated to CI and revoke it if compromised. This does not require
creating an App Store listing or distributing Pixel Forge through the App Store.

Apple's guides: [App Store Connect API](https://developer.apple.com/help/app-store-connect/get-started/app-store-connect-api/)
and [custom notarization workflows](https://developer.apple.com/documentation/security/customizing-the-notarization-workflow).

## 3. Add six GitHub repository secrets

Open [Pixel Forge Actions secrets](https://github.com/cipherfall-tcg/pixel-forge/settings/secrets/actions)
and select **New repository secret** for each entry:

| Secret | Value |
| --- | --- |
| `MACOS_CERTIFICATE_P12_BASE64` | Base64 encoding of the exported `.p12`, including its private key |
| `MACOS_CERTIFICATE_PASSWORD` | Password protecting that `.p12` |
| `APPLE_TEAM_ID` | Your ten-character Apple Developer Team ID |
| `APPLE_API_KEY_P8_BASE64` | Base64 encoding of the downloaded `.p8` private key |
| `APPLE_API_KEY_ID` | App Store Connect team API Key ID |
| `APPLE_API_ISSUER_ID` | App Store Connect team Issuer ID (UUID) |

Using the GitHub CLI on your Mac avoids printing private keys to the terminal.
Replace the example filenames with your actual local paths:

```sh
base64 -i "$HOME/Downloads/PixelForge-DeveloperID.p12" | tr -d '\r\n' | gh secret set MACOS_CERTIFICATE_P12_BASE64 --repo cipherfall-tcg/pixel-forge
base64 -i "$HOME/Downloads/AuthKey_YOURKEYID.p8" | tr -d '\r\n' | gh secret set APPLE_API_KEY_P8_BASE64 --repo cipherfall-tcg/pixel-forge
```

Run these commands one at a time; `gh` prompts for each value:

```sh
gh secret set MACOS_CERTIFICATE_PASSWORD --repo cipherfall-tcg/pixel-forge
gh secret set APPLE_TEAM_ID --repo cipherfall-tcg/pixel-forge
gh secret set APPLE_API_KEY_ID --repo cipherfall-tcg/pixel-forge
gh secret set APPLE_API_ISSUER_ID --repo cipherfall-tcg/pixel-forge
```

Keep the originals in your secure credential storage. Do not put private keys,
`.p12` files, passwords, or their base64 encodings into this public repository,
issues, logs, or chat. An organization secret is also usable if its repository
access policy explicitly includes Pixel Forge.

## 4. Build and verify a new release

Before building packages, you can run **Actions → Check Mac signing credentials →
Run workflow** on main. This checks the certificate/key pair and notarization
login without publishing a release. Its diagnostic artifact contains certificate
and private-key bag counts, certificate-type counts, and Team ID match booleans;
it does not contain private keys, subject names, passwords, or the Team ID value.

After configuration, follow [the release procedure](development.md#publish-a-release)
with a new version (for example `0.1.4`). Do not move the existing v0.1.3 tag.

For each Mac architecture, the tag job builds and independently verifies both
**Pixel Forge.app** (GUI) and **Pixel Forge CLI.app** (CLI runtime):

1. Imports the certificate and SHA-256-pinned public Developer ID intermediates
   from Apple into an isolated temporary keychain (without overriding root trust), selects its
   Developer ID Application identity matching Team ID, and stores a validated
   notarytool profile there. Raw `.p12`/`.p8` files are then removed.
2. Supplies the identity to PyInstaller and explicitly signs nested Mach-O files,
   including Node, Python, Qt libraries, and plugins, before the outer app.
   Signatures use hardened runtime and secure timestamps. Executables allow
   Node JIT and Python/libffi executable memory; library validation remains enabled.
3. Runs each product’s frozen smoke test after signing. GUI checks validate its
   foreground entry point and launch through Launch Services (`open`); CLI checks
   validate its background runtime bundle and shell launcher.
4. Submits an app ZIP with `xcrun notarytool`, waiting up to 20 minutes for
   **Accepted**. Rejections and timeouts fail the release; there is no unsigned fallback.
5. Staples the ticket to the `.app`, validates it, and checks the Developer ID
   signature, Team ID, hardened runtime, and Gatekeeper assessment.
6. Creates the final distribution ZIP after stapling. The extracted archive must
   pass signature/ticket/Gatekeeper verification and the frozen smoke test again.
7. Packages the stapled GUI app in a DMG with an Applications shortcut. Signs
   the DMG, submits it directly for notarization, staples the disk image ticket,
   and checks its signature and Gatekeeper disk-image assessment. Mounts it
   read-only and verifies a copied installation, including Launch Services.
8. Removes the temporary keychain and restores the keychain search list in an
   always-run cleanup step, including when earlier steps fail.

The publisher requires notarization evidence for all six Mac packages (four ZIPs and two GUI DMGs), matching
Apple Team IDs and SHA-256 hashes of the exact final downloads. It records the
submission IDs, verification results, and hashes in `release-info.json`. Signing
and notarization diagnostics are included in the workflow evidence artifact.
Credentials and submission ZIPs are outside the repository and upload paths.

Signing runs only on pushed `v*` tags. PRs, main pushes and manual development
builds do not import credentials or contact Apple. Keep release-tag write access
restricted to trusted maintainers; consider a GitHub tag ruleset for `v*`.
Windows signing is separate and is not enabled by this change.

## Troubleshooting and acceptance

- **Missing GitHub secrets:** configure all six above. Mac tag jobs intentionally
  fail rather than publishing unsigned apps.
- **No matching identity:** export a valid Developer ID Application certificate
  together with its private key, check the password and Team ID, and replace the
  GitHub secrets. Revoked or expired certificates cannot be used.
- **API authentication fails:** use a team API key, correct Key/Issuer IDs, and
  the matching `.p8`; check team membership and API access.
- **Apple rejects the submission:** inspect `notary-log.json` in the failed job's
  evidence artifact. Do not bypass notarization or publish the unsigned archive.
- **Notary timeout/stapling delay:** Apple can take longer than the configured
  wait. Retry failed jobs after checking the submission; publication remains blocked.
- **Expired/rotated credentials:** replace the relevant repository secrets before
  tagging the next release. Never include secret values in an issue.

For desktop acceptance, download each Mac GUI DMG through a browser on the
corresponding hardware, open it, drag **Pixel Forge.app** onto Applications, eject
the image, and launch the installed app from Finder.
Confirm the unverified-developer/malware-verification warning is absent; macOS may
still show its normal first-open confirmation for an Internet download. Exercise
file import, all effects (including Node depixelization), worker launches, and
export. Runner smoke checks do not replace this browser/Finder acceptance test.
