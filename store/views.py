
from django.shortcuts import render, redirect, get_object_or_404
from django.template.context_processors import request as req
from django.contrib.auth import login, logout, authenticate
from django.contrib.auth.models import User
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib import messages
from django.db.models import Sum, Count, Q
from django.utils import timezone
from datetime import timedelta
import io
import os
from urllib.parse import quote
import json
import requests as http_requests
from django.conf import settings
from django.views.decorators.csrf import csrf_exempt
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, HRFlowable
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER, TA_RIGHT, TA_LEFT
from django.http import FileResponse
from decimal import Decimal
from .models import Category, Product, Cart, CartItem, Order, OrderItem, UserProfile, Review, Coupon
from .sms import (sms_order_placed, sms_order_confirmed,
                  sms_order_shipped, sms_order_delivered,
                  sms_order_cancelled, sms_welcome, sms_khalti_paid)

def is_admin(user):
    return user.is_staff or user.is_superuser

def get_base_context():
    """Pass categories to all pages for the navbar dropdown"""
    return {'all_categories': Category.objects.all()}

# ── PUBLIC PAGES ──────────────────────────────────────────────────────────────

def home(request):
    featured_products = Product.objects.filter(is_available=True)[:8]
    new_arrivals      = Product.objects.filter(is_available=True).order_by('-created_at')[:8]
    categories        = Category.objects.all()

    faqs = [
        {'q': 'How long does delivery take?',
         'a': 'We deliver across Nepal within 3-5 business days. Kathmandu Valley orders within 1-2 days. Free delivery on orders above Rs. 2000.'},
        {'q': 'Are the products genuine?',
         'a': 'Yes! All products are 100% genuine sourced directly from authorized distributors. We provide warranty cards with every product.'},
        {'q': 'What payment methods are accepted?',
         'a': 'We accept Cash on Delivery (COD), Khalti digital wallet, eSewa, and Bank Transfer. Khalti payments receive extra cashback!'},
        {'q': 'Can I return a product?',
         'a': 'Yes! We offer a 7-day return policy on all unused products in original packaging. Contact us at +977-9800000000.'},
        {'q': 'How do I track my order?',
         'a': 'After placing an order, go to My Orders page to track your order status in real time. You will also receive SMS notifications.'},
    ]

    return render(request, 'store/home.html', {
        'products':     featured_products,
        'new_arrivals': new_arrivals,
        'categories':   categories,
        'faqs':         faqs,
    })


def product_list(request):
    products   = Product.objects.filter(is_available=True)
    categories = Category.objects.all()
    category_slug = request.GET.get('category')
    current_category = None
    if category_slug:
        current_category = get_object_or_404(Category, slug=category_slug)
        products = products.filter(category=current_category)
    query = request.GET.get('q')
    if query:
        products = products.filter(
            Q(name__icontains=query) | Q(description__icontains=query)
        )
    return render(request, 'store/product_list.html', {
        'products':         products,
        'categories':       categories,
        'current_category': current_category,
        'current_query':    query,
    })


def product_detail(request, slug):
    product  = get_object_or_404(Product, slug=slug, is_available=True)
    related  = Product.objects.filter(category=product.category).exclude(id=product.id)[:4]

    user_reviewed  = False
    user_purchased = False

    if request.user.is_authenticated:
        user_reviewed = Review.objects.filter(
            product=product, user=request.user
        ).exists()

        user_purchased = OrderItem.objects.filter(
            order__user=request.user,
            order__status__in=['pending', 'delivered', 'processing', 'shipped'],
            product=product
        ).exists()

    return render(request, 'store/product_detail.html', {
        'product':        product,
        'related':        related,
        'user_reviewed':  user_reviewed,
        'user_purchased': user_purchased,
    })


def category_view(request, slug):
    category = get_object_or_404(Category, slug=slug)
    products = Product.objects.filter(category=category, is_available=True)
    return render(request, 'store/product_list.html', {
        'products':         products,
        'current_category': category,
        'categories':       Category.objects.all(),
    })


# ── AUTH ──────────────────────────────────────────────────────────────────────

def register_view(request):
    if request.method == 'POST':
        username  = request.POST['username']
        email     = request.POST['email']
        password1 = request.POST['password1']
        password2 = request.POST['password2']
        if password1 != password2:
            messages.error(request, 'Passwords do not match.')
            return redirect('register')
        if User.objects.filter(username=username).exists():
            messages.error(request, 'Username already taken.')
            return redirect('register')
        user = User.objects.create_user(username=username, email=email, password=password1)
        UserProfile.objects.create(user=user)
        login(request, user)
        messages.success(request, f'Welcome, {username}! Account created.')
        # Send welcome SMS if phone provided
        phone = request.POST.get('phone', '')
        if phone:
            sms_welcome(phone, username)
        return redirect('home')
    return render(request, 'store/register.html')


def login_view(request):
    if request.method == 'POST':
        username = request.POST['username']
        password = request.POST['password']
        user     = authenticate(request, username=username, password=password)
        if user:
            login(request, user)
            return redirect('home')
        else:
            messages.error(request, 'Invalid username or password.')
    return render(request, 'store/login.html')


def logout_view(request):
    logout(request)
    return redirect('home')


# ── CART ──────────────────────────────────────────────────────────────────────

@login_required
def cart_view(request):
    cart, _  = Cart.objects.get_or_create(user=request.user)
    total    = cart.get_total()
    discount = Decimal('0')
    final    = total
    coupon   = None

    coupon_id = request.session.get('coupon_id')
    if coupon_id:
        try:
            coupon   = Coupon.objects.get(id=coupon_id)
            valid, _ = coupon.is_valid()
            if valid and total >= coupon.min_order:
                discount = coupon.get_discount_amount(total)
                final    = total - discount
        except Coupon.DoesNotExist:
            request.session.pop('coupon_id',   None)
            request.session.pop('coupon_code', None)

    return render(request, 'store/cart.html', {
        'cart':     cart,
        'total':    total,
        'discount': discount,
        'final':    final,
        'coupon':   coupon,
    })


@login_required
def add_to_cart(request, product_id):
    product            = get_object_or_404(Product, id=product_id)
    cart, _            = Cart.objects.get_or_create(user=request.user)
    cart_item, created = CartItem.objects.get_or_create(cart=cart, product=product)
    if not created:
        cart_item.quantity += 1
        cart_item.save()
    messages.success(request, f'"{product.name}" added to cart.')
    return redirect('cart')


@login_required
def remove_from_cart(request, item_id):
    item = get_object_or_404(CartItem, id=item_id, cart__user=request.user)
    item.delete()
    return redirect('cart')


@login_required
def update_cart(request, item_id):
    item     = get_object_or_404(CartItem, id=item_id, cart__user=request.user)
    quantity = int(request.POST.get('quantity', 1))
    if quantity < 1:
        item.delete()
    else:
        item.quantity = quantity
        item.save()
    return redirect('cart')


# ── CHECKOUT & ORDERS ─────────────────────────────────────────────────────────

@login_required
def checkout(request):
    cart = get_object_or_404(Cart, user=request.user)
    if not cart.items.exists():
        messages.warning(request, 'Your cart is empty.')
        return redirect('cart')
    if request.method == 'POST':
        address = request.POST['address']
        phone   = request.POST['phone']
        payment = request.POST['payment_method']
        # Apply coupon discount if any
        total    = cart.get_total()
        discount = Decimal('0')
        coupon   = None
        coupon_id = request.session.get('coupon_id')
        if coupon_id:
            try:
                coupon   = Coupon.objects.get(id=coupon_id)
                valid, _ = coupon.is_valid()
                if valid:
                    discount = coupon.get_discount_amount(total)
                    total    = total - discount
                    coupon.used_count += 1
                    coupon.save()
            except Coupon.DoesNotExist:
                pass
            # Clear coupon from session
            request.session.pop('coupon_id',   None)
            request.session.pop('coupon_code', None)
        order   = Order.objects.create(
            user             = request.user,
            shipping_address = address,
            phone            = phone,
            payment_method   = payment,
            total_price      = total,
        )
        for item in cart.items.all():
            OrderItem.objects.create(
                order      = order,
                product    = item.product,
                quantity   = item.quantity,
                unit_price = item.product.price,
            )
            item.product.stock -= item.quantity
            item.product.save()
        cart.items.all().delete()
        messages.success(request, f'Order #{order.id} placed successfully!')

        # Send order placed SMS
        sms_order_placed(phone, order.id, order.total_price)

        # If Khalti selected, redirect to Khalti payment
        if payment == 'khalti':
            return redirect('khalti_initiate', order_id=order.id)

        return redirect('order_success', order_id=order.id)

        return redirect('order_success', order_id=order.id)
    profile = getattr(request.user, 'userprofile', None)
    return render(request, 'store/checkout.html', {'cart': cart, 'profile': profile})


@login_required
def order_success(request, order_id):
    order = get_object_or_404(Order, id=order_id, user=request.user)
    return render(request, 'store/order_success.html', {'order': order})


@login_required
def my_orders(request):
    orders = Order.objects.filter(user=request.user)
    return render(request, 'store/my_orders.html', {'orders': orders})


# ── MIS DASHBOARD ─────────────────────────────────────────────────────────────

@login_required
@user_passes_test(is_admin)
def dashboard(request):
    today    = timezone.now()
    last_30  = today - timedelta(days=30)
    return render(request, 'store/dashboard.html', {
        'total_orders':      Order.objects.count(),
        'recent_orders':     Order.objects.filter(created_at__gte=last_30).count(),
        'total_revenue':     Order.objects.aggregate(Sum('total_price'))['total_price__sum'] or 0,
        'total_products':    Product.objects.count(),
        'low_stock':         Product.objects.filter(stock__lte=5, is_available=True),
        'recent_order_list': Order.objects.all()[:10],
    })


@login_required
@user_passes_test(is_admin)
def dashboard_orders(request):
    orders = Order.objects.select_related('user').all()
    status = request.GET.get('status')
    if status:
        orders = orders.filter(status=status)
    return render(request, 'store/dashboard_orders.html', {'orders': orders})


@login_required
@user_passes_test(is_admin)
def dashboard_inventory(request):
    products  = Product.objects.select_related('category').all()
    low_stock = products.filter(stock__lte=5)
    return render(request, 'store/dashboard_inventory.html', {
        'products':  products,
        'low_stock': low_stock,
    })


@login_required
@user_passes_test(is_admin)
def dashboard_reports(request):
    sales_by_category = (
        OrderItem.objects
        .values('product__category__name')
        .annotate(total=Sum('unit_price'))
        .order_by('-total')
    )
    orders_by_status = (
        Order.objects
        .values('status')
        .annotate(count=Count('id'))
    )
    today = timezone.now().date()
    daily_revenue = []
    for i in range(6, -1, -1):
        day = today - timedelta(days=i)
        rev = Order.objects.filter(created_at__date=day).aggregate(
                  t=Sum('total_price'))['t'] or 0
        daily_revenue.append({'day': day.strftime('%b %d'), 'revenue': float(rev)})
    top_products = (
        OrderItem.objects
        .values('product__name')
        .annotate(sold=Sum('quantity'))
        .order_by('-sold')[:5]
    )
    return render(request, 'store/dashboard_reports.html', {
        'sales_by_category': sales_by_category,
        'orders_by_status':  orders_by_status,
        'daily_revenue':     daily_revenue,
        'top_products':      top_products,
    })

# ── REVIEWS ───────────────────────────────────────────────────────────────────

@login_required
def add_review(request, slug):
    product = get_object_or_404(Product, slug=slug)

    # Check if user already reviewed this product
    existing = Review.objects.filter(product=product, user=request.user).first()
    if existing:
        messages.warning(request, 'You have already reviewed this product.')
        return redirect('product_detail', slug=slug)

    # Check if user actually purchased this product
    has_purchased = OrderItem.objects.filter(
        order__user=request.user,
        order__status__in=['pending', 'delivered', 'processing', 'shipped'],
        product=product
    ).exists()

    if not has_purchased:
        messages.error(request, 'You can only review products you have purchased.')
        return redirect('product_detail', slug=slug)

    if request.method == 'POST':
        rating = int(request.POST.get('rating', 5))
        title  = request.POST.get('title', '').strip()
        body   = request.POST.get('body', '').strip()

        if not title or not body:
            messages.error(request, 'Please fill in all review fields.')
            return redirect('product_detail', slug=slug)

        if rating < 1 or rating > 5:
            messages.error(request, 'Rating must be between 1 and 5.')
            return redirect('product_detail', slug=slug)

        Review.objects.create(
            product = product,
            user    = request.user,
            rating  = rating,
            title   = title,
            body    = body,
        )
        messages.success(request, 'Your review has been posted! Thank you.')
        return redirect('product_detail', slug=slug)

    return redirect('product_detail', slug=slug)


@login_required
def delete_review(request, review_id):
    review = get_object_or_404(Review, id=review_id, user=request.user)
    slug   = review.product.slug
    review.delete()
    messages.success(request, 'Your review has been deleted.')
    return redirect('product_detail', slug=slug)


# ── COUPONS ───────────────────────────────────────────────────────────────────

@login_required
def apply_coupon(request):
    if request.method == 'POST':
        code = request.POST.get('coupon_code', '').strip().upper()
        cart = get_object_or_404(Cart, user=request.user)

        try:
            coupon = Coupon.objects.get(code=code)
        except Coupon.DoesNotExist:
            messages.error(request, f'"{code}" is not a valid coupon code.')
            return redirect('cart')

        # Validate coupon
        valid, msg = coupon.is_valid()
        if not valid:
            messages.error(request, msg)
            return redirect('cart')

        # Check minimum order
        cart_total = cart.get_total()
        if cart_total < coupon.min_order:
            messages.error(request,
                f'This coupon requires a minimum order of Rs. {coupon.min_order}.')
            return redirect('cart')

        # Store coupon in session
        request.session['coupon_id']   = coupon.id
        request.session['coupon_code'] = coupon.code
        discount = coupon.get_discount_amount(cart_total)
        messages.success(request,
            f'Coupon "{code}" applied! You save Rs. {discount}.')

    return redirect('cart')


@login_required
def remove_coupon(request):
    request.session.pop('coupon_id',   None)
    request.session.pop('coupon_code', None)
    messages.info(request, 'Coupon removed.')
    return redirect('cart')

# ── PDF INVOICE ───────────────────────────────────────────────────────────────

@login_required
def download_invoice(request, order_id):
    # Only allow the order owner or admin
    if request.user.is_staff:
        order = get_object_or_404(Order, id=order_id)
    else:
        order = get_object_or_404(Order, id=order_id, user=request.user)

    buffer = io.BytesIO()
    doc    = SimpleDocTemplate(
        buffer,
        pagesize    = A4,
        rightMargin = 20*mm,
        leftMargin  = 20*mm,
        topMargin   = 20*mm,
        bottomMargin= 20*mm,
    )

    styles   = getSampleStyleSheet()
    elements = []

    # ── Styles ────────────────────────────────────────────────────────────────
    style_title = ParagraphStyle(
        'title',
        parent    = styles['Normal'],
        fontSize  = 28,
        textColor = colors.HexColor('#FFC107'),
        fontName  = 'Helvetica-Bold',
        alignment = TA_LEFT,
    )
    style_sub = ParagraphStyle(
        'sub',
        parent    = styles['Normal'],
        fontSize  = 9,
        textColor = colors.HexColor('#666666'),
        fontName  = 'Helvetica',
        alignment = TA_LEFT,
    )
    style_heading = ParagraphStyle(
        'heading',
        parent    = styles['Normal'],
        fontSize  = 11,
        textColor = colors.HexColor('#212529'),
        fontName  = 'Helvetica-Bold',
    )
    style_normal = ParagraphStyle(
        'normal',
        parent    = styles['Normal'],
        fontSize  = 10,
        textColor = colors.HexColor('#333333'),
        fontName  = 'Helvetica',
    )
    style_right = ParagraphStyle(
        'right',
        parent    = styles['Normal'],
        fontSize  = 10,
        fontName  = 'Helvetica',
        alignment = TA_RIGHT,
    )
    style_invoice = ParagraphStyle(
        'invoice',
        parent    = styles['Normal'],
        fontSize  = 22,
        textColor = colors.HexColor('#212529'),
        fontName  = 'Helvetica-Bold',
        alignment = TA_RIGHT,
    )

    # ── Header Row: Brand + INVOICE ───────────────────────────────────────────
    header_data = [[
        Paragraph('🏍 MotoZone', style_title),
        Paragraph('INVOICE', style_invoice),
    ]]
    header_table = Table(header_data, colWidths=[100*mm, 70*mm])
    header_table.setStyle(TableStyle([
        ('VALIGN',      (0,0), (-1,-1), 'MIDDLE'),
        ('BACKGROUND',  (0,0), (-1,-1), colors.HexColor('#212529')),
        ('ROWPADDING',  (0,0), (-1,-1), 10),
        ('TOPPADDING',  (0,0), (-1,-1), 12),
        ('BOTTOMPADDING',(0,0),(-1,-1), 12),
        ('LEFTPADDING', (0,0), (0,-1),  14),
        ('RIGHTPADDING',(-1,0),(-1,-1), 14),
        ('ROUNDEDCORNERS', [6]),
    ]))
    elements.append(header_table)
    elements.append(Spacer(1, 6*mm))

    # Sub header
    elements.append(Paragraph(
        'Nepal\'s #1 Online Motorbike Parts & Accessories Store',
        style_sub))
    elements.append(Paragraph(
        'Kathmandu, Nepal  |  support@motozone.com.np  |  +977-9800000000',
        style_sub))
    elements.append(Spacer(1, 6*mm))
    elements.append(HRFlowable(width='100%', thickness=1,
                               color=colors.HexColor('#FFC107')))
    elements.append(Spacer(1, 5*mm))

    # ── Order Info + Customer Info side by side ────────────────────────────────
    info_data = [[
        Paragraph('<b>Bill To:</b>', style_heading),
        Paragraph('<b>Order Details:</b>', style_heading),
    ],[
        Paragraph(order.user.get_full_name() or order.user.username, style_normal),
        Paragraph(f'Order ID:  <b>#{order.id}</b>', style_normal),
    ],[
        Paragraph(order.shipping_address.replace('\n', '<br/>'), style_normal),
        Paragraph(f'Date:  <b>{order.created_at.strftime("%d %B %Y")}</b>', style_normal),
    ],[
        Paragraph(f'Phone: {order.phone}', style_normal),
        Paragraph(f'Payment:  <b>{order.get_payment_method_display()}</b>', style_normal),
    ],[
        Paragraph(f'Email: {order.user.email}', style_normal),
        Paragraph(
            f'Status:  <b>{order.get_status_display()}</b>',
            ParagraphStyle('s', parent=styles['Normal'],
                           fontSize=10, fontName='Helvetica-Bold',
                           textColor=colors.HexColor('#198754'))),
    ]]

    info_table = Table(info_data, colWidths=[90*mm, 80*mm])
    info_table.setStyle(TableStyle([
        ('VALIGN',       (0,0), (-1,-1), 'TOP'),
        ('TOPPADDING',   (0,0), (-1,-1), 3),
        ('BOTTOMPADDING',(0,0), (-1,-1), 3),
        ('LEFTPADDING',  (0,0), (-1,-1), 0),
    ]))
    elements.append(info_table)
    elements.append(Spacer(1, 7*mm))

    # ── Items Table ───────────────────────────────────────────────────────────
    item_header = ['#', 'Product', 'Unit Price', 'Qty', 'Subtotal']
    item_rows   = [item_header]

    for i, item in enumerate(order.items.all(), 1):
        item_rows.append([
            str(i),
            item.product.name if item.product else 'Product Deleted',
            f'Rs. {item.unit_price}',
            str(item.quantity),
            f'Rs. {item.get_subtotal()}',
        ])

    items_table = Table(item_rows, colWidths=[10*mm, 80*mm, 30*mm, 15*mm, 32*mm])
    items_table.setStyle(TableStyle([
        # Header row
        ('BACKGROUND',   (0,0), (-1,0),  colors.HexColor('#212529')),
        ('TEXTCOLOR',    (0,0), (-1,0),  colors.white),
        ('FONTNAME',     (0,0), (-1,0),  'Helvetica-Bold'),
        ('FONTSIZE',     (0,0), (-1,0),  10),
        ('TOPPADDING',   (0,0), (-1,0),  8),
        ('BOTTOMPADDING',(0,0), (-1,0),  8),
        # Data rows
        ('FONTNAME',     (0,1), (-1,-1), 'Helvetica'),
        ('FONTSIZE',     (0,1), (-1,-1), 9),
        ('TOPPADDING',   (0,1), (-1,-1), 6),
        ('BOTTOMPADDING',(0,1), (-1,-1), 6),
        # Alternating row colors
        ('ROWBACKGROUNDS',(0,1),(-1,-1), [colors.white, colors.HexColor('#F8F9FA')]),
        # Grid
        ('GRID',         (0,0), (-1,-1), 0.5, colors.HexColor('#DEE2E6')),
        # Align amounts right
        ('ALIGN',        (2,0), (-1,-1), 'RIGHT'),
        ('ALIGN',        (0,0), (0,-1),  'CENTER'),
    ]))
    elements.append(items_table)
    elements.append(Spacer(1, 5*mm))

    # ── Totals ────────────────────────────────────────────────────────────────
    subtotal = sum(item.get_subtotal() for item in order.items.all())
    discount = subtotal - order.total_price

    totals_data = []
    totals_data.append(['', 'Subtotal:', f'Rs. {subtotal}'])
    if discount > 0:
        totals_data.append(['', 'Discount (Coupon):', f'− Rs. {discount}'])
    totals_data.append(['', 'Delivery:', 'Free'])
    totals_data.append(['', 'TOTAL AMOUNT:', f'Rs. {order.total_price}'])

    totals_table = Table(totals_data, colWidths=[107*mm, 40*mm, 30*mm])
    totals_table.setStyle(TableStyle([
        ('FONTNAME',     (0,0), (-1,-2), 'Helvetica'),
        ('FONTSIZE',     (0,0), (-1,-1), 10),
        ('ALIGN',        (1,0), (-1,-1), 'RIGHT'),
        ('TOPPADDING',   (0,0), (-1,-1), 4),
        ('BOTTOMPADDING',(0,0), (-1,-1), 4),
        # Total row
        ('FONTNAME',     (0,-1), (-1,-1), 'Helvetica-Bold'),
        ('FONTSIZE',     (0,-1), (-1,-1), 12),
        ('TEXTCOLOR',    (1,-1), (-1,-1), colors.HexColor('#FFC107')),
        ('BACKGROUND',   (0,-1), (-1,-1), colors.HexColor('#212529')),
        ('TOPPADDING',   (0,-1), (-1,-1), 8),
        ('BOTTOMPADDING',(0,-1), (-1,-1), 8),
        # Discount row in green
        *([('TEXTCOLOR', (1,1), (-1,1), colors.HexColor('#198754')),
           ('FONTNAME',  (1,1), (-1,1), 'Helvetica-Bold')]
          if discount > 0 else []),
    ]))
    elements.append(totals_table)
    elements.append(Spacer(1, 8*mm))

    # ── Footer ────────────────────────────────────────────────────────────────
    elements.append(HRFlowable(width='100%', thickness=1,
                               color=colors.HexColor('#FFC107')))
    elements.append(Spacer(1, 3*mm))
    elements.append(Paragraph(
        'Thank you for shopping with MotoZone! '
        'For support, contact support@motozone.com.np',
        ParagraphStyle('footer', parent=styles['Normal'],
                       fontSize=8, textColor=colors.HexColor('#888888'),
                       alignment=TA_CENTER)))
    elements.append(Paragraph(
        'This is a computer-generated invoice and does not require a signature.',
        ParagraphStyle('footer2', parent=styles['Normal'],
                       fontSize=7, textColor=colors.HexColor('#AAAAAA'),
                       alignment=TA_CENTER)))

    # ── Build PDF ─────────────────────────────────────────────────────────────
    doc.build(elements)
    buffer.seek(0)

    return FileResponse(
        buffer,
        as_attachment = True,
        filename      = f'MotoZone_Invoice_Order_{order.id}.pdf',
        content_type  = 'application/pdf',
    )

# ── KHALTI PAYMENT ────────────────────────────────────────────────────────────

@login_required
def khalti_initiate(request, order_id):
    order = get_object_or_404(Order, id=order_id, user=request.user)
    # Store order in session for verification
    request.session['khalti_order_id'] = order.id
    # Redirect to our simulated Khalti page
    return redirect('khalti_simulate', order_id=order.id)
def khalti_verify(request):
    order_id = request.session.get('khalti_order_id')
    if not order_id:
        messages.error(request, 'No payment session found.')
        return redirect('home')

    order = Order.objects.filter(id=order_id).first()
    if not order:
        messages.error(request, 'Order not found.')
        return redirect('home')

    order.payment_method = 'khalti'
    order.status         = 'processing'
    order.save()

    request.session.pop('khalti_order_id', None)
    # Send Khalti payment SMS
    sms_khalti_paid(order.phone, order.id, order.total_price)
    messages.success(request,
        f'✅ Khalti payment successful! Order #{order.id} confirmed.')
    return redirect('order_success', order_id=order.id)
@login_required
def khalti_simulate(request, order_id):
    order = get_object_or_404(Order, id=order_id, user=request.user)

    if request.method == 'POST':
        mobile = request.POST.get('mobile', '')
        mpin   = request.POST.get('mpin', '')
        otp    = request.POST.get('otp', '')

        # Simulate validation
        if mobile == '' or mpin == '' or otp == '':
            messages.error(request, 'Please fill all fields.')
            return redirect('khalti_simulate', order_id=order.id)

        if len(mobile) != 10 or not mobile.startswith('98'):
            messages.error(request, 'Enter a valid Nepali mobile number.')
            return redirect('khalti_simulate', order_id=order.id)

        # Payment successful — verify
        return redirect('khalti_verify')

    return render(request, 'store/khalti_simulate.html', {'order': order})

# ── BRAND DETAIL PAGE ─────────────────────────────────────────────────────────

def brand_detail(request, brand_name):
    """Shows all parts/images for a specific motorbike brand"""

    brand_map = {
        'ktm':          {'label': 'KTM',          'folder': 'KTM',          'logo': 'KTM.jpeg',          'color': '#E8342A', 'desc': 'KTM Duke, Adventure & RC Series Parts'},
        'bajaj':        {'label': 'Bajaj',         'folder': 'BAJAJ',        'logo': 'BAJAJ.jpeg',        'color': '#004B8D', 'desc': 'Pulsar, Dominar & NS Series Parts'},
        'hero':         {'label': 'Hero',          'folder': 'HERO',         'logo': 'HERO.png',          'color': '#007C3A', 'desc': 'Xpulse, Splendor & Xtreme Series Parts'},
        'honda':        {'label': 'Honda',         'folder': 'HONDA',        'logo': 'HONDA.png',         'color': '#CC0001', 'desc': 'NX, CRF & CB Series Parts'},
        'suzuki':       {'label': 'Suzuki',        'folder': 'SUZUKI',       'logo': 'SUZUKI.jpeg',       'color': '#005BAC', 'desc': 'V-Strom, Gixxer & Burgman Series Parts'},
        'tvs':          {'label': 'TVS',           'folder': 'TVS',          'logo': 'TVS.png',           'color': '#E8342A', 'desc': 'Apache, Raider & Ronin Series Parts'},
        'yamaha':       {'label': 'Yamaha',        'folder': 'YAMAHA',       'logo': 'YAMAHA.png',        'color': '#003087', 'desc': 'MT, FZ & R Series Parts'},
        'royalenfield': {'label': 'Royal Enfield', 'folder': 'RoyalEnfield', 'logo': 'RoyalEnfield.png',  'color': '#8B4513', 'desc': 'Classic, Himalayan & Meteor Series Parts'},
    }

    brand = brand_map.get(brand_name.lower())
    if not brand:
        return redirect('home')

    # Get all image files from the brand folder
    folder_path = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        'media', 'moto', brand['folder']
    )

    images = []
    valid_ext = {'.jpg', '.jpeg', '.png', '.webp', '.avif', '.gif'}

    if os.path.exists(folder_path):
        for fname in sorted(os.listdir(folder_path)):
            ext = os.path.splitext(fname)[1].lower()
            if ext in valid_ext:
                # Clean display name from filename
                name = os.path.splitext(fname)[0]
                name = name.replace('-', ' ').replace('_', ' ')
                # Remove common prefixes
                for prefix in ['Moto Torque ', 'MOTO TORQUE ', 'Vagary ']:
                    if name.startswith(prefix):
                        name = name[len(prefix):]
                name = name.strip()
                images.append({
                    'filename': fname,
                    'url':      f"/media/moto/{brand['folder']}/{quote(fname)}",
                    'name':     name,
                })

    # Also get matching products from DB
    db_products = Product.objects.filter(
        is_available=True,
        name__icontains=brand['label'].split()[0]
    )[:6]

    return render(request, 'store/brand_detail.html', {
        'brand':       brand,
        'brand_name':  brand_name,
        'images':      images,
        'db_products': db_products,
        'all_brands':  list(brand_map.values()),
    })