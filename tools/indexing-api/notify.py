#!/usr/bin/env python3
"""
notify.py — Google Indexing API se URL_UPDATED / URL_DELETED notifications bhejna.

Kya karta hai:
    Diye gaye har URL ke liye Google Indexing API ke publish endpoint par
    ek notification bhejta hai, taaki Google us page ko jald dobara crawl kare.
    Ye API sirf un pages ke liye hai jin par JobPosting structured data ho
    (ya BroadcastEvent wala VideoObject) — ConvertFiles par ye exam pages hain.

Zaruri cheezein (pehle SETUP.md dekho):
    1. Google Cloud project jisme Indexing API enabled ho.
    2. Ek service account, jiski JSON key file tumhare paas ho.
    3. Wahi service account Search Console ki convertfiles.in property me
       OWNER ke roop me joda gaya ho — warna har request 403 degi.

Key file kahan se milegi (is kram me):
    --key <path>  argument  >  GOOGLE_APPLICATION_CREDENTIALS env variable

Usage:
    # Ek ya zyada URLs seedha command line par:
    python3 notify.py --key ~/keys/cf-indexing-sa.json \
        https://convertfiles.in/exam-forms/jk-bank-apprentice-2026/

    # URLs ek text file se (ek URL per line, khaali line aur # wali line skip):
    python3 notify.py --file urls.txt

    # Env variable se key:
    GOOGLE_APPLICATION_CREDENTIALS=~/keys/cf-indexing-sa.json \
        python3 notify.py --file urls.txt

    # Page hata diya gaya ho to URL_DELETED bhejne ke liye:
    python3 notify.py --type URL_DELETED https://convertfiles.in/old-page/

Output:
    Har URL ke liye ek line: HTTP status + URL. Aakhir me summary.
    HTTP 200 = Google ne notification le liya (iska matlab sirf itna hai ki
    Google jald recrawl ki koshish kar sakta hai — indexing ki guarantee NAHI).

Quota (Google ke official docs ke hisaab se):
    200 publish requests / din / project (URL_UPDATED + URL_DELETED milakar),
    reset roz midnight Pacific Time par. Limit ko multiple accounts se
    bypass karna Google ke niyamon ke khilaf hai — aisa kabhi mat karna.

Dependencies:
    pip install google-auth requests
"""

import argparse
import os
import sys

from google.auth.transport.requests import AuthorizedSession
from google.oauth2 import service_account

ENDPOINT = "https://indexing.googleapis.com/v3/urlNotifications:publish"
SCOPES = ["https://www.googleapis.com/auth/indexing"]


def load_urls(args):
    """Command-line arguments aur --file dono se URLs ikatthe karo."""
    urls = list(args.urls or [])
    if args.file:
        with open(args.file, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line and not line.startswith("#"):
                    urls.append(line)
    return urls


def main():
    parser = argparse.ArgumentParser(
        description="Google Indexing API — URL notifications bhejo."
    )
    parser.add_argument(
        "urls", nargs="*", help="Ek ya zyada poore URLs (https://...)"
    )
    parser.add_argument(
        "--file",
        help="Text file jisme ek line me ek URL ho",
    )
    parser.add_argument(
        "--key",
        help="Service account JSON key ka path "
        "(na do to GOOGLE_APPLICATION_CREDENTIALS env variable use hoga)",
    )
    parser.add_argument(
        "--type",
        default="URL_UPDATED",
        choices=["URL_UPDATED", "URL_DELETED"],
        help="Notification ka type (default: URL_UPDATED)",
    )
    args = parser.parse_args()

    key_path = args.key or os.environ.get("GOOGLE_APPLICATION_CREDENTIALS")
    if not key_path:
        print(
            "ERROR: Service account key nahi mili. --key <path> do ya "
            "GOOGLE_APPLICATION_CREDENTIALS env variable set karo.",
            file=sys.stderr,
        )
        return 2
    if not os.path.exists(key_path):
        print(f"ERROR: Key file mili nahi: {key_path}", file=sys.stderr)
        return 2

    urls = load_urls(args)
    if not urls:
        print(
            "ERROR: Koi URL nahi diya. URLs arguments me do ya --file use karo.",
            file=sys.stderr,
        )
        return 2

    credentials = service_account.Credentials.from_service_account_file(
        key_path, scopes=SCOPES
    )
    session = AuthorizedSession(credentials)

    ok, failed = 0, 0
    for url in urls:
        try:
            resp = session.post(
                ENDPOINT, json={"url": url, "type": args.type}, timeout=30
            )
        except Exception as exc:  # network waghera ki galti — baaki URLs jaari rakho
            print(f"ERROR  {url}  ({exc})")
            failed += 1
            continue
        print(f"{resp.status_code}  {url}")
        if resp.status_code == 200:
            ok += 1
        else:
            failed += 1
            # Google ka error message chhota karke dikhao, taaki wajah samajh aaye
            # (403 = aksar service account property ka owner nahi hai,
            #  429 = roz ka 200 wala quota khatm).
            detail = resp.text.strip().replace("\n", " ")[:200]
            if detail:
                print(f"       -> {detail}")

    print(f"\nSummary: {ok} safal, {failed} fail, kul {len(urls)} URLs "
          f"(type={args.type})")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
