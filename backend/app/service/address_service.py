from app.models.address import Address
from app.models.regions import Region


class AddressService:
    def __init__(self, db):
        self.db = db

    def list(self, user_id):
        rows = self.db.query(Address).filter(Address.user_id == user_id).order_by(Address.is_default.desc(), Address.id.desc()).all()
        return [self.to_out(row) for row in rows]

    def create(self, user_id, data):
        self.validate_regions(data.province_id, data.city_id, data.district_id)
        if not self.db.query(Address.id).filter(Address.user_id == user_id).first() or data.is_default:
            self.db.query(Address).filter(Address.user_id == user_id).update({"is_default": False})
            data.is_default = True
        row = Address(user_id=user_id, **data.model_dump())
        self.db.add(row); self.db.commit(); self.db.refresh(row)
        return self.to_out(row)

    def update(self, user_id, address_id, data):
        row = self.own(user_id, address_id)
        self.validate_regions(data.province_id, data.city_id, data.district_id)
        if data.is_default:
            self.db.query(Address).filter(Address.user_id == user_id, Address.id != address_id).update({"is_default": False})
        for key, value in data.model_dump().items():
            setattr(row, key, value)
        self.db.commit(); self.db.refresh(row)
        return self.to_out(row)

    def delete(self, user_id, address_id):
        row = self.own(user_id, address_id)
        self.db.delete(row); self.db.commit()
        return {"message": "删除成功", "id": address_id}

    def own(self, user_id, address_id):
        row = self.db.query(Address).filter(Address.user_id == user_id, Address.id == address_id).first()
        if not row:
            raise ValueError("收货地址不存在")
        return row

    def validate_regions(self, province_id, city_id, district_id):
        province = self.db.get(Region, province_id)
        city = self.db.get(Region, city_id)
        if not province or province.level != 1 or not province.is_enabled:
            raise ValueError("请选择有效省份")
        if not city or city.level != 2 or city.parent_id != province.id or not city.is_enabled:
            raise ValueError("请选择匹配的城市")
        if district_id:
            district = self.db.get(Region, district_id)
            if not district or district.level != 3 or district.parent_id != city.id or not district.is_enabled:
                raise ValueError("请选择匹配的区县")

    def to_out(self, row):
        ids = [row.province_id, row.city_id, row.district_id]
        regions = {item.id: item for item in self.db.query(Region).filter(Region.id.in_([i for i in ids if i])).all()}
        province = regions.get(row.province_id); city = regions.get(row.city_id); district = regions.get(row.district_id)
        names = [item.name for item in (province, city, district) if item]
        full = "".join(dict.fromkeys(names)) + row.detail
        return {**row.__dict__, "province_name": province.name if province else "", "city_name": city.name if city else "",
                "district_name": district.name if district else None, "full_address": full}
