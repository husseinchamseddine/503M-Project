"""Create demo identities once; never reset an existing account's credentials."""
import secrets
import click
from flask.cli import with_appcontext
from sqlalchemy import select, text
from werkzeug.security import generate_password_hash
from . import db
from .models import User, SellerProfile


@click.command("seed-accounts")
@with_appcontext
def seed_accounts():
    db.session.execute(text("SELECT pg_advisory_xact_lock(503002)"))
    created = []
    specs = [
        ("admin@example.test", "Default Admin", "ADMIN", None),
        ("finance@example.test", "Finance Officer", "FINANCE", None),
        ("buyer@example.test", "Demo Buyer", "BUYER", None),
        ("verified@example.test", "Verified Seller", "BUYER", "VERIFIED"),
        ("unverified@example.test", "Unverified Seller", "BUYER", "UNVERIFIED"),
    ]
    for email, name, kind, verification in specs:
        query = select(User).where(User.account_type == "ADMIN") if kind == "ADMIN" else select(User).where(User.email == email)
        existing = db.session.execute(query).scalars().first()
        if existing:
            if existing.account_type != kind:
                raise click.ClickException("Seed email already in use; refusing to change account role")
            if verification and not db.session.get(SellerProfile, existing.id):
                raise click.ClickException("Seed seller email already in use; refusing to promote account")
            continue
        # Do not silently promote existing accounts; this is initial local seed only.
        if db.session.execute(select(User).where(User.email == email)).scalars().first():
            raise click.ClickException("Seed email already in use; refusing to change account role")
        secret = secrets.token_urlsafe(24)
        user = User(email=email, full_name=name, phone="0000000000", account_type=kind,
                    password_hash=generate_password_hash(secret), must_change_credentials=kind == "ADMIN")
        db.session.add(user)
        db.session.flush()
        if verification:
            db.session.add(SellerProfile(user_id=user.id, store_name=name, verification_status=verification))
        created.append((email, secret, user.id))
    db.session.commit()
    for email, secret, uid in created:
        click.echo(f"{email}  id={uid}  password={secret}")
    if not created:
        click.echo("Seed accounts already exist. No credentials reset.")


@click.command('seed-products')
@with_appcontext
def seed_products():
    """Create local demonstration products without replacing existing products."""
    from .models import Product
    db.session.execute(text('SELECT pg_advisory_xact_lock(503003)'))
    specs = [
        ('verified@example.test', 'Demo Laptop', 'Published laptop for checkout', 89900, 5, 'PUBLISHED'),
        ('verified@example.test', 'Demo Headphones', 'One remaining item for race testing', 4999, 1, 'PUBLISHED'),
        ('verified@example.test', 'Demo Draft', 'Not visible in the public catalog', 1200, 3, 'DRAFT'),
        ('unverified@example.test', 'Unverified Shop Draft', 'Cannot be published until verified', 2500, 4, 'DRAFT'),
    ]
    created = 0
    for address, name, description, price, stock, status in specs:
        user = db.session.scalar(select(User).where(User.email == address).with_for_update())
        profile = db.session.get(SellerProfile, user.id) if user else None
        if not profile or user.suspended or (status == 'PUBLISHED' and profile.verification_status != 'VERIFIED'):
            raise click.ClickException('Run seed-accounts first; demo sellers must be active and appropriately verified')
        if db.session.scalar(select(Product).where(Product.seller_id == user.id, Product.name == name).limit(1)):
            continue
        db.session.add(Product(seller_id=user.id, name=name, description=description, price_cents=price, stock=stock, status=status))
        created += 1
    db.session.commit()
    click.echo(f'Created {created} demonstration products; existing products unchanged.')


@click.command('seed-coupons')
@with_appcontext
def seed_coupons():
    from datetime import datetime, timedelta, timezone
    from decimal import Decimal
    from .models import Coupon
    db.session.execute(text('SELECT pg_advisory_xact_lock(503004)'))
    finance = db.session.scalar(select(User).where(User.email == 'finance@example.test', User.account_type == 'FINANCE'))
    if not finance or finance.suspended:
        raise click.ClickException('Run seed-accounts first; finance account must be active')
    timestamp = datetime.now(timezone.utc)
    for name, end, maximum in [('WELCOME10',30,100),('EXPIRED10',-1,100),('LASTUSE10',30,1)]:
        if db.session.scalar(select(Coupon).where(Coupon.code == name)):
            continue
        db.session.add(Coupon(code=name,discount_type='PERCENT',percentage=Decimal('10'),valid_from=timestamp-timedelta(days=2),valid_until=timestamp+timedelta(days=end),max_uses=maximum,created_by=finance.id))
    db.session.commit()
    click.echo('Demo coupons available: WELCOME10, EXPIRED10, LASTUSE10 (existing coupons unchanged).')
