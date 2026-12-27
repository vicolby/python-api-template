# python-api-template

Strict Python template for the AI era: a [cookiecutter](https://github.com/cookiecutter/cookiecutter) template for a FastAPI service, where linters, a type checker and layout rules catch what an AI agent (or a person) gets wrong, and each failure says how to fix it.

```sh
uvx cookiecutter gh:vicolby/python-api-template
```

## What you get

- **FastAPI on Python 3.14** (or 3.15), managed with [uv](https://docs.astral.sh/uv/), with `uv.lock` included. 3.14 is the default because every tool below supports it.
- **The module layout from [fastapi-best-practices#4](https://github.com/zhanymkanov/fastapi-best-practices/issues/4)**: `app/core/` for shared code, one package per business module in `app/modules/` (`routes.py`, `schemas.py`, `models.py`, `service.py`, ...), `app/routes.py` registering every router, and `tests/` mirroring `app/`.
- **[returns](https://github.com/dry-python/returns)** for failures as values: the example `notes` module's service returns `Result`, and its routes map it to responses.
- **ruff** with every rule selected (except the few that conflict with `ruff format` or with each other, and copyright headers until you choose a license), and `ruff format`.
- **mypy** in strict mode, plus extra error codes and the returns and pydantic plugins.
- **[wemake-python-styleguide](https://github.com/wemake-services/wemake-python-styleguide)** with every rule on and no ignores.
- **pytest** with 100% branch coverage required.
- **[june](https://github.com/vicolby/june)** rules that enforce the layout and the import layers. For now these cover structure and imports only, with no code-style rules.
- pre-commit hooks and a GitHub Actions workflow that run all of the above.

## Run the checks

In a generated project:

```sh
git init && make install && make check
```

`make check` runs lint, typecheck, test and `june verify`. The generated README lists every target and june rule.

## Variables

| Variable | Default |
| --- | --- |
| `project_name` | `My Service` |
| `project_slug` | from the name, such as `my-service` |
| `project_description` | `A FastAPI service.` |
| `author_name`, `author_email` | placeholders |
| `python_version` | `3.14` (or `3.15`; generation then runs `uv lock`) |

This repository's CI generates a project for each Python version, runs every check on it, and runs june over the whole generated tree.
