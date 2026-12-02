"""Prepares a fresh single-node Garage for the API: layout, bucket, access key. Idempotent.

Garage starts with no storage layout, so it cannot store anything yet. This script, through the
admin API (v2), assigns the node its role, applies the layout, creates the bucket, imports the
API's access key (known in advance, so no generated secret has to travel back into a Secret) and
lets the key read and write the bucket. Each step checks first: running it again changes nothing.

Standard library only: it runs in the API image (Kubernetes Job) or python:3.13-slim (compose).
Environment: GARAGE_ADMIN_URL, GARAGE_ADMIN_TOKEN, S3_BUCKET, S3_ACCESS_KEY_ID,
S3_SECRET_ACCESS_KEY, and optionally GARAGE_CAPACITY_BYTES (default 1 GiB).
"""

import json
import os
import sys
import time
import urllib.error
import urllib.request
from typing import Any

ADMIN_URL = os.environ["GARAGE_ADMIN_URL"].rstrip("/")
TOKEN = os.environ["GARAGE_ADMIN_TOKEN"]
BUCKET = os.environ["S3_BUCKET"]
KEY_ID = os.environ["S3_ACCESS_KEY_ID"]
KEY_SECRET = os.environ["S3_SECRET_ACCESS_KEY"]
CAPACITY = int(os.environ.get("GARAGE_CAPACITY_BYTES", str(1024**3)))


def call(operation: str, body: Any = None, **query: str) -> Any:
    """One admin API call: GET with a query string, or POST with a JSON body."""
    url = f"{ADMIN_URL}/v2/{operation}"
    if query:
        url += "?" + "&".join(f"{name}={value}" for name, value in query.items())
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(url, data=data, method="GET" if data is None else "POST")
    request.add_header("Authorization", f"Bearer {TOKEN}")
    request.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(request, timeout=10) as response:
        payload = response.read()
    return json.loads(payload) if payload else None


def exists(operation: str, **query: str) -> Any:
    """The resource, or None when the admin API answers 400 or 404."""
    try:
        return call(operation, **query)
    except urllib.error.HTTPError as exc:
        if exc.code in (400, 404):
            return None
        raise


def wait_for_admin_api(timeout: float = 120) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    while True:
        try:
            status: dict[str, Any] = call("GetClusterStatus")
            return status
        except (urllib.error.URLError, ConnectionError) as exc:
            if time.monotonic() >= deadline:
                sys.exit(f"Garage's admin API never answered: {exc}")
            print(f"waiting for Garage: {exc}", flush=True)
            time.sleep(2)


def main() -> None:
    status = wait_for_admin_api()
    [node] = status["nodes"]  # a single node, replication factor 1

    if node.get("role") is None:
        role = {"id": node["id"], "zone": "dc1", "capacity": CAPACITY, "tags": []}
        call("UpdateClusterLayout", {"roles": [role]})
        version = call("GetClusterLayout")["version"] + 1
        call("ApplyClusterLayout", {"version": version})
        print(f"layout: node {node['id'][:16]} assigned, version {version}")
    else:
        print("layout: already assigned")

    bucket = exists("GetBucketInfo", globalAlias=BUCKET)
    if bucket is None:
        bucket = call("CreateBucket", {"globalAlias": BUCKET})
        print(f"bucket: {BUCKET} created")
    else:
        print(f"bucket: {BUCKET} exists")

    if exists("GetKeyInfo", id=KEY_ID) is None:
        call(
            "ImportKey",
            {"accessKeyId": KEY_ID, "secretAccessKey": KEY_SECRET, "name": "docchat-api"},
        )
        print("key: imported")
    else:
        print("key: exists")

    permissions = {"read": True, "write": True, "owner": True}
    call(
        "AllowBucketKey",
        {"bucketId": bucket["id"], "accessKeyId": KEY_ID, "permissions": permissions},
    )
    print(f"key: may read and write {BUCKET}")


if __name__ == "__main__":
    main()
