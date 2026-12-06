#!/bin/bash
set -u

cd /app
mkdir -p /logs/verifier

cp /tests/test_feature.py /app/tests/test_feature.py

python3 - <<'PY'
import json
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

reward_path = Path("/logs/verifier/reward.txt")

try:
    p2p_ids = json.loads(Path("/tests/pass_to_pass.json").read_text(encoding="utf-8"))
    f2p_ids = json.loads(Path("/tests/fail_to_pass.json").read_text(encoding="utf-8"))

    p2p_proc = subprocess.run(
        ["pytest", "-q", "-p", "no:cacheprovider", "--junitxml=/tmp/p2p.xml", *p2p_ids],
        cwd="/app",
    )
    f2p_proc = subprocess.run(
        ["pytest", "-v", "-rA", "-p", "no:cacheprovider", "--junitxml=/tmp/f2p.xml", *f2p_ids],
        cwd="/app",
    )

    if p2p_proc.returncode not in (0, 1) or f2p_proc.returncode not in (0, 1):
        reward_path.write_text("0.0\n", encoding="utf-8")
        raise SystemExit(0)

    p2p_root = ET.parse("/tmp/p2p.xml").getroot()
    p2p_cases = list(p2p_root.iter("testcase"))
    p2p_bad = sum(
        1
        for tc in p2p_cases
        if tc.find("failure") is not None
        or tc.find("error") is not None
        or tc.find("skipped") is not None
    )
    print(f"P2P_SUMMARY: total={len(p2p_cases)} bad={p2p_bad}")
    if not p2p_cases or p2p_bad > 0:
        reward_path.write_text("0.0\n", encoding="utf-8")
        raise SystemExit(0)

    f2p_root = ET.parse("/tmp/f2p.xml").getroot()
    f2p_cases = list(f2p_root.iter("testcase"))
    if not f2p_cases:
        reward_path.write_text("0.0\n", encoding="utf-8")
        raise SystemExit(0)

    f2p_passed = sum(
        1
        for tc in f2p_cases
        if tc.find("failure") is None
        and tc.find("error") is None
        and tc.find("skipped") is None
    )
    reward = f2p_passed / len(f2p_cases)
    print(f"F2P_SUMMARY: total={len(f2p_cases)} passed={f2p_passed} reward={reward}")
    reward_path.write_text(f"{reward:.6f}".rstrip("0").rstrip(".") + "\n" if reward not in (0.0, 1.0) else f"{reward:.1f}\n", encoding="utf-8")
except Exception as exc:
    print(f"Verifier internal error: {exc}")
    raise SystemExit(1)
PY
