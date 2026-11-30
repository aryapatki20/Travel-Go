
from decimal import Decimal, InvalidOperation
from datetime import datetime

from flask import (
    Blueprint,
    render_template,
    request,
    redirect,
    url_for,
    session,
    flash,
)

from services.aws_service import aws_service
from utils.data import TRAVEL_CATALOG, BUSES, TRAINS, FLIGHTS, HOTELS


booking_bp = Blueprint('booking', __name__)


# -----------------------------------------------------------------------------
# Home
# -----------------------------------------------------------------------------

@booking_bp.route('/', endpoint='home')
@booking_bp.route('/', endpoint='index')
def home():
    """Render the landing page."""
    return render_template('index.html')


# -----------------------------------------------------------------------------
# Search
# -----------------------------------------------------------------------------

def filter_transport_data(mode_data, mode_name):
    """Filter transport or hotel listings by origin, destination and category."""

    origin = (
        request.form.get('origin')
        or request.args.get('origin', '')
    ).strip().lower()

    destination = (
        request.form.get('destination')
        or request.args.get('destination', '')
    ).strip().lower()

    category = (
        request.form.get('category')
        or request.args.get('category', 'all')
    ).lower()

    date = (
        request.form.get('date')
        or request.args.get(
            'date',
            datetime.today().strftime('%Y-%m-%d')
        )
    )

    results = list(mode_data)

    if origin:
        results = [
            item for item in results
            if origin in item['origin'].lower()
        ]

    if destination and mode_name != 'hotel':
        results = [
            item for item in results
            if destination in item['destination'].lower()
        ]

    if category in ('luxury', 'budget'):
        results = [
            item for item in results
            if item.get('category') == category
        ]

    return render_template(
        'booking/search.html',
        results=results,
        mode=mode_name,
        origin=(
            request.form.get('origin')
            or request.args.get('origin', 'Hyderabad')
        ),
        destination=(
            request.form.get('destination')
            or request.args.get('destination', 'Bangalore')
        ),
        category=category,
        date=date,
    )


@booking_bp.route('/bus', methods=['GET', 'POST'])
def bus_search():
    return filter_transport_data(BUSES, 'bus')


@booking_bp.route('/train', methods=['GET', 'POST'])
def train_search():
    return filter_transport_data(TRAINS, 'train')


@booking_bp.route('/flight', methods=['GET', 'POST'])
def flight_search():
    return filter_transport_data(FLIGHTS, 'flight')


@booking_bp.route('/hotel', methods=['GET', 'POST'])
def hotel_search():
    return filter_transport_data(HOTELS, 'hotel')


@booking_bp.route('/search', methods=['GET', 'POST'])
def search():
    mode = (
        request.form.get('mode')
        or request.args.get('mode', 'bus')
    ).lower()

    if mode == 'bus':
        return filter_transport_data(BUSES, 'bus')

    if mode == 'train':
        return filter_transport_data(TRAINS, 'train')

    if mode == 'flight':
        return filter_transport_data(FLIGHTS, 'flight')

    if mode == 'hotel':
        return filter_transport_data(HOTELS, 'hotel')

    return filter_transport_data(TRAVEL_CATALOG, 'bus')


# -----------------------------------------------------------------------------
# Seat Selection
# -----------------------------------------------------------------------------

@booking_bp.route('/select-seats/<listing_id>')
@booking_bp.route('/bus-seats/<listing_id>')
def select_seats(listing_id):
    if 'user_email' not in session:
        flash(
            'Please login to select seats and book your travel.',
            'warning'
        )
        return redirect(
            url_for('auth.login', next=request.url)
        )

    listing = next(
        (
            item for item in TRAVEL_CATALOG
            if item['id'] == listing_id
        ),
        None
    )

    if not listing:
        flash('Listing not found.', 'danger')
        return redirect(url_for('booking.search'))

    date = request.args.get(
        'date',
        datetime.today().strftime('%Y-%m-%d')
    )

    return render_template(
        'booking/bus_seats.html',
        listing=listing,
        date=date,
    )


# -----------------------------------------------------------------------------
# Booking
# -----------------------------------------------------------------------------

@booking_bp.route('/book', methods=['POST'])
def book():
    if 'user_email' not in session:
        flash(
            'Session expired or not logged in. Please login to complete booking.',
            'warning'
        )
        return redirect(url_for('auth.login'))

    user_email = session['user_email']

    listing_id = request.form.get('listing_id')

    listing = next(
        (
            item for item in TRAVEL_CATALOG
            if item['id'] == listing_id
        ),
        None
    )

    # A valid catalog listing is required for a booking.
    if not listing:
        flash(
            'Listing not found. Please select your travel again.',
            'danger'
        )
        return redirect(url_for('booking.search'))

    travel_mode = (
        request.form.get('travel_mode')
        or listing.get('travel_mode', 'bus')
    )

    origin = (
        request.form.get('origin')
        or listing.get('origin', 'Hyderabad')
    )

    destination = (
        request.form.get('destination')
        or listing.get('destination', 'Bangalore')
    )

    travel_date = (
        request.form.get('travel_date')
        or datetime.today().strftime('%Y-%m-%d')
    )

    seat_numbers = request.form.get('seat_numbers', '')
    room_preference = request.form.get('room_preference', '')

    provider_name = (
        request.form.get('provider_name')
        or listing.get('provider_name', 'TravelGo Express')
    )

    # Validate the trusted catalog price.
    # Never rely on the amount submitted by the browser for pricing.
    try:
        catalog_amount = Decimal(str(listing['total_amount']))

        if (
            not catalog_amount.is_finite()
            or catalog_amount <= 0
        ):
            raise ValueError('Invalid catalog price')

        # Preserve the original whole-number amount handling.
        total_amount = int(catalog_amount)

    except (InvalidOperation, ValueError, TypeError, KeyError):
        flash(
            'The price for this listing is invalid. Please try again.',
            'danger'
        )
        return redirect(url_for('booking.search'))

    # Prepare pending booking details.
    pending_booking = {
        'listing_id': listing_id,
        'travel_mode': travel_mode,
        'provider_name': provider_name,
        'origin': origin,
        'destination': destination,
        'travel_date': travel_date,
        'seat_numbers': seat_numbers,
        'room_preference': room_preference,
        'total_amount': total_amount,
        'departure_time': listing.get(
            'departure_time', '10:00 AM'
        ),
        'arrival_time': listing.get(
            'arrival_time', '06:00 PM'
        ),
    }

    # Store pending booking in the session.
    session['pending_booking'] = pending_booking

    payment_method = request.form.get('payment_method')

    direct_booking = (
        bool(payment_method)
        or request.form.get('skip_payment') == 'true'
        or request.headers.get('X-Direct-Book') == 'true'
    )

    if direct_booking:
        pending_booking['payment_method'] = (
            payment_method or 'Credit Card / UPI'
        )

        res = aws_service.create_booking(
            user_email=user_email,
            booking_data=pending_booking,
        )

        if res.get('success'):
            booking = res['booking']
            session.pop('pending_booking', None)

            flash(
                f"Booking {booking['booking_id']} confirmed! "
                "Real-time alert dispatched via AWS SNS.",
                'success'
            )

            return redirect(
                url_for(
                    'booking.confirmation',
                    booking_id=booking['booking_id']
                )
            )

        flash(
            f"Booking failed: {res.get('error', 'Unknown error')}",
            'danger'
        )
        return redirect(url_for('booking.payment'))

    # Otherwise, proceed to the payment page.
    return redirect(url_for('booking.payment'))


# -----------------------------------------------------------------------------
# Payment
# -----------------------------------------------------------------------------

@booking_bp.route('/payment', methods=['GET', 'POST'])
def payment():
    if 'user_email' not in session:
        flash(
            'Please login to complete your payment.',
            'warning'
        )
        return redirect(url_for('auth.login'))

    pending_booking = session.get('pending_booking')

    if not pending_booking:
        flash(
            'No pending booking found. Please select your travel first.',
            'info'
        )
        return redirect(url_for('booking.home'))

    if request.method == 'GET':
        return render_template(
            'booking/payment.html',
            booking=pending_booking
        )

    # POST: Process the submitted payment method.
    user_email = session['user_email']

    payment_method = (
        request.form.get('payment_method')
        or 'Credit Card / UPI'
    )

    pending_booking['payment_method'] = payment_method

    # Save booking to DynamoDB and dispatch SNS notification.
    res = aws_service.create_booking(
        user_email=user_email,
        booking_data=pending_booking,
    )

    if res.get('success'):
        booking = res['booking']
        session.pop('pending_booking', None)

        flash(
            f"Booking {booking['booking_id']} created successfully. "
            "Please verify payment status separately if using a payment gateway.",
            'success'
        )

        return redirect(url_for('dashboard.index'))

    flash(
        f"Booking failed: {res.get('error', 'Unknown error')}",
        'danger'
    )

    return redirect(url_for('booking.payment'))


# -----------------------------------------------------------------------------
# Direct Payment Processing Helper
# -----------------------------------------------------------------------------

@booking_bp.route('/payment-process')
def payment_process():
    """Process a pending booking directly."""

    if (
        'user_email' not in session
        or 'pending_booking' not in session
    ):
        return redirect(url_for('booking.home'))

    user_email = session['user_email']
    pending_booking = session['pending_booking']

    res = aws_service.create_booking(
        user_email=user_email,
        booking_data=pending_booking,
    )

    if res.get('success'):
        booking = res['booking']
        session.pop('pending_booking', None)

        flash(
            f"Booking {booking['booking_id']} confirmed. "
            "Check payment status separately if a payment gateway is used.",
            'success'
        )

        return redirect(
            url_for(
                'booking.confirmation',
                booking_id=booking['booking_id']
            )
        )

    flash(
        f"Booking failed: {res.get('error', 'Unknown error')}",
        'danger'
    )

    return redirect(url_for('booking.home'))


# -----------------------------------------------------------------------------
# Booking Confirmation
# -----------------------------------------------------------------------------

@booking_bp.route('/booking-confirmation/<booking_id>')
def confirmation(booking_id):
    if 'user_email' not in session:
        return redirect(url_for('auth.login'))

    user_email = session['user_email']

    bookings_res = aws_service.get_user_bookings(user_email)

    booking = next(
        (
            item
            for item in bookings_res.get('bookings', [])
            if item['booking_id'] == booking_id
        ),
        None
    )

    if not booking:
        flash(
            'Booking record could not be found. Please check your bookings.',
            'warning'
        )
        return redirect(url_for('dashboard.index'))

    return render_template(
        'booking/confirmation.html',
        booking=booking
    )
