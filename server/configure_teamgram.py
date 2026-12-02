#!/usr/bin/env python3
"""Rewrite Teamgram's docker configs (teamgramd/etc2) for LarpGram.

- sign-in codes go through the LarpGram auth bot
- generated MySQL / MinIO passwords instead of the public defaults
- tracing (Jaeger) disabled: not deployed, saves memory
"""
import os
import re
import sys
from pathlib import Path

etc = Path(sys.argv[1])
env = os.environ

for f in etc.glob("*.yaml"):
    s = f.read_text()
    s = s.replace("teamgram:teamgram@tcp(mysql:3306)", f"teamgram:{env['MYSQL_PASSWORD']}@tcp(mysql:3306)")
    s = s.replace("Level: debug", "Level: info")
    s = s.replace("AccessKeyID: minio", f"AccessKeyID: {env['MINIO_ROOT_USER']}")
    s = s.replace("SecretAccessKey: miniostorage", f"SecretAccessKey: {env['MINIO_ROOT_PASSWORD']}")
    # drop Telemetry blocks (key + indented lines)
    s = re.sub(r"(?m)^Telemetry:\n(?:[ \t]+.*\n?)*", "", s)
    if f.name == "bff.yaml":
        block = ("Code:\n  Name: \"larpbot\"\n  SendCodeUrl: \"http://bot:8088\"\n  VerifyCodeUrl: \"\"\n"
                 "  Key: \"\"\n  Secret: \"%s\"\n  RegionId: \"\"\n" % env["API_SECRET"])
        s, n = re.subn(r"(?m)^Code:\n(?:[ \t]+.*\n)*", block, s)
        if n != 1:
            sys.exit("bff.yaml: Code block not found")
    f.write_text(s)
print("teamgram configs updated")
