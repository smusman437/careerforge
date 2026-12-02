"""Shared API helpers: context access and the error format."""

from __future__ import annotations

from fastapi import Request

from app.context import AppContext


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str):
        self.status = status
        self.code = code
        self.message = message


def get_ctx(request: Request) -> AppContext:
    return request.app.state.ctx


def error_body(code: str, message: str) -> dict:
    return {"error": {"code": code, "message": message}}
