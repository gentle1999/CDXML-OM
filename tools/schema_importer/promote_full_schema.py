"""Promote pinned DTD/SDK evidence into the canonical static schema.

This is an offline source-maintenance command. Runtime document loading consumes
only generated Python metadata. The compiler reads the checked-in evidence
catalogs at build time only to resolve stable provenance source IDs to URIs; all
semantic model and codec decisions are already expressed in canonical YAML.
"""

from __future__ import annotations

from tools.schema_importer.promotion.catalog import PropertyCatalog
from tools.schema_importer.promotion.enums import build_enums
from tools.schema_importer.promotion.extensions import promote_extensions
from tools.schema_importer.promotion.inventory import canonical_rows, load_inventory
from tools.schema_importer.promotion.objects import build_objects
from tools.schema_importer.promotion.output import write_candidate
from tools.schema_importer.promotion.properties import promote_attributes


def promote_full_schema(*, dry_run: bool = False) -> tuple[int, int]:
    source = load_inventory()
    enums = build_enums(source)
    catalog = PropertyCatalog(canonical_rows("properties"), canonical_rows("objects"))
    promote_attributes(source, enums, catalog)
    promote_extensions(source, catalog)
    objects = build_objects(source, catalog)
    write_candidate(
        objects=objects,
        properties=catalog.rows,
        enums=list(enums.definitions.values()),
        overrides=source.overrides,
        expected_pairs=source.keys,
        expected_elements=len(source.elements),
        dry_run=dry_run,
    )
    return len(source.elements), len(source.pairs)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="validate and report the candidate without changing canonical YAML",
    )
    args = parser.parse_args()
    count_elements, count_pairs = promote_full_schema(dry_run=args.dry_run)
    action = "Validated" if args.dry_run else "Promoted"
    print(f"{action} {count_elements} DTD elements and {count_pairs} owner-attribute pairs.")
