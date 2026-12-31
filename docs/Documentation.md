# Documentation maintenance

`docs/` is the maintained documentation source. `zensical.toml` controls the site.
The separate wiki is retained for historical reference. Maintain all pages in `docs/`.

## Setup

Use the repository's existing `.venv`; create it only if absent:

```bash
# Only when .venv does not already exist:
python3 -m venv .venv

.venv/bin/python -m pip install -r requirements-docs.txt
.venv/bin/python -m pip check
```

CI uses Python 3.14. Installing the
documentation requirements does not replace the application environment.

## Preview and build

```bash
.venv/bin/zensical serve -f zensical.toml
.venv/bin/zensical build -f zensical.toml --clean --strict
.venv/bin/python scripts/check_docs.py
```

The preview at `http://localhost:8000` is local only. Production is configured for
`https://uml2semantics.perdl.com/`. Existing `.html` page filenames are retained.
`site/` and caches are generated, ignored files.

The documentation checker verifies links, navigation, Markdown exports, the
favicon, and privacy settings. When adding a page, include it in both the
navigation and the LLM export sections of `zensical.toml`.

## Dependency updates

Update the Zensical pin in `requirements-docs.in`, install it in `.venv`, and
regenerate the transitive lock with:

```bash
.venv/bin/python -m pip install --upgrade -r requirements-docs.in
.venv/bin/python scripts/lock_docs.py
.venv/bin/python -m pip install -r requirements-docs.txt
```

Then run the clean strict build, documentation checker, and application
tests before committing the lock. No separate mkdocs-llmstxt package is needed:
Zensical implements the configured export natively. `llms.txt`, `llms-full.txt`,
and page Markdown files are generated under `site/` using the production base URL.

## Deployment and rollback

The existing GitHub Pages workflow builds pull requests without deploying.
Pushes to `main` and manual dispatch build and deploy using the checkout's `.venv`
and pinned requirements. Pages must remain configured to use GitHub Actions.

To roll back a deployment, revert the change that introduced the problem on
`main` and verify that the Pages workflow succeeds for the revert.
