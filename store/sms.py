import requests
from django.conf import settings


def send_sms(phone, message):
    """
    Send SMS via Sparrow SMS API.
    Falls back to console print if SPARROW_SMS_ENABLED is False.
    """
    # Clean phone number — remove spaces, dashes, +977 prefix
    phone = str(phone).strip().replace(' ', '').replace('-', '')
    if phone.startswith('+977'):
        phone = phone[4:]
    if phone.startswith('977'):
        phone = phone[3:]

    # Validate phone
    if len(phone) != 10 or not phone.startswith('9'):
        print(f'[SMS] Invalid phone number: {phone}')
        return False

    # If SMS is disabled (test mode), just print to console
    if not settings.SPARROW_SMS_ENABLED:
        print(f'\n{"="*50}')
        print(f'[SPARROW SMS — TEST MODE]')
        print(f'To:      {phone}')
        print(f'Message: {message}')
        print(f'{"="*50}\n')
        return True

    # Real API call
    payload = {
        'token':  settings.SPARROW_SMS_TOKEN,
        'from':   settings.SPARROW_SMS_FROM,
        'to':     phone,
        'text':   message,
    }

    try:
        response = requests.post(
            settings.SPARROW_SMS_URL,
            data    = payload,
            timeout = 10,
        )
        if response.status_code == 200:
            print(f'[SMS] Sent successfully to {phone}')
            return True
        else:
            print(f'[SMS] Failed: {response.text}')
            return False
    except Exception as e:
        print(f'[SMS] Error: {str(e)}')
        return False


# ── Pre-built SMS message templates ───────────────────────────────────────────

def sms_order_placed(phone, order_id, total):
    message = (
        f'Dear Customer, your MotoZone Order #{order_id} '
        f'worth Rs.{total} has been placed successfully! '
        f'Thank you for shopping with us.'
    )
    return send_sms(phone, message)


def sms_order_confirmed(phone, order_id):
    message = (
        f'MotoZone: Your Order #{order_id} has been '
        f'CONFIRMED and is being processed. '
        f'We will notify you when it ships!'
    )
    return send_sms(phone, message)


def sms_order_shipped(phone, order_id):
    message = (
        f'MotoZone: Great news! Your Order #{order_id} '
        f'has been SHIPPED and is on its way to you. '
        f'Expected delivery: 2-3 business days.'
    )
    return send_sms(phone, message)


def sms_order_delivered(phone, order_id):
    message = (
        f'MotoZone: Your Order #{order_id} has been '
        f'DELIVERED successfully! '
        f'Thank you for choosing MotoZone Nepal.'
    )
    return send_sms(phone, message)


def sms_order_cancelled(phone, order_id):
    message = (
        f'MotoZone: Your Order #{order_id} has been '
        f'CANCELLED. For queries call +977-9800000000.'
    )
    return send_sms(phone, message)


def sms_welcome(phone, username):
    message = (
        f'Welcome to MotoZone, {username}! '
        f'Your account has been created successfully. '
        f'Shop Nepal\'s best motorbike parts at motozone.com.np'
    )
    return send_sms(phone, message)


def sms_khalti_paid(phone, order_id, amount):
    message = (
        f'MotoZone: Khalti payment of Rs.{amount} '
        f'for Order #{order_id} received successfully! '
        f'Your order is now being processed.'
    )
    return send_sms(phone, message)
