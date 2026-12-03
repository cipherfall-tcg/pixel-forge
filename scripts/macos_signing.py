"""Developer ID signing, notarization and ephemeral CI credential management."""

import argparse
import base64
import hashlib
import json
import os
import re
import secrets
import shlex
import shutil
import subprocess
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REQUIRED_SECRETS = (
    "MACOS_CERTIFICATE_P12_BASE64",
    "MACOS_CERTIFICATE_PASSWORD",
    "APPLE_TEAM_ID",
    "APPLE_API_KEY_P8_BASE64",
    "APPLE_API_KEY_ID",
    "APPLE_API_ISSUER_ID",
)
MACHO_MAGIC = {
    bytes.fromhex(value)
    for value in (
        "feedface",
        "cefaedfe",
        "feedfacf",
        "cffaedfe",
        "cafebabe",
        "bebafeca",
        "cafebabf",
        "bfbafeca",
    )
}


def command(args, *, sensitive=False, check=True, timeout=120, input_text=None):
    """Never print credential-bearing commands or their output on failure."""
    try:
        result = subprocess.run(
            args, capture_output=True, text=True, timeout=timeout, input=input_text
        )
    except subprocess.TimeoutExpired:
        raise RuntimeError(f"{args[0]} operation timed out (command details redacted)") from None
    if check and result.returncode:
        if sensitive:
            raise RuntimeError(f"{args[0]} credential operation failed (details redacted)")
        raise RuntimeError(f"{args[0]} failed: {result.stdout}\n{result.stderr}")
    return result


INTERMEDIATE_CERTIFICATES = (
    ("DeveloperIDCA.cer", "7afc9d01a62f03a2de9637936d4afe68090d2de18d03f29c88cfb0b1ba63587f"),
    ("DeveloperIDG2CA.cer", "f16cd3c54c7f83cea4bf1a3e6a0819c8aaa8e4a1528fd144715f350643d2df3a"),
)


def install_intermediates(folder, keychain):
    """Supply Apple's public issuer certificates without overriding root trust."""
    for name, expected in INTERMEDIATE_CERTIFICATES:
        with urllib.request.urlopen(
            "https://www.apple.com/certificateauthority/" + name, timeout=30
        ) as response:
            data = response.read()
        if hashlib.sha256(data).hexdigest() != expected:
            raise RuntimeError("Apple intermediate certificate checksum mismatch: " + name)
        target = folder / name
        target.write_bytes(data)
        command(["security", "add-certificates", "-k", str(keychain), str(target)])


def identity_diagnostics(keychain, team):
    """Report counts only, never certificate subject names or secret values."""
    all_result = command(["security", "find-identity", "-p", "codesigning", str(keychain)])
    names = re.findall(r'[A-Fa-f0-9]{40} "([^"\n]+)"', all_result.stdout)
    developer_ids = [name for name in names if name.startswith("Developer ID Application:")]
    return (
        f"imported identities={len(names)}, Developer ID Application identities={len(developer_ids)}, "
        f"matching Team ID={sum(name.endswith('(' + team + ')') for name in developer_ids)}"
    )


def inspect_import(cert, keychain, team, imported):
    """Public counts and booleans only; never emit certificate names or key data."""
    info = command(
        [
            "openssl",
            "pkcs12",
            "-in",
            str(cert),
            "-info",
            "-noout",
            "-passin",
            "env:MACOS_CERTIFICATE_PASSWORD",
        ],
        sensitive=True,
        check=False,
    )
    text = info.stdout + info.stderr
    result = {
        "pkcs12_inspect_ok": info.returncode == 0,
        "certificate_bags": len(re.findall(r"Certificate bag", text, re.I))
        if not info.returncode
        else None,
        "private_key_bags": len(re.findall(r"Shrouded\s+Keybag|Key\s+bag", text, re.I))
        if not info.returncode
        else None,
        "imported_identities": re.findall(
            r"(\d+) identit(?:y|ies) imported", imported.stdout + imported.stderr
        ),
        "developer_id_application_certificates": 0,
        "developer_id_matching_team": 0,
        "other_certificate_types": {},
    }
    certs = command(["security", "find-certificate", "-a", "-p", str(keychain)])
    for pem in re.findall(
        r"-----BEGIN CERTIFICATE-----.*?-----END CERTIFICATE-----",
        certs.stdout + certs.stderr,
        re.S,
    ):
        subject = command(
            ["openssl", "x509", "-noout", "-subject"], input_text=pem, sensitive=True
        ).stdout
        if "Developer ID Application:" in subject:
            result["developer_id_application_certificates"] += 1
            result["developer_id_matching_team"] += int("(" + team + ")" in subject)
        else:
            family = next(
                (
                    name
                    for name in (
                        "Developer ID Installer",
                        "Apple Distribution",
                        "Apple Development",
                        "Mac Developer",
                        "3rd Party Mac Developer",
                    )
                    if name + ":" in subject
                ),
                "other",
            )
            result["other_certificate_types"][family] = (
                result["other_certificate_types"].get(family, 0) + 1
            )
    destination = ROOT / "dist/signing-preflight.json"
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(result, indent=2) + "\n")
    print("Signing preflight: " + json.dumps(result, sort_keys=True), flush=True)
    return result


def credential_folder():
    return Path(os.environ["RUNNER_TEMP"]) / "pixel-forge-signing"


def prepare():
    missing = [name for name in REQUIRED_SECRETS if not os.environ.get(name)]
    if missing:
        raise RuntimeError("Mac releases require GitHub secrets: " + ", ".join(missing))
    folder = credential_folder()
    folder.mkdir(mode=0o700)
    keychain = folder / "release.keychain-db"
    old_keychains = shlex.split(command(["security", "list-keychains", "-d", "user"]).stdout)
    (folder / "previous-keychains.json").write_text(json.dumps(old_keychains))
    cert = folder / "certificate.p12"
    api_key = folder / "AuthKey.p8"
    for path, name in [
        (cert, "MACOS_CERTIFICATE_P12_BASE64"),
        (api_key, "APPLE_API_KEY_P8_BASE64"),
    ]:
        path.write_bytes(base64.b64decode("".join(os.environ[name].split()), validate=True))
        path.chmod(0o600)
    password = secrets.token_urlsafe(32)
    command(["security", "create-keychain", "-p", password, str(keychain)], sensitive=True)
    command(["security", "set-keychain-settings", "-lut", "21600", str(keychain)])
    command(["security", "unlock-keychain", "-p", password, str(keychain)], sensitive=True)
    imported = command(
        [
            "security",
            "import",
            str(cert),
            "-k",
            str(keychain),
            "-P",
            os.environ["MACOS_CERTIFICATE_PASSWORD"],
            "-T",
            "/usr/bin/codesign",
            "-T",
            "/usr/bin/security",
        ],
        sensitive=True,
    )
    command(
        [
            "security",
            "set-key-partition-list",
            "-S",
            "apple-tool:,apple:,codesign:",
            "-s",
            "-k",
            password,
            str(keychain),
        ],
        sensitive=True,
    )
    command(["security", "list-keychains", "-d", "user", "-s", str(keychain), *old_keychains])
    identities = command(["security", "find-identity", "-v", "-p", "codesigning", str(keychain)])
    team = os.environ["APPLE_TEAM_ID"]
    if not re.fullmatch(r"[A-Z0-9]{10}", team):
        raise RuntimeError("APPLE_TEAM_ID must be the ten-character Apple team identifier")
    inspect_import(cert, keychain, team, imported)
    matches = re.findall(
        r'([A-Fa-f0-9]{40}) "Developer ID Application: [^"\n]+ \(' + re.escape(team) + r'\)"',
        identities.stdout,
    )
    if len(matches) != 1:
        raise RuntimeError(
            "Import exactly one valid Developer ID Application identity for APPLE_TEAM_ID; "
            + identity_diagnostics(keychain, team)
        )
    profile = "pixel-forge-notary"
    command(
        [
            "xcrun",
            "notarytool",
            "store-credentials",
            profile,
            "--key",
            str(api_key),
            "--key-id",
            os.environ["APPLE_API_KEY_ID"],
            "--issuer",
            os.environ["APPLE_API_ISSUER_ID"],
            "--keychain",
            str(keychain),
        ],
        sensitive=True,
    )
    cert.unlink()
    api_key.unlink()
    with Path(os.environ["GITHUB_ENV"]).open("a") as env:
        for name, value in {
            "PIXEL_FORGE_SIGNING_IDENTITY": matches[0],
            "PIXEL_FORGE_SIGNING_KEYCHAIN": str(keychain),
            "PIXEL_FORGE_NOTARY_PROFILE": profile,
            "PIXEL_FORGE_TEAM_ID": team,
        }.items():
            env.write(f"{name}={value}\n")


def cleanup():
    folder = credential_folder()
    previous = folder / "previous-keychains.json"
    errors = []
    try:
        if previous.exists():
            command(
                [
                    "security",
                    "list-keychains",
                    "-d",
                    "user",
                    "-s",
                    *json.loads(previous.read_text()),
                ]
            )
    except (RuntimeError, OSError, ValueError):
        errors.append("restore keychain search list")
    try:
        keychain = folder / "release.keychain-db"
        if keychain.exists():
            command(["security", "delete-keychain", str(keychain)])
    except (RuntimeError, OSError):
        errors.append("delete signing keychain")
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    if errors:
        raise RuntimeError("Signing cleanup could not " + ", ".join(errors))


def signing_required(system, env=None):
    env = os.environ if env is None else env
    return system == "macos" and (
        env.get("PIXEL_FORGE_MACOS_RELEASE") == "1"
        or (env.get("GITHUB_REF_TYPE") == "tag" and env.get("GITHUB_REF_NAME", "").startswith("v"))
    )


def signing_environment():
    required = [
        "PIXEL_FORGE_SIGNING_IDENTITY",
        "PIXEL_FORGE_SIGNING_KEYCHAIN",
        "PIXEL_FORGE_NOTARY_PROFILE",
        "PIXEL_FORGE_TEAM_ID",
    ]
    missing = [name for name in required if not os.environ.get(name)]
    if missing:
        raise RuntimeError("Mac release signing was not prepared: " + ", ".join(missing))


def macho_files(app):
    result = []
    for path in app.rglob("*"):
        if path.is_symlink() or not path.is_file():
            continue
        with path.open("rb") as stream:
            if stream.read(4) in MACHO_MAGIC:
                result.append(path)
    return sorted(result, key=lambda p: (-len(p.parts), str(p)))


def sign_app(app):
    signing_environment()
    identity = os.environ["PIXEL_FORGE_SIGNING_IDENTITY"]
    base = [
        "codesign",
        "--force",
        "--sign",
        identity,
        "--timestamp",
        "--options",
        "runtime",
        "--keychain",
        os.environ["PIXEL_FORGE_SIGNING_KEYCHAIN"],
    ]
    entitlements = ["--entitlements", str(ROOT / "packaging/macos/entitlements.plist")]
    # Include Node and all Mach-O data files, even outside standard code directories.
    binaries = macho_files(app)
    if not binaries:
        raise RuntimeError("App contains no Mach-O binaries")
    for path in binaries:
        description = command(["file", "-b", str(path)]).stdout
        if "Mach-O" not in description:
            continue
        executable = "executable" in description
        command([*base, *(entitlements if executable else []), str(path)])
    bundles = [
        p
        for p in app.rglob("*")
        if p.is_dir()
        and not p.is_symlink()
        and p.suffix in (".framework", ".app", ".xpc", ".bundle")
        and any(binary.is_relative_to(p) for binary in binaries)
    ]
    for path in sorted(bundles, key=lambda p: (-len(p.parts), str(p))):
        command([*base, *(entitlements if path.suffix in (".app", ".xpc") else []), str(path)])
    command([*base, *entitlements, str(app)])
    verify_app(app, notarized=False)


def verify_app(app, *, notarized=True):
    command(["codesign", "--verify", "--deep", "--strict", "--verbose=2", str(app)])
    details = command(["codesign", "--display", "--verbose=4", str(app)]).stderr
    team = os.environ.get("PIXEL_FORGE_TEAM_ID", "")
    actual = re.search(r"^TeamIdentifier=([A-Z0-9]{10})$", details, re.MULTILINE)
    if (
        not actual
        or "Authority=Developer ID Application:" not in details
        or (team and actual[1] != team)
        or not re.search(r"\bflags=0x[0-9a-fA-F]+\([^\n)]*\bruntime\b", details)
    ):
        raise RuntimeError(
            "App must have a hardened-runtime Developer ID signature from the expected team"
        )
    if notarized:
        command(["xcrun", "stapler", "validate", str(app)])
        command(["spctl", "--assess", "--type", "execute", "--verbose=4", str(app)])
    return actual[1]


def notarize_app(app, evidence):
    signing_environment()
    folder = credential_folder()
    submission = folder / "notary-submission.zip"
    command(["ditto", "-c", "-k", "--sequesterRsrc", "--keepParent", str(app), str(submission)])
    auth = [
        "--keychain-profile",
        os.environ["PIXEL_FORGE_NOTARY_PROFILE"],
        "--keychain",
        os.environ["PIXEL_FORGE_SIGNING_KEYCHAIN"],
    ]
    result = command(
        [
            "xcrun",
            "notarytool",
            "submit",
            str(submission),
            *auth,
            "--wait",
            "--timeout",
            "20m",
            "--output-format",
            "json",
        ],
        check=False,
        timeout=1500,
    )
    try:
        record = json.loads(result.stdout)
    except ValueError:
        raise RuntimeError(
            "Notarization did not return a result; release will not be published"
        ) from None
    evidence.parent.mkdir(parents=True, exist_ok=True)
    evidence.write_text(json.dumps(record, indent=2) + "\n")
    if result.returncode or record.get("status") != "Accepted":
        if record.get("id"):
            command(
                [
                    "xcrun",
                    "notarytool",
                    "log",
                    record["id"],
                    *auth,
                    str(evidence.with_name("notary-log.json")),
                ],
                check=False,
            )
        raise RuntimeError(
            f"Apple notarization was not accepted: {record.get('status', 'unknown')}"
        )
    for attempt in range(4):
        staple = command(["xcrun", "stapler", "staple", str(app)], check=False)
        if staple.returncode == 0:
            break
        if attempt == 3:
            raise RuntimeError("Apple accepted the submission but ticket stapling failed")
        time.sleep(10)
    team = verify_app(app)
    record.update(team_id=team, stapled=True, signature_verified=True, gatekeeper_verified=True)
    evidence.write_text(json.dumps(record, indent=2) + "\n")
    submission.unlink(missing_ok=True)
    return record


def archive_evidence(archive, record):
    record = dict(
        record, archive=archive.name, sha256=hashlib.sha256(archive.read_bytes()).hexdigest()
    )
    target = archive.with_name(archive.name.removesuffix(".zip") + ".notarization.json")
    target.write_text(json.dumps(record, indent=2) + "\n")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("operation", choices=["prepare", "cleanup"])
    args = parser.parse_args()
    if args.operation == "prepare":
        prepare()
    else:
        cleanup()


if __name__ == "__main__":
    main()
