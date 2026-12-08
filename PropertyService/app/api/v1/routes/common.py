from fastapi import Request


def single_response(request: Request, data: dict) -> dict:
    return {"data": data, "request_id": request.state.request_id}


def list_response(request: Request, result: dict) -> dict:
    return {**result, "request_id": request.state.request_id}
