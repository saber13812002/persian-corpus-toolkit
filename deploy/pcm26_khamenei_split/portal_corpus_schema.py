#!/usr/bin/env python3
"""READ-ONLY: dump corpus table schema + all current rows (to model the insert)."""
import subprocess

def psql(sql):
    cmd = ["docker", "exec", "ragportal_db", "psql", "-U", "ragportal", "-d", "ragportal", "-tA", "-F", " || ", "-c", sql]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    return r.returncode, r.stdout, r.stderr

rc, out, err = psql("SELECT column_name, data_type, is_nullable, column_default FROM information_schema.columns WHERE table_name='corpus' AND table_schema='public' ORDER BY ordinal_position")
print("=== corpus table columns ===")
print(out)

print("=== all corpus rows (id, name_fa, model, description, min_points) ===")
rc, out, err = psql("SELECT id, name_fa, model, description, min_points FROM corpus ORDER BY id")
print(out)
if err: print("ERR:", err[:500])

# primary key / constraints
print("=== PK / constraints ===")
rc, out, err = psql("SELECT conname, pg_get_constraintdef(oid) FROM pg_constraint WHERE conrelid='corpus'::regclass")
print(out)
