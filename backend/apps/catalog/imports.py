import csv
from io import StringIO

from django.db import IntegrityError, transaction
from rest_framework import serializers

from apps.common.services import Conflict

from .models import Product, Unit, Variant


class ImportInput(serializers.Serializer):
    csv = serializers.CharField(max_length=100000, trim_whitespace=False)
    confirm = serializers.BooleanField(default=False)


def import_products(company: int, csv_text: str, confirm: bool):
    try:
        rows = list(csv.reader(StringIO(csv_text.lstrip("\ufeff")), strict=True))
    except csv.Error as exc:
        raise serializers.ValidationError("Invalid CSV quoting.") from exc
    if not 2 <= len(rows) <= 101 or rows[0] != [
        "name",
        "sku",
        "unit",
        "category",
        "brand",
    ]:
        raise serializers.ValidationError("Use the template header and 1–100 products.")
    units = dict(
        Unit.objects.filter(company_id=company, active=True).values_list("name", "pk")
    )
    names = set(
        Product.objects.filter(company_id=company).values_list("name", flat=True)
    )
    skus = set(Variant.objects.filter(company_id=company).values_list("sku", flat=True))
    preview = []
    for number, row in enumerate(rows[1:], 2):
        if len(row) != 5:
            preview.append({"line": number, "error": "Expected five columns."})
            continue
        name, sku, unit, category, brand = [cell.strip() for cell in row]
        sku = sku.upper()
        errors = []
        if not name or len(name) > 150 or name in names:
            errors.append("Missing, long or duplicate product")
        if not sku or len(sku) > 80 or sku in skus:
            errors.append("Missing, long or duplicate SKU")
        if unit not in units:
            errors.append("Unknown or inactive unit")
        if max(len(category), len(brand)) > 80:
            errors.append("Category or brand exceeds 80 characters")
        names.add(name)
        skus.add(sku)
        preview.append(
            {
                "line": number,
                "name": name,
                "sku": sku,
                "unit": unit,
                "category": category,
                "brand": brand,
                "error": "; ".join(errors),
            }
        )
    valid = not any(r["error"] for r in preview)
    if confirm and valid:
        try:
            with transaction.atomic():
                for item in preview:
                    product = Product.objects.create(
                        company_id=company,
                        name=item["name"],
                        category=item["category"],
                        brand=item["brand"],
                    )
                    Variant.objects.create(
                        company_id=company,
                        product=product,
                        sku=item["sku"],
                        unit_id=units[item["unit"]],
                    )
        except IntegrityError as exc:
            raise Conflict("Catalogue changed. Run preview again.") from exc
    return {
        "results": preview,
        "valid": valid,
        "created": len(preview) if confirm and valid else 0,
    }
