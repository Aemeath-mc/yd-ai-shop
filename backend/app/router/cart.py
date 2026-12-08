from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.db.postgres import get_db
from app.schemas.cart import CartCreateIn, CartListOut, CartItemOut, CartUpdateIn
from app.service.cart_service import CartService
from app.service.tracking_service import record_success
from app.utils.user_deps import get_current_user

router = APIRouter(prefix="/cart", tags=["cart"])


@router.get("", response_model=CartListOut)
def read_cart(user=Depends(get_current_user), db: Session = Depends(get_db)):
    return CartService(db).list(user.id)


@router.post("", response_model=CartItemOut)
def add_cart(data: CartCreateIn, request: Request, user=Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        result = CartService(db).add(user.id, data)
        record_success(request, "add_to_cart", goods_id=data.goods_id)
        return result
    except ValueError as error:
        raise HTTPException(400, str(error))


@router.post("/{cart_id}/update", response_model=CartItemOut)
def update_cart(cart_id: int, data: CartUpdateIn, user=Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        return CartService(db).update(user.id, cart_id, data)
    except ValueError as error:
        raise HTTPException(400, str(error))


@router.post("/{cart_id}/delete")
def delete_cart(cart_id: int, user=Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        return CartService(db).delete(user.id, cart_id)
    except ValueError as error:
        raise HTTPException(400, str(error))
