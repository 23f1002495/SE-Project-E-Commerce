from extensions import db
from datetime import datetime
from decimal import Decimal
from utils.timezone_utils import ist_now

def _ist_now_naive():
    """Return current IST datetime (with both date and time) as naive datetime for database defaults."""
    dt = ist_now()
    # Ensure we have both date and time components
    return datetime(dt.year, dt.month, dt.day, dt.hour, dt.minute, dt.second, dt.microsecond)

class Products(db.Model):
    __tablename__ = "products"
    
    product_id = db.Column(db.Integer, primary_key=True)
    product_name = db.Column(db.String(50), nullable=False)
    product_desc = db.Column(db.Text, nullable=False)
    price = db.Column(db.Numeric(10, 2), nullable=False)
    qty = db.Column(db.Integer, default=0, nullable=False)
    stock_status = db.Column(db.String(20), default='Out of Stock', nullable=False)
    images = db.Column(db.Text, nullable=True) 
    
    # Relationships
    specifications = db.relationship('Specifications', backref='product', lazy=True, cascade='all, delete-orphan')
    inventory_logs = db.relationship('InventoryMgmt', backref='product', lazy=True, cascade='all, delete-orphan')
    
    def add_prod(self):
        """Add a new product"""
        db.session.add(self)
        db.session.commit()
        return self
    
    def edit_prod(self, **kwargs):
        """Edit product fields"""
        for key, value in kwargs.items():
            if hasattr(self, key):
                setattr(self, key, value)
        db.session.commit()
        return self
    
    def delete_prod(self):
        """Delete the product"""
        db.session.delete(self)
        db.session.commit()
        return True
    
    def update_stock(self, new_qty, commit=True):
        """Update stock quantity and status"""
        self.qty = new_qty
        if self.qty <= 0:
            self.stock_status = 'Out of Stock'
        elif self.qty < 10:
            self.stock_status = 'Low Stock'
        else:
            self.stock_status = 'In Stock'
        if commit:
            db.session.commit()
        return self
    
    def prod_details(self):
        """Get product details with specifications"""
        return {
            'product_id': self.product_id,
            'product_name': self.product_name,
            'product_desc': self.product_desc,
            'price': float(self.price),
            'qty': self.qty,
            'stock_status': self.stock_status,
            'images': self.images,
            'specifications': [spec.spec_details() for spec in self.specifications]
        }


class Specifications(db.Model):
    __tablename__ = "specifications"
    
    spec_id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(db.Integer, db.ForeignKey('products.product_id'), nullable=False)
    spec_title = db.Column(db.String(100), nullable=False)
    spec_desc = db.Column(db.String(200), nullable=False)
    
    def spec_details(self):
        """Get specification details"""
        return {
            'spec_id': self.spec_id,
            'spec_title': self.spec_title,
            'spec_desc': self.spec_desc
        }


class InventoryMgmt(db.Model):
    __tablename__ = "inventory_mgmt"
    
    inv_log_id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(db.Integer, db.ForeignKey('products.product_id'), nullable=False)
    update_qty = db.Column(db.Integer, nullable=False)  # Positive for additions, negative for deductions
    reason = db.Column(db.String(100), nullable=False)
    last_update = db.Column(db.DateTime, default=_ist_now_naive, nullable=False)
    
    def add_inventory_log(self):
        """Add a new inventory log entry"""
        db.session.add(self)
        db.session.commit()
        return self
    
    def update_stock(self, product_id, update_qty, reason):
        """Update stock and create inventory log entry"""
        product = Products.query.get(product_id)
        if product:
            # Create inventory log entry
            self.product_id = product_id
            self.update_qty = update_qty
            self.reason = reason
            self.last_update = ist_now()
            
            # Update product stock
            new_qty = product.qty + update_qty
            product.update_stock(new_qty)
            
            # Save inventory log
            db.session.add(self)
            db.session.commit()
        return self
    
    def hist_stock_changes(self, product_id):
        """Get historical stock changes for a product"""
        return InventoryMgmt.query.filter_by(product_id=product_id).order_by(InventoryMgmt.last_update.desc()).all()
    
    @staticmethod
    def total_stock(product_id):
        """Calculate total stock for a product"""
        product = Products.query.get(product_id)
        if product:
            return product.qty
        return 0