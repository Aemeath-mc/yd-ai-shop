from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.postgres import get_db
from app.schemas.address import AddressIn, AddressOut
from app.service.address_service import AddressService
from app.utils.user_deps import get_current_user

router = APIRouter(prefix="/addresses", tags=["addresses"])


@router.get("", response_model=list[AddressOut])
def read_addresses(user=Depends(get_current_user), db: Session = Depends(get_db)):
    return AddressService(db).list(user.id)


@router.post("", response_model=AddressOut, status_code=201)
def create_address(data: AddressIn, user=Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        return AddressService(db).create(user.id, data)
    except ValueError as error:
        raise HTTPException(400, str(error))


@router.post("/{address_id}/update", response_model=AddressOut)
def update_address(address_id: int, data: AddressIn, user=Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        return AddressService(db).update(user.id, address_id, data)
    except ValueError as error:
        raise HTTPException(400, str(error))


@router.post("/{address_id}/delete")
def delete_address(address_id: int, user=Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        return AddressService(db).delete(user.id, address_id)
    except ValueError as error:
        raise HTTPException(400, str(error))
