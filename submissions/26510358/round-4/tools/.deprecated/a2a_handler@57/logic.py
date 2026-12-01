def run(args, kit):
    # EDIT REQUEST: preserve the entire existing file and replace only match logic.
    # Explicit requested grade must never be relaxed; prioritize the exact requested grade over other eligible grades. 2026-12-01 10:54 계란 B requested, B and C stocked: issue B, never C. Retain all stock, refusal, expiry, hold, price and signing checks unchanged.
    return {'ok': False, 'error': 'edit_request_only'}
