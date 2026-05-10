from django.db import models
from django.utils import timezone
import re
import uuid
from django.core.exceptions import ValidationError
from .utils import generate_string_id


class Role(models.Model):
    id = models.AutoField(primary_key=True)
    name = models.CharField(max_length=10, unique=True)
    is_deleted = models.BooleanField(default=False)
    deleted_at = models.DateTimeField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.name

    def soft_delete(self):
        self.is_deleted = True
        self.deleted_at = timezone.now()
        self.save(update_fields=["is_deleted", "deleted_at", "updated_at"])

#Bracnch
class Branch(models.Model):
    id = models.CharField(primary_key=True, max_length=10, editable=False)
    branch_name =models.CharField(max_length=100, unique=True)
    address = models.CharField(max_length=100)
    contact_number = models.BigIntegerField()
    is_active = models.BooleanField(default=True)

    organization = models.ForeignKey(
        "Organization",
        on_delete=models.CASCADE,
        db_column="org_id"
    )

    def __str__(self):
        return self.branch_name


class Organization(models.Model):
    id = models.CharField(primary_key=True, max_length=10, editable=False)
    organizationName = models.CharField(max_length=100, unique=True)
    organizationType = models.CharField(max_length=50)
    numberOfEmployees = models.CharField(
        max_length=20,
        choices=[
            ("1-10", "1-10"),
            ("10-50", "10-50"),
            ("50-100", "50-100"),
        ],
    )
    gst_number = models.CharField(
        max_length=17,
        unique=True,
        null=True,
        blank=True,
        help_text="GST Number must be 15 digits (e.g., 33ABCDE1234F1Z5)"
    )
    contact_number = models.BigIntegerField(null=True, blank=True)
    Address = models.CharField(max_length=255, null=True, blank=True)
    is_deleted = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.organizationName

    def save(self, *args, **kwargs):
        if not self.id:
            self.id = generate_string_id(Organization, 'ORG')
        super().save(*args, **kwargs)

    def soft_delete(self):
        self.is_deleted = True
        self.save(update_fields=["is_deleted", "updated_at"])


        


class User(models.Model):
    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []

    is_anonymous = False

    @property
    def is_authenticated(self):
        return True

    ROLE_ID_CHOICES = (
        (1, 'Admin'),
        (2, 'User'),
        (3, 'Manager'),
        (4, 'Trainee')
    )

    id = models.CharField(primary_key=True, max_length=10, editable=False)
    name = models.CharField(max_length=50, default="Unknown")
    role_id = models.IntegerField(choices=ROLE_ID_CHOICES, default=2)
    role_name = models.CharField(max_length=20, editable=False, default="User")
    email = models.EmailField(unique=True)
    phone = models.CharField(max_length=15, blank=True, null=True)
    password = models.CharField(max_length=500)
    is_active = models.BooleanField(default=True)
    is_deleted = models.BooleanField(default=False)
    deleted_at = models.DateTimeField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, null=True, blank=True)
    current_password = models.CharField(max_length=255, null=True, blank=True)
    current_password_expiry = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.id:
            self.id = generate_string_id(User, 'USER')
        self.role_name = self.get_role_id_display()
        super().save(*args, **kwargs)

    def soft_delete(self):
        self.is_deleted = True
        self.deleted_at = timezone.now()
        self.is_active = False
        self.save(update_fields=["is_deleted", "deleted_at", "is_active", "updated_at"])


class ProductCategory(models.Model):
    id = models.CharField(primary_key=True, max_length=10, editable=False)
    category_name = models.CharField(max_length=50)
    is_deleted = models.BooleanField(default=False)
    deleted_at = models.DateTimeField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, null=True, blank=True)

    class Meta:
        db_table = "myapp_product_category"
        ordering = ["id"]
        constraints = [
            models.UniqueConstraint(
                fields=["category_name", "organization", "is_deleted"],
                name="unique_category_per_org"
            )
        ]

    def __str__(self):
        return self.category_name

    def save(self, *args, **kwargs):
        if not self.id:
            self.id = generate_string_id(ProductCategory, 'CAT')
        super().save(*args, **kwargs)

    def soft_delete(self):
        self.is_deleted = True
        self.deleted_at = timezone.now()
        self.save(update_fields=["is_deleted", "deleted_at", "updated_at"])


class Product(models.Model):
    id = models.CharField(primary_key=True, max_length=50, editable=False)
    name = models.CharField(max_length=150)
    category = models.ForeignKey(ProductCategory, on_delete=models.PROTECT, null=True, blank=True)
    expiry_date = models.DateField(blank=True, null=True)
    stock_quantity = models.PositiveIntegerField()
    price = models.DecimalField(max_digits=10, decimal_places=2)
    sale_price = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    description = models.TextField(blank=True)
    productimageurl = models.URLField(max_length=500, blank=True, null=True)
    Gst = models.DecimalField(max_digits=5, decimal_places=2, default=0.00)
    product_code = models.CharField(max_length=50, blank=True, null=True)
    is_deleted = models.BooleanField(default=False)
    deleted_at = models.DateTimeField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, null=True, blank=True)

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.id:
            self.id = generate_string_id(Product, 'PROD')
        super().save(*args, **kwargs)

    def soft_delete(self):
        self.is_deleted = True
        self.deleted_at = timezone.now()
        self.save(update_fields=["is_deleted", "deleted_at", "updated_at"])


class Customer(models.Model):
    id = models.CharField(primary_key=True, max_length=10, editable=False)
    customer_name = models.CharField(max_length=100)
    mobile_number = models.CharField(max_length=10)
    total_purchase_price = models.IntegerField(default=0)
    count_of_visits = models.IntegerField(default=0)
    organization = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
    )

    class Meta:
        db_table = "customer"

    def __str__(self):
        return self.customer_name

    def save(self, *args, **kwargs):
        if not self.id:
            self.id = generate_string_id(Customer, 'CUST')
        super().save(*args, **kwargs)


class StoreProfile(models.Model):
    id = models.CharField(primary_key=True, max_length=10, editable=False)
   
    organization = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
    )
    store_name = models.CharField(max_length=255)
    store_address = models.CharField(max_length=255)
    gst_number = models.CharField(max_length=50)

    def __str__(self):
        return self.store_name

    def save(self, *args, **kwargs):
        if not self.id:
            self.id = generate_string_id(StoreProfile, 'STORE')
        super().save(*args, **kwargs)


class Bill(models.Model):
    id = models.CharField(primary_key=True, max_length=10, editable=False)
    receipt_number = models.CharField(max_length=20,blank=True, null=True)
    organization = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="bills",
    )
    customer_name = models.CharField(max_length=100, blank=True, null=True)
    customer_phone = models.CharField(max_length=10, blank=True, null=True)
    total_items = models.IntegerField()
    total_amount = models.DecimalField(max_digits=10, decimal_places=2)
    payment_mode = models.CharField(max_length=20)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Bill {self.id}"

    def save(self, *args, **kwargs):
        if not self.id:
            self.id = generate_string_id(Bill, 'BILL')
        super().save(*args, **kwargs)


class BillItem(models.Model):
    id = models.CharField(primary_key=True, max_length=10, editable=False)
    bill = models.ForeignKey(Bill, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey(Product, on_delete=models.CASCADE, null=True, blank=True)
    product_name = models.CharField(max_length=255)
    product_code = models.CharField(max_length=50, null=True, blank=True)
    category = models.CharField(max_length=100)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    gst_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    gst_percent = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    quantity = models.IntegerField()
    total_price = models.DecimalField(max_digits=10, decimal_places=2)
    weight = models.FloatField(default=0)

    def __str__(self):
        return self.product_name

    def save(self, *args, **kwargs):
        if not self.id:
            self.id = generate_string_id(BillItem, 'ITEM')
        super().save(*args, **kwargs)


