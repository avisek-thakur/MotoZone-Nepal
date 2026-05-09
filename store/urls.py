from django.urls import path
from . import views

urlpatterns = [
    # Public pages
    path('',                                  views.home,               name='home'),
    path('products/',                         views.product_list,       name='product_list'),
    path('products/<slug:slug>/',             views.product_detail,     name='product_detail'),
    path('category/<slug:slug>/',             views.category_view,      name='category'),

    # Auth
    path('register/',                         views.register_view,      name='register'),
    path('login/',                            views.login_view,         name='login'),
    path('logout/',                           views.logout_view,        name='logout'),

    # Cart
    path('cart/',                             views.cart_view,          name='cart'),
    path('cart/add/<int:product_id>/',        views.add_to_cart,        name='add_to_cart'),
    path('cart/remove/<int:item_id>/',        views.remove_from_cart,   name='remove_from_cart'),
    path('cart/update/<int:item_id>/',        views.update_cart,        name='update_cart'),

    # Orders
    path('checkout/',                         views.checkout,           name='checkout'),
    path('order/success/<int:order_id>/',     views.order_success,      name='order_success'),
    path('my-orders/',                        views.my_orders,          name='my_orders'),

   # Khalti Payment
    path('khalti/initiate/<int:order_id>/', views.khalti_initiate,  name='khalti_initiate'),
    path('khalti/verify/',                  views.khalti_verify,    name='khalti_verify'),
    path('khalti/pay/<int:order_id>/',      views.khalti_simulate,  name='khalti_simulate'),

    # Brand Pages
    path('brand/<str:brand_name>/', views.brand_detail, name='brand_detail'),
    
   # Invoice
    path('order/<int:order_id>/invoice/', views.download_invoice, name='download_invoice'),

   # Coupons
    path('cart/apply-coupon/',   views.apply_coupon,   name='apply_coupon'),
    path('cart/remove-coupon/',  views.remove_coupon,  name='remove_coupon'),

   # Reviews
    path('products/<slug:slug>/review/',  views.add_review,     name='add_review'),
    path('review/delete/<int:review_id>/', views.delete_review,  name='delete_review'),

    # Admin MIS Dashboard
    path('dashboard/',                        views.dashboard,          name='dashboard'),
    path('dashboard/orders/',                 views.dashboard_orders,   name='dashboard_orders'),
    path('dashboard/inventory/',              views.dashboard_inventory,name='dashboard_inventory'),
    path('dashboard/reports/',                views.dashboard_reports,  name='dashboard_reports'),
]
