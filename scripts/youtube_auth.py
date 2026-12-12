#!/usr/bin/env python3
"""One-time helper: turn a Google OAuth client into a REFRESH_TOKEN secret.

Runs on a phone (device flow, no browser needed on this machine):

    python3 scripts/youtube_auth.py <client-id> <client-secret>

Setup before running:
  1. console.cloud.google.com -> new project -> enable "YouTube Data API v3"
  2. OAuth consent screen -> add your own Google account as a test user,
     then PUBLISH the app (an app left in "testing" kills refresh tokens after 7 days)
  3. Credentials -> Create credentials -> OAuth client ID ->
     application type "TVs and Limited Input devices"
  4. paste the client id/secret into the command above

The printed token goes into the repo secret REFRESH_TOKEN, along with CLIENT_ID
and CLIENT_SECRET.
"""

import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

SCOPE = "https://www.googleapis.com/auth/youtube.upload"


def post(url, data):
    body = urllib.parse.urlencode(data).encode()
    req = urllib.request.Request(
        url, data=body, headers={"Content-Type": "application/x-www-form-urlencoded"}
    )
    try:
        with urllib.request.urlopen(req) as res:
            return json.load(res)
    except urllib.error.HTTPError as err:
        return json.load(err)


def main():
    if len(sys.argv) != 3:
        print("usage: python3 scripts/youtube_auth.py <client-id> <client-secret>")
        return 1
    client_id, client_secret = sys.argv[1], sys.argv[2]

    device = post(
        "https://oauth2.googleapis.com/device/code",
        {"client_id": client_id, "scope": SCOPE},
    )
    if "device_code" not in device:
        print("device flow refused:", json.dumps(device))
        return 1

    print(f"\n1. open {device['verification_url']} on the phone")
    print(f"2. enter this code: {device['user_code']}\n")
    input("press enter once you have approved it... ")

    deadline = time.time() + device.get("expires_in", 1800)
    while time.time() < deadline:
        token = post(
            "https://oauth2.googleapis.com/token",
            {
                "client_id": client_id,
                "client_secret": client_secret,
                "device_code": device["device_code"],
                "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
            },
        )
        if token.get("refresh_token"):
            print("\nAdd this as the repo secret REFRESH_TOKEN:\n")
            print(token["refresh_token"])
            return 0
        if token.get("error") in {"authorization_pending", "slow_down"}:
            time.sleep(device.get("interval", 5) + 2)
            continue
        print("failed:", json.dumps(token))
        return 1
    print("timed out waiting for approval")
    return 1


if __name__ == "__main__":
    sys.exit(main())
