from flask_restx import Namespace, Resource, fields
from flask import request
from models.product_management import *
from extensions import db
from flask_jwt_extended import jwt_required, get_jwt_identity
from utils.rolecheck import require_role

product_namespace=Namespace("products",description="Product Catalog & Purchase API's (Customer's)")

product_model=product_namespace.model("Products",{
    "product_id":fields.Integer(),
    "product_name":fields.String(),
    "product_desc":fields.String(),
    "price":fields.Float(),
    "qty":fields.Integer(),
    "stock_status":fields.String(),
    "images":fields.String(),
})


def _product_payload(product: Products) -> dict:
    return {
        "product_id": product.product_id,
        "product_name": product.product_name,
        "product_desc": product.product_desc,
        "price": float(product.price),
        "qty": product.qty,
        "stock_status": product.stock_status,
        "images": product.images,
        "specifications": [
            {
                "spec_id": spec.spec_id,
                "spec_title": spec.spec_title,
                "spec_desc": spec.spec_desc,
            }
            for spec in product.specifications
        ],
    }


@product_namespace.route("")
class list_products(Resource):
    @product_namespace.marshal_list_with(product_model)
    def get(self):
        search_data=request.args.get("search")
        if search_data:
            products=Products.query.filter(Products.product_name.ilike(f"%{search_data}%")).all()
        else:
            products=Products.query.all()
        return products, 200
    

@product_namespace.route("/<int:product_id>")
class product_detail(Resource):
    @jwt_required(optional=True)
    @product_namespace.response(404, "Product not found")
    def get(self, product_id: int):
        # Allow public access to product details (no authentication required)
        # Authentication is optional - if provided, it's validated but not required
        product = Products.query.get(product_id)
        if not product:
            product_namespace.abort(404, "Product not found")
        return _product_payload(product), 200


@product_namespace.route("/<int:product_id>/buy")
class buy_product(Resource):
    @jwt_required()
    @require_role('customer')
    def post(self,product_id):
        user_id=int(get_jwt_identity())
        product=Products.query.get(product_id)
        if not product:
            return {"message":"Product not found"},404
        elif product.qty<=0:
            return {"message":"Product Out of Stock"},400
        product.update_stock(product.qty-1)
        
        inv_log=InventoryMgmt(product_id=product_id,update_qty=-1,reason=f"Product placed by user {user_id}")
        inv_log.add_inventory_log()
        return {"message":"Order placed successfully"},201