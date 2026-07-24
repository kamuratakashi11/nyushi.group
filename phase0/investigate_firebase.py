"""Phase 0 investigation script for the kvillage Firebase Storage bucket.

Purpose (see docs/design.md section 1 "Phase 0"):
  1. Connect to Firebase Storage and inspect the bucket's structure /
     zip-file naming convention.
  2. Download one (or a few) sample zip file(s) and list the PDF file
     names stored inside, without extracting or reading the PDF content.
  3. Produce JSON reports that a human can read to figure out how
     zips map to 単元 (unit) / 大学 (university) / 年度 (year), so that
     the real collection pipeline's "kvillage DB search" step can be
     designed.

This script does NOT decide the indexing method for you -- it only
gathers the raw facts (names, metadata, folder layout, zip contents)
needed to make that decision. Run it, then share the two JSON reports
it produces (or a summary of them) so the mapping approach can be
finalized.

Usage (Windows PowerShell example):

    python investigate_firebase.py --credentials "C:\\path\\to\\service-account.json" --bucket your-project-id.appspot.com

If --bucket is omitted, the script guesses the default bucket name from
the service account's project_id (<project_id>.appspot.com). Firebase
projects created since ~2024 sometimes use <project_id>.firebasestorage.app
instead -- check the Storage tab in the Firebase console if the guess
fails with a "bucket not found" error, and pass --bucket explicitly.

Nothing here is uploaded or committed anywhere: all output stays in
--output-dir (default: ./output, which is git-ignored).
"""

import argparse
import json
import os
import sys
import zipfile
from datetime import datetime, timezone


def _default_output_dir():
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "output")


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--credentials",
        default=os.environ.get("GOOGLE_APPLICATION_CREDENTIALS"),
        help="Path to the Firebase/GCP service account JSON key. "
        "Defaults to the GOOGLE_APPLICATION_CREDENTIALS environment variable.",
    )
    parser.add_argument(
        "--bucket",
        default=None,
        help="Firebase Storage bucket name (e.g. your-project-id.appspot.com). "
        "If omitted, guessed from the credentials' project_id.",
    )
    parser.add_argument(
        "--prefix",
        default=None,
        help="Optional path prefix to limit listing to a subfolder of the bucket.",
    )
    parser.add_argument(
        "--list-limit",
        type=int,
        default=5000,
        help="Max number of objects to list before stopping (safety cap). Default 5000.",
    )
    parser.add_argument(
        "--sample-count",
        type=int,
        default=1,
        help="How many zip files to download and inspect the contents of. Default 1.",
    )
    parser.add_argument(
        "--output-dir",
        default=_default_output_dir(),
        help="Directory to write reports and downloaded samples into. Default ./output (git-ignored).",
    )
    return parser.parse_args()


def guess_bucket_name(credentials_path):
    with open(credentials_path, "r", encoding="utf-8") as f:
        key_data = json.load(f)
    project_id = key_data.get("project_id")
    if not project_id:
        raise ValueError(
            "Could not find 'project_id' in the credentials file to guess a bucket name. "
            "Pass --bucket explicitly."
        )
    return f"{project_id}.appspot.com"


def list_bucket(client, bucket_name, prefix, limit):
    print(f"Listing objects in gs://{bucket_name}/{prefix or ''} (limit={limit}) ...")
    entries = []
    for i, blob in enumerate(client.list_blobs(bucket_name, prefix=prefix)):
        if i >= limit:
            print(f"  Reached --list-limit ({limit}); stopping early. "
                  f"Re-run with a higher --list-limit to see more.")
            break
        entries.append(
            {
                "name": blob.name,
                "size_bytes": blob.size,
                "content_type": blob.content_type,
                "time_created": blob.time_created.isoformat() if blob.time_created else None,
                "updated": blob.updated.isoformat() if blob.updated else None,
                "custom_metadata": blob.metadata,  # dict or None -- worth checking for unit/university tags
            }
        )
    print(f"  Found {len(entries)} objects.")
    return entries


def summarize_structure(entries):
    top_level_prefixes = {}
    extensions = {}
    has_custom_metadata = 0
    for e in entries:
        parts = e["name"].split("/")
        top = parts[0] if len(parts) > 1 else "(root)"
        top_level_prefixes[top] = top_level_prefixes.get(top, 0) + 1
        ext = os.path.splitext(e["name"])[1].lower() or "(none)"
        extensions[ext] = extensions.get(ext, 0) + 1
        if e["custom_metadata"]:
            has_custom_metadata += 1
    return {
        "total_objects": len(entries),
        "top_level_folder_counts": dict(
            sorted(top_level_prefixes.items(), key=lambda kv: -kv[1])
        ),
        "extension_counts": dict(sorted(extensions.items(), key=lambda kv: -kv[1])),
        "objects_with_custom_metadata": has_custom_metadata,
    }


def inspect_zip_samples(client, bucket_name, entries, sample_count, output_dir):
    zip_entries = [e for e in entries if e["name"].lower().endswith(".zip")]
    if not zip_entries:
        print("No .zip objects found in the listed entries -- nothing to sample.")
        return []

    samples_dir = os.path.join(output_dir, "samples")
    os.makedirs(samples_dir, exist_ok=True)

    bucket = client.bucket(bucket_name)
    results = []
    for e in zip_entries[:sample_count]:
        blob_name = e["name"]
        local_name = blob_name.replace("/", "__")
        local_path = os.path.join(samples_dir, local_name)
        print(f"Downloading sample zip: {blob_name} -> {local_path}")
        blob = bucket.blob(blob_name)
        blob.download_to_filename(local_path)

        with zipfile.ZipFile(local_path) as zf:
            names = zf.namelist()
        print(f"  Contains {len(names)} file(s) inside.")

        results.append(
            {
                "bucket_object_name": blob_name,
                "local_download_path": local_path,
                "internal_file_names": names,
            }
        )
    return results


def main():
    args = parse_args()

    if not args.credentials:
        sys.exit(
            "Error: no credentials path given. Pass --credentials <path-to-key.json> "
            "or set the GOOGLE_APPLICATION_CREDENTIALS environment variable."
        )
    if not os.path.isfile(args.credentials):
        sys.exit(f"Error: credentials file not found: {args.credentials}")

    try:
        from google.cloud import storage
    except ImportError:
        sys.exit(
            "Error: google-cloud-storage is not installed. Run:\n"
            "  pip install -r requirements.txt"
        )

    bucket_name = args.bucket or guess_bucket_name(args.credentials)
    print(f"Using bucket: {bucket_name}")

    client = storage.Client.from_service_account_json(args.credentials)

    try:
        entries = list_bucket(client, bucket_name, args.prefix, args.list_limit)
    except Exception as exc:  # noqa: BLE001 -- surface any GCS error clearly to the user
        sys.exit(
            f"Error while listing bucket '{bucket_name}': {exc}\n"
            "Common causes: wrong bucket name (check Firebase console > Storage), "
            "or the service account lacks Storage read permission."
        )

    if not entries:
        sys.exit(
            "No objects found. Double-check --bucket and --prefix, "
            "and that this service account has access to the bucket."
        )

    structure = summarize_structure(entries)
    print("\n--- Bucket structure summary ---")
    print(json.dumps(structure, ensure_ascii=False, indent=2))

    os.makedirs(args.output_dir, exist_ok=True)

    bucket_listing_path = os.path.join(args.output_dir, "bucket_listing.json")
    with open(bucket_listing_path, "w", encoding="utf-8") as f:
        json.dump(
            {
                "generated_at": datetime.now(timezone.utc).isoformat(),
                "bucket": bucket_name,
                "prefix": args.prefix,
                "structure_summary": structure,
                "objects": entries,
            },
            f,
            ensure_ascii=False,
            indent=2,
        )
    print(f"\nWrote full bucket listing to: {bucket_listing_path}")

    zip_samples = inspect_zip_samples(
        client, bucket_name, entries, args.sample_count, args.output_dir
    )
    zip_samples_path = os.path.join(args.output_dir, "zip_samples.json")
    with open(zip_samples_path, "w", encoding="utf-8") as f:
        json.dump(
            {
                "generated_at": datetime.now(timezone.utc).isoformat(),
                "bucket": bucket_name,
                "samples": zip_samples,
            },
            f,
            ensure_ascii=False,
            indent=2,
        )
    print(f"Wrote zip sample report to: {zip_samples_path}")

    print(
        "\nDone. See phase0/README.md for what to look for in these two "
        "reports and how to report the findings back."
    )


if __name__ == "__main__":
    main()
