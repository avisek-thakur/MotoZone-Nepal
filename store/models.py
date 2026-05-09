from django.db import models
from django.contrib.auth.models import User


class Category(models.Model):
    name        = models.CharField(max_length=200)
    slug        = models.SlugField(unique=True)
    description = models.TextField(blank=True)
    image       = models.ImageField(upload_to='categories/', blank=True, null=True)
    created_at  = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name_plural = 'Categories'
        ordering = ['name']

    def __str__(self):
        return self.name


class Product(models.Model):
    category     = models.ForeignKey(Category, on_delete=models.CASCADE, related_name='products')
    name         = models.CharField(max_length=300)
    slug         = models.SlugField(unique=True)
    description  = models.TextField()
    price        = models.DecimalField(max_digits=10, decimal_places=2)
    stock        = models.PositiveIntegerField(default=0)
    image        = models.ImageField(upload_to='products/', blank=True, null=True)
    is_available = models.BooleanField(default=True)
    created_at   = models.DateTimeField(auto_now_add=True)
    updated_at   = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return self.name

    def is_in_stock(self):
        return self.stock > 0


class Cart(models.Model):
    user       = models.OneToOneField(User, on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Cart of {self.user.username}"

    def get_total(self):
        return sum(item.get_subtotal() for item in self.items.all())

    def get_item_count(self):
        return sum(item.quantity for item in self.items.all())


class CartItem(models.Model):
    cart     = models.ForeignKey(Cart, on_delete=models.CASCADE, related_name='items')
    product  = models.ForeignKey(Product, on_delete=models.CASCADE)
    quantity = models.PositiveIntegerField(default=1)

    def __str__(self):
        return f"{self.quantity} x {self.product.name}"

    def get_subtotal(self):
        return self.product.price * self.quantity


class Order(models.Model):
    STATUS_CHOICES = [
        ('pending',    'Pending'),
        ('processing', 'Processing'),
        ('shipped',    'Shipped'),
        ('delivered',  'Delivered'),
        ('cancelled',  'Cancelled'),
    ]
    PAYMENT_CHOICES = [
        ('cod',   'Cash on Delivery'),
        ('esewa', 'eSewa'),
        ('bank',  'Bank Transfer'),
    ]

    user             = models.ForeignKey(User, on_delete=models.CASCADE, related_name='orders')
    status           = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    payment_method   = models.CharField(max_length=20, choices=PAYMENT_CHOICES, default='cod')
    total_price      = models.DecimalField(max_digits=10, decimal_places=2)
    shipping_address = models.TextField()
    phone            = models.CharField(max_length=15)
    note             = models.TextField(blank=True)
    created_at       = models.DateTimeField(auto_now_add=True)
    updated_at       = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"Order #{self.id} by {self.user.username}"


class OrderItem(models.Model):
    order      = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='items')
    product    = models.ForeignKey(Product, on_delete=models.SET_NULL, null=True)
    quantity   = models.PositiveIntegerField()
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)

    def __str__(self):
        return f"{self.quantity} x {self.product.name}"

    def get_subtotal(self):
        return self.unit_price * self.quantity


class UserProfile(models.Model):
    user    = models.OneToOneField(User, on_delete=models.CASCADE)
    phone   = models.CharField(max_length=15, blank=True)
    address = models.TextField(blank=True)
    city    = models.CharField(max_length=100, blank=True)

    def __str__(self):
        return f"Profile of {self.user.username}"

# ── PRODUCT REVIEW ────────────────────────────────────────────────────────────
class Review(models.Model):
    RATING_CHOICES = [
        (1, '⭐ 1 — Poor'),
        (2, '⭐⭐ 2 — Fair'),
        (3, '⭐⭐⭐ 3 — Good'),
        (4, '⭐⭐⭐⭐ 4 — Very Good'),
        (5, '⭐⭐⭐⭐⭐ 5 — Excellent'),
    ]

    product    = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='reviews')
    user       = models.ForeignKey(User, on_delete=models.CASCADE)
    rating     = models.IntegerField(choices=RATING_CHOICES)
    title      = models.CharField(max_length=200)
    body       = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        # One review per user per product
        unique_together = ('product', 'user')
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.user.username} — {self.product.name} ({self.rating}★)"

# ── COUPON ────────────────────────────────────────────────────────────────────
class Coupon(models.Model):
    DISCOUNT_TYPE = [
        ('percent', 'Percentage (%)'),
        ('fixed',   'Fixed Amount (Rs.)'),
    ]

    code           = models.CharField(max_length=50, unique=True)
    discount_type  = models.CharField(max_length=10, choices=DISCOUNT_TYPE, default='percent')
    discount_value = models.DecimalField(max_digits=10, decimal_places=2)
    min_order      = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    max_uses       = models.PositiveIntegerField(default=100)
    used_count     = models.PositiveIntegerField(default=0)
    is_active      = models.BooleanField(default=True)
    expires_at     = models.DateTimeField(null=True, blank=True)
    created_at     = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.code} — {self.discount_value}{'%' if self.discount_type == 'percent' else ' Rs.'}"

    def is_valid(self):
        from django.utils import timezone
        if not self.is_active:
            return False, 'This coupon is inactive.'
        if self.used_count >= self.max_uses:
            return False, 'This coupon has expired.'
        if self.expires_at and timezone.now() > self.expires_at:
            return False, 'This coupon has expired.'
        return True, 'Valid'

    def get_discount_amount(self, total):
        if self.discount_type == 'percent':
            return round(total * self.discount_value / 100, 2)
        else:
            return min(self.discount_value, total)
