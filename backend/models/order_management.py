from extensions import db
from models.product_management import Products
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from utils.timezone_utils import ist_isoformat, ist_now, ensure_ist_aware

IST = timezone(timedelta(hours=5, minutes=30))

def _ist_now_naive():
    """Return current IST datetime (with both date and time) as naive datetime for database defaults."""
    dt = ist_now()
    # Ensure we have both date and time components
    return datetime(dt.year, dt.month, dt.day, dt.hour, dt.minute, dt.second, dt.microsecond)

class OrdersHistory(db.Model):
    __tablename__ = "orders_history"
    
    order_hist_id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey('orders.order_id'), nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey('products.product_id'),nullable=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    status = db.Column(db.String(20), nullable=False)
    changed_at = db.Column(db.DateTime, default=_ist_now_naive, nullable=False)
    last_update = db.Column(db.DateTime, default=_ist_now_naive, onupdate=_ist_now_naive, nullable=False)
    
    # Relationships
    order = db.relationship('Orders', backref='history_records', lazy=True)
    
    def track_status_change(self):
        """Track a status change for an order"""
        db.session.add(self)
        db.session.commit()
        return self
    
    def hist_by_order(self, order_id):
        """Get history records for a specific order"""
        return OrdersHistory.query.filter_by(order_id=order_id).order_by(OrdersHistory.changed_at.desc()).all()


class Orders(db.Model):
    __tablename__ = "orders"
    
    order_id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    order_date = db.Column(db.DateTime, default=_ist_now_naive, nullable=False)
    delivery_date = db.Column(db.DateTime, nullable=True)
    status = db.Column(db.String(20), default='pending', nullable=False)
    amount = db.Column(db.Numeric(10, 2), nullable=False)
    shipping_fee = db.Column(db.Numeric(10, 2), default=Decimal("0.00"), nullable=False)
    tax_amount = db.Column(db.Numeric(10, 2), default=Decimal("0.00"), nullable=False)
    shipping_address = db.Column(db.String(300), nullable=False)
    last_update = db.Column(db.DateTime, default=_ist_now_naive, onupdate=_ist_now_naive, nullable=False)
    
    # Relationships
    order_products = db.relationship('OrdersProducts', backref='order', lazy=True, cascade='all, delete-orphan')
    payments = db.relationship('Payments', backref='order', lazy=True)
    
    def place_order(self):
        """Place a new order"""
        # Set delivery date to 3 minutes after order date first
        self.ensure_delivery_date()
        # Set initial status based on delivery time
        self.update_status_based_on_delivery_date()
        db.session.add(self)
        db.session.commit()
        return self
    
    def cancel_order(self):
        """Cancel the order"""
        self.status = 'cancelled'
        self.last_update = ist_now()
        db.session.commit()
        return self
    
    def update_status(self, new_status):
        """Update the order status"""
        self.status = new_status
        self.last_update = ist_now()
        # Track status change in history
        history_record = OrdersHistory(
            order_id=self.order_id,
            user_id=self.user_id,
            status=new_status,
            changed_at=ist_now()
        )
        db.session.add(history_record)
        db.session.commit()
        return self
    
    def order_details(self):
        """Get order details with products"""
        self.ensure_delivery_date()
        subtotal = sum(Decimal(str(op.total_amount)) for op in self.order_products)
        shipping_fee = Decimal("99.00") if subtotal > Decimal("0.00") else Decimal("0.00")
        tax_amount = (subtotal * Decimal("0.12")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        computed_total = subtotal + shipping_fee + tax_amount
        amount_value = Decimal(str(self.amount)) if self.amount is not None else computed_total
        payment_reference = self.payments[0].payment_id if self.payments else None

        # Use stored values if available, otherwise use calculated values
        stored_shipping_fee = float(self.shipping_fee) if self.shipping_fee else float(shipping_fee)
        stored_tax_amount = float(self.tax_amount) if self.tax_amount else float(tax_amount)
        
        return {
            'order_id': self.order_id,
            'user_id': self.user_id,
            'order_date': ist_isoformat(self.order_date),
            'delivery_date': ist_isoformat(self.delivery_date),
            'status': self.status,
            'amount': float(amount_value),
            'subtotal': float(subtotal),
            'shipping_fee': stored_shipping_fee,
            'tax_amount': stored_tax_amount,
            'shipping_address': self.shipping_address,
             'payment_id': payment_reference,
            'products': [op.product_details() for op in self.order_products]
        }
    
    def _update_return_statuses(self):
        """Check and update return statuses if 3 minutes have passed since return request"""
        now = ist_now()
        for line in self.order_products:
            # Check if return should be processed (3 minutes after return request)
            if line.line_status == 'return_pending' and line.returned_at:
                returned_at_aware = ensure_ist_aware(line.returned_at)
                if returned_at_aware and returned_at_aware <= now:
                    # Process the return - update line status to returned
                    line.line_status = 'returned'
                    db.session.add(line)
                    # Restore stock back to product
                    product = Products.query.get(line.product_id)
                    if product:
                        new_qty = product.qty + line.qty
                        product.update_stock(new_qty, commit=False)
                    # Set refund to be processed 3 minutes from now (3 min after return is processed)
                    import sys
                    current_module = sys.modules[__name__]
                    Refunds = getattr(current_module, 'Refunds', None)
                    if Refunds:
                        refund = Refunds.query.filter_by(order_product_id=line.order_product_id).order_by(Refunds.requested_at.desc()).first()
                        if refund and refund.status and refund.status.lower() == 'pending':
                            refund.refunded_at = ist_now() + timedelta(minutes=3)
                            db.session.add(refund)
    
    def _update_refund_statuses(self):
        """Check and update refund statuses if 3 minutes have passed since:
        - Cancellation (for cancelled items: refund processes 3 min after cancellation)
        - Return was processed (for returned items: refund processes 3 min after return is processed)"""
        # Refunds is defined later in this file - reference it via the module
        import sys
        current_module = sys.modules[__name__]
        Refunds = getattr(current_module, 'Refunds', None)
        if not Refunds:
            return
        
        now = ist_now()
        for line in self.order_products:
            refund = Refunds.query.filter_by(order_product_id=line.order_product_id).order_by(Refunds.requested_at.desc()).first()
            if refund and refund.status and refund.status.lower() == 'pending' and refund.refunded_at:
                refunded_at_aware = ensure_ist_aware(refund.refunded_at)
                if refunded_at_aware and refunded_at_aware <= now:
                    refund.status = 'processed'
                    db.session.add(refund)
                    # Line status should already be 'returned' or 'cancelled' at this point
                    # No need to update line status here
    
    def _has_processed_refunds(self):
        """Check if any refunds have been processed"""
        # Refunds is defined later in this file - reference it via the module
        import sys
        current_module = sys.modules[__name__]
        Refunds = getattr(current_module, 'Refunds', None)
        if not Refunds:
            return False
        
        for line in self.order_products:
            refund = Refunds.query.filter_by(order_product_id=line.order_product_id).order_by(Refunds.requested_at.desc()).first()
            if refund and refund.status and refund.status.lower() == 'processed':
                return True
        return False
    
    def update_status_based_on_delivery_date(self):
        """Update order status based on delivery date and current time (3 minutes after order)"""
        delivery_date = self.ensure_delivery_date()
        if not delivery_date:
            return self
        
        # Check and update return statuses first (returns process 3 min after request)
        self._update_return_statuses()
        # Then check and update refund statuses
        # For cancelled items: refunds process 3 min after cancellation
        # For returned items: refunds process 3 min after return is processed
        self._update_refund_statuses()
        
        # Don't update status if already cancelled
        current_status_lower = (self.status or '').lower()
        if current_status_lower == 'cancelled':
            return self
        
        # Check if order is delivered (delivery time has passed)
        now = ist_now()
        # Ensure delivery_date is timezone-aware (IST) to match now
        delivery_date_aware = ensure_ist_aware(delivery_date)
        total_seconds_until_delivery = (delivery_date_aware - now).total_seconds()
        minutes_until_delivery = total_seconds_until_delivery / 60
        is_delivered = minutes_until_delivery <= 0
        
        # If refunds are processed, update order status accordingly
        if self._has_processed_refunds():
            # Check if all items are returned/cancelled
            all_returned = all(
                line.line_status in ('returned', 'cancelled') 
                for line in self.order_products
            )
            if all_returned and current_status_lower not in ('returned', 'refunded'):
                self.update_status('returned')
            elif not is_delivered and current_status_lower not in ('return requested', 'returned', 'refunded'):
                # Partial refund for non-delivered orders - update to return requested
                self.update_status('return requested')
            # For delivered orders with partial refunds, keep "return requested" but don't override "delivered"
            # This allows other items to still be returned
            return self
        
        # Update status based on delivery time (only if not returned/refunded)
        # For delivered orders, preserve "return requested" status if items are being returned
        if is_delivered:
            # If delivered, check if we should keep "return requested" or set to "delivered"
            has_return_pending = any(
                line.line_status in ('return_pending', 'returned') 
                for line in self.order_products
            )
            if has_return_pending and current_status_lower == 'return requested':
                # Keep "return requested" status to allow other items to be returned
                return self
            elif current_status_lower != 'delivered':
                # Set to delivered if not already
                self.update_status('delivered')
                # Update line_status for all items that are not cancelled, returned, or return_pending
                for line in self.order_products:
                    if line.line_status not in ('cancelled', 'returned', 'return_pending'):
                        line.line_status = 'delivered'
                        db.session.add(line)
        else:
            # Not delivered yet - update based on time
            if minutes_until_delivery <= 1:
                new_status = 'out for delivery'
            elif minutes_until_delivery <= 2:
                new_status = 'shipped'
            elif minutes_until_delivery <= 3:
                new_status = 'processing'
            else:
                new_status = 'pending'
            
            # Only update if status has changed
            if current_status_lower != new_status.lower():
                self.update_status(new_status)
        
        return self
    
    def total_amount(self):
        """Calculate total amount from order products"""
        subtotal = sum(Decimal(str(op.total_amount)) for op in self.order_products)
        shipping_fee = Decimal("99.00") if subtotal > Decimal("0.00") else Decimal("0.00")
        tax_amount = (subtotal * Decimal("0.12")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        self.amount = subtotal + shipping_fee + tax_amount
        # Store shipping_fee and tax_amount in the database
        self.shipping_fee = shipping_fee
        self.tax_amount = tax_amount
        db.session.commit()
        return self.amount

    def ensure_delivery_date(self):
        """Ensure the delivery date is always 3 minutes after the order date."""
        if self.order_date:
            # Always recalculate to ensure it's exactly 3 minutes after order date
            expected_delivery = self.order_date + timedelta(minutes=3)
            if not self.delivery_date or self.delivery_date != expected_delivery:
                self.delivery_date = expected_delivery
                db.session.flush()
        return self.delivery_date


class OrdersProducts(db.Model):
    __tablename__ = "orders_products"
    
    order_product_id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey('orders.order_id'), nullable=False)
    product_id = db.Column(db.Integer, nullable=False)  # Foreign key to Products table (if exists)
    qty = db.Column(db.Integer, nullable=False)
    unit_price = db.Column(db.Numeric(10, 2), nullable=False)
    discount = db.Column(db.Numeric(5, 2), default=0.00, nullable=False)
    total_amount = db.Column(db.Numeric(10, 2), nullable=False)
    line_status = db.Column(db.String(20), default='pending', nullable=False)
    cancelled_at = db.Column(db.DateTime, nullable=True)
    returned_at = db.Column(db.DateTime, nullable=True)
    
    def remove_prod(self):
        """Remove product from order"""
        db.session.delete(self)
        db.session.commit()
        return True
    
    def update_qty(self, new_qty):
        """Update quantity of the product"""
        self.qty = new_qty
        self.calculate_total()
        db.session.commit()
        return self
    
    def add_prod_to_order(self, order_id, product_id, qty, unit_price, discount=0.00):
        """Add a product to an order"""
        self.order_id = order_id
        self.product_id = product_id
        self.qty = qty
        self.unit_price = Decimal(str(unit_price))
        self.discount = Decimal(str(discount))
        self.line_status = 'pending'
        self.calculate_total()
        db.session.add(self)
        db.session.commit()
        return self
    
    def calculate_total(self):
        """Calculate total amount for this product line item"""
        subtotal = float(self.unit_price) * self.qty
        discount_amount = subtotal * (float(self.discount) / 100)
        self.total_amount = Decimal(str(subtotal - discount_amount))
        return self.total_amount
    
    def product_details(self):
        """Get product details"""
        product = Products.query.get(self.product_id)
        refund = Refunds.query.filter_by(order_product_id=self.order_product_id).order_by(Refunds.requested_at.desc()).first()
        
        # Check if return should be processed (3 minutes after return request)
        if self.line_status == 'return_pending' and self.returned_at:
            returned_at_aware = ensure_ist_aware(self.returned_at)
            if returned_at_aware and returned_at_aware <= ist_now():
                # Process the return
                self.line_status = 'returned'
                db.session.add(self)
                # Restore stock
                if product:
                    new_qty = product.qty + self.qty
                    product.update_stock(new_qty, commit=False)
                # Set refund to be processed 3 minutes from now
                if refund and refund.status and refund.status.lower() == 'pending':
                    refund.refunded_at = ist_now() + timedelta(minutes=3)
                    db.session.add(refund)
        
        # Check and update refund status if refunded_at time has passed
        # For cancelled items: refund processes 3 minutes after cancellation
        # For returned items: refund processes 3 minutes after return is processed
        if refund and refund.status and refund.status.lower() == 'pending' and refund.refunded_at:
            refunded_at_aware = ensure_ist_aware(refund.refunded_at)
            if refunded_at_aware and refunded_at_aware <= ist_now():
                refund.status = 'processed'
                db.session.add(refund)
        
        return {
            'order_product_id': self.order_product_id,
            'product_id': self.product_id,
            'qty': self.qty,
            'unit_price': float(self.unit_price),
            'discount': float(self.discount),
            'total_amount': float(self.total_amount),
            'product_name': product.product_name if product else None,
            'product_image': product.images if product else None,
            'line_status': self.line_status,
            'cancelled_at': ist_isoformat(self.cancelled_at),
            'returned_at': ist_isoformat(self.returned_at),
            'refund_status': refund.status if refund else None,
            'refund_amount': float(refund.refund_amt) if refund else None,
            'refund_requested_at': ist_isoformat(refund.requested_at) if refund else None,
            'refund_date': ist_isoformat(refund.refunded_at) if refund else None,
        }


class Payments(db.Model):
    __tablename__ = "payments"
    
    payment_id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey('orders.order_id'), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    payment_mode = db.Column(db.String(20), nullable=False)
    payment_status = db.Column(db.String(20), default='pending', nullable=False)
    amount = db.Column(db.Numeric(10, 2), nullable=False)
    payment_date = db.Column(db.DateTime, default=_ist_now_naive, nullable=False)
    
    # Relationships
    refunds = db.relationship('Refunds', backref='payment', lazy=True)


class Refunds(db.Model):
    __tablename__ = "refunds"
    
    refund_id = db.Column(db.Integer, primary_key=True)
    payment_id = db.Column(db.Integer, db.ForeignKey('payments.payment_id'), nullable=False)
    order_product_id = db.Column(db.Integer, db.ForeignKey('orders_products.order_product_id'), nullable=True)
    refund_amt = db.Column(db.Numeric(10, 2), nullable=False)
    reason = db.Column(db.String(300), nullable=False)
    status = db.Column(db.String(20), default='pending', nullable=False)
    requested_at = db.Column(db.DateTime, default=_ist_now_naive, nullable=False)
    refunded_at = db.Column(db.DateTime, nullable=True)
    
    def request_refund(self):
        """Request a refund"""
        self.status = 'pending'
        db.session.add(self)
        db.session.commit()
        return self
    
    def approve_refund(self):
        """Approve and process the refund"""
        self.status = 'approved'
        self.refunded_at = ist_now()
        db.session.commit()
        return self
    
    def reject_refund(self):
        """Reject the refund request"""
        self.status = 'rejected'
        db.session.commit()
        return self

