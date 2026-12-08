import base64

from app.utils.config import ALIPAY_APP_ID, ALIPAY_APP_PRIVATE_KEY, ALIPAY_GATEWAY, ALIPAY_PUBLIC_KEY, ALIPAY_RETURN_URL


def _pem(raw: str, kind: str) -> str:
    from Cryptodome.PublicKey import RSA

    raw = raw.strip().replace("\\n", "\n")
    if raw.startswith("-----BEGIN "):
        return raw
    body = "".join(raw.split())
    key = RSA.import_key(base64.b64decode(body, validate=True))
    return key.export_key(format="PEM", pkcs=8 if kind == "private" else 1).decode("ascii")


def _client():
    try:
        from alipay import AliPay
        from alipay.utils import AliPayConfig
        from Cryptodome.PublicKey import RSA
    except ImportError as error:
        raise RuntimeError("未安装支付宝 SDK，请配置 python-alipay-sdk") from error

    if not ALIPAY_APP_ID or not ALIPAY_APP_PRIVATE_KEY or not ALIPAY_PUBLIC_KEY:
        raise RuntimeError("未配置支付宝沙箱参数")
    keys = {}
    for kind, raw, label in (("private", ALIPAY_APP_PRIVATE_KEY, "应用私钥"),
                             ("public", ALIPAY_PUBLIC_KEY, "支付宝公钥")):
        try:
            key = RSA.import_key(_pem(raw, kind))
        except (ValueError, IndexError, TypeError) as error:
            raise RuntimeError(f"{label}格式无效，请从支付宝沙箱控制台重新复制完整密钥") from error
        if key.size_in_bits() < 2048 or key.has_private() != (kind == "private"):
            raise RuntimeError(f"{label}须为 RSA2 使用的 2048 位或以上 RSA 密钥")
        keys[kind] = key.export_key().decode("ascii")
    return AliPay(appid=ALIPAY_APP_ID, app_notify_url=None,
                  app_private_key_string=keys["private"],
                  alipay_public_key_string=keys["public"], sign_type="RSA2", debug=True,
                  config=AliPayConfig(timeout=10))


def build_pay_url(order_no: str, amount: str, subject: str) -> str:
    client = _client()
    query = client.api_alipay_trade_page_pay(out_trade_no=order_no, total_amount=amount,
                                             subject=subject[:256], return_url=ALIPAY_RETURN_URL, notify_url=None)
    return f"{ALIPAY_GATEWAY}?{query}"


def verify_return(params: dict) -> bool:
    if params.get("app_id") != ALIPAY_APP_ID:
        return False
    if params.get("sign_type") != "RSA2" or not params.get("sign"):
        return False
    try:
        client = _client()
        data = {key: value for key, value in params.items() if value not in (None, "")}
        signature = data.pop("sign", None)
        return bool(signature and client.verify(data, signature))
    except (RuntimeError, ValueError, TypeError):
        return False


def query_trade(order_no: str) -> dict:
    from alipay.exceptions import AliPayException

    try:
        response = _client().api_alipay_trade_query(out_trade_no=order_no)
    except (AliPayException, OSError, ValueError, TypeError) as error:
        raise RuntimeError("支付宝交易查询失败，请稍后重试") from error
    if response.get("code") != "10000" or response.get("out_trade_no") != order_no:
        raise RuntimeError("支付宝尚未确认该订单交易")
    return response
