"""Seed the fictional sample templates into the database and the object store.

Usage:
    python -m app.seed
    python -m app.seed --reset-statuses   # also re-apply status/version metadata

Idempotent: rows are upserted on (type, version) and objects are overwritten.
"""

from __future__ import annotations

import argparse
import sys
import uuid

from sqlalchemy import select

from .config import load_settings
from .db import make_engine, session_scope
from .models import Base, SalesDocTemplate
from .services.storage import build_store
from .template_specs import PLATFORM_ORG_ID, SITE_ID, TEMPLATE_SPECS, template_asset_path


def seed(session=None, store=None) -> list[SalesDocTemplate]:
    owned_session = session is None
    if owned_session:
        engine = make_engine(load_settings().database_url)
        Base.metadata.create_all(engine)
        from sqlalchemy.orm import sessionmaker

        session = sessionmaker(bind=engine, expire_on_commit=False, future=True)()
    store = store or build_store()
    org_id = uuid.UUID(PLATFORM_ORG_ID)
    site_id = uuid.UUID(SITE_ID)

    rows: list[SalesDocTemplate] = []
    try:
        for spec in TEMPLATE_SPECS:
            path = template_asset_path(spec.filename)
            if not path.is_file():
                raise SystemExit(
                    f"missing template asset {path}; run scripts/build_sample_templates.py first"
                )
            key = f"templates/{spec.template_type}/v{spec.version}/{spec.filename}"
            store.put(key, path.read_bytes(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")

            existing = session.scalars(
                select(SalesDocTemplate).where(
                    SalesDocTemplate.template_type == spec.template_type,
                    SalesDocTemplate.version == spec.version,
                )
            ).first()
            if existing is None:
                existing = SalesDocTemplate(
                    id=uuid.uuid4(),
                    org_id=org_id,
                    site_id=site_id,
                    template_type=spec.template_type,
                    version=spec.version,
                )
                session.add(existing)
            existing.status = spec.status
            existing.file_key = key
            existing.variables_schema = spec.variables_schema
            existing.deleted_at = None
            rows.append(existing)
        session.flush()
        if owned_session:
            session.commit()
    finally:
        if owned_session:
            session.close()
    return rows


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="seed fictional sales document templates")
    parser.add_argument("--json", action="store_true", help="print machine readable summary")
    args = parser.parse_args(argv)

    rows = seed()
    if args.json:
        import json

        print(json.dumps(
            [
                {
                    "type": row.template_type,
                    "version": row.version,
                    "status": row.status,
                    "file_key": row.file_key,
                    "required": row.variables_schema.get("required", []),
                }
                for row in rows
            ],
            ensure_ascii=False,
            indent=2,
        ))
    else:
        for row in rows:
            required = ", ".join(row.variables_schema.get("required", []))
            print(f"{row.template_type:>16}@v{row.version} {row.status:<6} {row.file_key}")
            print(f"{'':>16} required: {required}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
