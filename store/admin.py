
from django.contrib import admin
from .models import Category, Product, Cart, CartItem, Order, OrderItem, UserProfile, Review, Coupon
from .sms import sms_order_confirmed, sms_order_shipped, sms_order_delivered, sms_order_cancelled


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display        = ['name', 'slug']
    prepopulated_fields = {'slug': ('name',)}


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display        = ['name', 'category', 'price', 'stock', 'is_available']
    list_filter         = ['category', 'is_available']
    list_editable       = ['price', 'stock', 'is_available']
    prepopulated_fields = {'slug': ('name',)}
    search_fields       = ['name', 'description']


class OrderItemInline(admin.TabularInline):
    model           = OrderItem
    extra           = 0
    readonly_fields = ['product', 'quantity', 'unit_price']


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display    = ['id', 'user', 'status', 'payment_method', 'total_price', 'created_at']
    list_filter     = ['status', 'payment_method']
    list_editable   = ['status']
    inlines         = [OrderItemInline]
    readonly_fields = ['user', 'total_price', 'created_at']

    def save_model(self, request, obj, form, change):
        if change and 'status' in form.changed_data:
            # Send SMS based on new status
            phone = obj.phone
            if obj.status == 'processing':
                sms_order_confirmed(phone, obj.id)
            elif obj.status == 'shipped':
                sms_order_shipped(phone, obj.id)
            elif obj.status == 'delivered':
                sms_order_delivered(phone, obj.id)
            elif obj.status == 'cancelled':
                sms_order_cancelled(phone, obj.id)
        super().save_model(request, obj, form, change)


admin.site.register(UserProfile)
admin.site.register(Cart)
admin.site.register(CartItem)

@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display  = ['user', 'product', 'rating', 'title', 'created_at']
    list_filter   = ['rating']
    search_fields = ['user__username', 'product__name', 'title']
    readonly_fields = ['user', 'product', 'created_at']

@admin.register(Coupon)
class CouponAdmin(admin.ModelAdmin):
    list_display  = ['code', 'discount_type', 'discount_value', 'min_order',
                     'used_count', 'max_uses', 'is_active', 'expires_at']
    list_editable = ['is_active']
    search_fields = ['code']
