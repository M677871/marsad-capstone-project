# Middleware

The concerns every HTTP request shares live in `marsad/backend/app/core/middleware/`. Routes and
services never repeat them.

| Module | What it does |
|---|---|
| `cors.py` | `install_cors(app, settings)`: Starlette's `CORSMiddleware`, with the allowed origins from `CORS_ORIGINS` |
| `security_headers.py` | `SecurityHeadersMiddleware`: five response headers on every HTTP response |
| `exception_handlers.py` | `install_error_handlers(app)`: the four handlers that give every error one body shape |

## Registration order

`app.main.create_app` registers them in this order, and the order matters:

```python
install_cors(app, settings)                  # 1
app.add_middleware(SecurityHeadersMiddleware)  # 2
install_error_handlers(app)                  # 3
```

Starlette runs the middleware added last first, so the security headers wrap CORS. That puts
them on every response that comes through the stack, including CORS preflight answers and CORS
rejections.

Where an error response comes from decides whether it gets them:
- **The first three handlers** run inside both middlewares, in Starlette's exception middleware.
  Their responses (every 4xx, and an `APIError` of any status) carry the CORS and security headers
  like any other response.
- **The catch-all handler for unhandled exceptions** is installed on Starlette's server-error
  middleware, which sits outside all user middleware. Its 500 response passes through neither.

## CORS (`cors.py`)

- **Origins:** only those in `CORS_ORIGINS` (the dashboard's). The WebSocket endpoints check the
  same list themselves (`core/realtime/protocol.py`), because CORS does not apply to a WebSocket
  handshake.
- **Methods:** `GET`, `POST`, `PUT`, `PATCH`, `DELETE`.
- **Request headers:**
  - `Authorization` and `Content-Type`;
  - `Range`: the evidence-clip player fetches a clip in byte ranges, with its token in a header,
    never in the URL.
- **Exposed response headers:**
  - `Content-Disposition`: the file name of a report export;
  - `Content-Range`: the total size of a clip.

## Security headers (`security_headers.py`)

A pure ASGI middleware. It adds each header only when the response does not already set it:

| Header | Value | Why |
|---|---|---|
| `X-Content-Type-Options` | `nosniff` | The browser trusts the declared content type |
| `X-Frame-Options` | `DENY` | The API is never framed |
| `Content-Security-Policy` | `frame-ancestors 'none'` | The same, for current browsers |
| `Referrer-Policy` | `no-referrer` | No URL leaks to another site |
| `Cache-Control` | `no-store` | API responses name people and are never cached |

It passes WebSocket connections through untouched: they carry no HTTP response body to protect,
and their origin check lives in `core/realtime/protocol.py`.

## Exception handlers (`exception_handlers.py`)

Every error body has one shape, `{"error": {"code", "message", "details"?}}`, built by
`core/errors/error_body`.

| Handler | Catches | Answers |
|---|---|---|
| `_api_error_handler` | `APIError`, raised by services and routes | The error's own status, code, message, details and headers |
| `_validation_error_handler` | `RequestValidationError` | 422 `validation_error`, with one `{path, message}` per problem |
| `_http_exception_handler` | Starlette's `HTTPException` | Its status, with code `not_found`, `method_not_allowed` or `http_error` |
| `_unhandled_error_handler` | any other exception | 500 `internal_error`, and a log line |

**The 500 log line carries no personal data.**
- A database error or a validation error quotes the data it failed on. For those, the log keeps
  the stack, the error type, the SQLSTATE, and the constraint, table and field names, but
  withholds the message.
- Any other exception is a programming error, and it is logged in full.
- The logger keeps its original name, `app.core.errors`, so log filters still match.

## What is deliberately not middleware

- **Mapping a SIS failure to an API error.** It stays where each SIS call is made: the identity
  routes, the admin onboarding service and the drop decision. Each answers with its own message,
  which a global handler could not reproduce.
- **Request logging and timing.** Mrsad has none, and this refactor added none.

## Adding middleware

Write it as a pure ASGI class or an `install_*` function in `core/middleware/`, export it from
`core/middleware/__init__.py`, and register it in `create_app` at the place in the order above
that it needs. Then check:
- the HTTP baseline, CORS preflights included;
- that WebSockets still connect, since a WebSocket is not an HTTP request.
