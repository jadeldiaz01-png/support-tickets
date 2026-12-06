#!/usr/bin/env python3
"""Convert only the designated, already-read staging DSN to a new private env file.

Pipe the staging secret from a dedicated, limited OpenBao token into standard input.
The program never prints the DSN. It refuses to replace files. No services start.
"""
import argparse
import os
import pathlib
import re
import sys
from urllib.parse import urlsplit

def validate(value):
    try:
        p = urlsplit(value)
        return (
            p.scheme == "postgresql+psycopg" and p.hostname == "support-db" and p.port == 5432
            and p.username == "support_stage_runtime" and p.path == "/support_stage"
            and p.query == "" and p.fragment == "" and p.password is not None
            and re.fullmatch(r"[A-Za-z0-9_-]{32,128}", p.password) is not None
            and value == f"postgresql+psycopg://support_stage_runtime:{p.password}@support-db:5432/support_stage"
        )
    except ValueError:
        return False

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=pathlib.Path)
    args = parser.parse_args()
    try:
        secret = sys.stdin.buffer.read(513).decode("ascii").removesuffix("\n")
        if not validate(secret):
            print("STAGING_DSN_REJECTED", file=sys.stderr)
            return 1
        if not args.output.is_absolute():
            raise OSError
        st = args.output.parent.stat()
        if st.st_uid != os.geteuid() or st.st_mode & 0o077:
            raise OSError
        fd = os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write("DATABASE_URL=" + secret + "\n")
        print("STAGING_ENV_CREATED")
        return 0
    except (UnicodeError, OSError):
        print("STAGING_ENV_NOT_CREATED", file=sys.stderr)
        return 1

if __name__ == "__main__":
    raise SystemExit(main())
