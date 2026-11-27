"""Sauvegarde de PostgreSQL vers le stockage objet (CronJob Kubernetes, ISO 27001 A.8.13).

pg_dump (format custom, compressé) -> objet chiffré SSE-C dans le bucket de sauvegardes,
puis rotation : seules les N sauvegardes les plus récentes sont conservées.
"""

import logging
import subprocess  # noqa: S404 - appel contrôlé de pg_dump
from datetime import UTC, datetime

from worker import common

log = logging.getLogger("backup")


def main() -> None:
    common.setup_logging()
    bucket = common.env("S3_BUCKET_BACKUPS", "pcb-backups")
    keep = int(common.env("BACKUP_KEEP", "7"))
    # pg_dump attend une URL libpq standard (sans le suffixe du pilote SQLAlchemy)
    url = common.env("DATABASE_URL").replace("postgresql+psycopg://", "postgresql://")

    dump = subprocess.run(  # noqa: S603 - arguments fixes, pas d'entrée utilisateur
        ["/usr/bin/pg_dump", "--format=custom", "--compress=6", "--no-owner", f"--dbname={url}"],
        check=True,
        capture_output=True,
    ).stdout
    key = f"postgres/pcb-{datetime.now(UTC):%Y%m%dT%H%M%SZ}.dump"
    common.put(bucket, key, dump, "application/octet-stream")
    log.info("sauvegarde envoyée", extra={"fields": {"key": key, "bytes": len(dump)}})

    objects = common.s3().list_objects_v2(Bucket=bucket, Prefix="postgres/").get("Contents", [])
    for obj in sorted(objects, key=lambda o: o["Key"], reverse=True)[keep:]:
        common.s3().delete_object(Bucket=bucket, Key=obj["Key"])
        log.info("ancienne sauvegarde supprimée", extra={"fields": {"key": obj["Key"]}})


if __name__ == "__main__":
    main()
