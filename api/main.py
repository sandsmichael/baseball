"""FastAPI app: research, fantasy, draft and data routes under /api.

    uvicorn api.main:app --port 8020
"""
import logging
import threading
from contextlib import asynccontextmanager

import requests
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from bball import config
from bball.fantasy.yahoo import auth as yahoo_auth

from .deps import YahooUnavailable, creds_file, yahoo_configured
from .routers import bowman_discounts, collectables, cosmic, player_cards, data, draft, fantasy, offseason, prospects, quant, research

log = logging.getLogger(__name__)
TOKEN_REFRESH_SECONDS = 50 * 60


def _refresh_token() -> None:
    try:
        if yahoo_auth.token_is_expired(creds_file()):
            ok = yahoo_auth.refresh_tokens(creds_file())
            log.info('Yahoo token refresh %s', 'OK' if ok else 'FAILED')
    except Exception as e:
        log.warning('Yahoo token refresh error: %s', e)


def _token_refresh_loop(stop: threading.Event) -> None:
    while not stop.wait(TOKEN_REFRESH_SECONDS):
        _refresh_token()


@asynccontextmanager
async def lifespan(app: FastAPI):
    stop = threading.Event()
    if yahoo_configured():
        _refresh_token()
        threading.Thread(target=_token_refresh_loop, args=(stop,), daemon=True, name='yahoo-token').start()
    else:
        log.warning('Yahoo credentials not found at %s; fantasy endpoints will return 503', creds_file())
    yield
    stop.set()


def create_app() -> FastAPI:
    app = FastAPI(title='bball API', version='0.1.0', lifespan=lifespan,
                  description='Baseball research, fantasy management and draft prep.')
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[f'http://{host}:{port}' for host in ('localhost', '127.0.0.1') for port in (5173, 5180)],
        allow_methods=['*'],
        allow_headers=['*'],
    )

    @app.exception_handler(YahooUnavailable)
    async def yahoo_unavailable(_: Request, exc: YahooUnavailable):
        return JSONResponse(status_code=503, content={'error': str(exc), 'detail': str(exc)})

    @app.exception_handler(StarletteHTTPException)
    async def http_error(_: Request, exc: StarletteHTTPException):
        return JSONResponse(status_code=exc.status_code, content={'error': exc.detail, 'detail': exc.detail},
                            headers=getattr(exc, 'headers', None))

    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, exc: RequestValidationError):
        errors = exc.errors()
        msg = '; '.join(f"{'.'.join(str(p) for p in e['loc'][1:])}: {e['msg']}" for e in errors)
        return JSONResponse(status_code=422, content={'error': msg, 'detail': _jsonable(errors)})

    @app.exception_handler(requests.HTTPError)
    async def upstream_error(request: Request, exc: requests.HTTPError):
        status = exc.response.status_code if exc.response is not None else None
        log.warning('Upstream error on %s: %s', request.url.path, exc)
        return JSONResponse(status_code=502, content={'error': f'Upstream data source returned {status} '
                                                               f'(not published or unavailable)'})

    @app.exception_handler(Exception)
    async def unhandled(request: Request, exc: Exception):
        log.exception('Unhandled error on %s', request.url.path)
        return JSONResponse(status_code=500, content={'error': f'{type(exc).__name__}: {exc}'})

    for module in (bowman_discounts, collectables, cosmic, player_cards, research, offseason, prospects, quant, draft, fantasy, data):
        app.include_router(module.router)

    @app.get('/api/health')
    def health():
        return {'status': 'ok', 'season': config.CURRENT_SEASON, 'yahoo_configured': yahoo_configured()}

    return app


def _jsonable(errors: list[dict]) -> list[dict]:
    return [{k: (v if k != 'ctx' else {ck: str(cv) for ck, cv in v.items()}) for k, v in e.items() if k != 'url'}
            for e in errors]


app = create_app()
