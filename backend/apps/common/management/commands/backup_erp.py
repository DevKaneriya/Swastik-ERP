"""Back up the database and private attachments together, never over an existing file."""

import hashlib
import os
import subprocess
from pathlib import Path
from uuid import uuid4

import psycopg
from django.core.management.base import BaseCommand, CommandError
from django.db import connection
from psycopg import sql


def fingerprint(db):
    """Compare every public row, including file bytes, allocations and posting links."""
    result = {}
    tables = db.execute(
        "SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY 1"
    ).fetchall()
    for (table,) in tables:
        digest = hashlib.sha256()
        query = sql.SQL(
            'COPY (SELECT row_to_json(t)::text COLLATE "C" FROM public.{} t ORDER BY 1) TO STDOUT'
        ).format(sql.Identifier(table))
        count = 0
        with db.cursor().copy(query) as copy:
            for chunk in copy:
                digest.update(chunk)
                count += 1
        result[table] = (count, digest.hexdigest())
    return result


class Command(BaseCommand):
    help = "Write a custom PostgreSQL archive. --verify rehearses a restore to a new temporary database."

    def add_arguments(self, parser):
        parser.add_argument("archive", type=Path)
        parser.add_argument("--verify", action="store_true")

    def handle(self, archive, verify, **options):
        config = connection.settings_dict
        params = {
            k.lower(): config[k]
            for k in ("HOST", "PORT", "USER", "PASSWORD")
            if config.get(k)
        }
        params.update(config.get("OPTIONS", {}))
        source = config["NAME"]
        env = {**os.environ, **{"PG" + k.upper(): str(v) for k, v in params.items()}}
        if archive.exists():
            raise CommandError("Choose a new archive name.")
        with psycopg.connect(dbname=source, **params) as db:
            db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
            snapshot = db.execute("SELECT pg_export_snapshot()").fetchone()[0]
            with archive.open("xb") as output:
                if os.name != "nt":
                    os.fchmod(output.fileno(), 0o600)
                subprocess.run(
                    [
                        "pg_dump",
                        "--no-password",
                        "--format=custom",
                        "--snapshot",
                        snapshot,
                        "--dbname",
                        source,
                    ],
                    stdout=output,
                    env=env,
                    check=True,
                )
            if not verify:
                self.stdout.write("Archive created; restore not tested.")
                return
            expected = fingerprint(db)
        target = "swastik_verify_" + uuid4().hex
        with psycopg.connect(dbname=source, autocommit=True, **params) as admin:
            admin.execute(
                sql.SQL("CREATE DATABASE {} TEMPLATE template0").format(
                    sql.Identifier(target)
                )
            )
            try:
                subprocess.run(
                    [
                        "pg_restore",
                        "--no-password",
                        "--exit-on-error",
                        "--no-owner",
                        "--no-privileges",
                        "--dbname",
                        target,
                        str(archive),
                    ],
                    env=env,
                    check=True,
                )
                with psycopg.connect(dbname=target, **params) as restored:
                    if fingerprint(restored) != expected:
                        raise CommandError(
                            "Restored rows do not match the backup snapshot."
                        )
                self.stdout.write(
                    f"Verified {len(expected)} tables; {sum(n for n, _ in expected.values())} rows match."
                )
            finally:
                admin.execute(
                    sql.SQL("DROP DATABASE {}").format(sql.Identifier(target))
                )
