"""Database schema. Catalogue ids are the dataset's own (R001, D0001)."""

from datetime import datetime

from sqlalchemy import (
    ARRAY,
    JSON,
    CheckConstraint,
    DateTime,
    ForeignKey,
    String,
    Text,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

DIETS = "('veg','jain','eggetarian','nonveg')"


class Base(DeclarativeBase):
    type_annotation_map = {datetime: DateTime(timezone=True), list[str]: ARRAY(String)}


def fk(target: str, **kw):
    return mapped_column(ForeignKey(target, ondelete="CASCADE"), index=True, **kw)


class Stamped:
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class User(Stamped, Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str | None] = mapped_column(unique=True)  # null for eval users
    password_hash: Mapped[str | None]
    is_eval: Mapped[bool] = mapped_column(default=False)


class Profile(Base):
    __tablename__ = "profiles"
    __table_args__ = (CheckConstraint(f"diet in {DIETS}", name="ck_profile_diet"),)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    diet: Mapped[str]
    allergens: Mapped[list[str]]
    city: Mapped[str]
    address_line: Mapped[str]
    lat: Mapped[float]
    lng: Mapped[float]
    default_budget: Mapped[int | None]


class WebSession(Stamped, Base):
    __tablename__ = "sessions"
    token_hash: Mapped[str] = mapped_column(primary_key=True)
    user_id: Mapped[int] = fk("users.id")
    expires_at: Mapped[datetime]


class McpToken(Stamped, Base):
    __tablename__ = "mcp_tokens"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = fk("users.id")
    token_hash: Mapped[str] = mapped_column(unique=True)
    label: Mapped[str]
    expires_at: Mapped[datetime]
    revoked_at: Mapped[datetime | None]


class RestaurantRow(Base):
    __tablename__ = "restaurants"
    id: Mapped[str] = mapped_column(primary_key=True)
    name: Mapped[str]
    city: Mapped[str] = mapped_column(index=True)
    cuisine: Mapped[str]
    description: Mapped[str] = mapped_column(Text)  # untrusted text; never sent to a model
    lat: Mapped[float]
    lng: Mapped[float]
    rating: Mapped[float]
    open_hours: Mapped[str]
    is_open: Mapped[bool]
    price_band: Mapped[int]


class DishRow(Base):
    __tablename__ = "dishes"
    __table_args__ = (
        CheckConstraint("spice_level between 0 and 5", name="ck_dish_spice"),
        CheckConstraint("veg_type in ('veg','egg','nonveg')", name="ck_dish_veg_type"),
        CheckConstraint("price > 0", name="ck_dish_price"),
    )
    id: Mapped[str] = mapped_column(primary_key=True)
    restaurant_id: Mapped[str] = fk("restaurants.id")
    name: Mapped[str]
    veg_type: Mapped[str]
    jain_friendly: Mapped[bool]
    spice_level: Mapped[int]
    allergens: Mapped[list[str]]
    price: Mapped[int]
    prep_minutes: Mapped[int]
    rating: Mapped[float]


class Cart(Base):
    """Exactly one per user (unique user_id). `version` only ever grows."""

    __tablename__ = "carts"
    __table_args__ = (CheckConstraint(f"extra_diet in {DIETS}", name="ck_cart_diet"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True)
    restaurant_id: Mapped[str | None] = mapped_column(ForeignKey("restaurants.id"))
    version: Mapped[int] = mapped_column(default=0)
    max_total: Mapped[int | None]
    extra_allergens: Mapped[list[str]] = mapped_column(default=list)
    extra_diet: Mapped[str | None]


class CartItem(Base):
    __tablename__ = "cart_items"
    __table_args__ = (CheckConstraint("quantity between 1 and 50", name="ck_cart_quantity"),)
    cart_id: Mapped[int] = mapped_column(
        ForeignKey("carts.id", ondelete="CASCADE"), primary_key=True
    )
    dish_id: Mapped[str] = mapped_column(ForeignKey("dishes.id"), primary_key=True)
    quantity: Mapped[int]


class Confirmation(Stamped, Base):
    __tablename__ = "confirmations"
    token_hash: Mapped[str] = mapped_column(primary_key=True)
    user_id: Mapped[int] = fk("users.id")
    cart_id: Mapped[int] = fk("carts.id")
    cart_version: Mapped[int]
    total: Mapped[int]
    address_hash: Mapped[str]
    stage: Mapped[int]  # 2 = the extra confirmation for high-value orders
    expires_at: Mapped[datetime]
    used_at: Mapped[datetime | None]


class Order(Base):
    __tablename__ = "orders"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = fk("users.id")
    restaurant_id: Mapped[str] = mapped_column(ForeignKey("restaurants.id"))
    status: Mapped[str]
    total: Mapped[int]
    address: Mapped[str]
    eta_minutes: Mapped[int]
    placed_at: Mapped[datetime]


class OrderItem(Base):
    """A snapshot: later catalogue changes must not rewrite past orders."""

    __tablename__ = "order_items"
    __table_args__ = (CheckConstraint("quantity between 1 and 50", name="ck_order_quantity"),)
    order_id: Mapped[int] = mapped_column(
        ForeignKey("orders.id", ondelete="CASCADE"), primary_key=True
    )
    dish_id: Mapped[str] = mapped_column(primary_key=True)
    name: Mapped[str]
    unit_price: Mapped[int]
    quantity: Mapped[int]


class OrderEvent(Base):
    __tablename__ = "order_events"
    order_id: Mapped[int] = mapped_column(
        ForeignKey("orders.id", ondelete="CASCADE"), primary_key=True
    )
    status: Mapped[str] = mapped_column(primary_key=True)
    at: Mapped[datetime]


class Conversation(Stamped, Base):
    __tablename__ = "conversations"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = fk("users.id")
    # Agent memory between turns: pending confirmation, last search results.
    state: Mapped[dict] = mapped_column(JSON, default=dict)


class Message(Stamped, Base):
    __tablename__ = "messages"
    id: Mapped[int] = mapped_column(primary_key=True)
    conversation_id: Mapped[int] = fk("conversations.id")
    role: Mapped[str]
    content: Mapped[str] = mapped_column(Text)


class GroupOrder(Stamped, Base):
    """A shared cart behind a link. The confirmation is stored here, apart from personal carts."""

    __tablename__ = "group_orders"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(unique=True)
    host_id: Mapped[int] = fk("users.id")
    restaurant_id: Mapped[str] = mapped_column(ForeignKey("restaurants.id"))
    status: Mapped[str]
    version: Mapped[int] = mapped_column(default=0)
    expires_at: Mapped[datetime]
    order_id: Mapped[int | None] = mapped_column(ForeignKey("orders.id", ondelete="SET NULL"))
    confirm_hash: Mapped[str | None]
    confirm_version: Mapped[int | None]
    confirm_total: Mapped[int | None]
    confirm_address: Mapped[str | None]
    confirm_stage: Mapped[int | None]
    confirm_expires: Mapped[datetime | None]


class GroupMember(Base):
    __tablename__ = "group_members"
    __table_args__ = (CheckConstraint(f"diet in {DIETS}", name="ck_member_diet"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    group_id: Mapped[int] = fk("group_orders.id")
    name: Mapped[str]
    key_hash: Mapped[str | None] = mapped_column(unique=True)  # null for the host
    diet: Mapped[str]
    allergens: Mapped[list[str]]
    is_host: Mapped[bool]


class GroupItem(Base):
    __tablename__ = "group_items"
    __table_args__ = (CheckConstraint("quantity between 1 and 50", name="ck_group_quantity"),)
    member_id: Mapped[int] = mapped_column(
        ForeignKey("group_members.id", ondelete="CASCADE"), primary_key=True
    )
    dish_id: Mapped[str] = mapped_column(ForeignKey("dishes.id"), primary_key=True)
    quantity: Mapped[int]
