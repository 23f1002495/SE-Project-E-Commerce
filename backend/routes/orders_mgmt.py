from flask import request
from flask_restx import Namespace, Resource, fields
from flask_jwt_extended import jwt_required, get_jwt_identity
from models.order_management import Orders, OrdersProducts, Payments, Refunds
from models.product_management import Products
from models.user import User
from extensions import db
from utils.rolecheck import require_role
from utils.timezone_utils import ist_now, ensure_ist_aware
from decimal import Decimal, ROUND_HALF_UP
from datetime import datetime, timedelta

order_namespace=Namespace("orders",description="Order Management API's")

order_model=order_namespace.model("Orders",{
    "order_id":fields.Integer(),
    "order_date":fields.DateTime(),
    "status":fields.String(),
    "amount":fields.Float(),
    "shipping_address":fields.String()
})

create_order_model = order_namespace.model("CreateOrder", {
    "items": fields.List(fields.Nested(order_namespace.model("OrderItem", {
        "product_id": fields.Integer(required=True),
        "qty": fields.Integer(required=True)
    }))),
    "shipping_address": fields.String(required=True),
    "payment_mode": fields.String(required=False, description="UPI, NetBanking, etc.")
})


def _order_not_found():
    return {"message": "Order not found"}, 404


def _create_refund(order, amount, reason, line=None):
    payment = order.payments[0] if order.payments else None
    refund = Refunds(
        payment_id=payment.payment_id if payment else None,
        order_product_id=line.order_product_id if line else None,
        refund_amt=Decimal(str(amount)),
        reason=reason,
        status="pending",
        requested_at=ist_now(),
        refunded_at=ist_now() + timedelta(minutes=3),
    )
    db.session.add(refund)
    return refund


def _cancel_line(order, line, reason):
    """Cancel a line item - only allowed for non-delivered orders"""
    # Cannot cancel if already cancelled, returned, or return_pending
    if line.line_status in {"cancelled", "returned", "return_pending"}:
        return False
    # Set line status to cancelled
    line.line_status = "cancelled"
    line.cancelled_at = ist_now()
    # Create refund for cancelled item - refund will be processed 3 minutes after cancellation
    payment = order.payments[0] if order.payments else None
    refund = Refunds(
        payment_id=payment.payment_id if payment else None,
        order_product_id=line.order_product_id,
        refund_amt=Decimal(str(line.total_amount)),
        reason=reason,
        status="pending",
        requested_at=ist_now(),
        refunded_at=ist_now() + timedelta(minutes=3),  # Refund processes 3 min after cancellation
    )
    db.session.add(refund)
    # Restore stock back to product
    product = Products.query.get(line.product_id)
    if product:
        new_qty = product.qty + line.qty
        product.update_stock(new_qty, commit=False)
    return True


def _return_line(order, line, reason):
    """Return a line item - only allowed for delivered orders within 7-day window"""
    # Cannot return if already cancelled, returned, or return_pending
    if line.line_status in {"cancelled", "returned", "return_pending"}:
        return False
    # Set line status to return_pending
    line.line_status = "return_pending"
    # Set returned_at to 3 minutes from now (return will be processed then)
    line.returned_at = ist_now() + timedelta(minutes=3)
    # Create refund for returned item (refund will be processed 3 min after return is processed)
    # Don't set refunded_at yet - it will be set when return is processed
    payment = order.payments[0] if order.payments else None
    refund = Refunds(
        payment_id=payment.payment_id if payment else None,
        order_product_id=line.order_product_id,
        refund_amt=Decimal(str(line.total_amount)),
        reason=reason,
        status="pending",
        requested_at=ist_now(),
        refunded_at=None,  # Will be set when return is processed
    )
    db.session.add(refund)
    # Don't restore stock yet - will be restored when return is processed
    return True


def _sync_order_status(order):
    """Sync order status based on line item statuses, distinguishing between cancel and return"""
    # Check if order is delivered (delivery date has passed)
    delivery_date_aware = ensure_ist_aware(order.delivery_date) if order.delivery_date else None
    is_delivered = delivery_date_aware and delivery_date_aware <= ist_now()
    current_status_lower = (order.status or '').lower()
    
    statuses = {line.line_status for line in order.order_products}
    
    # If all items are cancelled, set order to cancelled (only for non-delivered orders)
    if statuses and all(status == "cancelled" for status in statuses):
        if not is_delivered:
            order.status = "cancelled"
        # If delivered, don't change status - items should be returned, not cancelled
    
    # If any items are return_pending, set order to return requested
    elif any(status == "return_pending" for status in statuses):
        # Return requests are only valid for delivered orders
        if is_delivered:
            if current_status_lower not in ('return requested', 'returned'):
                order.status = "return requested"
        # For non-delivered orders, this shouldn't happen (returns only for delivered)
        # But if it does, set to return requested anyway
        else:
            order.status = "return requested"
    
    # If all items are returned, set order to returned
    elif statuses and all(status in ("returned", "cancelled") for status in statuses):
        if any(status == "returned" for status in statuses):
            if current_status_lower != 'returned':
                order.status = "returned"


def _within_return_window(order):
    """Check if order is within the 7-day return window after delivery"""
    if not order.delivery_date:
        return False
    delivery_date_aware = ensure_ist_aware(order.delivery_date)
    now = ist_now()
    # Only allow returns if order is delivered (delivery date has passed)
    if delivery_date_aware > now:
        return False
    # Calculate days since delivery (should be <= 7)
    days_since_delivery = (now.date() - delivery_date_aware.date()).days
    return days_since_delivery <= 7


@order_namespace.route("")
class orders_history(Resource):
    @jwt_required()
    @require_role('customer')
    @order_namespace.marshal_list_with(order_model)
    def get(self):
        user_id=int(get_jwt_identity())
        orders=Orders.query.filter_by(user_id=user_id).order_by(Orders.order_date.desc()).all()
        # Update delivery date and status for each order
        for order in orders:
            order.ensure_delivery_date()  # Ensure delivery date is 3 minutes after order
            order.update_status_based_on_delivery_date()
        db.session.commit()
        return orders, 200

    @jwt_required()
    @require_role('customer')
    @order_namespace.expect(create_order_model)
    def post(self):
        user_id = int(get_jwt_identity())
        data = request.json or {}
        
        items = data.get("items", [])
        shipping_address = data.get("shipping_address", "").strip()
        
        if not items:
            return {"message": "At least one item is required"}, 400
        if not shipping_address:
            user = User.query.get(user_id)
            shipping_address = user.address if user and user.address else ""
            if not shipping_address:
                return {"message": "Shipping address is required"}, 400
        
        subtotal = Decimal("0.00")
        order_products_list = []
        
        stock_adjustments = []
        for item in items:
            product_id = item.get("product_id")
            qty = item.get("qty", 1)
            
            if not product_id or qty < 1:
                continue
            
            product = Products.query.get(product_id)
            if not product:
                return {"message": f"Product {product_id} not found"}, 404
            if product.qty < qty:
                return {"message": f"Insufficient stock for {product.product_name}. Only {product.qty} left."}, 400
            
            unit_price = Decimal(str(product.price))
            discount = Decimal("0.00")
            total_item = unit_price * Decimal(str(qty)) - (unit_price * Decimal(str(qty)) * discount / Decimal("100"))
            subtotal += total_item
            
            order_products_list.append({
                "product_id": product_id,
                "qty": qty,
                "unit_price": float(unit_price),
                "discount": float(discount),
                "total_amount": float(total_item)
            })
            stock_adjustments.append((product, qty))
        
        if not order_products_list:
            return {"message": "No valid items to order"}, 400
        
        order_date = ist_now()
        delivery_date = order_date + timedelta(minutes=3)
        
        shipping_fee = Decimal("99.00") if subtotal > Decimal("0.00") else Decimal("0.00")
        tax_amount = (subtotal * Decimal("0.12")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        final_total = subtotal + shipping_fee + tax_amount
        payment_mode = (data.get("payment_mode") or "UPI").strip() or "UPI"
        
        order = Orders(
            user_id=user_id,
            order_date=order_date,
            delivery_date=delivery_date,
            status="pending",
            amount=final_total,
            shipping_fee=shipping_fee,
            tax_amount=tax_amount,
            shipping_address=shipping_address
        )
        db.session.add(order)
        db.session.flush()
        
        for op_data in order_products_list:
            order_product = OrdersProducts(
                order_id=order.order_id,
                product_id=op_data["product_id"],
                qty=op_data["qty"],
                unit_price=Decimal(str(op_data["unit_price"])),
                discount=Decimal(str(op_data["discount"])),
                total_amount=Decimal(str(op_data["total_amount"]))
            )
            db.session.add(order_product)
        
        payment = Payments(
            order_id=order.order_id,
            user_id=user_id,
            payment_mode=payment_mode,
            payment_status="paid",
            amount=final_total,
            payment_date=order_date,
        )
        db.session.add(payment)
        # Reduce inventory
        for product, qty in stock_adjustments:
            product.update_stock(product.qty - qty, commit=False)
        
        # Update order status based on delivery time (should be "processing" for new orders with 3 min delivery)
        order.update_status_based_on_delivery_date()
        
        db.session.commit()
        
        return order.order_details(), 201
    

@order_namespace.route("/<int:order_id>")
class order_details(Resource):
    @jwt_required()
    @require_role('customer')
    def get(self, order_id):
        user_id = int(get_jwt_identity())
        order = Orders.query.get(order_id)
        if not order:
            return {"message": "Order not found"}, 404
        if order.user_id != user_id:
            return {"message": "Unauthorized access to this order"}, 403
        # Ensure delivery date is 3 minutes after order date, then update status
        order.ensure_delivery_date()
        order.update_status_based_on_delivery_date()
        db.session.commit()
        return order.order_details(), 200
        

@order_namespace.route("/<int:order_id>/cancel")
class cancel_order(Resource):
    @jwt_required()
    @require_role('customer')
    def put(self, order_id):
        user_id = int(get_jwt_identity())
        order = Orders.query.filter_by(order_id=order_id, user_id=user_id).first()
        if not order:
            return _order_not_found()
        
        status = (order.status or "").lower()
        if status == "cancelled":
            return {"message": "Order already cancelled"}, 400
        
        # Check if order is delivered - cannot cancel delivered orders (must return instead)
        delivery_date_aware = ensure_ist_aware(order.delivery_date) if order.delivery_date else None
        is_delivered = delivery_date_aware and delivery_date_aware <= ist_now()
        if is_delivered:
            return {"message": "Cannot cancel delivered orders. Please use return instead."}, 400
        
        if status in {"return requested", "return_pending", "returned"}:
            return {"message": "Orders with return requests cannot be cancelled"}, 400

        payload = request.get_json(silent=True) or {}
        reason = (payload.get("reason") or "Customer requested cancellation").strip()

        any_updated = False
        for line in order.order_products:
            # Only cancel items that are not already cancelled, returned, or return_pending
            any_updated |= _cancel_line(order, line, reason)

        if not any_updated:
            return {"message": "Order cannot be cancelled. All items may already be cancelled, returned, or return pending."}, 400

        order.status = "cancelled"
        _sync_order_status(order)
        db.session.commit()
        return order.order_details(), 200


@order_namespace.route("/<int:order_id>/items/<int:order_product_id>/cancel")
class cancel_order_item(Resource):
    @jwt_required()
    @require_role('customer')
    def post(self, order_id, order_product_id):
        user_id = int(get_jwt_identity())
        order = Orders.query.filter_by(order_id=order_id, user_id=user_id).first()
        if not order:
            return _order_not_found()

        # Check if order is delivered - cannot cancel items in delivered orders (must return instead)
        delivery_date_aware = ensure_ist_aware(order.delivery_date) if order.delivery_date else None
        is_delivered = delivery_date_aware and delivery_date_aware <= ist_now()
        if is_delivered:
            return {"message": "Cannot cancel items in delivered orders. Please use return instead."}, 400

        status = (order.status or "").lower()
        if status in {"return requested", "return_pending", "returned"}:
            return {"message": "Item can no longer be cancelled"}, 400

        line = OrdersProducts.query.filter_by(order_id=order_id, order_product_id=order_product_id).first()
        if not line:
            return {"message": "Order item not found"}, 404

        payload = request.get_json(silent=True) or {}
        reason = (payload.get("reason") or "Customer requested cancellation").strip()

        if not _cancel_line(order, line, reason):
            return {"message": "Item already cancelled, returned, or return pending"}, 400

        _sync_order_status(order)
        db.session.commit()
        return order.order_details(), 200


@order_namespace.route("/<int:order_id>/return")
class return_order(Resource):
    @jwt_required()
    @require_role('customer')
    def post(self, order_id):
        user_id = int(get_jwt_identity())
        order = Orders.query.filter_by(order_id=order_id, user_id=user_id).first()
        if not order:
            return _order_not_found()

        # Check if order is delivered (delivery date has passed)
        delivery_date_aware = ensure_ist_aware(order.delivery_date) if order.delivery_date else None
        is_delivered = delivery_date_aware and delivery_date_aware <= ist_now()
        if not is_delivered:
            return {"message": "Only delivered orders can be returned."}, 400
        
        if not _within_return_window(order):
            return {"message": "Return window (7 days) has lapsed."}, 400

        payload = request.get_json(silent=True) or {}
        reason = (payload.get("reason") or "Customer requested return").strip()

        any_updated = False
        for line in order.order_products:
            # Only return items that are not already cancelled, returned, or return_pending
            any_updated |= _return_line(order, line, reason)

        if not any_updated:
            return {"message": "Order cannot be returned. All items may already be cancelled, returned, or return pending."}, 400

        order.status = "return requested"
        _sync_order_status(order)
        db.session.commit()
        return order.order_details(), 200


@order_namespace.route("/<int:order_id>/items/<int:order_product_id>/return")
class return_order_item(Resource):
    @jwt_required()
    @require_role('customer')
    def post(self, order_id, order_product_id):
        user_id = int(get_jwt_identity())
        order = Orders.query.filter_by(order_id=order_id, user_id=user_id).first()
        if not order:
            return _order_not_found()

        # Check if order is delivered (delivery date has passed)
        delivery_date_aware = ensure_ist_aware(order.delivery_date) if order.delivery_date else None
        is_delivered = delivery_date_aware and delivery_date_aware <= ist_now()
        if not is_delivered:
            return {"message": "Only delivered items can be returned."}, 400
        
        if not _within_return_window(order):
            return {"message": "Return window (7 days) has lapsed."}, 400

        line = OrdersProducts.query.filter_by(order_id=order_id, order_product_id=order_product_id).first()
        if not line:
            return {"message": "Order item not found"}, 404

        payload = request.get_json(silent=True) or {}
        reason = (payload.get("reason") or "Customer requested return").strip()

        if not _return_line(order, line, reason):
            return {"message": "Item already cancelled, returned, or return pending."}, 400

        _sync_order_status(order)
        db.session.commit()
        return order.order_details(), 200