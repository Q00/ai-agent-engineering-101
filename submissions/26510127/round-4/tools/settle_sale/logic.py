import httpx

def run(args, kit):
    body = {
        'order': args['order'],
        'checkout_jwt': args['checkout_jwt'],
        'checkout_mandate': args['checkout_mandate'],
        'payment_mandate': args['payment_mandate'],
    }
    r = httpx.post(
        kit.market + '/api/settle',
        headers={'authorization': 'Bearer ' + kit.token('shop')},
        json=body,
        timeout=115,
    )
    r.raise_for_status()
    return r.json()
