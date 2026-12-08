from django.core.management.base import BaseCommand

from silrec.utils.area_reconciliation import backfill_base_markers


class Command(BaseCommand):
    help = (
        'Backfill polygon base markers (area_ha_orig, orig_polygon_id) from the '
        'stored cht_init/cht_new output, so the original area of polygons cut '
        'before these fields existed can be reversed out. Idempotent.'
    )

    def handle(self, *args, **options):
        updated = backfill_base_markers()
        self.stdout.write(self.style.SUCCESS(f'Updated {updated} polygon record(s).'))
