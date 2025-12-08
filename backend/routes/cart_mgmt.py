from flask import request
from flask_restx import Namespace, Resource, fields
from flask_jwt_extended import jwt_required, get_jwt_identity
from extensions import db
from models.cart_model import Cart
from models.product_management import Products
from utils.rolecheck import require_role


cart_namespace=Namespace("cart", description="Cart management APIs")
cart_model=cart_namespace.model("Cart_Add", {
    "product_id": fields.Integer(required=True),
    "qty": fields.Integer(required=False)})

cart_swag_model = cart_namespace.model("Cart_Swag", {
    "cart_id": fields.Integer(),
    "product_id": fields.Integer(),
    "qty": fields.Integer()
})



@cart_namespace.route("")
class cart_mgmt(Resource):
    @jwt_required()
    @require_role('customer')
    def get(self):
        user_id = int(get_jwt_identity())
        cart_items = Cart.query.filter_by(user_id=user_id).all()
        cart_data = []
        for item in cart_items:
            product = Products.query.get(item.product_id)
            if product:
                cart_data.append({
                    "cart_id": item.cart_id,
                    "product_id": item.product_id,
                    "qty": item.qty,
                    "name": product.product_name,
                    "price": float(product.price),
                    "image": product.images or "",
                    "stock_status": product.stock_status
                })
        return {"cart": cart_data}, 200


    @jwt_required()
    @require_role('customer')
    @cart_namespace.expect(cart_model)
    def post(self):
        user_id = int(get_jwt_identity())
        data = request.json
        product = Products.query.get(data.get("product_id"))
        if not product:
            return {"message": "Product not found"}, 404

        requested_qty = data.get("qty", 1)
        if requested_qty < 1:
            return {"message": "Quantity must be at least 1"}, 400

        cart_item = Cart.query.filter_by(user_id=user_id, product_id=data["product_id"]).first()
        if cart_item:
            # Check if adding this quantity would exceed stock
            total_qty = cart_item.qty + requested_qty
            if total_qty > product.qty:
                return {
                    "message": f"Insufficient stock. Only {product.qty} available. You already have {cart_item.qty} in cart."
                }, 400
            cart_item.qty = total_qty
        else:
            # Check if requested quantity exceeds stock
            if requested_qty > product.qty:
                return {
                    "message": f"Insufficient stock. Only {product.qty} available."
                }, 400
            new_item = Cart(user_id=user_id, product_id=data["product_id"], qty=requested_qty)
            db.session.add(new_item)
        db.session.commit()
        return {"message": "Product added to cart"}, 201





@cart_namespace.route("/<int:item_id>")
class delete_cart(Resource):
    @jwt_required()
    @require_role('customer')
    def delete(self, item_id):
        user_id = int(get_jwt_identity())
        cart_item = Cart.query.filter_by(cart_id=item_id, user_id=user_id).first()
        if not cart_item:
            return {"message": "Product not found in cart"}, 404
        db.session.delete(cart_item)
        db.session.commit()
        return {"message": "Product removed from cart"}, 200

    @jwt_required()
    @require_role('customer')
    def patch(self, item_id):
        user_id = int(get_jwt_identity())
        cart_item = Cart.query.filter_by(cart_id=item_id, user_id=user_id).first()
        if not cart_item:
            return {"message": "Product not found in cart"}, 404
        
        data = request.json
        new_qty = data.get("qty")
        if new_qty is None:
            return {"message": "qty is required"}, 400
        if new_qty < 1:
            return {"message": "Quantity must be at least 1"}, 400
        
        # Check if new quantity exceeds product stock
        product = Products.query.get(cart_item.product_id)
        if not product:
            return {"message": "Product not found"}, 404
        
        if new_qty > product.qty:
            return {
                "message": f"Insufficient stock. Only {product.qty} available."
            }, 400
        
        cart_item.qty = new_qty
        db.session.commit()
        return {"message": "Cart item updated", "cart_id": cart_item.cart_id, "qty": cart_item.qty}, 200