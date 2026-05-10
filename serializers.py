from decimal import Decimal
import re
import uuid

from django.db import transaction
from rest_framework import serializers

from .models import Bill, BillItem
from .models import Customer, StoreProfile
from .models import Organization, Product, ProductCategory, Role, User


class RoleSerializer(serializers.ModelSerializer):
    class Meta:
        model = Role
        fields = (
            'id',
            'name',
            'created_at',
            'updated_at',
        )
        read_only_fields = ('id', 'created_at', 'updated_at')


class UserSerializer(serializers.ModelSerializer):
    role = serializers.SerializerMethodField(read_only=True)
    role_id = serializers.IntegerField(write_only=True, required=False)
    organizationName = serializers.CharField(source='organization.organizationName', read_only=True)

    def get_role(self, obj):
        return obj.get_role_id_display().upper()

    class Meta:
        model = User
        fields = (
            'id',
            'name',
            'role_id',
            'role',
            'email',
            'phone',
            'password',
            'is_active',
            'organization',
            'organizationName',
            'created_at',
            'updated_at',
        )
        extra_kwargs = {
            'organization': {'write_only': True},
        }
        read_only_fields = ('id', 'created_at', 'updated_at')


class ProductSerializer(serializers.ModelSerializer):
    price = serializers.DecimalField(max_digits=10, decimal_places=2)
    sale_price = serializers.DecimalField(max_digits=10, decimal_places=2)

    categoryId = serializers.PrimaryKeyRelatedField(
        source='category',
        queryset=ProductCategory.objects.all(),
        required=False,
        allow_null=True
    )

    expiryDate = serializers.DateField(source='expiry_date', required=False, allow_null=True)
    stockQuantity = serializers.IntegerField(source='stock_quantity')

    organizationName = serializers.CharField(
        source='organization.organizationName',
        read_only=True
    )

    createdAt = serializers.DateTimeField(source='created_at', read_only=True)
    updatedAt = serializers.DateTimeField(source='updated_at', read_only=True)

    Gst = serializers.DecimalField(max_digits=5, decimal_places=2, required=False)
    productCode = serializers.CharField(source='product_code', required=False, allow_null=True, allow_blank=True)

    def to_internal_value(self, data):
        if hasattr(data, 'copy'):
            data = data.copy()

        alias_map = {
            'expiry_date': 'expiryDate',
            'stock_quantity': 'stockQuantity',
            'category_id': 'categoryId',
            'gst': 'Gst',
            'product_code': 'productCode',
        }

        for source_key, target_key in alias_map.items():
            if source_key in data and target_key not in data:
                data[target_key] = data[source_key]

        org_id = data.get('organization_id') or data.get('organization')

        if not org_id:
            request = self.context.get('request')
            if request and request.user and not request.user.is_anonymous:
                org_id = getattr(request.user, 'organization_id', None)

        if 'category' in data and data['category']:
            category_value = data['category']

            organization = None
            if org_id:
                organization = Organization.objects.filter(id=org_id).first()

            if not organization:
                raise serializers.ValidationError({
                    "organization": "Organization is required"
                })

            category_obj = ProductCategory.objects.filter(
                id=category_value,
                organization=organization,
                is_deleted=False
            ).first()

            if not category_obj:
                category_obj = ProductCategory.objects.filter(
                    category_name=category_value,
                    organization=organization,
                    is_deleted=False
                ).first()

            if not category_obj:
                category_obj = ProductCategory.objects.create(
                    category_name=category_value,
                    organization=organization
                )

            data['categoryId'] = category_obj.id
            data.pop('category', None)

        if org_id:
            data['organization'] = org_id
            data.pop('organization_id', None)
            data.pop('organizationName', None)

        return super().to_internal_value(data)

    def to_representation(self, instance):
        ret = super().to_representation(instance)
        ret['category'] = instance.category.category_name if instance.category else None
        ret.pop('categoryId', None)
        return ret

    def create(self, validated_data):
        return Product.objects.create(**validated_data)

    def update(self, instance, validated_data):
        return super().update(instance, validated_data)

    class Meta:
        model = Product
        fields = (
            'id',
            'name',
            'category',
            'categoryId',
            'expiryDate',
            'stockQuantity',
            'price',
            'sale_price',
            'Gst',
            'description',
            'organization',
            'organizationName',
            'createdAt',
            'updatedAt',
            'productimageurl',
            'productCode',
        )
        extra_kwargs = {
            'organization': {'write_only': True},
        }


class ProductCategorySerializer(serializers.ModelSerializer):
    categoryName = serializers.CharField(source='category_name', required=False)
    createdAt = serializers.DateTimeField(source='created_at', read_only=True)
    updatedAt = serializers.DateTimeField(source='updated_at', read_only=True)

    def to_internal_value(self, data):
        if hasattr(data, 'copy'):
            data = data.copy()
        if 'category_name' in data:
            data['categoryName'] = data.get('category_name')
        return super().to_internal_value(data)

    class Meta:
        model = ProductCategory
        fields = (
            'id',
            'categoryName',
            'organization',
            'createdAt',
            'updatedAt',
        )
        read_only_fields = ('id', 'createdAt', 'updatedAt')


class OrganizationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Organization
        fields = (
            'id',
            'organizationName',
            'organizationType',
            'numberOfEmployees',
            'gst_number',
            'Address',
            'created_at',
            'updated_at',
        )
        read_only_fields = ('id', 'created_at', 'updated_at')

    def validate(self, attrs):
        if 'gst_number' in attrs:
            gst = attrs['gst_number']
            if gst:
                gst = gst.strip().upper()
                pattern = r'^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z]{1}[1-9A-Z]{1}Z[0-9A-Z]{1}$'
                if not re.match(pattern, gst):
                    raise serializers.ValidationError({"gst_number": "Invalid GST Number format"})
        return attrs


class CustomerSerializer(serializers.ModelSerializer):
    class Meta:
        model = Customer
        fields = '__all__'


class StoreProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model = StoreProfile
        fields = '__all__'



class BillItemSerializer(serializers.ModelSerializer):
    productCode = serializers.CharField(write_only=True, required=False, allow_null=True, allow_blank=True)
    gst_amount = serializers.DecimalField(
        max_digits=10,
        decimal_places=2,
        required=False,
        default=Decimal('0.00'),
        coerce_to_string=False
    )
    gst_percent = serializers.DecimalField(
        max_digits=5,
        decimal_places=2,
        required=False,
        default=Decimal('0.00'),
        coerce_to_string=False
    )
    weight = serializers.DecimalField(
        max_digits=10,
        decimal_places=2,
        write_only=True,
        required=False,
        default=Decimal('0.00')
    )

    class Meta:
        model = BillItem
        fields = '__all__'
        extra_kwargs = {
            'bill': {'required': False},
            'product': {'required': False},
            'product_name': {'required': False},
            'product_code': {'required': False},
            'category': {'required': False},
            'total_price': {'required': False},
        }

    def to_representation(self, instance):
        data = super().to_representation(instance)
        data['gst_amount'] = float(data['gst_amount'])
        data['gst_percent'] = float(data['gst_percent'])
        return data



class BillSerializer(serializers.ModelSerializer):
    customer_name = serializers.CharField(
        required=False, allow_blank=True, allow_null=True
    )
    customer_phone = serializers.CharField(
        required=False, allow_blank=True, allow_null=True
    )

    items = BillItemSerializer(many=True)

    class Meta:
        model = Bill
        unique_together = ['organization', 'receipt_number']
        fields = '__all__'
        extra_kwargs = {
            'id': {'read_only': True},
            'organization': {'read_only': True},
            'created_at': {'read_only': True},
            'total_amount': {'required': False},
        }
  


    @transaction.atomic
    def create(self, validated_data):
        items_data = validated_data.pop("items")

        validated_data["customer_name"] = (
            validated_data.get("customer_name") or "Walk-in Customer"
        )
        validated_data["customer_phone"] = (
            validated_data.get("customer_phone") or ""
        )

        validated_data['total_amount'] = Decimal('0.00')

        # ✅ STEP 1: Create bill first
        bill = Bill.objects.create(**validated_data)

        # ✅ STEP 2: GENERATE RECEIPT NUMBER HERE
        last_bill = (
            Bill.objects.select_for_update()
            .filter(organization=bill.organization)
            .exclude(receipt_number__isnull=True)
            .order_by("-id")
            .first()
        )

        if last_bill and last_bill.receipt_number:
            last_number = int(last_bill.receipt_number.replace("REC", ""))
            new_number = last_number + 1
        else:
            new_number = 1

        bill.receipt_number = f"REC{new_number:03d}"
        bill.save(update_fields=["receipt_number"])

        # ✅ STEP 3: Continue your existing logic
        total_amount = Decimal('0.00')

        for item in items_data:
            product = item.get("product")
            product_code_input = item.get("productCode") or item.get("product_code")

            if not product and product_code_input:
                product = Product.objects.filter(
                    product_code=product_code_input,
                    organization=bill.organization
                ).first()

            quantity = item['quantity']
            price = item['price']
            gst_percent = item.get('gst_percent', Decimal('0.00'))
            gst_amount = item.get('gst_amount')

            if gst_amount is None:
                gst_amount = (price * gst_percent / Decimal('100')).quantize(Decimal('0.01'))
            else:
                gst_amount = gst_amount.quantize(Decimal('0.01'))

            if price and not item.get('gst_percent'):
                gst_percent = ((gst_amount * Decimal('100')) / price).quantize(Decimal('0.01'))

            total_price = ((price + gst_amount) * quantity).quantize(Decimal('0.01'))
            total_amount += total_price

            if product:
                if product.stock_quantity < quantity:
                    raise serializers.ValidationError(
                        f"Not enough stock for {product.name}"
                    )

                product.stock_quantity -= quantity
                product.save()

                BillItem.objects.create(
                    bill=bill,
                    product=product,
                    product_name=product.name,
                    product_code=product.product_code,
                    category=product.category.category_name if product.category else "",
                    price=price,
                    gst_amount=gst_amount,
                    gst_percent=gst_percent,
                    quantity=quantity,
                    total_price=total_price
                )
            else:
                BillItem.objects.create(
                    bill=bill,
                    product=None,
                    product_name=item.get("product_name") or "Unknown Product",
                    product_code=product_code_input,
                    category=item.get("category") or "",
                    price=price,
                    gst_amount=gst_amount,
                    gst_percent=gst_percent,
                    quantity=quantity,
                    total_price=total_price
                )

        bill.total_amount = total_amount.quantize(Decimal('0.01'))
        bill.save(update_fields=['total_amount'])

        return bill