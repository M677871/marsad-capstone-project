"""Feature modules (docs/ARCHITECTURE_REFACTOR.md §4.1).

Each feature holds its own routes, service logic, schemas and models. A feature imports
`app.core`; `app.core` never imports a feature.
"""
