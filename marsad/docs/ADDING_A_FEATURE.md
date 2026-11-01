# Adding a feature

A short walk through adding a feature to Mrsad, on both sides. The rules behind each step are in
[ARCHITECTURE_STANDARD.md](ARCHITECTURE_STANDARD.md): §3 for the backend, §8 for the frontend.
The existing `scheduling` feature (backend) and `dashboard` feature (frontend) are small,
complete examples to copy from.

## Backend (`marsad/backend/app/features/<feature>/`)

Create only the layer folders the feature has code for. Each one is a package whose
`__init__.py` re-exports what it holds.

1. **`models/`**: one SQLAlchemy model per file, on `app.core.database.Base`. Import each model
   in `app/models.py`, so Alembic sees it. Then write a migration with
   `alembic revision --autogenerate`, read it, and check `alembic check` is clean.
2. **`dto/`**: the Pydantic request and response models, on `app.core.dto.APIModel`. A class
   name is an OpenAPI schema name, so it must be unique across the API.
3. **`validators/`**: pure checks that the DTOs' `field_validator`s call. They do no I/O.
4. **`repositories/`**: every query, as module-level `async def`s taking `session` first. ORM
   only, with no SQL strings. They never commit.
5. **`services/`**: the rules. They take `session`, call repositories, and decide where the
   transaction commits. They never import FastAPI.
6. **`controllers/`**: the handlers, as plain `async def`s with no decorator.
   - Guard every handler with a dependency from `app.core.dependencies` in its signature:
     `UniversityUser`, `TeachingUser`, `DirectorUser` or `PlatformAdminUser`.
   - Call one service and return a DTO.
   - Raise `APIError` for anything the caller should see.
   - The function name becomes the operationId, so pick it with care and do not rename it later.
7. **`routes/`**: the route table, and nothing else.
   - Start each module with `router = APIRouter(prefix=..., tags=[...])`.
   - Map each path to its handler:
     `router.add_api_route("/path", x_controller.handler, methods=["GET"], response_model=...)`.
   - Split a controller that grows past about 300 lines by use case, give each part its own
     routes module, and mount the parts in order from `routes/__init__.py`.
8. **`dependencies/`**: providers for app-scoped objects on `app.state`. Use the shared ones in
   `app.core.dependencies.providers` before writing another.
9. **`jobs/`**: work the ticker or the lifespan runs. Register it in `app/ticker.py` or `app/main.py`.
10. **`__init__.py`**: the feature's surface. It exports `router`, plus whatever another feature
   is allowed to use. When the feature takes part in an import cycle, export lazily with
   `app.core.surface.lazy_exports`, as `attendance` and `proctoring` do.
11. **Mount the router** in `app/router.py`, at the place in the list where its URLs belong.
12. **Settings**: add them to a group in `app/core/config/`, document them in `.env.example`, and
    add them to [CONFIGURATION.md](CONFIGURATION.md).

Then check:

```bash
.venv/Scripts/python -m ruff check . && .venv/Scripts/python -m ruff format --check .
.venv/Scripts/python -m mypy
.venv/Scripts/python scripts/check_structure.py
.venv/Scripts/python -m pytest
```

**The SIS** is reached only through `app.core.sis_client`, and the one write it allows is the
roster drop (root CLAUDE.md, invariant 1). A new feature that needs SIS data reads the mirrored
tables in `app.core.reference.models`.

## Frontend (`marsad/frontend/src/features/<feature>/`)

1. **`services/<feature>.service.js`**: reads are TanStack Query hooks built on `useAuth()`'s
   `request`. Writes are plain functions that a component calls inside its own `useMutation`.
2. **`pages/<Name>Page.jsx`**: one routed screen per file, plus the pieces it renders in
   `components/`. Hooks, pure helpers and styles go in `hooks/`, `utils/` and `styles/` when the
   feature has them.
3. **`index.js`**: re-exports the pages the route map imports, and nothing else.
4. **The route**: import the page in `src/App.jsx` from the feature's `index.js`, and add its
   `<Route>`. A page in the header also needs its item in `src/shared/data/navigation.js`.
5. **Sharing**: a feature never imports another feature. Code a second feature needs moves into
   `src/shared/`:
   - `api/` for network code;
   - `ui/` for small components;
   - `hooks/`, `utils/` and `styles/` for the rest.
6. **Styles**: use the tokens in `src/shared/styles/tokens.css`, never a hard-coded colour.

Then check:

```bash
npm run lint && npm test && npm run build
node scripts/check-structure.mjs
```

The fixed parts of the design are listed in `marsad/CLAUDE.md` under "Frontend rules": the five
header items, the logo from `/api/branding`, the footer and the light and dark themes. A new
feature fits inside them rather than adding to them.
