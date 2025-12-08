from extensions import db
from datetime import datetime

class Cart(db.Model):
    __tablename__ = "Cart"
    cart_id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey("products.product_id"), nullable=False)
    qty = db.Column(db.Integer, default=1)

