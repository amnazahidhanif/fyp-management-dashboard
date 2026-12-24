#!/usr/bin/env python3
"""Runs every block in checks.sql. '-- CHECK:' blocks PASS when they return 0 rows;
'-- INFO:' blocks are scenario-coverage queries and PASS when they return >= 1 row."""
import os
import re
import sys

import pymysql
from dotenv import load_dotenv

HERE = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(HERE, ".env"))
load_dotenv(os.path.join(HERE, "..", ".env"))


def blocks(text):
    cur = None
    for line in text.splitlines():
        m = re.match(r"^-- (CHECK|INFO):\s*(.*)$", line)
        if m:
            if cur:
                yield cur
            cur = [m.group(1), m.group(2), []]
        elif cur is not None and not line.startswith("--"):
            cur[2].append(line)
    if cur:
        yield cur


def main():
    conn = pymysql.connect(host=os.getenv("DB_HOST", "127.0.0.1"), port=int(os.getenv("DB_PORT", "3306")),
                           user=os.getenv("DB_USER", "root"), password=os.getenv("DB_PASSWORD", ""),
                           database=os.getenv("DB_NAME", "fyp_db"), charset="utf8mb4")
    cur = conn.cursor()
    text = open(os.path.join(HERE, "checks.sql"), encoding="utf-8").read()
    bad = 0
    total = 0
    for kind, name, lines in blocks(text):
        sql = "\n".join(lines).strip().rstrip(";")
        if not sql:
            continue
        total += 1
        cur.execute(sql)
        rows = cur.fetchall()
        ok = (len(rows) == 0) if kind == "CHECK" else (len(rows) >= 1)
        print(f"[{'PASS' if ok else 'FAIL'}] {kind}: {name}" + ("" if kind == "CHECK" else f"  ({len(rows)} row(s))"))
        if not ok:
            bad += 1
            for r in rows[:5]:
                print("        ", r)
    print(f"\n{total - bad}/{total} passed")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
