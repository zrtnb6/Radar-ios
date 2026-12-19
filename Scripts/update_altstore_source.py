#!/usr/bin/env python3
"""Update source.json from the latest Radar-ios GitHub release.

Reads the IPA asset from the release, parses its Info.plist for the real
version, build number, minimum iOS version and privacy usage descriptions,
then rewrites source.json. Safe to run repeatedly: the same release
produces no change.
"""
import json
import os
import plistlib
import sys
import urllib.request
import zipfile
from io import BytesIO

REPO = "zrtnb6/Radar-ios"
SOURCE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "source.json")


def fetch_json(url):
    request = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json",
                                                    "User-Agent": "radar-source-updater"})
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        request.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.load(response)


def main():
    tag = os.environ.get("RELEASE_TAG", "").strip()
    if tag:
        release = fetch_json(f"https://api.github.com/repos/{REPO}/releases/tags/{tag}")
    else:
        release = fetch_json(f"https://api.github.com/repos/{REPO}/releases/latest")

    ipa_assets = [a for a in release.get("assets", []) if a["name"].lower().endswith(".ipa")]
    if not ipa_assets:
        print(f"No IPA asset in release {release.get('tag_name')}, nothing to do.")
        return 0
    asset = ipa_assets[0]

    request = urllib.request.Request(asset["browser_download_url"],
                                     headers={"User-Agent": "radar-source-updater"})
    with urllib.request.urlopen(request, timeout=120) as response:
        ipa_bytes = response.read()

    with zipfile.ZipFile(BytesIO(ipa_bytes)) as archive:
        plist_name = next(n for n in archive.namelist()
                          if n.count("/") == 2 and n.endswith("Info.plist"))
        info = plistlib.loads(archive.read(plist_name))

    version = info["CFBundleShortVersionString"]
    build = str(info.get("CFBundleVersion", "1"))
    min_os = info.get("MinimumOSVersion", "17.0")
    privacy = [
        {"name": key.removeprefix("NS").removesuffix("UsageDescription"),
         "usageDescription": value}
        for key, value in sorted(info.items()) if key.endswith("UsageDescription")
    ]
    notes = (release.get("body") or "").strip() or f"Radar {version}"

    with open(SOURCE_PATH, encoding="utf-8") as handle:
        source = json.load(handle)
    app = source["apps"][0]

    entry = {
        "version": version,
        "buildVersion": build,
        "date": release["published_at"],
        "localizedDescription": notes[:4000],
        "downloadURL": asset["browser_download_url"],
        "size": asset["size"],
        "minOSVersion": min_os,
    }
    versions = [v for v in app.get("versions", []) if v.get("version") != version]
    versions.insert(0, entry)
    app["versions"] = versions
    app["version"] = version
    app["versionDate"] = release["published_at"]
    app["versionDescription"] = notes[:4000]
    app["downloadURL"] = asset["browser_download_url"]
    app["size"] = asset["size"]
    app.setdefault("appPermissions", {"entitlements": [], "privacy": []})
    app["appPermissions"]["privacy"] = privacy

    with open(SOURCE_PATH, "w", encoding="utf-8") as handle:
        json.dump(source, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    print(f"source.json now points at Radar {version} ({asset['size']} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
