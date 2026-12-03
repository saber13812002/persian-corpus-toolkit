#!/usr/bin/env python3
"""READ-ONLY: inspect the ragportal PG corpora table schema + current khamenei rows."""
import subprocess, sys, json

# run psql inside the ragportal_db container
def psql(sql):
    cmd = ["docker", "exec", "ragportal_db", "psql", "-U", "ragportal", "-d", "ragportal", "-tA", "-F", "|", "-c", sql]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    return r.returncode, r.stdout, r.stderr

# 1) list tables
rc, out, err = psql("\\dt")
print("=== TABLES ===")
print(out)

# 2) find corpora-like table
rc, out, err = psql("SELECT table_name FROM information_schema.tables WHERE table_schema='public' ORDER BY 1")
print("=== PUBLIC TABLES ===")
for line in out.strip().split("\n"):
    if line.strip():
        print(" ", line.strip())

# 3) try common names
for tbl in ["corpora", "corpus", "rag_corpora", "corpus_list", "rag_ids", "sources"]:
    rc, out, err = psql(f"SELECT column_name, data_type FROM information_schema.columns WHERE table_name='{tbl}' ORDER BY ordinal_position")
    if rc == 0 and out.strip():
        print(f"\n=== SCHEMA of '{tbl}' ===")
        print(out)
