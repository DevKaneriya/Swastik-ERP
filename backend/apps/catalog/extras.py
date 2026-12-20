import base64
from io import BytesIO

from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiTypes, extend_schema
from PIL import Image
from reportlab.graphics.barcode.code128 import Code128
from reportlab.pdfgen.canvas import Canvas
from rest_framework import serializers as s
from rest_framework.decorators import action

from apps.common.commands import CommandViewSet, command, require

from .models import Photo, Price, Product, Variant


class PriceForm(s.Serializer):
    variant = s.IntegerField(min_value=1)
    name = s.CharField(max_length=80)
    effective = s.DateField()
    amount = s.DecimalField(max_digits=16, decimal_places=2, min_value=0)


class PriceRow(s.ModelSerializer):
    sku = s.CharField(source="variant.sku")

    class Meta:
        model = Price
        fields = ("id", "name", "sku", "variant", "effective", "amount")


class Prices(CommandViewSet):
    allowed_roles = ("sales", "accountant")
    queryset = Price.objects.select_related("variant")
    serializer_class = PriceRow
    search_fields = ("variant__sku", "name")

    @command(PriceForm, True)
    def create(self, request, company_id):
        def apply(variant, name, **data):
            item = get_object_or_404(
                Variant,
                pk=variant,
                company_id=company_id,
                active=True,
                product__active=True,
                unit__active=True,
            )
            return Price.objects.create(
                company_id=company_id, variant=item, name=name.lower(), **data
            )

        return self.run(PriceForm, apply)


class PhotoForm(s.Serializer):
    product = s.IntegerField(min_value=1)
    name = s.CharField(max_length=150)
    content = s.CharField(max_length=1400000)

    def validate_content(self, value):
        try:
            data = base64.b64decode(value, validate=True)
            image = Image.open(BytesIO(data), formats=["PNG", "JPEG"])
            if image.width * image.height > 8000000 or len(data) > 1048576:
                raise ValueError
            image.thumbnail((1280, 1280))
            output = BytesIO()
            image.convert("RGB").save(output, "JPEG", quality=85)
            return output.getvalue()
        except (OSError, ValueError, Image.DecompressionBombError) as exc:
            raise s.ValidationError(
                "Upload a PNG or JPEG under 1 MiB and 8 megapixels."
            ) from exc


class PhotoRow(s.ModelSerializer):
    product_name = s.CharField(source="product.name")

    class Meta:
        model = Photo
        fields = ("id", "product", "product_name", "name")


class Photos(CommandViewSet):
    allowed_roles = ("sales", "accountant", "warehouse")
    queryset = Photo.objects.select_related("product").defer("content")
    serializer_class = PhotoRow
    search_fields = ("name", "product__name")

    @command(PhotoForm, True)
    def create(self, request, company_id):
        def apply(product, **data):
            item = get_object_or_404(
                Product, company_id=company_id, pk=product, active=True
            )
            return Photo.objects.create(company_id=company_id, product=item, **data)

        return self.run(PhotoForm, apply)

    @extend_schema(responses={(200, "image/jpeg"): OpenApiTypes.BINARY})
    @action(detail=True, methods=["get"])
    def download(self, request, **kwargs):
        return HttpResponse(
            bytes(self.get_object().content),
            content_type="image/jpeg",
            headers={"Cache-Control": "private, no-store"},
        )


def label(item):
    value = item.barcode or item.sku
    require(value.isascii() and value.isprintable(), "Use a printable ASCII barcode.")
    code = Code128(value, barWidth=1, barHeight=54)
    output = BytesIO()
    width = max(300, code.width + 30)
    pdf = Canvas(output, pagesize=(width, 110))
    code.drawOn(pdf, (width - code.width) / 2, 31)
    pdf.drawCentredString(width / 2, 12, value)
    pdf.setFont("Helvetica", 10)
    pdf.drawCentredString(width / 2, 94, item.sku[:40])
    pdf.save()
    return HttpResponse(
        output.getvalue(),
        content_type="application/pdf",
        headers={"Cache-Control": "private, no-store"},
    )
